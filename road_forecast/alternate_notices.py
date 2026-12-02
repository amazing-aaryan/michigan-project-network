"""Check school and state procurement directly with the issuing bodies."""

from datetime import date, datetime, timedelta
from hashlib import sha256
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import fitz

from road_forecast.municipal_bid_tracking import EGR, THREE_RIVERS, abonmarche, construction_title
from road_forecast.public_pipeline_sources import clean, json_response, normalize, range_of_months, record, source
from road_forecast.sources import Capture, SourceError


GRPS = "https://grps.org/departments/business-services/"
DNR = "https://www.michigan.gov/dnr/managing-resources/business/concessions"
CVS = "https://vendors.chippewavalleyschools.org/vendors/bids.asp"
DTMB_RESULTS = ("https://www.michigan.gov/dtmb/procurement/design-and-construction/"
                "pro-and-construction-contractors/construction-bid-results")
DTMB_PROPOSALS = "https://www.michigan.gov/dtmb/procurement/contractconnect/bid-proposals"
TAYLOR = "https://taylorschools.net/boe-meetings"
TAYLOR_MINUTES = "1fsHLMgn8IxVl32HZj897-pj9AvZn-nub"
TAYLOR_SHA = "6e625ec72cb5b524042eb71d0c28edec24f24057b90d8095846a7f552aecbab6"
EGR_BIDS = "https://www.eastgrmi.gov/Bids.aspx"
EGR_PACKET = "https://www.eastgrmi.gov/AgendaCenter/ViewFile/Agenda/_11232026-968"
THREE_RIVERS_BIDS = "https://www.threeriversmi.org/notices-bids/"
THREE_RIVERS_PLAN = "https://threeriversmi.civicweb.net/document/155755/"
THREE_RIVERS_RESOLUTION = "https://threeriversmi.civicweb.net/document/156174/"
THREE_RIVERS_RESOLUTION_SHA = "24c5cc5afe347f95f79c1edaf7956cdbeb92cae68e8c06b778254d56c64ce943"
FV_BIDS = "https://www.fveng.com/bid-room/"
THREE_RIVERS_SCOPE = (r"lead(?: (?:and )?galvanized)? service|lead lines|water service|water system|"
                      r"water distribution|dwsrf|lslr|7812 01|876880")
EGLE_2027 = ("https://www.michigan.gov/egle/-/media/Project/Websites/egle/Documents/Funding/"
             "State-Revolving-Fund/DWSRF/Program-Documents/2027/Final-FY27-DWSRF-Intended-Use-Plan.pdf"
             "?rev=77cd4c75258a49a9a69a3fc9353e892d")
