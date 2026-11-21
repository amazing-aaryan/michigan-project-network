from datetime import datetime
from pathlib import Path

from road_forecast.schedule_tracker import collect_matches, merge_matches, next_monday, original, results


ORIGINAL = Path(__file__).with_name("network") / "forecast-original.json"


def test_original_and_procurement_outcomes():
    issue = original(ORIGINAL)
    assert len(issue["projects"]) == 7
    dates = [("2026-12-04", "in_window"), ("2026-12-03", "early"), ("2027-01-02", "late"),
             ("2026-11-21", "preexisting"), (None, "date_unknown")]
    matches = [
        {"job": row["job"], "ad_day": stamp, "contract": "contract"}
        for row, (stamp, _) in zip(issue["projects"], dates)
    ]
    states = [row["state"] for row in results(issue, matches, "2027-08-01")]
    assert states == [status for _, status in dates] + ["window_elapsed_unresolved", "pending"]


def test_exact_date_basis_and_earliest_observation_retained():
    ads = [{
        "jobs": ["221601", "other"], "contract": "01000-221601", "ad_day": "2026-12-08",
        "ad_date_basis": "advertised", "day": "2027-01-08", "ad_page": 1,
        "evidence": {"final_url": "https://example.org/ads.pdf", "sha256": "digest"},
    }]
    assert not collect_matches({"221601"}, ads, "2026-12-07", "first")
    one = collect_matches({"221601"}, ads, "2026-12-08", "first")
    two = collect_matches({"221601"}, ads, "2026-12-09", "later")
    assert len(one) == 1 and one[0]["ad_day"] == "2026-12-08"
    assert merge_matches(one, two) == one
    ads[0]["ad_date_basis"] = "notice_header"
    assert collect_matches({"221601"}, ads, "2026-12-08", "first")[0]["ad_day"] is None


def test_monday_is_local_across_daylight_saving_shift():
    before_spring = datetime.fromisoformat("2027-03-08T15:00:00+00:00")
    after_fall = datetime.fromisoformat("2027-11-07T12:00:00+00:00")
    assert next_monday(before_spring).isoformat() == "2027-03-15T09:00:00-04:00"
    assert next_monday(after_fall).isoformat() == "2027-11-08T09:00:00-05:00"
