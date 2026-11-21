"""Verify lead-time math and the served historical evidence summary."""

from pathlib import Path
from unittest import TestCase

from forecast import read_json
from road_forecast.historical_lead import RUNS, measure, report

NETWORK = Path(__file__).resolve().parent / "network"


class HistoricalLeadTests(TestCase):
    def test_served_report_matches_reference_outcomes(self):
        result = report()
        self.assertEqual(result, read_json(NETWORK / "historical-lead.json"))
        self.assertEqual(result["slots"], 30)
        self.assertEqual(result["plan"]["measured"], 13)
        self.assertEqual((result["plan"]["minimum"], result["plan"]["median"], result["plan"]["maximum"]),
                         (27, 209, 318))
        self.assertTrue(result["same_matched_contract_dates"])

    def test_contracts_are_deduplicated_and_prior_notices_rejected(self):
        lock = read_json(RUNS / "2025" / "LOCK.json")
        score = read_json(RUNS / "2025" / "SCORE.json")
        rows = measure(lock, score, "plan")
        self.assertEqual(len(rows), len({row["contract"] for row in rows}))
        longest = max(rows, key=lambda row: row["ad"]["days"])
        self.assertEqual((longest["contract"], longest["ad"]["page"]), ("82000-200183", 34))
        job = longest["jobs"][0]
        score["job_audit"][job]["outcome"]["ad_day"] = lock["cutoff"]
        with self.assertRaisesRegex(ValueError, "already public at cutoff"):
            measure(lock, score, "plan")
