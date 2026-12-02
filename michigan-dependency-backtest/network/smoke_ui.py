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
    expect(page.locator("#status")).to_contain_text("No verified regional shortlist has been issued.")
    page.get_by_text("Source review on November 21, 2026", exact=True).click()
    vote = page.get_by_role("link", name="WATS vote")
    expect(vote).to_be_visible()
    expect(vote).to_have_attribute("href", "https://www.miwats.org/s/DRAFT-Minutes_WATS-Policy-Committee_111826.pdf#page=3")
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
    expect(page.get_by_role("heading", name="Why this forecast")).to_be_visible()
    expect(page.locator("#detail-content")).to_contain_text("$1,445,833")
    expect(page.get_by_role("link", name="MDOT STIP amendment 11")).to_be_visible()
    expect(page.locator("#county-map [data-county='26007'].has-forecast.is-selected")).to_be_visible()
    page.get_by_role("link", name="How this was predicted").click()
    flow = page.get_by_role("list", name="Sources, calculation and forecast")
    expect(flow).to_contain_text("35 to 21 days")
    expect(flow).to_contain_text("Dec 4, 2026 – Dec 18, 2026")
    flow.get_by_text("MDOT November projected lettings", exact=True).press("Enter")
    expect(flow.get_by_role("link", name="Open original source")).to_have_attribute(
        "href", published["issue"]["projects"][0]["sources"][0]["url"] + "#page=1")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.locator("#project").select_option("elbel")
    other = published["issue"]["projects"][1]
    page.locator("#prediction-select").select_option(other["id"])
    expect(page.locator("#prediction-content > h3")).to_have_text(other["title"])
    assert "project=elbel" in page.url
    page.go_back()
    expect(page.locator("#prediction-content > h3")).to_contain_text("US-23 pathway")
    page.get_by_role("link", name="View in Alpena County").click()
    expect(page.locator("#detail-heading")).to_contain_text("US-23 pathway")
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
    page.goto(base + "/logic/?forecast=" + outcomes[0]["id"] + "#prediction-graph")
    expect(page.locator("#prediction-status")).to_contain_text("Showing the original schedule forecast")
    network = page.get_by_role("region", name="Project evidence and graph")
    expect(network).to_contain_text("historical lag")
    network.get_by_role("button", name="Paper method").click()
    expect(network.locator(".bid-walk-project").first).to_contain_text("Roads, bridges and pathways")


def test_industry_explanation(page, base, folder):
    window = {"earliest": "2027-01-01", "central": "2027-01-15", "latest": "2027-01-31"}
    project = {"id": "test-pump-station", "title": "Pump Station Project", "reference": "PS-01",
               "counties": ["Wayne"], "buyer": "Public Water Authority", "sector": "Wastewater and stormwater",
               "window": window, "reason": "The authority lists procurement for January.",
               "issued_at": "2026-11-21T12:00:00-05:00", "stale": True,
               "sources": [{"url": "https://example.org/capital-plan.pdf", "page": 3, "label": "Procurement plan",
                            "passage": "Pump Station Project · January 2027"}]}
    (folder / "industry.json").write_bytes(json_bytes({"projects": [project], "history": [], "leads": [],
                                                       "sources": [], "checked_at": project["issued_at"]}))
    page.goto(base + "/forecast/")
    project_card = page.locator("#schedule-years li").filter(has=page.get_by_role("heading", name=project["title"]))
    project_card.get_by_role("link", name="How this was predicted").click()
    flow = page.get_by_role("list", name="Sources, calculation and forecast")
    expect(page.locator("#prediction-status")).to_contain_text("buyer source check is stale")
    expect(flow).to_contain_text("cited plan, meeting or procurement schedule")
    expect(flow).to_contain_text("Model score unavailable")
    expect(flow).to_contain_text("Jan 1, 2027 – Jan 31, 2027")
    flow.get_by_text("Procurement plan", exact=True).click()
    expect(flow.get_by_role("link", name="Open original source")).to_have_attribute(
        "href", "https://example.org/capital-plan.pdf#page=3")
    network = page.get_by_role("region", name="Project evidence and graph")
    network.get_by_role("button", name="Paper method").click()
    expect(network.locator(".bid-walk-project").first).to_contain_text(project["title"])
    expect(network.locator(".bid-walk-project").first.get_by_role("link")).to_have_attribute(
        "href", "https://example.org/capital-plan.pdf#page=3")
    expect(network.locator(".bid-walk-figure")).to_be_hidden()
    page.get_by_role("link", name="View in Wayne County").click()
    expect(page.locator("#detail-heading")).to_have_text(project["title"])
    page.get_by_role("link", name="Explore the prediction graph").click()
    expect(page.get_by_role("region", name="Project evidence and graph")).to_be_visible()


