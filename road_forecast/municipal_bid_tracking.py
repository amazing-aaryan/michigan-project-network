"""Retain municipal bid observations against the original issued windows."""

from datetime import datetime
import re
import shutil
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from road_forecast.public_pipeline_sources import clean, normalize, source
from road_forecast.sources import Capture, MAX_BODY, SourceError, safe_url


ABONMARCHE = "https://www.abonmarche.com/bids/"
BASELINE = "5a6d88e25cb1d098259561cfd7b47a6ecca8eca86ef6711ec91e72f7ece13cbf"
ISSUED_AT = "2026-11-23T22:36:02.431471-05:00"
EGR = "east-grand-rapids-waterfront-park-ii"
THREE_RIVERS = "three-rivers-lead-lines-fy27"
PROJECTS = {
    EGR: ("Waterfront Park Phase II improvements", "2027-01-01", "2027-01-30", "2027-02-28",
          ("East Grand Rapids", "Abonmarche")),
    THREE_RIVERS: ("Three Rivers lead service line replacement", "2027-05-01", "2027-05-16", "2027-05-31",
                   ("Three Rivers", "Fleis & VandenBrink")),
}


def construction_title(identity, value):
    title = normalize(value)
    if re.search(r"\b(?:rfq|design|architect|engineering|consulting|professional services|hearing|planning)\b", title):
        return False
    if identity == EGR:
        return bool(re.search(r"waterfront park(?: improvements?)? phase (?:2|ii)\b", title))
    return bool(re.search(r"lead(?: (?:and )?galvanized)? service lines? replacement|\blslr\b", title)) and "middle street" not in title


def room_html(capture):
    from playwright.sync_api import Error, sync_playwright

    hosts = {"www.abonmarche.com", "abonmarche.com"}
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
            with browser:
                page = browser.new_page(java_script_enabled=False, accept_downloads=False)
                session = page.context.new_cdp_session(page)
                closing = False

                def allow_document(event):
                    request_id = {"requestId": event["requestId"]}
                    try:
                        safe_url(event["request"]["url"], hosts)
                    except SourceError:
                        allowed = False
                    else:
                        allowed = event["resourceType"] == "Document" and event["request"]["method"] == "GET"
                    try:
                        if allowed:
                            session.send("Fetch.continueRequest", request_id)
                        else:
                            session.send("Fetch.failRequest", {**request_id, "errorReason": "BlockedByClient"})
                    except Error:
                        if not closing:
                            raise

                session.on("Fetch.requestPaused", allow_document)
                session.send("Fetch.enable")
                try:
                    capture.before_request()
                    response = page.goto(ABONMARCHE, wait_until="domcontentloaded", timeout=35_000)
                    if not response or response.status != 200 or not response.headers.get(
                            "content-type", "").startswith("text/html"):
                        raise SourceError("Abonmarche public bid room did not return a complete HTML page")
                    final_url = safe_url(response.url, hosts)
                    raw = response.body()
                finally:
                    closing = True
        except Error as error:
            raise SourceError(f"Abonmarche public bid room was unavailable ({type(error).__name__})") from None
    if not raw or len(raw) > MAX_BODY:
        raise SourceError("Incomplete or oversized Abonmarche bid room")
    _, receipt = capture.save(ABONMARCHE, final_url, raw)
    return BeautifulSoup(raw, "html.parser"), receipt


def read_abonmarche_advertisement(capture, url, day):
    import fitz

    path, receipt = capture.get(url, pdf=True)
    with fitz.open(path) as document:
        for page in document:
            content = clean(page.get_text())
            if not all(marker in normalize(content) for marker in (
                    "east grand rapids", "waterfront park", "26 0498")):
                continue
            match = re.search(r"\b(?:Date of advertisement|Advertised on|Published on)\s*:?\s*"
                              r"([A-Za-z]+ \d{1,2}, 20\d\d)", content, re.I)
            if match:
                stamp = datetime.strptime(match[1], "%B %d, %Y").date()
                if stamp <= day:
                    return source(receipt, "Abonmarche original construction advertisement", match[0],
                                  day=stamp.isoformat(), page=page.number + 1)
    return None


