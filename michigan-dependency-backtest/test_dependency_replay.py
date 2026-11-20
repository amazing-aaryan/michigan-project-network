"""Regression checks for phase matching and bid adjudication."""

import unittest

from dependency_replay import evaluate, forecasts
from phases import semcog_rows


def phase(job, role, year, status="programmed", county="Monroe"):
    return {
        "job": job, "phase": role, "year": year, "status": status, "as_of": "2022-12-02",
        "county": county, "scope": "Reconstruct pavement", "plan_cost": 100,
    }


def bid(contract, jobs, opening, ad_day, price):
    return {
        "contract": contract, "jobs": jobs, "day": opening, "ad_day": ad_day,
        "bid": price, "checked_url": "checked" if price else None, "class": "road_reconstruction",
    }


class DependencyReplayTest(unittest.TestCase):
    def test_exact_job_edge_and_programming_penalty(self):
        rows = [
            phase("123456", "CON", 2023), phase("123456", "PES", 2023),
            phase("123457", "CON", 2023), phase("123458", "ROW", 2022),
        ]
        result = forecasts(rows, [], 2023)
        self.assertEqual(result["123456"]["edges"][0]["relation"], "structural_design")
        self.assertEqual(result["123456"]["score"]["dependencies"], -1)
        self.assertEqual(result["123457"]["edges"], [])

    def test_active_and_conflicting_construction_rows(self):
        rows = [
            phase("123456", "CON", 2023), phase("123456", "ROW", 2022, "active"),
            phase("123457", "CON", 2023), phase("123457", "CON", 2023, county="Wayne"),
        ]
        result = forecasts(rows, [], 2023)
        self.assertEqual(result["123456"]["score"]["active_only"], 1)
        self.assertEqual(result["123456"]["score"]["dependencies"], 1)
        self.assertNotIn("123457", result)

    def test_dated_earlier_unpriced_ad_blocks_relet_and_bundle_is_counted_once(self):
        rows = [phase(job, "CON", 2023) for job in ("123456", "123457", "123458")]
        lock = {
            "target": 2023, "cutoff": "2022-12-31", "review_slots": 3,
            "forecasts": forecasts(rows, [], 2023), "statewide": {"class": "other", "cost": 50},
        }
        archive = {"records": [
            bid("A", ["123456"], "2023-01-04", "2022-12-20", None),
            bid("B", ["123456"], "2023-02-05", "2023-01-20", 100),
            bid("C", ["123457", "123458"], "2023-05-05", "2023-04-20", 150),
        ]}
        scored = evaluate(lock, archive)
        self.assertEqual(scored["job_audit"]["123456"]["status"], "known_ad")
        self.assertEqual(scored["hit_contracts"]["dependencies"], ["C"])
        self.assertEqual(scored["standalone_class_n"], 0)

    def test_dated_table_accepts_standalone_phase_and_skips_shifted_heading(self):
        listing = (
            "Line TIP Fiscal Job Phase County Total Phase Cost\n"
            "1 TIP only 2023 123456 CON Monroe MDOT M-1 Rehab 1.2 Reconstruction $9 $12 Add\n"
            "2 TIP only 2022 123456 PE-S Monroe MDOT M-1 Rehab 1.2 Reconstruction $3 $12 Add\n"
            "3       CON 2023 Monroe MDOT M-1 Rehab 1.2 Reconstruction $9 $12 Add\n"
        )
        parsed = list(semcog_rows(listing))
        self.assertEqual([(row["phase"], row["plan_cost"]) for row in parsed], [("CON", 9), ("PES", 3)])


if __name__ == "__main__":
    unittest.main()
