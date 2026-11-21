from copy import deepcopy
from pathlib import Path

from road_forecast.schedule_tracker import original
from road_forecast.weekly_discovery import candidate_text, matches, reconcile, scope_key


def row(letting="2027-01-22", route="I-69 E", location="from Lake George Road to Newark Road"):
    return {"letting": letting, "route": route, "location": location,
            "region": "Bay", "work": "160-Reconstruction",
            "source": {"url": "https://www.michigan.gov/schedule.pdf", "page": 2}}


def plan(job=208831, route="I-69 E"):
    return {"JOBNET_ID": job, "RPT_RTE_NAME": route, "RPT_LOC_DESC": "Lake George Rd to Newark Rd",
            "RPT_WK_DESC": "Reconstruction", "CNTY_DESC": "Lapeer", "SHORT_DESC": "Reconstruction",
            "source": {"url": "https://mdotgis.state.mi.us/construction"}}


def test_exact_project_identity_and_ambiguity():
    assert set(matches([row()], [plan()])) == {"208831"}
    assert not matches([row()], [plan(route="I-69 W")])
    assert not matches([row()], [plan(), plan(job=123456)])
    assert not matches([row(), row("2027-02-05")], [plan()])
    assert not matches([row(location="Newark Road")], [plan()])


def test_new_revised_and_original_windows():
    baseline = original(Path(__file__).with_name("network") / "forecast-original.json")
    saved = deepcopy(baseline)
    scopes = {"208831": scope_key(row())}
    future = {"208831": (row("2027-02-05"), plan())}
    cutoff = "2026-11-23T09:00:00-05:00"
    current, versions = reconcile(baseline, {}, future, set(), cutoff, scopes)
    assert baseline == saved
    assert current["208831"] == versions[0]
    assert versions[0]["prior_window"]["central"] == "2026-12-25"
    assert versions[0]["window"]["central"] == "2027-01-08"
    assert not reconcile(baseline, current, future, set(), cutoff, scopes)[1]
    assert not reconcile(baseline, {}, future, {"208831"}, cutoff, scopes)[1]
    different = {"208831": (row("2027-02-05", location="Other Road to Newark Road"), plan())}
    assert not reconcile(baseline, {}, different, set(), cutoff, scopes)[1]


def test_text_leads_and_existing_ad_exclusion():
    assert candidate_text("The Council will fund replacement of the Depot Street bridge.")
    assert not candidate_text("Council awarded the Depot Street bridge construction contract.")
    assert not candidate_text("Council will fund an opera festival.")