MUNICIPAL_HEADERS = {
    "Accept": "text/html,application/pdf,*/*",
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
}
DATE_PHRASE = r"\b([A-Za-z]+)\.?\s*(\d{1,2}),\s*(20\d\d)\b"
MONTH = {name: i for i, name in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".lower().split(), 1)}


def html(capture, url, *, headers=None):
    path, receipt = capture.get(url, headers=headers)
    return BeautifulSoup(path.read_bytes(), "html.parser"), receipt


def pdf(capture, url, *, headers=None):
    path, receipt = capture.get(url, pdf=True, headers=headers)
    with fitz.open(path) as document:
        pages = [page.get_text() for page in document]
    return pages, receipt


def one_link(page, base, predicate):
    links = {urljoin(base, a["href"]) for a in page.find_all("a", href=True) if predicate(a)}
    if len(links) != 1:
        raise SourceError(f"Missing or ambiguous official link on {base}")
    return links.pop()


def dates(text):
    return [date(int(year), MONTH[month[:3].lower()], int(day))
            for month, day, year in re.findall(DATE_PHRASE, text) if month[:3].lower() in MONTH]


def text_at(pages, receipt, label, expression, *, day, required=()):
    for number, page in enumerate(pages, 1):
        compact = clean(page)
        match = re.search(expression, compact, re.I)
        if match and all(item.casefold() in compact.casefold() for item in required):
            return source(receipt, label, match[0], day=day.isoformat(), page=number)
    raise SourceError(f"Reviewed timing or scope changed in {label}")


def bidnet(capture, portal, buyer, day):
    page, _ = html(capture, portal)
    titles, evidence = [], []
    for tab in ("Open", "Closed", "Awarded"):
        label = f"{tab} Solicitations"
        url = one_link(page, portal, lambda a: clean(a.get_text(" ")) == label)
        listing, receipt = html(capture, url)
        body = clean(listing.get_text(" "))
        rows = listing.select(".sol-title a[href]")
        if buyer not in body or label not in body or (not rows and "there are no" not in body.lower()):
            raise SourceError(f"Unrecognized {buyer} {tab.lower()} list")
        if listing.select('a[rel="next"], .pagination a[href*="page"]'):
            raise SourceError(f"{buyer} {tab.lower()} list is paginated")
        evidence.append(source(receipt, f"{buyer} · BidNet {tab.lower()}",
                               f"{len(rows)} visible titles", day=day.isoformat()))
        titles.extend((clean(row.get_text(" ")), urljoin(url, row["href"])) for row in rows)
    return titles, evidence


def grps(folder, day):
    capture = Capture(folder, hosts={"grps.org", "www.grps.org", "grps-cdn.fxbrt.com",
                                     "www.bidnetdirect.com", "grps.bonfirehub.com"})
    hub, hub_receipt = html(capture, GRPS)
    portal = one_link(hub, GRPS, lambda a: urlsplit(a["href"]).hostname == "www.bidnetdirect.com")
    bidnet_titles, evidence = bidnet(capture, portal, "Grand Rapids Public Schools", day)
    evidence.insert(0, source(hub_receipt, "GRPS district purchasing", "District bid index and addenda", day=day.isoformat()))
    titles = bidnet_titles + [(text, GRPS) for heading in hub.find_all(["h2", "h3", "h4"])
                              if (text := clean(heading.get_text(" "))).lower().startswith("advertisement for bids")]
    euna_base = one_link(hub, GRPS, lambda a: urlsplit(a["href"]).hostname == "grps.bonfirehub.com")
    notices = []
    for mode in ("Open", "Past"):
        try:
            endpoint = urljoin(euna_base, f"/PublicPortal/get{mode}PublicOpportunitiesSectionData")
            path, receipt = capture.get(endpoint)
            result = json_response(path)
            raw = result["payload"]["projects"]
            if not result.get("success") or not isinstance(raw, (list, dict)):
                raise SourceError("Unrecognized GRPS Bonfire listing")
            records = list(raw.values()) if isinstance(raw, dict) else raw
            if mode == "Past" and not records:
                raise SourceError("Empty GRPS historical inventory")
            titles.extend((row["ProjectName"], urljoin(euna_base, f"/opportunities/{int(row['ProjectID'])}"))
                          for row in records)
            evidence.append(source(receipt, f"GRPS Bonfire {mode.lower()}", f"{len(records)} visible titles",
                                   day=day.isoformat()))
        except (SourceError, OSError, ValueError, TypeError, KeyError):
            notices.append({"title": f"GRPS Bonfire {mode.lower()} history unavailable", "url": euna_base,
                            "detail": "The district site and public BidNet listings supplied the alternate check."})
    if not any(item["label"] == "GRPS Bonfire open" for item in evidence):
        raise SourceError("GRPS current Bonfire listing could not be confirmed")
    docs = {}
    for name in ("_cm_presubmission_addendum_1.pdf", "_ae_presubmission_addendum_1.pdf",
                 "_2026.10_cm_rfq_-_auditoriums.pdf", "_cm_presubmission_addendum_1_-_auditoriums.pdf"):
        url = one_link(hub, GRPS, lambda a: urlsplit(a["href"]).path.lower().endswith("/" + name))
        docs[name] = pdf(capture, url)
    date_added = date(2026, 10, 21)
    revised = [text_at(*docs[name], label, r"Bidding\s*[–-]\s*March\s*/\s*April 2027", day=date_added,
                       required=("Union HS & Harrison Park", "subject to change"))
               for name, label in (("_cm_presubmission_addendum_1.pdf", "GRPS construction-management addendum"),
                                   ("_ae_presubmission_addendum_1.pdf", "GRPS architectural-design addendum"))]
    october = date(2026, 10, 2)
    auditorium = text_at(*docs["_2026.10_cm_rfq_-_auditoriums.pdf"], "GRPS auditorium preliminary schedule",
                         r"March\s+3\s*[-–]\s*24,\s*2027\s+Bidding Period", day=october,
                         required=("Request for Qualifications distributed", "Construction Document Approval"))
    pages, receipt = docs["_cm_presubmission_addendum_1_-_auditoriums.pdf"]
    update = text_at(pages, receipt, "GRPS auditorium RFQ addendum",
                     r"Proposal due date has changed to Tuesday, October 27, 2026",
                     day=date_added, required=("Auditorium",))
    projects, holds = [], {}
    for identity, title, scope in (
        ("union", "Union High School and auditorium construction", "union high|union auditorium"),
        ("harrison", "Harrison Park Academy construction", "harrison park"),
        ("auditoriums", "City High Middle and Burton school auditorium construction", "city high|city middle high|burton"),
    ):
        matches = [dict(title=label, url=url) for label, url in titles
                   if re.search(scope, normalize(label)) and not re.search(
                       r"construction management|architectural and engineering|architectural design|rfq.{0,30}cm\b",
                       normalize(label))]
        key = "grps-" + identity
        if matches:
            holds[key] = {"reason": f"Possible construction notice for {title}", "matches": matches}
            continue
        first, center, latest = ("2027-03-03", "2027-03-13", "2027-03-24") if identity == "auditoriums" else (
            "2027-03-01", "2027-03-31", "2027-04-30")
        schedule = [auditorium, update] if identity == "auditoriums" else revised
        why = ("The construction-management RFQ has a preliminary March 3–24 bidding period for these auditoriums."
               if identity == "auditoriums" else
               "October 21 addenda identify March or April bidding for the first package under a proposed split.")
        row = record(key, "GRPS 2023 bond", title, "Education", "Grand Rapids Public Schools", ["Kent"],
                     {"earliest": first, "central": center, "latest": latest}, why, schedule,
                     stage="Preliminary package schedule")
        projects.append({**row, "event": "construction solicitation", "plan_day": schedule[0]["day"],
                         "signals": [{**item, "kind": "official"} for item in schedule],
                         "window_source": "Preliminary district schedule",
                         "notice_checks": evidence,
                         "notice_status": "No same-scope construction notice in the district, BidNet and Bonfire open listings checked. Other notice routes remain unverified."})
    return projects, [], holds, evidence, notices


def published(identity, title, buyer, sector, due, receipts):
    return {"id": identity, "title": title, "buyer": buyer, "sector": sector,
            "due": due.isoformat(), "sources": receipts}


def cvs(folder, day):
    capture = Capture(folder, hosts={"vendors.chippewavalleyschools.org"})
    page, index = html(capture, CVS)
    open_bids = {
        "6.2627B": ("2027 District-wide Renovations & Site Work", date(2026, 12, 1), r"December 1, 2026, at 11:00 a\.m\."),
        "7.2627": ("Football Helmet Reconditioning Services", date(2026, 12, 2), r"December 2, 2026, at 10:00 a\.m\."),
    }
    notices = []
    for row in page.find_all("tr"):
        cells = row.find_all("td", recursive=False)[-3:]
        if len(cells) != 3 or (reference := clean(cells[0].get_text(" "))) not in open_bids:
            continue
        title, due, formula = open_bids[reference]
        if due < day:
            continue
        listed = clean(cells[2].get_text(" "))
        if title not in clean(cells[1].get_text(" ")) or not listed or tuple(map(int, listed.split("/"))) != (
                due.month, due.day, due.year):
            raise SourceError(f"Chippewa Valley scope or deadline changed for {reference}")
        url = one_link(cells[1], CVS, lambda a: "advertisement" in clean(a.get_text(" ")).lower())
        pages, receipt = pdf(capture, url)
        proof = text_at(pages, receipt, "Chippewa Valley Schools official invitation to bid",
                        formula, day=day, required=(reference, title))
        notices.append(published("cvs-" + reference.lower(), title, "Chippewa Valley Schools", "Education", due, [proof]))
    return [], notices, {}, [source(index, "Chippewa Valley district notice index",
                                   f"{len(notices)} verified current district advertisements", day=day.isoformat())], []


def dnr(folder, day):
    capture = Capture(folder, hosts={"www.michigan.gov"})
    active, active_receipt = html(capture, DNR)
    if "Active requests for proposals" not in active.get_text(" "):
        raise SourceError("DNR active concession source structure changed")
    listed, notices = [], []
    for row in active.find_all("tr"):
        cells = [clean(cell.get_text(" ")) for cell in row.find_all("td", recursive=False)]
        if len(cells) != 5 or cells[2] not in {"Bid scheduled", "Open to proposals"}:
            continue
        listed.append((cells[0], cells[1]))
        packet = {urljoin(DNR, item["href"]) for cell in row.find_all("td", recursive=False)[-1:]
                  for item in cell.find_all("a", href=True)
                  if urlsplit(item["href"]).path.lower().endswith(".pdf")
                  and urlsplit(urljoin(DNR, item["href"])).hostname == "www.michigan.gov"}
        deadlines = dates(cells[3])
        if cells[2] != "Bid scheduled" or not deadlines or deadlines[-1] < day or len(packet) != 1:
            continue
        title = f"{cells[0]} · {cells[1]}"
        identity = "dnr-posted-" + sha256(normalize(title).encode()).hexdigest()[:16]
        proof = source(active_receipt, "Michigan DNR's active concession list", f"{title} · due {deadlines[-1]}",
                       day=day.isoformat())
        notices.append({**published(identity, title, "Michigan DNR", "State park concessions", deadlines[-1], [proof]),
                        "packet_url": next(iter(packet))})
    if len(listed) < 5:
        raise SourceError("DNR active list could not be reconciled")
    notice_check = source(active_receipt, "DNR active requests for proposals", f"{len(listed)} visible state concession rows",
                          day=day.isoformat())
    register_url = DNR + "/current-concessions"
    try:
        registers, register_receipt = html(capture, register_url)
        editions = [match for line in registers.stripped_strings
                    if (match := re.fullmatch(r"Updated ([A-Za-z]+) (20\d\d)", clean(line)))]
        if len(editions) != 1 or editions[0][1][:3].lower() not in MONTH:
            raise SourceError("DNR dated register structure changed")
        edition = date(int(editions[0][2]), MONTH[editions[0][1][:3].lower()], 1)
        if edition > day or (day - edition).days > 180:
            raise SourceError("DNR concession register is outside the current review period")
    except SourceError as error:
        return [], notices, {}, [notice_check], [{"title": "DNR concession register unavailable",
                                                  "url": register_url, "detail": str(error)}]
    bounds = date(2026, 12, 31)
    projects, holds, notes = [], {}, []
    scope = (
        ("sterling-mobile-store", "Sterling State Park", "Mobile Beach Store", "Monroe",
         r"(?:beach|mobile).*(?:store|food)|store.*(?:beach|mobile)"),
        ("wilson-waterpark-food", "Wilson State Park", "Waterpark and Food", "Clare", r"water\s*park|food"),
        ("sleepy-hollow-vending", "Sleepy Hollow State Park", "Vending Machines", "Clinton", r"vend"),
    )
    for identity, park, package, county, advertised_type in scope:
        key = "dnr-" + identity
        if any(normalize(park) in normalize(location) and re.search(advertised_type, normalize(label))
               for location, label in listed):
            holds[key] = {"reason": f"DNR lists an active related concession for {park}", "matches": [
                {"title": f"{park} · {package}", "url": DNR}]}
            continue
        matches = [clean(row.get_text(" ")) for row in registers.find_all("tr")
                   if [clean(cell.get_text(" ")) for cell in row.find_all("td", recursive=False)][:2]
                   == [park, package]]
        if len(matches) != 1 or not re.search(r"Bid (?:will|to) post prior to 2027", matches[0]) or day >= bounds:
            detail = matches[0] if len(matches) == 1 else "No matching package in the updated register."
            notes.append({"title": f"{park} · {package}", "url": register_receipt["final_url"], "detail": detail})
            continue
        earliest = day + timedelta(days=1)
        central = earliest + (bounds - earliest) // 2
        plan = source(register_receipt, f"Michigan DNR concession register · {edition:%B %Y}", matches[0],
                      day=day.isoformat())
        forecast = record(key, "DNR concession register", f"{park} · {package}", "State park concessions",
                          "Michigan DNR", [county],
                          {"earliest": earliest.isoformat(), "central": central.isoformat(), "latest": bounds.isoformat()},
                          "The owner’s register calls for posting before 2027. The window shows the remaining period through year-end.",
                          [plan], stage="Published advance plan")
        projects.append({**forecast, "event": "concession solicitation", "plan_day": day.isoformat(), "signals": [],
                         "window_source": "Remaining window in DNR posting plan", "notice_checks": [notice_check],
                         "notice_status": "No matching entry in DNR’s active list. Closed or withdrawn notices are outside this check."})
    return projects, notices, holds, [notice_check], notes


def dtmb(folder, day):
    capture = Capture(folder, hosts={"www.michigan.gov"})
    page, index = html(capture, DTMB_RESULTS)
    publications = {}
    for item in page.find_all("a", href=True):
        label = clean(item.get_text(" "))
        stamp = dates(label)
        if stamp and stamp[0] <= day and "Bid Results" in label:
            url = urljoin(DTMB_RESULTS, item["href"])
            if urlsplit(url).path.lower().endswith(".pdf"):
                previous = publications.get(stamp[0])
                if not previous or "revised" in label.lower():
                    publications[stamp[0]] = url
    newest = sorted(publications, reverse=True)[:6]
    if len(newest) != 6 or day - newest[0] > timedelta(days=21):
        raise SourceError("Recent DTMB construction bid results could not be verified")
    results = []
    for stamp in newest:
        pages, receipt = pdf(capture, publications[stamp])
        for number, page_text in enumerate(pages, 1):
            match = re.search(r"(?m)^\s*Scope[ \t]*\n([^\n]+)", page_text)
            if match and "Bid Tabulation" in page_text:
                results.append(source(receipt, "DTMB opened bid results", clean(match[1]),
                                      day=stamp.isoformat(), page=number))
    proposals, proposal_receipt = html(capture, DTMB_PROPOSALS)
    titles = [clean(node.get_text(" ")) for node in proposals.find_all(["h2", "h3", "h4"])]
    historical = [item for item in titles if re.search(r"220000002034.*Health Professional Recovery Program", item)]
    sources = [source(index, "DTMB construction bid tabulation index",
                      f"{len(results)} matched scope entries from six recent opening dates", day=day.isoformat()),
               source(proposal_receipt, "DTMB public bidder submissions archive",
                      "The archive contains past bidder submissions and awards", day=day.isoformat())]
    notes = [{"title": "DTMB bid results and awards checked", "url": DTMB_RESULTS, "detail":
              f"Read {len(results)} scope entries across six recent opening dates. These are opened bids. Current state purchasing notices still lack a comprehensive alternate index."}]
    if len(historical) == 1:
        sources.append(source(proposal_receipt, "DTMB prior HPRP award", historical[0], day="2022-07-14"))
        notes.append({"title": "Health Professional Recovery Program · prior procurement", "url": DTMB_PROPOSALS,
                      "detail": historical[0] + " The later rebid remains unverified."})
    return [], [], {}, [*sources, *results], notes


def taylor(folder, day):
    capture = Capture(folder, hosts={"taylorschools.net", "www.taylorschools.net",
                                     "drive.google.com", "drive.usercontent.google.com"})
    index, _ = html(capture, TAYLOR)
    minutes = one_link(index, TAYLOR, lambda a: "Minutes" in a.get_text() and "November 4, 2026" in a.get_text())
    if f"/file/d/{TAYLOR_MINUTES}/" not in urlsplit(minutes).path:
        raise SourceError("Taylor replaced the visually reviewed meeting minutes")
    _, receipt = capture.get(f"https://drive.google.com/uc?export=download&id={TAYLOR_MINUTES}", pdf=True)
    if receipt["sha256"] != TAYLOR_SHA:
        raise SourceError("Taylor minutes changed since the page-four review")
    proof = source(receipt, "Taylor board minutes · November 4",
                   "approve the Taylor High School Redesign plan that was presented at the Special Board Meeting on October 29, 2026",
                   url=minutes, page=4, day="2026-11-04")
    return [], [], {}, [proof], [{"title": "Taylor High School redesign passed 6–1", "url": minutes,
                                 "detail": "The board approved the redesign. No independently verified current construction notice or exact ad date was found."}]


def east_grand_rapids_notice(capture, link, title, day):
    if not construction_title(EGR, title):
        return None
    page, receipt = html(capture, link, headers=MUNICIPAL_HEADERS)
    fields = {}
    for row in page.select("tr"):
        label = row.select_one("td > span.BidDetail > strong")
        value = row.select_one("td > span.BidDetailSpec")
        if label and value:
            fields[clean(label.get_text(" "))] = clean(value.get_text(" "))
    label = page.find("span", class_="BidListHeader", string=re.compile(r"^\s*Publication Date/Time:\s*$"))
    header = label.find_parent("tr") if label else None
    detail = header.find_next_sibling("tr") if header else None
    if fields.get("Bid Title:") != title or "construction" not in normalize(fields.get("Category:", "")):
        return None
    date_text = clean(detail.get_text(" ")) if detail else ""
    raw_day = date_text.split()
    published = None
    if raw_day and re.fullmatch(r"\d{1,2}/\d{1,2}/20\d\d", raw_day[0]):
        candidate = datetime.strptime(raw_day[0], "%m/%d/%Y").date()
        if candidate <= day:
            published = candidate.isoformat()
    passage = f"{title} · Publication Date/Time {date_text}" if published else title
    evidence = source(receipt, "East Grand Rapids construction bid", passage, day=published)
    return {"publication_date": published, "observed_by": day.isoformat(), "source": evidence}


def east_grand_rapids(folder, day):
    edition = date(2026, 11, 23)
    if day < edition:
        return [], [], {}, [], []
    capture = Capture(folder, hosts={"www.eastgrmi.gov", "eastgrmi.gov"})
    candidates, checks = {}, []
    for archived in (False, True):
        url = EGR_BIDS + ("?showAllBids=on" if archived else "")
        page, receipt = html(capture, url, headers=MUNICIPAL_HEADERS)
        control = page.select_one("input#showAllBids")
        titles = {urljoin(url, a["href"]): clean(a.get_text(" ")) for a in page.select("a[href]")
                  if re.search(r"[?&]bidID=\d+", a["href"], re.I)
                  and not clean(a.get_text(" ")).lower().startswith("read on")}
        design = [title for url, title in titles.items() if url.lower().endswith("?bidid=41")]
        if (control is None or control.has_attr("checked") != archived or not titles
                or (archived and design != ["Waterfront Park Professional Landscape Architect Services"])):
            raise SourceError("East Grand Rapids bid view or closed design control could not be verified")
        checks.append(source(receipt, "East Grand Rapids " + ("all bid statuses" if archived else "open bids"),
                             f"{len(titles)} public entries checked", day=day.isoformat()))
        candidates.update({link: title for link, title in titles.items() if (
            re.search(r"waterfront|reeds lake|26 0498", normalize(title))
            and not (urlsplit(link).query.lower() == "bidid=41"
                     and title == "Waterfront Park Professional Landscape Architect Services"))})
    if candidates:
        matches, observations = [], []
        for link, title in candidates.items():
            try:
                observed = east_grand_rapids_notice(capture, link, title, day)
            except (SourceError, ValueError):
                observed = None
            if observed:
                observations.append(observed)
            else:
                matches.append({"title": title, "url": link})
        return [], [], {EGR: {"reason": "Waterfront Park construction bid found or requires review",
                              "matches": matches, "observations": observations}}, checks, []
    if day >= date(2027, 3, 1):
        return [], [], {}, checks, []
    pages, receipt = pdf(capture, EGR_PACKET, headers=MUNICIPAL_HEADERS)
    schedule = text_at(pages, receipt, "East Grand Rapids parks commission packet · October 26 minutes",
                       r"Bidding is anticipated to be open January or February 2027\.", day=edition,
                       required=("Waterfront Park Phase II Update", "EGLE permit is in review"))
    design_progress = text_at(pages, receipt, "East Grand Rapids parks director · November 19 memo",
                              r"advanced the Waterfront Park Phase 2 project to the 60% design completion milestone",
                              day=edition, required=("November 19, 2026", "AbonMarche"))
    window = range_of_months(date(2027, 1, 1), date(2027, 1, 30), date(2027, 2, 1))
    row = record(EGR, "Abonmarche 26-0498", "Waterfront Park Phase II improvements", "Parks and recreation",
                 "City of East Grand Rapids", ["Kent"], window,
                 "The parks commission anticipates January or February bidding. "
                 "The later city memo records 60% design and the city’s February 2026 solicitation was for design services.",
                 [schedule, design_progress], stage="Design development · tentative bidding")
    projects = [{**row, "event": "construction solicitation", "plan_day": edition.isoformat(),
                 "signals": [{**design_progress, "kind": "official"}],
                 "window_source": "Parks and Recreation Commission’s anticipated bidding period",
                 "notice_checks": checks, "notice_status": "No same-scope construction notice in the city’s open and archived listings checked. External notice history can be incomplete."}]
    return projects, [], {}, checks, []


def three_rivers_notice(capture, link, title, published, day):
    if not construction_title(THREE_RIVERS, title):
        return None
    post, receipt = html(capture, link, headers=MUNICIPAL_HEADERS)
    headline = post.select_one("h1")
    stamp = post.select_one(".the-post-header .posted-on time[datetime]")
    if (not headline or clean(headline.get_text(" ")) != title or not stamp
            or datetime.fromisoformat(stamp["datetime"]).date() != published):
        return None
    original = one_link(post, link, lambda a: re.search(
        r"advertisement for bids?", clean(a.get_text(" ")), re.I) is not None)
    pages, ad_receipt = pdf(capture, original, headers=MUNICIPAL_HEADERS)
    for number, page in enumerate(pages, 1):
        text = normalize(page)
        scope = re.search(r"7812 01|876880|\b616 (?:lead|known|service lines)", text)
        if (scope and "three rivers" in text and re.search(r"lead(?: (?:and )?galvanized)? service lines? replacement", text)
                and re.search(r"advertisement for bids?|invitation to bid", text)
                and "middle street water service replacement" not in text):
            evidence = source(receipt, "Three Rivers published construction bid", title, day=published.isoformat())
            return {"publication_date": published.isoformat(), "observed_by": day.isoformat(), "source": evidence,
                    "advertisement": source(ad_receipt, "Three Rivers original construction advertisement",
                                            clean(page)[:550], page=number)}
    return None


def three_rivers(folder, day):
    edition = date(2026, 5, 19)
    if day < date(2026, 10, 26):
        return [], [], {}, [], []
    capture = Capture(folder, hosts={"www.threeriversmi.org", "threeriversmi.org", "threeriversmi.civicweb.net",
                                     "www.michigan.gov"})
    checks, municipal = [], {}
    url, oldest = THREE_RIVERS_BIDS, day
    visited = set()
    while oldest > edition:
        if url in visited or len(visited) >= 12:
            raise SourceError("Three Rivers bid archive could not be read back to its project plan")
        visited.add(url)
        page, receipt = html(capture, url, headers=MUNICIPAL_HEADERS)
        entries = [(item.select_one("h2.post-title a[href]"), item.select_one("time.post-date[datetime]"))
                   for item in page.select("article.l-post")]
        if not entries or any(a is None or stamp is None for a, stamp in entries):
            raise SourceError("Three Rivers bid archive format changed")
        dated = [(datetime.fromisoformat(stamp["datetime"]).date(), clean(a.get_text(" ")), urljoin(url, a["href"]))
                 for a, stamp in entries]
        days = [stamp for stamp, _, _ in dated]
        if days != sorted(days, reverse=True) or days[0] > oldest:
            raise SourceError("Three Rivers bid archive is out of date order")
        oldest = days[-1]
        municipal.update({link: (title, stamp) for stamp, title, link in dated if stamp >= edition})
        checks.append(source(receipt, "Three Rivers municipal bid notices",
                             f"{len(dated)} entries dated {oldest} to {days[0]}", day=day.isoformat()))
        next_page = page.select_one("a.next.page-numbers[href]")
        if oldest > edition and next_page is None:
            raise SourceError("Three Rivers bid archive ended after the project plan date")
        if next_page:
            url = urljoin(url, next_page["href"])

    possible = {link: (title, stamp) for link, (title, stamp) in municipal.items()
                if re.search(THREE_RIVERS_SCOPE, normalize(title))}
    # Confirm the known similar notice from its original advertisement before removing it.
    for link in tuple(possible):
        if urlsplit(link).path == "/2026/06/bid-notice-middle-street-wsr-2026/":
            post, _ = html(capture, link, headers=MUNICIPAL_HEADERS)
            original = one_link(post, link, lambda a: clean(a.get_text(" ")) == "Advertisement for Bids (PDF)")
            pages, receipt = pdf(capture, original, headers=MUNICIPAL_HEADERS)
            checks.append(text_at(pages, receipt, "Distinguished bid · Middle Street water services",
                                  r"inside 20 residences along Middle Street", day=date(2026, 6, 29),
                                  required=("Middle Street Water Service Replacement", "July 23, 2026")))
            possible.pop(link)
    matches, observations = [], []
    for link, (title, stamp) in possible.items():
        try:
            observed = three_rivers_notice(capture, link, title, stamp, day)
        except (SourceError, ValueError):
            observed = None
        if observed:
            observations.append(observed)
        else:
            matches.append({"title": title, "url": link})
    if matches or observations:
        return [], [], {THREE_RIVERS: {"reason": "Three Rivers construction bid found or requires review",
                                       "matches": matches, "observations": observations}}, checks, []
    if day >= date(2027, 6, 1):
        return [], [], {}, checks, []
    pages, receipt = pdf(capture, THREE_RIVERS_PLAN)
    schedule = text_at(pages, receipt, "Three Rivers FY2027 project plan", r"Bidding May 2027", day=edition,
                       required=("876880 Three Rivers DWSRF FY27 Project Plan", "Submit Final Plans & Specifications"))
    _, receipt = capture.get(THREE_RIVERS_RESOLUTION, pdf=True)
    if receipt["sha256"] != THREE_RIVERS_RESOLUTION_SHA:
        raise SourceError("Three Rivers replaced the visually reviewed signed resolution")
    resolution = source(receipt, "Three Rivers signed Resolution 12-26",
                        "recommends replacement of up to 616 known or suspected lead service lines",
                        day=edition.isoformat(), page=1)
    pages, receipt = pdf(capture, EGLE_2027, headers=MUNICIPAL_HEADERS)
    funding = text_at(pages, receipt, "EGLE final FY2027 funded priority list",
                      r"7812-01 City of Three Rivers Lead Service Line Replacement \$12,610,000 Not Overburdened "
                      r"23 \$49,684 \$11,349,000 \$1,261,000 \$12,610,000",
                      day=date(2026, 10, 26), required=("October 2026",))
    window = range_of_months(date(2027, 5, 1), date(2027, 5, 16), date(2027, 5, 1))
    row = record(THREE_RIVERS, "EGLE 7812-01 · F&V 876880", "Three Rivers lead service line replacement",
                 "Drinking water", "City of Three Rivers", ["St. Joseph"], window,
                 "The city’s project plan schedules May bidding for up to 616 lines. "
                 "The final state priority list includes $12.61 million in financing. The bid schedule remains tentative.",
                 [schedule, resolution, funding], stage="Final state funding list · tentative bidding")
    projects = [{**row, "event": "construction solicitation", "plan_day": edition.isoformat(),
                 "signals": [{**funding, "kind": "official"}], "window_source": "City’s anticipated bidding month",
                 "notice_checks": checks, "notice_status": "No same-scope match in the public city bid archive since the plan. Public Purchase history requires login."}]
    return projects, [], {}, checks, []


def three_rivers_bid_room(folder, day):
    capture = Capture(folder, hosts={"www.fveng.com", "fveng.com"})
    room, receipt = html(capture, FV_BIDS, headers=MUNICIPAL_HEADERS)
    records = [(card.select_one(".fvbr-title"), card.select_one(".fvbr-owner span"), card)
               for card in room.select(".fvbr-row")]
    if (not records or "Current Projects Out for Bid" not in clean(room.get_text(" "))
            or any(title is None or owner is None for title, owner, _ in records)
            or not room.select(".fvbr-doc[href]")):
        raise SourceError("Fleis & VandenBrink bid-room format changed")
    checks = [source(receipt, "Fleis & VandenBrink current bid room",
                     f"{len(records)} advertised or recently closed projects checked", day=day.isoformat())]
    matches, observations = [], []
    for title_node, owner, card in records:
        title = clean(title_node.get_text(" "))
        if (normalize(owner.get_text(" ")) not in {"city of three rivers", "three rivers"}
                or not re.search(THREE_RIVERS_SCOPE, normalize(title))):
            continue
        docs = [link for link in card.select("a.fvbr-doc[href]")
                if "advertisement for bids" in normalize(link.get_text(" "))
                and urlsplit(link["href"]).hostname == "fveng.sharefile.com"
                and urlsplit(link["href"]).scheme == "https"]
        if construction_title(THREE_RIVERS, title) and re.search(r"7812 01|876880|\bfy ?2027\b",
                                                               normalize(title)) and len(docs) == 1:
            evidence = source(receipt, "Fleis & VandenBrink construction bid listing", title,
                              url=docs[0]["href"], day=day.isoformat())
            observations.append({"publication_date": None, "observed_by": day.isoformat(), "source": evidence})
        else:
            matches.append({"title": title, "url": FV_BIDS})
    holds = {THREE_RIVERS: {"reason": "Three Rivers construction bid found or requires review",
                            "matches": matches, "observations": observations}} if matches or observations else {}
    return [], [], holds, checks, []


def collect_alternates(folder, day):
    projects, notices, holds, receipts, notes, gaps = [], [], {}, {}, [], []
    for name, reader in (("GRPS", grps), ("Michigan DNR", dnr), ("Chippewa Valley Schools", cvs),
                         ("DTMB results", dtmb), ("Taylor School District", taylor),
                         ("East Grand Rapids", east_grand_rapids), ("Abonmarche", abonmarche),
                         ("Three Rivers", three_rivers), ("Fleis & VandenBrink", three_rivers_bid_room)):
        try:
            rows, posted, blocked, checks, context = reader(folder / name, day)
        except (SourceError, OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError, ImportError) as error:
            gaps.append({"source": name, "reason": str(error)})
            continue
        projects.extend(rows)
        notices.extend(posted)
        for identity, hold in blocked.items():
            saved = holds.setdefault(identity, hold)
            if saved is not hold:
                saved["matches"].extend(hold["matches"])
                saved["observations"].extend(hold["observations"])
        receipts[name] = checks
        notes.extend(context)
    return projects, sorted(notices, key=lambda item: (item["due"], item["title"])), holds, receipts, notes, gaps
