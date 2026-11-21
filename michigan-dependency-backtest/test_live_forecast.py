from datetime import date, datetime, timezone
from http.client import IncompleteRead
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from forecast import changes, make_issue, rank, read_json, refresh, writer
from road_forecast.evaluation import evaluate
from road_forecast.public_audit import AECTables
from road_forecast.sources import (
    Capture, Index, SourceError, load_ad_parser, parse_plan, reconciled_ad_rows, safe_url,
)


DAY = date(2026, 11, 20)
STAMP = datetime(2026, 11, 20, 17, tzinfo=timezone.utc)
CONFIG = {"notice_start": "2025-10-01", "notice_inventory_reviewed": True}
EVIDENCE = {"url": "https://www.semcog.org/example.pdf", "sha256": "a" * 64,
            "page": 5, "document_date": "2026-08-31", "known_public_by": STAMP.isoformat(),
            "kind": "TIP listing", "detail": "Fixture construction row"}


def row(job="111111", **fields):
    return {"job": job, "phase": "CON", "status": "programmed", "year": 2027,
            "job_type": "trunkline", "scope": "Fixture reconstruction", "county": "Oakland",
            "effective": "2026-08-31", "publisher": "SEMCOG", "evidence": EVIDENCE, **fields}


def ad(jobs, day, contract="12345-111111", verified=True):
    return {"ad_day": day, "jobs": jobs, "contract": contract, "source_verified": verified}


class ForecastTests(TestCase):
    def test_rank_cutoff_bundle_ties_and_unknowns(self):
        rows = [row(str(111110 + i)) for i in range(14)] + [row("999999", year=2028)]
        proof = dict.fromkeys((r["job"] for r in rows[:-2]), EVIDENCE)
        proof["999999"] = EVIDENCE
        prior = [ad(["111110", "111111"], DAY.isoformat()), ad(["111112"], None)]
        result, counts, quarantine = rank(rows, prior, DAY, proof, CONFIG["notice_start"])
        self.assertEqual([r["job"] for r in result], [str(i) for i in range(111113, 111123)])
        self.assertEqual(counts["eligible"], 11)
        self.assertEqual(counts["cutoff_ambiguous"], 2)
        self.assertIn("111112", quarantine)
        self.assertIn("111123", quarantine)

    def test_fiscal_boundary_and_amendment_removal(self):
        rows = [row("111110", year=2026), row(), row("111112", year=2028),
                row("111111", status="removed", effective="2026-09-10")]
        picked, _, _ = rank(rows, [], date(2026, 9, 30),
                            dict.fromkeys((r["job"] for r in rows), EVIDENCE), CONFIG["notice_start"])
        self.assertEqual(picked, [])
        self.assertEqual(rank([row()], [], date(2026, 9, 30),
                              {"111111": EVIDENCE}, CONFIG["notice_start"])[0][0]["score"], -4)

    def test_conflicting_sources_and_repeatable_issue(self):
        rows = [row(), row("111111", publisher="WATS", year=2028, effective="2026-09-02")]
        args = (rows, [], STAMP, {"111111": EVIDENCE}, CONFIG, [], ["2026-10-02"], None)
        first, quarantine = make_issue(*args)
        self.assertEqual(first, make_issue(*args)[0])
        self.assertEqual(first["shortlist"], [])
        self.assertIn("111111", quarantine)

    def test_movement_tracks_score_source_and_rank(self):
        old = {"shortlist": [{"job": "111111", "rank": 4, "score": -4,
                              "evidence": EVIDENCE, "supporting_evidence": [EVIDENCE]}]}
        new = [{**old["shortlist"][0], "score": 0, "rank": 2}]
        self.assertEqual(changes(old, new, DAY.isoformat())[0]["reason"], "Fiscal-year rollover")

    def test_partial_keeps_last_good_and_one_writer(self):
        with TemporaryDirectory() as temp:
            store = Path(temp)
            export = store / "public" / "forecast-status.json"
            with writer(store), self.assertRaisesRegex(SourceError, "writer owns"):
                with writer(store):
                    self.fail("A second writer acquired the lock")
            with patch("forecast.capture_plans", return_value=([row()], [])), \
                 patch("forecast.capture_ads", return_value=([], ["2026-11-06"], [])), \
                 patch("forecast.verify_origins", return_value={"111111": EVIDENCE}), \
                 patch("forecast.utc_now", return_value=STAMP):
                first = refresh(store, CONFIG, export)
            self.assertEqual(first["latest_attempt"]["state"], "success")
            with patch("forecast.capture_plans", side_effect=SourceError("HTTP 503")), \
                 patch("forecast.utc_now", return_value=STAMP):
                partial = refresh(store, CONFIG, export)
            self.assertEqual(partial["latest_attempt"]["state"], "partial")
            self.assertEqual(first["pointer"], partial["pointer"])
            self.assertEqual(first["issue"], read_json(export)["issue"])
            self.assertEqual(len(list((store / "issues").iterdir())), 1)

    def test_partial_saves_extracted_rows_without_publishing_an_issue(self):
        with TemporaryDirectory() as temp:
            store = Path(temp)
            ads = [ad(["111111"], "2026-11-19")]
            with patch("forecast.capture_plans", return_value=([row()], [{"reason": "Open amendment"}])), \
                 patch("forecast.capture_ads", return_value=(ads, ["2026-11-20"], [])), \
                 patch("forecast.utc_now", return_value=STAMP):
                status = refresh(store, CONFIG)
            self.assertIsNone(status["issue"])
            attempt = read_json(next((store / "attempts").glob("*.json")))
            data = read_json(store / attempt["extracted_data"]["path"])
            self.assertEqual(data["plans"], [row()])
            self.assertEqual(data["advertisements"], ads)


