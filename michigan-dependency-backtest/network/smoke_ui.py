"""Chromium smoke checks for county browsing, graph evidence and forecast state."""

import json
import os
import subprocess
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

NETWORK = Path(__file__).resolve().parent


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def http_status(url):
    try:
        with urlopen(url, timeout=5) as response:
            return response.status
    except HTTPError as error:
        return error.code


def examples():
    return json.loads((NETWORK / "reviewed-relationships.json").read_bytes())


def test_counties(page, base):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base + "/")
    expect(page.get_by_role("heading", name="Explore Michigan projects")).to_be_visible()
    paths = page.locator("#county-map path")
    expect(paths).to_have_count(83)
    expect(page.locator("#county-select option")).to_have_count(84)
    zoom = page.locator("#county-map").get_attribute("viewBox")
    page.locator("#county-map [data-county='26163']").click()
    expect(page.locator("#county-heading")).to_have_text("Wayne County")
    assert page.locator("#county-map").get_attribute("viewBox") != zoom
    expect(page.locator("#current-projects")).to_contain_text("I-94")
    expect(page.locator("#prediction-status")).to_have_text("No verified shortlist has been published.")
    expect(page.locator("#outlook-projects")).to_contain_text("M-153")
    page.locator("#outlook-projects a").first.press("Enter")
    expect(page.locator("#detail-heading")).to_be_focused()
    expect(page.locator("#detail-heading")).to_contain_text("M-153")
    expect(page.locator("#detail-content")).to_contain_text("Conditional ad window")
    expect(page.locator("#detail-content")).to_contain_text("Potential client")
    expect(page.locator("#detail-content")).to_contain_text("How long tracked")
    expect(page.locator("#detail-content")).to_contain_text("Price range")
    expect(page.locator("#detail-content")).to_contain_text("Probability")
    assert page.get_by_role("link", name="MDOT projected lettings report").get_attribute("href").endswith("#page=4")
    page.reload()
    expect(page.locator("#detail-heading")).to_contain_text("M-153")
    page.get_by_role("button", name="Back to projects", exact=False).click()
    expect(page.locator("#current-projects")).to_contain_text("I-94")
    page.locator("#current-projects a").filter(has_text="I-94").first.click()
    expect(page.locator("#detail-content")).to_contain_text("MDOT published")
    expect(page.get_by_role("link", name="MDOT construction advertisement")).to_be_visible()
    page.go_back()
    expect(page.locator("#current-projects")).to_contain_text("I-94")
    page.locator("#county-select").select_option(label="Keweenaw")
    expect(page.locator("#current-empty")).to_contain_text("No advertised work")
    page.get_by_role("button", name="Reset map").click()
    expect(page.locator("#county-heading")).to_have_text("All counties")
    assert page.locator("#county-map").get_attribute("viewBox") == zoom
    page.get_by_role("link", name="Math & Logic").click()
    expect(page.get_by_role("heading", name="How we calculate")).to_be_visible()
    expect(page.get_by_role("heading", name="Where the information comes from")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not errors, errors


def test_graph(page, base):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base + "/logic/")
    expect(page.get_by_role("heading", name="Reviewed project relationships")).to_be_visible()
    data = examples()
    edges = data["relationships"]
    projects = {project["id"]: project for project in data["projects"]}
    arrows = page.locator(".arrow")
    expect(arrows).to_have_count(len(edges))
    for number, edge in enumerate(edges):
        arrows.nth(number).press("Enter")
        expect(page.locator("#evidence-heading")).to_be_focused()
        expect(page.locator("#evidence h3")).to_have_text(
            projects[edge["from"]]["title"] + " → " + projects[edge["to"]]["title"])
        expect(page.locator("#evidence blockquote")).to_have_text(edge["quote"])
        source = edge["source"]
        url = source["url"] + (f"#page={source['page']}" if source["page"] else "")
        expect(page.get_by_role("link", name="Open original record")).to_have_attribute("href", url)
    page.reload()
    expect(page.locator("#evidence blockquote")).to_have_text(edges[-1]["quote"])
    page.locator("#project").select_option(edges[0]["from"])
    expect(arrows).to_have_count(1)
    page.go_back()
    expect(arrows).to_have_count(len(edges))
    page.locator("#lead-details summary").click()
    expect(page.locator("#lead-list li")).to_have_count(13)
    expect(page.locator("#lead")).to_contain_text("209 days")
    expect(page.locator("#live")).to_contain_text("No verified shortlist")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not errors, errors


