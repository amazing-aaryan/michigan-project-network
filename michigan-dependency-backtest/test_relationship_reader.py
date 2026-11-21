"""Regression checks for source gates in relationship discovery."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from forecast import atomic_json, json_bytes
from road_forecast.relationships import (
    candidates,
    effective_reviews,
    export_reviewed,
    grounded_edge,
    record_review,
    verify_review,
)
from road_forecast.sources import SourceError, digest

TEXT = ("The River Pump Station was built as a separate city project. The "
        "Downtown Water Treatment Plant needs its output in order to operate.")
QUOTE = "The Downtown Water Treatment Plant needs its output in order to operate."
PROJECTS = [
    {"id": "pump", "title": "River Pump Station", "buyer": "City",
     "aliases": ["River Pump Station"]},
    {"id": "plant", "title": "Downtown Water Treatment Plant", "buyer": "City",
     "aliases": ["Downtown Water Treatment Plant"]},
]


class RelationshipTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = Path(temporary.name)
        raw = b"test publisher bytes"
        checksum = digest(raw)
        self.blob = self.store / "blobs" / checksum[:2] / checksum
        self.blob.parent.mkdir(parents=True)
        self.blob.write_bytes(raw)
        text_hash = digest(TEXT.encode("utf-8"))
        atomic_json(self.store / "relationship-text" / (text_hash + ".json"), {"text": TEXT})
        self.run = {"projects": PROJECTS, "documents": [{
            "id": "minutes", "date": "2026-08-12", "publisher": "City",
            "url": "https://example.gov/meeting.pdf",
            "receipt": {"sha256": checksum, "observed_at": "2026-08-13T00:00:00+00:00"},
            "locators": [{"page": 2, "text_sha256": text_hash, "text_mode": "pdf_layout"}],
        }]}
        self.decision = {"state": "supported", "document": "minutes", "document_sha256": checksum,
                         "identity_sha256": digest(json_bytes(sorted(PROJECTS, key=lambda project: project["id"]))),
                         "page": 2, "reviewer": "Source reviewer", "reviewed_at": "2026-08-13",
                         "reason": "Distinct approvals and a stated operational requirement.",
                         "section": "Project approval",
                         "edge": {"from": "pump", "to": "plant", "kind": "required_for",
                                  "stage": "observed", "quote": QUOTE, "scope": "Plant operation"}}

    def test_candidate_requires_distinct_exact_aliases(self):
        self.assertEqual(next(candidates(TEXT, PROJECTS))["pair"], ["plant", "pump"])
        self.assertEqual(list(candidates("River Pump Station before River Pump Station", PROJECTS)), [])
        self.assertEqual(list(candidates("River Pump Stationery and Downtown Water Treatment Plant", PROJECTS)), [])

    def test_model_quote_and_direction_are_checked(self):
        window = {"pair": ["plant", "pump"], "text": TEXT}
        raw = {key: self.decision["edge"][key] for key in ("kind", "stage", "quote", "scope")}
        raw["prerequisite"] = "B"
        self.assertEqual(grounded_edge(raw, window)["from"], "pump")
        self.assertIsNone(grounded_edge(None, window))
        with self.assertRaisesRegex(SourceError, "Quote is absent"):
            grounded_edge({**raw, "quote": "An invented quote about both projects."}, window)
        with self.assertRaisesRegex(SourceError, "Invalid endpoints"):
            grounded_edge({**raw, "prerequisite": "C"}, window)

    def test_export_requires_review_and_keeps_exact_location(self):
        pending = {**self.decision, "state": "pending"}
        rejected = {**self.decision, "state": "unsupported"}
        self.assertEqual(export_reviewed(self.store, self.run, [pending, rejected])["relationships"], [])
        export = export_reviewed(self.store, self.run, [self.decision])
        self.assertEqual(export["relationships"][0]["source"]["page"], 2)
        self.assertEqual(export["relationships"][0]["quote"], QUOTE)
        self.assertEqual({project["id"] for project in export["projects"]}, {"pump", "plant"})

    def test_new_review_supersedes_decision_without_erasing_record(self):
        record_review(self.store, self.run, self.decision)
        record_review(self.store, self.run, {**self.decision, "state": "unsupported"})
        decisions = effective_reviews(self.store, [self.decision])
        self.assertEqual(export_reviewed(self.store, self.run, decisions)["relationships"], [])
        self.assertEqual(len(list((self.store / "relationship-reviews").glob("*.json"))), 2)

    def test_new_version_and_corrupt_blob_require_reverification(self):
        current = deepcopy(self.run)
        current["documents"][0]["receipt"]["sha256"] = "a" * 64
        with self.assertRaisesRegex(SourceError, "different publisher version"):
            verify_review(self.store, current, self.decision)
        rebound = deepcopy(self.run)
        rebound["projects"][0]["title"] = "Replacement project"
        with self.assertRaisesRegex(SourceError, "identities have changed"):
            verify_review(self.store, rebound, self.decision)
        self.blob.write_bytes(b"wrong bytes")
        with self.assertRaisesRegex(SourceError, "bytes differ"):
            verify_review(self.store, self.run, self.decision)

    def test_review_must_point_to_existing_location_and_checked_ocr(self):
        with self.assertRaisesRegex(SourceError, "location is unavailable"):
            verify_review(self.store, self.run, {**self.decision, "page": 3})
        self.run["documents"][0]["locators"][0]["text_mode"] = "ocr_requires_visual_check"
        with self.assertRaisesRegex(SourceError, "visual verification"):
            verify_review(self.store, self.run, self.decision)
        self.assertEqual(verify_review(
            self.store, self.run, {**self.decision, "visual_checked": True}
        )["source"]["section"], "Project approval")
