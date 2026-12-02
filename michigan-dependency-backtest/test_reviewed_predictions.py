from datetime import date, datetime
from hashlib import sha256
import json
from math import exp
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bs4 import BeautifulSoup

from road_forecast.alternate_notices import DNR, EGR_BIDS, dnr, east_grand_rapids
from road_forecast.dependency_rank import dependency_queue, rank_with_dependencies
from road_forecast.plan_text_model import load_model, predict
from road_forecast.reviewed_predictions import novi_predictions, rank, restore_issue, road_predictions, stip_funding
from road_forecast.schedule_tracker import json_bytes
from road_forecast.sources import SourceError


class ReviewedPredictionTests(unittest.TestCase):
    def test_exact_program_funding_is_encoded_and_conflicting_amounts_stay_unknown(self):
        day = date(2026, 11, 23)
        rows = [{"stip_funding_job": job, "stip_funding_type": "T", "id": job, "title": job, "sources": [],
                 "window": {"central": "2027-01-01", "latest": "2027-01-20"}, "plan_day": "2026-11-05", "signals": []}
                for job in ("123", "456")]
        features = [{"attributes": {"JOBNET_ID": job, "JOB_TYPE_CD": job_type,
                                    "STIP_FSCL_YR": year, "TOT_PRJ_COST": cost}}
                    for job, job_type, year, cost in [(123, "T", 2026, 300), (123, "T", 2027, 1000),
                                                     (123, "T", 2027, 1000), (123, "L", 2027, 5000),
                                                     (456, "T", 2027, 1500), (456, "T", 2027, 3000)]]
        receipt = {"final_url": "https://example.org/stip", "sha256": "example", "observed_at": "2026-11-23"}
        with patch("road_forecast.reviewed_predictions.Capture") as capture, \
                patch("road_forecast.reviewed_predictions.json_response", return_value={"features": features}):
            capture.return_value.get.return_value = (None, receipt)
            stip_funding(Path("."), rows, day)
        result = {row["id"]: row["score_calculation"] for row in rank(rows, load_model(), day)}
        self.assertEqual(result["123"]["program"], {"year": 2027, "amount": 1000, "gap_years": 0})
        self.assertEqual(result["456"]["program"], {"year": 2027, "amount": None, "gap_years": 0})
        factors = {item["feature"]: item["value"] for item in result["123"]["terms"]}
        self.assertEqual(factors["fiscal_distance"], 0)
        self.assertGreater(factors["planned_amount"], 0)

    def test_dependency_ranking_changes_only_candidates_with_a_dated_prerequisite(self):
        day = date(2026, 11, 23)
        edge = {"day": "2026-10-01", "source": "earlier-design-contract", "quote": "Design before bidding",
                "url": "https://example.org/design"}
        rows = [
            {"id": identity, "title": identity, "sector": sector, "dependency_edges": dependencies,
             "model_score": 1 / (1 + exp(-logit)), "score_calculation": {"logit": logit}}
            for identity, sector, dependencies, logit in (
                ("a", "Water", [{**edge, "day": "2026-11-24"}], 0.2),
                ("b", "Parks", [edge], 0.1),
            )
        ]
        adjusted = dependency_queue(rows, {"coefficient": 0.35}, day)
        self.assertEqual([row["id"] for row in adjusted], ["b", "a"])
        self.assertEqual(adjusted[0]["dependency_contribution"], 0.35)
        self.assertEqual(adjusted[1]["score"], rows[0]["model_score"])
        published = rank_with_dependencies(rows, {"coefficient": 0.35}, day)
        self.assertEqual([row["id"] for row in published], ["b", "a"])
        self.assertEqual(published[0]["dependency_ranking"]["base_rank"], 2)
        self.assertEqual(published[0]["rank_score"], adjusted[0]["score"])
        self.assertEqual(published[0]["model_score"], rows[1]["model_score"])

    def test_paired_notices_compare_instants_and_exclude_posted_jobs(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            tracking = {"checked_at": "2026-11-21T21:00:00+00:00", "state": "checked",
                        "last_complete_day": "2026-11-21", "lettings_checked": ["2026-12-04"],
                        "notice_index": "https://example.org/index", "scan_from_letting": "2025-10-27",
                        "next_check_at": "2026-11-23T09:00:00-05:00"}
            sources = [{"day": "2026-11-05"}, {"passage": "Road resurfacing"}]
            projects = [{"job": job, "sources": sources,
                         "window": {"earliest": "2026-12-04"}} for job in ("17", "18", "19")]
            discovery = {"checked_at": "2026-11-21T16:00:00-05:00", "projects": projects,
                         "advertised_jobs": ["17"], "holds": [], "review_holds": {"18": "mixed scope"}}
            for name, content in (("tracking", tracking), ("discovery", discovery)):
                (folder / f"{name}.json").write_text(json.dumps(content), encoding="utf-8")
            sunday = datetime.fromisoformat("2026-11-22T15:00:00-05:00")
            rows, _, _ = road_predictions(folder, sunday.date(), now=sunday)
            self.assertEqual([row["reference"] for row in rows], ["JobNet 19"])
            monday = datetime.fromisoformat("2026-11-23T09:01:00-05:00")
            with self.assertRaises(SourceError):
                road_predictions(folder, monday.date(), now=monday)

    def test_novi_is_held_after_jobnet_advertisement(self):
        with patch("road_forecast.reviewed_predictions.road_notice_inventory",
                   return_value=({"projects": []}, {"223735"}, {})), \
                patch("road_forecast.reviewed_predictions.Capture") as capture:
            rows, holds, _ = novi_predictions(Path("."), date(2026, 11, 23), now=None, baseline=None)
        capture.assert_not_called()
        self.assertEqual(rows, [])
        self.assertIn("novi-roundabout-223735", holds)

    def test_dnr_register_failure_keeps_current_advertisements(self):
        entries = "".join(
            f'<tr><td>Park {number}</td><td>Beach store</td><td>Bid scheduled</td>'
            f'<td>Jan. 6, 2027</td><td><a href="/bid-{number}.pdf">Bid packet</a></td></tr>'
            for number in range(5)
        )
        listing = BeautifulSoup(f"<h1>Active requests for proposals</h1><table>{entries}</table>", "html.parser")
        receipt = {"final_url": DNR, "sha256": "x", "observed_at": "2026-11-23T12:00:00Z"}
        with patch("road_forecast.alternate_notices.html", side_effect=[
            (listing, receipt), SourceError("Register could not be read"),
        ]):
            projects, notices, _, _, notes = dnr(Path("."), date(2026, 11, 23))
        self.assertEqual(projects, [])
        self.assertEqual(len(notices), 5)
        self.assertEqual(notes[0]["detail"], "Register could not be read")

    def test_east_grand_rapids_holds_archived_construction_match(self):
        open_list = '<input id="showAllBids"><a href="bids.aspx?bidID=19">Public Works Bids</a>'
        archive = ('<input id="showAllBids" checked>'
                   '<a href="bids.aspx?bidID=41">Waterfront Park Professional Landscape Architect Services</a>'
                   '<a href="bids.aspx?bidID=42">Waterfront Park Phase II Construction</a>')
        receipt = {"final_url": EGR_BIDS, "sha256": "x", "observed_at": "2026-11-23T12:00:00Z"}
        with patch("road_forecast.alternate_notices.html", side_effect=[
            (BeautifulSoup(open_list, "html.parser"), receipt),
            (BeautifulSoup(archive, "html.parser"), receipt),
            SourceError("Detail unavailable"),
        ]), patch("road_forecast.alternate_notices.pdf") as pdf:
            rows, _, holds, _, _ = east_grand_rapids(Path("."), date(2027, 3, 10))
        pdf.assert_not_called()
        self.assertEqual(rows, [])
        self.assertEqual(holds["east-grand-rapids-waterfront-park-ii"]["matches"], [{
            "title": "Waterfront Park Phase II Construction", "url": "https://www.eastgrmi.gov/bids.aspx?bidID=42",
        }])

    def test_exported_text_arm_uses_dated_passages_and_freezes_the_horizon(self):
        model = load_model()
        origin = date(2026, 11, 22)
        window = {"earliest": "2026-12-01", "central": "2026-12-15", "latest": "2027-02-28"}
        args = (model["fit"], "Replacement pump station", window, origin, "2026-11-01")
        baseline = predict(*args)
        news = {"day": "2026-11-07", "passage": "Plans and specifications funded", "kind": "news"}
        self.assertNotEqual(predict(*args, [news]), baseline)
        self.assertEqual(predict(*args, [{**news, "day": "2026-11-23"}]), baseline)
        candidate = {"id": "A", "title": args[1], "window": window, "plan_day": args[-1], "signals": [news]}
        later = {**candidate, "id": "B", "window": {**window, "central": "2027-07-01", "latest": "2027-08-01"}}
        ranked = rank([candidate, later], model, origin)
        self.assertEqual([row["id"] for row in ranked], ["A"])
        calculation = ranked[0]["score_calculation"]
        self.assertEqual(ranked[0]["model_score"], predict(*args, [news]))
        self.assertEqual(calculation["as_of"], origin.isoformat())
        self.assertEqual(calculation["logit"], calculation["intercept"]
                         + sum(term["value"] * term["weight"] for term in calculation["terms"]))

    def test_second_publish_preserves_exact_history_and_cannot_replace_newer_pointer(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)

            def issue(day, history):
                body = {"schema": 2, "checked_at": day, "projects": []}
                version = sha256(json_bytes(body)).hexdigest()
                return {**body, "version": version,
                        "history": [{"version": version, "checked_at": day, "projects": 0}, *history]}

            seed = folder / "seed.json"
            first = issue("2026-11-22T15:00:00-05:00", [])
            second = issue("2026-11-22T15:30:00-05:00", first["history"])
            now = datetime.fromisoformat("2026-11-22T16:00:00-05:00")
            seed.write_bytes(json_bytes(first))
            restore_issue(folder, seed, now)
            seed.write_bytes(json_bytes(second))
            restore_issue(folder, seed, now)
            self.assertEqual(json.loads((folder / "predictions.json").read_bytes()), second)
            seed.write_bytes(json_bytes(issue("2026-11-22T15:45:00-05:00", first["history"])))
            restore_issue(folder, seed, now)
            self.assertEqual(json.loads((folder / "predictions.json").read_bytes()), second)
            for item in second["history"]:
                key = item["version"]
                archive = folder / "forecast-versions" / f"{key}.json"
                self.assertEqual(sha256(archive.read_bytes()).hexdigest(), key)
