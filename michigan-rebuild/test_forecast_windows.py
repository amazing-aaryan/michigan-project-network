"""Check the difference between a conditional watch and an observed bid."""

from forecast_windows import historical_ad_index, window


def test_january_letting_produces_a_december_ad_window():
    stats = {"p10": 21, "median": 28, "p90": 35}
    scheduled = {"letting": "2027-01-08", "ad_status": "not_matched_in_captured_ads", "jobs": []}
    estimate = window(scheduled, stats, {}, "2026-11-21")
    assert estimate["conditional_ad_window"] == {
        "earliest": "2026-12-04", "central": "2026-12-11", "latest": "2026-12-18",
    }
    assert estimate["disposition"] == "conditional_watch"


def test_archive_cutoff_excludes_future_ads_from_known_status():
    ads = [
        {"jobs": ["123456"], "ad_day": "2026-11-13", "ad_page": 5, "contract": "81000-123456"},
        {"jobs": ["234567"], "ad_day": "2026-12-01", "ad_page": 8, "contract": "81000-234567"},
    ]
    index = historical_ad_index(ads, "2026-11-21")
    assert set(index) == {"123456"}
    pick = {"letting": "2026-12-11", "ad_status": "not_matched_in_captured_ads", "jobs": ["123456"]}
    result = window(pick, {"p10": 21, "median": 28, "p90": 35}, index, "2026-11-21")
    assert result["disposition"] == "observed_excluded"
    assert result["verified_ads"][0]["ad_day"] == "2026-11-13"
