from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from forecast import read_json
from road_forecast.documents import HTMLText, extract_block, handoff, ingest, locate_claim, review_record, validate_claim
from road_forecast.sources import SourceError, digest


QUOTE = "City of Example issued C-1725, Jefferson water main replacement, on July 2, 2026."
CLAIM = {"event_type": "solicitation", "buyer": "City of Example", "package_id": "C-1725",
         "scope": "Jefferson water main replacement", "date_text": "July 2, 2026", "quote": QUOTE}
ITEM = {"url": "https://example.com/bid", "format": "html", "group": "drinking water",
        "namespace": "example-bid"}
RECEIPT = {"url": ITEM["url"], "sha256": "a" * 64}


class MockReader:
    model = "test-model"

    def __init__(self, *records):
        self.calls = 0
        self.records = records

    def __call__(self, text, source_format, allowed_events):
        self.calls += 1
        locators = {"line": 1} if source_format == "html" else {"start_line": 1, "end_line": 1}
        return {"records": [{**locators, **{k: v for k, v in record.items() if k != "quote"}}
                            for record in self.records]}


class DocumentReaderTests(TestCase):
    def test_exact_source_quote_and_fields_required(self):
        self.assertEqual(validate_claim(CLAIM, QUOTE)["event_date"], "2026-07-02")
        for key, value in (("quote", "This quote was fabricated."),
                           ("package_id", "1725"), ("package_id", "C"),
                           ("scope", "Lincoln water main replacement"),
                           ("date_text", "July 3, 2026")):
            with self.subTest(key=key, value=value), self.assertRaises(SourceError):
                validate_claim({**CLAIM, key: value}, QUOTE)

    def test_html_keeps_distinct_rows(self):
        text = HTMLText("<table><tr><td>City A</td><td>C-1725</td><td>Planned shaft</td></tr>"
                        "<tr><td>City B</td><td>A-1725</td><td>Road resurfacing</td></tr></table>").text()
        claim = {"event_type": "plan", "package_id": "C-1725", "buyer": "City A",
                 "scope": "Road resurfacing", "date_text": "", "quote": " ".join(text.split())}
        with self.assertRaisesRegex(SourceError, "Quotation"):
            validate_claim(claim, text, "html")

    def test_quote_cannot_end_inside_a_package_identifier(self):
        full = "City of Example issued Jefferson water main replacement C-1725."
        clipped = full.removesuffix("25.")
        claim = {**CLAIM, "package_id": "C-17", "date_text": "", "quote": clipped}
        with self.assertRaisesRegex(SourceError, "Quotation"):
            validate_claim(claim, clipped, full_text=full)
        with self.assertRaisesRegex(SourceError, "Quotation"):
            validate_claim(claim, full)

    def test_locators_copy_source_and_leave_unsupported_model_fields_blank(self):
        before, after = QUOTE.split(", Jefferson ")
        text = f"{before},\nJefferson {after}\nThen the meeting adjourned."
        fields = {k: v for k, v in CLAIM.items() if k != "quote"}
        raw = {**fields, "start_line": 1, "end_line": 2, "package_id": "1725", "date_text": "2026"}
        claim = locate_claim(raw, text, "pdf", text)
        self.assertEqual(claim["quote"], QUOTE)
        self.assertEqual(claim["scope"], CLAIM["scope"])
        self.assertEqual(claim["package_id"], "")
        self.assertIsNone(claim["event_date"])
        self.assertEqual(claim["unresolved_fields"], ["package_id", "date_text"])

    def test_cache_retains_valid_evidence_and_candidate_only_matches(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            reader = MockReader(CLAIM, {**CLAIM, "line": 2})
            first = extract_block(root, ITEM, RECEIPT, reader, None, 0, len(QUOTE), QUOTE)
            self.assertEqual(first, extract_block(root, ITEM, RECEIPT, reader, None, 0, len(QUOTE), QUOTE))
            self.assertEqual(reader.calls, 1)
            self.assertEqual(len(first["rejected"]), 1)
            other = {**ITEM, "url": "https://example.com/award"}
            other_receipt = {"url": other["url"], "sha256": "b" * 64}
            extract_block(root, other, other_receipt, reader, None, 0, len(QUOTE), QUOTE)
            extract_block(root, {**ITEM, "namespace": "unrelated-year"}, RECEIPT, reader, None, 0, len(QUOTE), QUOTE)
            queue = handoff(root)
            self.assertEqual(len(queue["evidence"]), 3)
            exact = queue["exact_key_candidates"]
            self.assertEqual([len(candidate["record_ids"]) for candidate in exact], [2, 1])
            self.assertTrue(all(record["review_state"] == "pending" for record in queue["evidence"]))
            self.assertEqual(queue["forecast_eligible"], 0)

    def test_ingest_saves_partial_handoff_after_publisher_failure(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            html = root / "ad.html"
            html.write_text(f"<p>{QUOTE}</p>", encoding="utf-8")
            manifest = {"publisher_hosts": ["example.com"], "documents": [
                ITEM, {**ITEM, "url": "https://example.com/failing"},
            ]}
            with patch("road_forecast.documents.Capture.get",
                       side_effect=[(html, RECEIPT), SourceError("HTTP 503")]):
                run = ingest(root, manifest, MockReader(CLAIM))
            self.assertEqual(run["state"], "partial")
            self.assertEqual(run["handoff_records"], 1)
            self.assertEqual(read_json(root / "handoff.json")["evidence"][0]["quote"], QUOTE)
            self.assertEqual(len(list((root / "runs").glob("*.json"))), 1)

    def test_review_is_scoped_to_evidence_version_and_changes_no_forecast(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            reader = MockReader(CLAIM)
            extract_block(root, ITEM, RECEIPT, reader, None, 0, len(QUOTE), QUOTE)
            record = handoff(root)["evidence"][0]
            review_record(root, record["id"], "unsupported", "Archive metadata contradicts the event.")
            self.assertEqual(handoff(root)["exact_key_candidates"], [])
            review_record(root, record["id"], "supported", "Validated against the signed publisher notice.")
            extract_block(root, ITEM, {**RECEIPT, "sha256": "c" * 64},
                          reader, None, 0, len(QUOTE), QUOTE)
            queue = handoff(root)
            self.assertEqual({row["review_state"] for row in queue["evidence"]}, {"supported", "pending"})
            self.assertEqual(queue["forecast_eligible"], 0)
            self.assertEqual(len(list((root / "reviews").glob("*.json"))), 2)

    def test_capture_handoff_reuses_exact_blob_and_detects_corruption(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            html = f"<p>{QUOTE}</p>".encode()
            checksum = digest(html)
            blob = root / "blobs" / checksum[:2] / checksum
            blob.parent.mkdir(parents=True)
            blob.write_bytes(html)
            receipt = {**RECEIPT, "sha256": checksum}
            manifest = {"publisher_hosts": ["example.com"], "documents": [ITEM]}
            with patch("road_forecast.documents.Capture.get", return_value=(blob, receipt)) as fetch:
                captured = ingest(root, manifest, None)
                self.assertEqual(captured["state"], "captured")
                extracted = ingest(root, manifest, MockReader(CLAIM), from_run=captured["id"])
                self.assertEqual(extracted["handoff_records"], 1)
                fetch.assert_called_once()
            blob.write_bytes(b"Changed bytes")
            bad = ingest(root, manifest, MockReader(CLAIM), from_run=captured["id"])
            self.assertEqual(bad["state"], "partial")
            self.assertIn("did not match its hash", bad["documents"][0]["gaps"][0]["reason"])