def parse_abonmarche(page, receipt, day, capture=None):
    cards = [(item.select_one(".project-title"), item.select_one(".project-owner"))
             for item in page.select(".project-details")]
    if (len(cards) < 20 or any(title is None or owner is None for title, owner in cards)
            or not re.search(r"View Archived Bids", page.get_text(" ", strip=True), re.I)):
        raise SourceError("Abonmarche current and archived bid listings could not be verified")
    checks = [source(receipt, "Abonmarche current and archived bids",
                     f"{len(cards)} displayed project records checked", day=day.isoformat())]
    matches, observations = [], []
    for title_node, owner_node in cards:
        title = clean(title_node.get_text(" "))
        owner = normalize(owner_node.get_text(" "))
        related = re.search(r"waterfront|reeds lake|26 0498", normalize(title))
        if not related or owner not in {"project owner city of east grand rapids", "project owner east grand rapids"}:
            continue
        block = title_node.find_parent(class_="bid-project-block")
        anchor = block.get("id") if block else None
        url = ABONMARCHE + ("#" + anchor if anchor and re.fullmatch(r"[\w-]+", anchor) else "")
        if not construction_title(EGR, title):
            if not re.search(r"\b(?:design|architect|engineering|professional services)\b", normalize(title)):
                matches.append({"title": title, "url": url})
            continue
        links = {urljoin(ABONMARCHE, link["href"]) for link in (block.select("a[href]") if block else [])
                 if re.fullmatch(r"(?:bid )?advertisement(?: for bids?)?(?: pdf)?",
                                 normalize(link.get_text(" ")))}
        public_ads = [href for href in links if urlsplit(href).hostname in {"www.abonmarche.com", "abonmarche.com"}
                      and urlsplit(href).scheme == "https" and urlsplit(href).path.lower().endswith(".pdf")]
        if len(public_ads) != 1:
            matches.append({"title": title, "url": url})
            continue
        evidence = source(receipt, "Abonmarche construction bid listing", title, url=url, day=day.isoformat())
        observation = {"key": public_ads[0], "publication_date": None, "observed_by": day.isoformat(), "source": evidence}
        if capture:
            try:
                advertisement = read_abonmarche_advertisement(capture, public_ads[0], day)
            except (SourceError, ValueError, RuntimeError):
                advertisement = None
            if advertisement:
                observation.update(publication_date=advertisement["day"], advertisement=advertisement)
        observations.append(observation)
    return matches, observations, checks


def abonmarche(folder, day):
    capture = Capture(folder, hosts={"www.abonmarche.com", "abonmarche.com"})
    matches, observations, checks = parse_abonmarche(*room_html(capture), day, capture)
    holds = {EGR: {"reason": "Waterfront Park construction bid found or requires review",
                   "matches": matches, "observations": observations}} if matches or observations else {}
    return [], [], holds, checks, []


def compare_window(window, published):
    if not published:
        return None
    if published < ISSUED_AT[:10]:
        return "predates forecast"
    if published == ISSUED_AT[:10]:
        return "on forecast issue date"
    if published < window["earliest"]:
        return "early"
    return "late" if published > window["latest"] else "in window"


def municipal_tracking(previous, holds, checks, now):
    older = {row["id"]: row for row in previous.get("municipal_tracking", [])}
    day = now.date().isoformat()
    results = []
    for identity, (title, earliest, central, latest, publishers) in PROJECTS.items():
        old = older.get(identity, {})
        hold = holds.get(identity, {})
        observations = {item.get("key", item["source"]["url"]): item for item in old.get("observations", [])}
        for item in hold.get("observations", []):
            key = item.get("key", item["source"]["url"])
            earlier = observations.get(key)
            posted = item["publication_date"]
            if not earlier:
                observations[key] = item
            elif posted and (not earlier["publication_date"] or posted < earlier["publication_date"]):
                observations[key] = {**item, "observed_by": min(item["observed_by"], earlier["observed_by"])}
        observations = sorted(observations.values(), key=lambda item: (
            item["observed_by"], item["publication_date"] or "", item["source"]["url"]))
        dated = [item for item in observations if item["publication_date"]]
        known = min((item["observed_by"] for item in observations), default=None)
        first_dated = min(dated, key=lambda item: item["publication_date"], default=None)
        published = first_dated["publication_date"] if first_dated else None
        window = {"earliest": earliest, "central": central, "latest": latest}
        # An earlier undated sighting makes the later dated ad only another listing.
        comparable = published if known and published and published <= known else None
        missing = [name for name in publishers if not checks.get(name)]
        state = ("advertised" if observations else "review" if hold.get("matches")
                 else "source gap" if missing else "unresolved" if day > latest else "pending")
        results.append({
            "id": identity, "title": title, "original_version": BASELINE, "original_issued_at": ISSUED_AT,
            "original_window": window, "state": state, "first_observed_by": known,
            "publication_date": comparable, "comparison": compare_window(window, comparable),
            "observations": observations, "possible_matches": hold.get("matches", []),
            "missing_sources": missing, "checked_at": now.isoformat(),
        })
    return results