def test_forecast(page, base, status):
    attempt = {"state": "partial", "finished_at": "2026-11-20T22:47:39-05:00",
               "gaps": [{"source": "MDOT", "reason": "Prior-notice audit pending"}]}
    partial = {"latest_attempt": attempt, "issue": None, "pointer": None}
    status.write_bytes(json_bytes(partial))
    page.goto(base + "/forecast/")
    expect(page.locator("#status")).to_contain_text("No verified forecast yet.")
    expect(page.locator("#gaps")).to_contain_text("Prior-notice audit pending")
    assert http_status(base + "/forecast/issue.json") == 404

    issue = {"id": "synthetic-test-issue", "cutoff": "2026-11-01T09:00:00-05:00",
             "cutoff_day": "2026-11-01", "window_start": "2026-11-02", "window_end": "2027-11-01",
             "coverage": {"region": "Test fixture"}, "counts": {"quarantined": 4}, "changes": [],
             "shortlist": [{"job": "111111", "county": "Wayne", "scope": "Fixture project",
                            "year": 2027, "score": 0, "plan_cost": 2000000, "supporting_evidence": []}]}
    valid = {**partial, "issue": issue,
             "pointer": {"id": issue["id"], "sha256": sha256(json_bytes(issue)).hexdigest()}}
    status.write_bytes(json_bytes(valid))
    page.reload()
    expect(page.locator("#status")).to_contain_text("Stale forecast. Showing the last verified issue.")
    expect(page.locator("#rows")).to_contain_text("Fixture project")
    assert http_status(base + "/forecast/issue.json") == 200
    page.goto(base + "/?county=26163")
    expect(page.locator("#prediction-status")).to_contain_text("Last verified issue")
    page.get_by_role("link", name="Fixture project", exact=False).click()
    expect(page.locator("#detail-content")).to_contain_text("$2,000,000")
    expect(page.locator("#detail-content")).to_contain_text("Rank points")

    valid["pointer"]["sha256"] = "0" * 64
    status.write_bytes(json_bytes(valid))
    page.goto(base + "/forecast/")
    expect(page.locator("#status")).to_have_text("Forecast status is unavailable.")
    assert http_status(base + "/forecast/issue.json") == 503


def test_schedule(page, base, schedule):
    published = json.loads((NETWORK / "forecast-schedule.json").read_bytes())
    schedule.write_bytes(json_bytes(published))
    page.goto(base + "/forecast/")
    expect(page.get_by_role("heading", name="2026 expected ads")).to_be_visible()
    expect(page.get_by_role("heading", name="2027 expected ads")).to_be_visible()
    expect(page.locator(".schedule-list > li")).to_have_count(len(published["issue"]["projects"]))
    expect(page.locator("#schedule-years")).to_contain_text("227108")
    expect(page.locator("#schedule-years")).to_contain_text("219531")
    assert http_status(base + "/forecast/schedule.json") == 200
    page.goto(base + "/?county=26007")
    expect(page.locator("#predicted-projects")).to_contain_text("US-23 pathway")
    expect(page.locator("#outlook-projects")).not_to_contain_text("US-23")
    page.locator("#predicted-projects a").click()
    expect(page.get_by_role("heading", name="Why a bid ad is likely")).to_be_visible()
    expect(page.locator("#detail-content")).to_contain_text("$1,445,833")
    expect(page.get_by_role("link", name="MDOT STIP amendment 11")).to_be_visible()
    page.goto(base + "/?county=26143")
    expect(page.locator("#predicted-projects")).to_contain_text("Long Lake Road")
    page.locator("#predicted-projects a").click()
    expect(page.locator("#county-heading")).to_have_text("Roscommon County")
    expect(page.get_by_role("link", name="MDOT bid notice index")).to_be_visible()
    published["pointer"]["sha256"] = "0" * 64
    schedule.write_bytes(json_bytes(published))
    assert http_status(base + "/forecast/schedule.json") == 503