def test_ranked_project_mapping(page, base, folder):
    window = {"earliest": "2035-01-01", "central": "2035-01-15", "latest": "2035-01-31"}
    common = {"counties": ["Wayne"], "window": window, "event": "construction solicitation",
              "window_source": "Buyer schedule", "reason": "The official schedule lists this package.",
              "notice_status": "Notice records checked.", "notice_checks": []}
    source = {"label": "Approved project plan", "page": 2, "url": "https://example.org/plan.pdf",
              "passage": "Earlier work is published under this project reference."}
    road = {**common, "id": "mdot-123456", "job": "123456", "reference": "JobNet 123456",
            "title": "Ranked road project", "sector": "Roads, bridges and pathways",
            "buyer": "Michigan Department of Transportation", "sources": [source]}
    handoff = {"label": "Engineering contract", "day": "2021-07-28",
               "url": ("https://glwater.legistar.com/LegislationDetail.aspx?FullText=1&GUID="
                       "FE8EE7AB-7710-4B45-9805-DD38F5A0E53F&ID=5028192&Options=&Search="),
               "passage": "technical assistance to GLWA during public bidding of the construction contract"}
    water = {**common, "id": "test-pump-station", "reference": "111012", "title": "Ranked water project",
             "sector": "Drinking water", "buyer": "Great Lakes Water Authority", "sources": [handoff],
             "model_score": 0.5, "rank_score": 0.58,
             "dependency_ranking": {"base_rank": 2, "contribution": 0.35,
                 "edges": [{"source": "glwa-contract-2004549", "label": "Engineering contract",
                            "quote": handoff["passage"], "url": handoff["url"]}]},
             "score_calculation": {"intercept": -1, "logit": 0, "as_of": "2026-11-23",
               "terms": [{"feature": "has_plan", "value": 1, "weight": 1, "contribution": 1}]}}
    (folder / "predictions.json").write_bytes(json_bytes({
        "checked_at": "2026-11-23T09:24:00-05:00",
        "projects": [water, {**road, "dependency_ranking": {"base_rank": 1, "contribution": 0, "edges": []}}],
        "dependency_fit": {"coefficient": 0.35},
        "history": [], "gaps": [], "possible_matches": {},
    }))
    phase = {"JOBNET_ID": 123456, "PHASE_TYPE_ABBRV": "PE", "STIP_FSCL_YR": 2034, "PHASE_STATUS": "Active"}
    page.route("https://mdotgis.state.mi.us/**", lambda route: route.fulfill(
        json={"features": [{"attributes": phase}]}, headers={"Access-Control-Allow-Origin": "*"}))
    page.goto(base + "/forecast/")
    portfolio = page.locator("#schedule-years")
    page.locator("#forecast-method").select_option("Plans, text and dependencies")
    expect(portfolio.locator("h4").first).to_have_text(water["title"])
    expect(portfolio.locator("h4").filter(has_text=water["title"])).to_have_count(1)
    expect(portfolio.locator("h4").filter(has_text="Pump Station Project")).to_have_count(0)
    page.locator("#forecast-sector").select_option("Drinking water")
    expect(page.locator("#forecast-total")).to_have_text("1 forecast window")
    water_card = page.locator("#model-projects li").filter(has=page.get_by_role("heading", name=water["title"]))
    water_card.get_by_role("link", name="View project evidence and relationships").click()
    expect(page.locator("#prediction-content > h3")).to_have_text(water["title"])
    expect(page.locator("#prediction-content")).to_contain_text("31 calendar days")
    expect(page.locator("#prediction-content")).to_contain_text("Model score 0.58")
    page.locator("summary").filter(has_text="Show the score calculation").click()
    expect(page.locator(".forecast-calculation[open]")).to_contain_text("Plan record present · 1 × 1 = 1")
    expect(page.get_by_text("Rank before dependencies 2.", exact=False)).to_be_visible()
    page.get_by_text("Prerequisites used in the rank", exact=True).click()
    expect(page.get_by_role("link", name="Open the prerequisite record")).to_have_attribute("href", handoff["url"])
    expect(page.locator(".prediction-relationships")).to_contain_text("Contract 2004549")
    expect(page.get_by_role("link", name="Open the documented handoff")).to_have_attribute("href", handoff["url"])
    network = page.get_by_role("region", name="How the graph feeds the forecast")
    expect(network).to_contain_text("#2 → #1")
    expect(network.get_by_role("link", name="Engineering contract", exact=True)).to_have_attribute("href", handoff["url"])
    network.get_by_role("button", name="Paper method").press("Enter")
    walk = network.locator(".bid-walk-figure")
    expect(network.get_by_role("heading", name="Paper method inputs for this project")).to_be_visible()
    expect(network.locator(".bid-walk-project").first).to_contain_text(water["title"])
    expect(network.locator(".bid-walk-buyer").first.get_by_role("link", name="Open original source")) \
        .to_have_attribute("href", handoff["url"])
    expect(network.get_by_role("link", name="Open related project")).to_have_attribute(
        "href", "/?county=26163&project=" + water["id"] + "&related=glwa-contract-2004549")
    expect(network).to_contain_text("An outcome score is unavailable for this project.")
    expect(walk).to_be_hidden()
    network.get_by_text("Open the fictional worked example", exact=True).click()
    expect(network).to_contain_text("fictional buyers")
    expect(walk).to_contain_text("Harbor City → West Pier")
    expect(walk.locator(".bid-walk-yes")).to_contain_text("Buyer walk")
    expect(walk.locator(".bid-walk-yes")).to_contain_text("Project walk")
    expect(walk.locator(".bid-walk-no")).to_contain_text("No-bid link")
    walk.get_by_role("button", name="Infer next link").click()
    expect(walk.locator(".bid-walk-history")).to_contain_text("West Pier")
    expect(walk.locator(".bid-walk-round")).to_contain_text("Inferred seed")
    walk.get_by_role("button", name="Infer next link").click()
    expect(walk.get_by_role("button", name="Infer next link")).to_be_disabled()
    walk.get_by_role("button", name="Reset example").click()
    expect(walk.locator(".bid-walk-history li")).to_have_count(0)
    expect(walk).to_contain_text("Harbor City → West Pier")
    expect(network).not_to_contain_text("#2 → #1")
    original_url = page.url
    results_toggle = network.get_by_role("button", name="Backtest results")
    results_toggle.press("Enter")
    expect(results_toggle).to_have_attribute("aria-pressed", "true")
    expect(network.get_by_role("heading", name="Michigan bid backtests")).to_be_visible()
    expect(network.get_by_role("row", name="730 days 8 12 12")).to_be_visible()
    example = network.locator(".backtest-example")
    expect(example).to_contain_text("542 days")
    expect(example.locator("time").first).to_have_attribute("datetime", "2024-03-04")
    expect(example.locator("time").last).to_have_attribute("datetime", "2025-08-28")
    expect(example.get_by_role("link")).to_have_attribute("href", "https://beavertonmi.org/trail-of-two-cities/")
    assert page.url == original_url
    network.get_by_role("button", name="Current ranking").click()
    expect(network).to_contain_text("#2 → #1")
    page.get_by_role("link", name="View in Wayne County").click()
    expect(page.locator("#detail-heading")).to_have_text(water["title"])
    expect(page.locator("#detail-content")).to_contain_text("1 reviewed prerequisite used")
    page.get_by_role("link", name="How this was predicted").click()
    assert "view=ranked" in page.url
    page.locator("#prediction-select").select_option("test-pump-station")
    expect(page.locator("#prediction-content > h3")).to_have_text("Pump Station Project")
    expect(page.locator(".prediction-relationships")).not_to_contain_text("Contract 2004549")
    page.locator("#prediction-select").select_option("ranked:mdot-123456")
    expect(network).to_contain_text("No prerequisite record is available")
    network.get_by_role("button", name="Paper method").click()
    expect(network.get_by_role("link", name="Check approved phases for this JobNet ID")).to_be_visible()
    expect(walk).to_be_hidden()
    network.get_by_text("Open the fictional worked example", exact=True).click()
    expect(walk).to_be_visible()
    expect(walk).to_contain_text("Harbor City → West Pier")
    page.get_by_text("Other approved phases for JobNet 123456").click()
    expect(page.locator(".prediction-relationships")).to_contain_text("Preliminary engineering · FY 2034 · Active")
    assert "123456" in page.get_by_role("link", name="Open matching MDOT program records").get_attribute("href")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")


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
                    test_industry_explanation(desktop, base, tracking)
                    test_ranked_project_mapping(desktop, base, tracking)
                    test_ranked_project_mapping(mobile, base, tracking)
                    browser.close()
                print("Chromium desktop and 320px mobile, county drill-down, source links, deep links, and forecast state passed")
            finally:
                server.terminate()


if __name__ == "__main__":
    main()
