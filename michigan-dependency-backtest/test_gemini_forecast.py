from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from forecast import read_json, refresh
from road_forecast import gemini
from road_forecast.sources import SourceError
from test_live_forecast import CONFIG, EVIDENCE, STAMP, ad, row


PROGRESS = {**EVIDENCE, "detail": "Preliminary engineering along the I-94 corridor.", "page": 6}


class GeminiForecastTests(TestCase):
    def refresh(self, store, reply, *, key="fixture-key", gaps=(), ads=(), stamp=STAMP):
        rows = [row(), row("111112"), row("111112", phase="PE", status="obligated", evidence=PROGRESS),
                row("111113"), row("111114", evidence={
                    **EVIDENCE, "known_public_by": datetime(2027, 1, 1, tzinfo=timezone.utc).isoformat(),
                })]
        with patch("forecast.capture_plans", return_value=(rows, list(gaps))), \
             patch("forecast.capture_ads", return_value=(list(ads), ["2026-11-06"], [])), \
             patch("forecast.verify_origins", return_value=dict.fromkeys(("111111", "111112"), EVIDENCE)), \
             patch("forecast.utc_now", return_value=stamp), \
             patch("road_forecast.gemini.request_batch", return_value=reply) as request:
            status = refresh(store, CONFIG, gemini_key=key)
        return status, request

    def response(self):
        return [{"job": "111111", "phase": "", "quote": ""},
                {"job": "111112", "phase": "PE", "quote": PROGRESS["detail"]}]

    def test_gemini_signal_reorders_shadow_and_archive_is_cached(self):
        with TemporaryDirectory() as temp:
            store = Path(temp)
            status, request = self.refresh(store, self.response(), ads=[ad(["111113"], "2026-11-19")])
            self.assertEqual(status["latest_attempt"]["gemini"]["comparison"], "archived")
            self.assertEqual(status["latest_attempt"]["gemini"]["projects_processed"], 2)
            self.assertEqual([r["job"] for r in request.call_args.args[0]], ["111111", "111112"])
            self.assertEqual([r["job"] for r in status["issue"]["shortlist"]], ["111111", "111112"])
            first_attempt, = (store / "attempts").glob("*.json")
            shadow = read_json(first_attempt)["gemini_evidence"]
            self.assertEqual([r["job"] for r in shadow["gemini_top10"]], ["111112", "111111"])
            self.assertEqual(shadow["signals"]["111112"]["source"], PROGRESS)
            second, request = self.refresh(store, None, ads=[ad(["111113"], "2026-11-19")],
                                           stamp=STAMP + timedelta(hours=1))
            request.assert_not_called()
            self.assertEqual(second["latest_attempt"]["gemini"]["requests"], 0)
            self.assertEqual(second["latest_attempt"]["gemini"]["archive_sha256"],
                             status["latest_attempt"]["gemini"]["archive_sha256"])

    def test_gemini_processes_records_but_respects_source_gates(self):
        with TemporaryDirectory() as temp:
            store = Path(temp)
            status, request = self.refresh(store, self.response(), ads=[ad(["111113"], "2026-11-19")],
                                           gaps=[{"source": "SEMCOG", "reason": "Amendment under review"}])
            request.assert_called_once()
            self.assertEqual(status["latest_attempt"]["gemini"]["comparison"], "withheld")
            self.assertEqual(status["latest_attempt"]["gemini"]["verified_signals"], 1)
            self.assertIsNone(status["issue"])

    def test_hallucinated_quote_cannot_feed_ranking_or_cache(self):
        with TemporaryDirectory() as temp:
            store = Path(temp)
            reply = self.response()
            reply[1]["quote"] = "The project is guaranteed to bid."
            status, _ = self.refresh(store, reply, ads=[ad(["111113"], "2026-11-19")])
            self.assertEqual(status["latest_attempt"]["gemini"]["state"], "partial")
            self.assertEqual(status["latest_attempt"]["gemini"]["comparison"], "withheld")
            self.assertEqual(status["issue"]["shortlist"][0]["job"], "111111")
            self.assertEqual(list((store / "gemini-extractions").glob("*.json")), [])
            self.assertNotIn("guaranteed", json.dumps(status))

    def test_missing_secret_reports_gap_without_a_request(self):
        with TemporaryDirectory() as temp:
            status, request = self.refresh(Path(temp), None, key="")
            request.assert_not_called()
            self.assertEqual(status["latest_attempt"]["gemini"]["reason"], "GEMINI_API_KEY is missing")
            self.assertEqual(status["issue"]["method"], "plan-fiscal-year/v1")

    def test_api_key_uses_header_and_provider_errors_are_redacted(self):
        with patch("road_forecast.gemini.build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError(
                gemini.ENDPOINT, 429, "credential-bearing provider message", {}, None)
            with self.assertRaisesRegex(SourceError, r"^Gemini returned HTTP 429$"):
                gemini.request_batch([], "fixture-key")
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.get_header("X-goog-api-key"), "fixture-key")
            self.assertNotIn("fixture-key", request.full_url)
            self.assertNotIn(b"fixture-key", request.data)

    def test_structured_rest_response_is_decoded(self):
        payload = [{"job": "111111", "phase": "", "quote": ""}]
        envelope = {"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"thought": True, "text": "Ignored reasoning"},
            {"text": json.dumps(payload)},
        ]}}]}
        with patch("road_forecast.gemini.build_opener") as opener:
            opener.return_value.open.return_value = BytesIO(json.dumps(envelope).encode())
            self.assertEqual(gemini.request_batch([], "fixture-key"), payload)
            body = json.loads(opener.return_value.open.call_args.args[0].data)
            self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
            self.assertEqual(body["generationConfig"]["responseJsonSchema"]["type"], "array")