def test_tracking(page, base, schedule, folder):
    forecast = (NETWORK / "forecast-original.json").read_bytes()
    schedule.write_bytes(forecast)
    issue = json.loads(forecast)["issue"]
    outcomes = [{**row, "state": "pending", "actual": None} for row in issue["projects"]]
    outcomes[0].update(state="in_window", actual={
        "ad_day": "2026-12-04",
        "source_url": "https://mdotjboss.state.mi.us/BidLetting/example.pdf",
        "page": 2,
    })
    folder.mkdir()
    (folder / "tracking.json").write_bytes(json_bytes({
        "issue_id": issue["id"], "checked_at": "2026-12-07T14:00:00+00:00",
        "next_check_at": "2026-12-14T09:00:00-05:00", "state": "checked", "outcomes": outcomes,
    }))
    page.goto(base + "/forecast/")
    expect(page.locator("#tracking-projects > li")).to_have_count(7)
    expect(page.locator("#tracking-status")).to_contain_text("1 in window")
    expect(page.locator("#tracking-projects").get_by_role("link", name="Official bid notice")).to_have_attribute(
        "href", "https://mdotjboss.state.mi.us/BidLetting/example.pdf#page=2")
    expect(page.locator(".schedule-list:not(#tracking-projects) > li")).to_have_count(6)
    page.goto(base + "/?county=26007")
    expect(page.locator("#predicted-projects a")).to_have_count(0)
    page.goto(base + "/?county=26007&project=2027-north-us23-outer-island")
    expect(page.get_by_role("link", name="Open official bid notice")).to_be_visible()
    assert http_status(base + "/forecast/original.json") == 200


def main():
    with TemporaryDirectory() as tmp:
        status = Path(tmp) / "forecast-status.json"
        schedule = Path(tmp) / "forecast-schedule.json"
        tracking = Path(tmp) / "tracking"
        env = {**os.environ, "PORT": "0", "BIND_HOST": "127.0.0.1", "FORECAST_STATUS_FILE": str(status),
               "SCHEDULE_FORECAST_FILE": str(schedule), "SCHEDULE_TRACKER_DIR": str(tracking)}
        with subprocess.Popen(["node", str(NETWORK / "preview.mjs")], env=env, cwd=NETWORK,
                              stdout=subprocess.PIPE, text=True) as server:
            try:
                line = server.stdout.readline().strip()
                assert "listening on" in line, line
                base = "http://" + line.rsplit(" ", 1)[-1]
                assert http_status(base + "/healthz") == 200
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch()
                    desktop = browser.new_page(viewport={"width": 1280, "height": 900})
                    test_counties(desktop, base)
                    test_graph(desktop, base)
                    mobile = browser.new_page(viewport={"width": 320, "height": 760}, has_touch=True, is_mobile=True)
                    test_counties(mobile, base)
                    test_graph(mobile, base)
                    desktop.goto(base + "/?project=elbel")
                    expect(desktop.locator("#project")).to_have_value("elbel")
                    assert "/logic/?project=elbel" in desktop.url
                    desktop.goto(base + "/?year=2025&node=job%3A208609")
                    expect(desktop.locator("#detail")).to_contain_text("208609")
                    assert "/history/?year=2025&node=job%3A208609" in desktop.url
                    test_forecast(desktop, base, status)
                    test_schedule(desktop, base, schedule)
                    test_schedule(mobile, base, schedule)
                    test_tracking(desktop, base, schedule, tracking)
                    browser.close()
                print("Chromium desktop and 320px mobile, county drill-down, source links, deep links, and forecast state passed")
            finally:
                server.terminate()


if __name__ == "__main__":
    main()
