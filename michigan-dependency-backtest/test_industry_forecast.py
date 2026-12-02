from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from road_forecast.industry_forecast import refresh
from road_forecast.public_pipeline_sources import DTMB_COLUMNS, dtmb_projects, glwa_projects, record
from road_forecast.schedule_tracker import DETROIT
from road_forecast.sources import SourceError


SOURCE = {
    "final_url": "https://example.gov/schedule.pdf",
    "sha256": "a" * 64,
    "observed_at": "2026-11-21T10:00:00-05:00",
}


class IndustryForecastTests(unittest.TestCase):
    def test_public_dashboard_repeat_cells_and_future_window(self):
        schema = [{"N": f"G{i}"} for i in range(6)]
        schema[0]["DN"] = "D0"
        rows = [
            {"S": schema, "C": [0, "New Bid", "public contact", 1, "December", 2026]},
            {"C": ["Airport management", "Re-Bid", 2], "R": 52},
            {"C": ["Recycling program", 3, "November"], "R": 38},
        ]
        table = {"PH": [{"DM0": rows}], "ValueDicts": {"D0": ["Commercial Broadband"]}}
        data = {"descriptor": {"Select": [{"Name": name} for name in DTMB_COLUMNS]}, "dsr": {"DS": [table]}}
        response = {"results": [{"result": {"data": data}}]}
        today = date(2026, 11, 21)
        broadband, airport, recycling = dtmb_projects(response, SOURCE, today, today)
        self.assertEqual(broadband["sector"], "Broadband and telecom")
        self.assertEqual(airport["sector"], "Aviation")
        self.assertEqual(broadband["window"]["earliest"], "2026-11-01")
        self.assertEqual(airport["window"]["latest"], "2027-01-31")
        self.assertEqual(recycling["sector"], "Solid waste and recycling")
        self.assertIsNone(recycling["window"])
        self.assertNotIn("public contact", json.dumps(broadband))

    def test_glwa_separates_packages_timing_and_recurring_issues(self):
        table = [
            ["Wastewater (next three months)", None, None, None],
            ["Design", "261001", "Clarifiers – Design", "$8,000,000"],
            ["Construction", "261001", "Clarifiers – Construction", "$30,000,000"],
            ["Water System (next four to nine months)", None, None, None],
            ["Supplies", "O&M", "Liquid Chlorine", "$5,000"],
            ["Projects moved to Procurement Team", None, None, None],
            ["Supplies", "O&M", "Repair Parts", "$1,000"],
        ]
        design, construction, chlorine, parts = list(glwa_projects(table, SOURCE, date(2026, 11, 1), 3))
        self.assertNotEqual(design["id"], construction["id"])
        self.assertEqual(construction["window"]["latest"], "2027-02-28")
        self.assertEqual(chlorine["window"]["latest"], "2027-08-31")
        self.assertIsNone(parts["window"])
        future = list(glwa_projects(table, SOURCE, date(2027, 11, 1), 3))
        self.assertNotEqual(chlorine["id"], future[2]["id"])

    def test_refresh_preserves_original_version_and_marks_stale_sources(self):
        def row(latest):
            return record("local-test", "R1", "Test bid", "Education", "School", ["Wayne"],
                          {"earliest": "2027-01-01", "central": "2027-01-15", "latest": latest},
                          "Pending buyer schedule", [SOURCE])

        def run(folder, day, value):
            reader = [lambda *_: ("2026-11-21", [value], {}), "School", SOURCE["final_url"], None, "test"]
            if value is None:
                def unavailable(*_):
                    raise SourceError("offline")
                reader[0] = unavailable
            with patch("road_forecast.industry_forecast.READERS", {"local": reader}):
                return refresh(folder, datetime(2026, 11, day, 10, tzinfo=DETROIT))

        with TemporaryDirectory() as directory:
            folder = Path(directory)
            first = run(folder, 21, row("2027-01-31"))["projects"][0]
            same = run(folder, 22, row("2027-01-31"))["projects"][0]
            self.assertEqual(first["version"], same["version"])
            revised = run(folder, 23, row("2027-02-28"))["projects"][0]
            self.assertNotEqual(first["version"], revised["version"])
            self.assertEqual(revised["previous_window"], first["window"])
            stored = (folder / "forecast-versions" / (first["version"] + ".json")).read_bytes()
            self.assertEqual(sha256(stored).hexdigest(), first["version"])
            self.assertEqual(json.loads(stored)["window"]["latest"], "2027-01-31")
            stale = run(folder, 24, None)
            self.assertTrue(stale["projects"][0]["stale"])
            self.assertEqual(len(stale["history"]), 2)
            self.assertEqual(stale["sources"][0]["error"], "offline")