class SourceTests(TestCase):
    def test_index_reads_exact_letting_ids_and_https(self):
        index = Index('<input title="2026-11-06" onclick="getLettingInfo.htm?letting=2026-11-06&index=0">')
        self.assertEqual(index.lettings, {date(2026, 11, 6): 0})
        for url in ["http://www.semcog.org/x", "https://www.semcog.org@example.org/x"]:
            with self.subTest(url=url), self.assertRaises(SourceError):
                safe_url(url)

    def test_semcog_wrap_preserves_identity_and_citation(self):
        text = ("2027 Trunklin\ne\n217215 CON Program\nmed\nMDOT MDOT I-94BL\n"
                "over Black River Rehabilitation 0.000 Bridge 1000 St. Clair S/TIP\n")
        results = parse_plan(text, "SEMCOG", EVIDENCE, "2026-08")
        self.assertEqual(results[0]["job"], "217215")
        self.assertEqual(results[0]["county"], "St. Clair")
        self.assertEqual(results[0]["status"], "programmed")
        self.assertEqual(results[0]["scope"], "I-94BL over Black River Rehabilitation")
        self.assertEqual(results[0]["evidence"]["page"], 1)

    def test_university_bundled_tabulation_keeps_both_ids(self):
        html = ("<h2>Bid Tabulations</h2><table><tr><td>P00024025 &amp; P00024145</td></tr></table>"
                "<h2>Other list</h2><table><tr><td>P00024731</td></tr></table>")
        self.assertEqual(AECTables(html).tables["Bid Tabulations"], {"P00024025", "P00024145"})

    def test_frozen_ad_parser_extracts_bundle_and_first_ad(self):
        text = ("NOTICE OF ADVERTISEMENTS\n\fCall Number Contract ID\n 004 77032-214965 NH 77032 214965A 26A1124\n"
                "       BFP 77032 217215A 26A1003\n"
                "Description: I-94BL road reconstruction in St. Clair County.\n"
                "Date Advertised: 9/25/2026\n")
        rows = reconciled_ad_rows(text, "2026-11-06", load_ad_parser())
        self.assertEqual(rows[0]["jobs"], ["214965", "217215"])
        self.assertEqual(rows[0]["ad_day"], "2026-09-25")


    def test_missing_call_heading_row_fails_closed(self):
        text = "Call Number Contract ID\n 004 77032-214965\n\fCall Number Contract ID\nUnparsed call"
        with self.assertRaisesRegex(SourceError, "page 2"):
            reconciled_ad_rows(text, "2026-11-06", load_ad_parser())

    def test_incomplete_publisher_response_is_a_source_error(self):
        with TemporaryDirectory() as temp:
            capture = Capture(Path(temp))
            with patch.object(capture.opener, "open", side_effect=IncompleteRead(b"partial")):
                with self.assertRaisesRegex(SourceError, "IncompleteRead"):
                    capture.get("https://www.semcog.org/example.pdf")
            self.assertEqual(capture.receipts[0]["error"], "IncompleteRead")


class EvaluationTests(TestCase):
    def test_partial_horizon_does_not_create_a_negative(self):
        issue = {"id": "x", "window_start": "2026-11-21", "window_end": "2027-11-20",
                 "cutoff": STAMP.isoformat(), "published_at": STAMP.isoformat(),
                 "shortlist": [{"job": "111111"}]}
        day = date(2027, 11, 20)
        partial = evaluate([issue], [], day, (date(2027, 1, 1), day))
        complete = evaluate([issue], [], day, (date(2026, 11, 21), day))
        self.assertEqual(partial["outcomes_by_issue"]["x"]["111111"], "pending")
        self.assertEqual(complete["outcomes_by_issue"]["x"]["111111"], "miss")

    def test_earliest_published_top_10_credits_bundle_once(self):
        shared = {"window_start": "2026-11-21", "window_end": "2027-11-20",
                  "cutoff": "2026-11-20T17:00:00+00:00"}
        first = {**shared, "id": "a", "published_at": "2026-11-20T18:00:00+00:00",
                 "shortlist": [{"job": "111111"}, {"job": "111112"}]}
        later = {**shared, "id": "b", "published_at": "2026-11-23T18:00:00+00:00",
                 "shortlist": [{"job": "111111"}, {"job": "111113"}]}
        report = evaluate([later, first],
                          [ad(["111111", "111112"], "2026-11-25"), ad(["111113"], None)],
                          date(2026, 12, 1))
        self.assertEqual(len(report["credited_events"]), 1)
        self.assertEqual(report["credited_events"][0]["lead_days"], 5)
        self.assertEqual(report["outcomes_by_issue"]["b"],
                         {"111111": "observed_credited_elsewhere", "111113": "unknown"})
