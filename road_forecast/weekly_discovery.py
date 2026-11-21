"""Discover projects from public records and version evidence-backed bid windows."""

from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlencode, urljoin, urlsplit
from xml.etree import ElementTree

from road_forecast.sources import Capture, SourceError

SCHEDULE = "https://www.michigan.gov/mdot/-/media/Project/Websites/MDOT/Business/Contractors/Bid-Letting/Twelve-Month-Projected-Lettings.pdf"
STIP = "https://mdotgis.state.mi.us/arcgis/rest/services/Planning/MdotStip/FeatureServer"
MEETINGS = "https://webapi.legistar.com/v1/a2gov/Events"
DISCOVERY_SCHEMA = 2
FEEDS = {
    "Michigan Public": ("news", "https://www.michiganpublic.org/news.rss"),
    "WEMU": ("news", "https://www.wemu.org/wemu-news.rss"),
    "WGVU": ("news", "https://www.wgvunews.org/news.rss"),
    "Michigan Advance": ("news", "https://michiganadvance.com/feed/"),
}
MDOT_RELEASES = "https://www.michigan.gov/mdot/news-outreach/pressreleases"
HOSTS = {"www.michigan.gov", "mdotgis.state.mi.us", "webapi.legistar.com",
         "a2gov.legistar.com", "a2gov.legistar1.com",
         "www.michiganpublic.org", "www.wemu.org", "www.wgvunews.org", "michiganadvance.com", "www.michiganadvance.com"}
REVIEW_HOLDS = {
    "225196": "Official construction records disagree on the starting limits of US-31.",
    "214893": "The published M-21 letting and construction program need timing reconciliation.",
    "127665": "The prior M-153 scope and timing review is unresolved.",
}
FIELDS = ("JOBNET_ID", "CNTY_DESC", "RPT_RTE_NAME", "RPT_LOC_DESC",
          "RPT_WK_DESC", "STIP_FSCL_YR", "SHORT_DESC", "PHASE_STATUS", "STIP_STAT_DESC")
INFRASTRUCTURE = re.compile(r"road|street|bridge|intersection|sidewalk|pathway|sewer|water main|rail|transit|airport|"
                            r"computing cent(?:er|re)|data cent(?:er|re)|power substation", re.I)
ACTION = re.compile(r"construct|reconstruct|rehabilitat|resurfac|improv|design|fund|replac|renovat|expand|pavement", re.I)
ALREADY = re.compile(r"\b(award(?:ed)?|completed|starts? (?:monday|tuesday|wednesday|thursday|friday)|now open|bid opening)\b", re.I)
LOOK_AHEAD = re.compile(r"plan|propos|could|would|will|expect|budget|grant|financ|capital|advanc", re.I)
ROUTE = re.compile(r"\b(I|US|M)[ -]?(\d{1,3})(BL|BR|BUS)?\b", re.I)
WORK = {
    "reconstruction": r"reconstruct",
    "overlay": r"overlay|resurfac|(?:mill|milling).*asphalt",
    "deck": r"deck replacement|replace.*deck",
    "culvert": r"culvert",
    "path": r"non.?motorized|shared.use path|pedestrian facility",
    "signals": r"traffic signal",
    "barrier": r"barrier railing",
    "sealing": r"crack seal|joint reseal",
    "rail": r"grade crossing",
    "signs": r"sign replace|overhead sign",
    "chip": r"chip seal",
    "lighting": r"roadway lighting",
    "safety": r"intersection improvements",
}
STREET_WORDS = {"rd": "road", "st": "street", "ave": "avenue", "blvd": "boulevard",
                "dr": "drive", "hwy": "highway", "northerly": "north", "southerly": "south"}


def words(value):
    return " ".join(STREET_WORDS.get(word, word) for word in re.findall(r"[a-z0-9]+", value.lower())
                    if word not in {"the", "from"})


def route(value):
    match = ROUTE.match(value.strip())
    if not match or "/" in value or re.search(r"\bramp\b", value, re.I):
        return None
    return "".join(filter(None, match.groups())).upper()


def direction(value):
    match = re.search(r"\s([NSEW])B?$", value.strip(), re.I)
    return match[1].upper() if match else None


def work_groups(value):
    return {group for group, pattern in WORK.items() if re.search(pattern, value, re.I)}


def get(capture, url, *, pdf=False):
    path, receipt = capture.get(url, pdf=pdf)
    return path, {"url": receipt["final_url"], "sha256": receipt["sha256"],
                  "observed_at": receipt["observed_at"]}


def read_schedule(capture, today):
    import fitz

    path, source = get(capture, SCHEDULE, pdf=True)
    with fitz.open(path) as doc:
        match = re.search(r"Report Date\s+(\d{2}-[A-Za-z]{3}-\d{4})", doc[0].get_text())
        if not match:
            raise ValueError("Missing MDOT letting report date")
        report = datetime.strptime(match[1], "%d-%b-%Y").date()
        if not 0 <= (today - report).days <= 60:
            raise ValueError("The projected letting report is out of date")
        rows = []
        for page in doc:
            for table in page.find_tables().tables:
                if table.col_count != 5:
                    continue
                for values in table.extract():
                    letting, region, road, location, work = (" ".join((v or "").split()) for v in values)
                    if not re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2}", letting) or not (road and location and work):
                        continue
                    rows.append({
                        "letting": datetime.strptime(letting, "%m/%d/%y").date().isoformat(),
                        "region": region, "route": road, "location": location, "work": work,
                        "source": {**source, "page": page.number + 1, "day": report.isoformat(),
                                   "label": "MDOT projected lettings",
                                   "passage": " · ".join((letting, road, location, work))},
                    })
    if len(rows) < 50:
        raise ValueError("The MDOT table could not be read reliably")
    return report.isoformat(), rows


def read_stip(capture, today):
    where = (f"STIP_FSCL_YR BETWEEN {today.year} AND {today.year + 2} AND "
             "PHASE_TYPE_ABBRV = 'CON' AND JOB_TYPE_CD = 'T' AND STIP_STAT_DESC = 'Approved' "
             "AND PHASE_STATUS IN ('Programmed','Active','Obligated')")
    output = []
    for layer in (2, 4):
        endpoint = f"{STIP}/{layer}/query"
        offset = 0
        while offset < 16000:
            params = {"where": where, "outFields": ",".join(FIELDS), "returnGeometry": "false",
                      "orderByFields": "ID ASC", "resultRecordCount": 1000, "resultOffset": offset, "f": "json"}
            path, source = get(capture, endpoint + "?" + urlencode(params))
            data = json.loads(path.read_bytes())
            features = data.get("features")
            if not isinstance(features, list):
                raise ValueError("Invalid MDOT construction program response")
            for feature in features:
                row = feature["attributes"]
                identifier = row.get("JOBNET_ID")
                if not isinstance(identifier, int):
                    continue
                detail = endpoint + "?" + urlencode({"where": f"JOBNET_ID={identifier} AND ({where})",
                                                      "outFields": ",".join(FIELDS), "f": "pjson",
                                                      "returnGeometry": "false"})
                output.append({**row, "source": {**source, "url": detail, "label": "MDOT approved STIP",
                                                "passage": f"Construction JobNet {identifier} · "
                                                f"{row['RPT_RTE_NAME']} · {row['RPT_LOC_DESC']} · {row['RPT_WK_DESC']}"}})
            offset += len(features)
            if not data.get("exceededTransferLimit"):
                break
            if not features:
                raise ValueError("Incomplete MDOT construction program pagination")
        else:
            raise ValueError("MDOT construction program exceeded the scan limit")
    if not output:
        raise ValueError("No approved MDOT construction rows were available")
    return output


def matches(lettings, program):
    by_scope = {}
    for plan in program:
        road, location = plan["RPT_RTE_NAME"] or "", plan["RPT_LOC_DESC"] or ""
        if route(road) and len(words(location).split()) >= 3 and not re.search(
            r"\b(various|multiple|regionwide|countywide)\b", location, re.I
        ):
            by_scope.setdefault((route(road), words(location)), []).append(plan)
    by_job = {}
    for row in lettings:
        key = route(row["route"]), words(row["location"])
        # One reviewed report abbreviates the US-45 scope to its northern endpoint.
        if key == ("US45", "baltimore river") and row["region"] == "Superior":
            key = ("US45", "gogebic ontonagon county line north to baltimore river")
        bearing = direction(row["route"])
        options = [plan for plan in by_scope.get(key, [])
                   if (not bearing or direction(plan["RPT_RTE_NAME"]) in (None, bearing)) and
                   work_groups(row["work"]) & work_groups((plan["SHORT_DESC"] or "") + " " + (plan["RPT_WK_DESC"] or ""))]
        jobs = {option["JOBNET_ID"] for option in options}
        if len(jobs) == 1:
            job = jobs.pop()
            by_job.setdefault(str(job), []).append((row, options[0]))
    return {job: picks[0] for job, picks in by_job.items() if len({row["letting"] for row, _ in picks}) == 1}


def candidate_text(value):
    return bool(INFRASTRUCTURE.search(value) and ACTION.search(value) and not ALREADY.search(value))


def excerpt(value):
    clean = " ".join(value.split())
    parts = clean.split()
    if len(parts) <= 24:
        return clean
    subject = INFRASTRUCTURE.search(clean)
    start = max(0, len(clean[:subject.start()].split()) - 12) if subject else 0
    return ("… " if start else "") + " ".join(parts[start:start + 24]) + (" …" if start + 24 < len(parts) else "")


def recent_meetings(capture, today):
    import fitz

    lower = today - timedelta(days=35)
    query = {"$filter": f"EventDate ge datetime'{lower}' and EventDate le datetime'{today}'",
             "$orderby": "EventDate desc", "$top": 50}
    path, _ = get(capture, MEETINGS + "?" + urlencode(query))
    events = json.loads(path.read_bytes())
    eligible = [row for row in events if row.get("EventMinutesStatusName") == "Final"
                and row.get("EventMinutesFile") and row.get("EventMinutesLastPublishedUTC")
                and row["EventMinutesLastPublishedUTC"][:10] <= today.isoformat()]
    leads, gaps, read = [], [], 0
    for row in eligible[:8]:
        url = row["EventMinutesFile"].replace("http://", "https://", 1)
        try:
            path, source = get(capture, url, pdf=True)
            with fitz.open(path) as doc:
                read += 1
                for page in doc:
                    lines = [line.strip() for line in page.get_text().splitlines() if line.strip()]
                    for offset in range(len(lines)):
                        passage = " ".join(lines[offset:offset + 3])
                        if not candidate_text(passage) or not LOOK_AHEAD.search(passage):
                            continue
                        leads.append({"kind": "meeting", "title": excerpt(passage), "counties": ["Washtenaw"],
                                      "sources": [{**source, "label": "Ann Arbor " + row["EventBodyName"],
                                                   "day": row["EventMinutesLastPublishedUTC"][:10],
                                                   "page": page.number + 1, "passage": excerpt(passage)}]})
                        break
        except (SourceError, ValueError) as error:
            gaps.append(str(error))
    return leads[:12], read, gaps


def read_article(capture, label, kind, url, title, published):
    from bs4 import BeautifulSoup

    article, source = get(capture, url)
    soup = BeautifulSoup(article.read_bytes(), "html.parser")
    body = soup.find("article") or soup.find("main")
    if not body:
        return None
    passage = next((text for node in body.find_all("p")
                    if candidate_text(text := node.get_text(" ", strip=True)) and LOOK_AHEAD.search(text)), None)
    if passage:
        return {"kind": kind, "title": title, "counties": [],
                "sources": [{**source, "label": label, "day": published.isoformat(),
                             "passage": excerpt(passage)}]}
    return None


def recent_feed(capture, label, kind, url, today):
    from email.utils import parsedate_to_datetime

    path, _ = get(capture, url)
    feed = path.read_bytes()
    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)\b", feed, re.I):
        raise ValueError("Unexpected feed declaration")
    root = ElementTree.fromstring(feed)
    leads, gaps, read = [], [], 0
    for entry in root.findall(".//item")[:40]:
        title = " ".join((entry.findtext("title") or "").split())
        link = (entry.findtext("link") or "").strip()
        if not title or not link or read >= 8 or ALREADY.search(title):
            continue
        summary = entry.findtext("description") or ""
        if not (INFRASTRUCTURE.search(title) or
                LOOK_AHEAD.search(title) and INFRASTRUCTURE.search(summary)):
            continue
        try:
            published = parsedate_to_datetime(entry.findtext("pubDate", "")).date()
            if not 0 <= (today - published).days <= 35:
                continue
            read += 1
            lead = read_article(capture, label, kind, link, title, published)
            if lead:
                leads.append(lead)
        except (SourceError, ValueError, TypeError) as error:
            gaps.append(str(error))
    return leads, read, gaps


def recent_mdot(capture, today):
    from bs4 import BeautifulSoup

    path, _ = get(capture, MDOT_RELEASES)
    html = BeautifulSoup(path.read_bytes(), "html.parser")
    leads, gaps, read = [], [], 0
    seen = set()
    for link in html.find_all("a", href=True):
        url = urljoin(MDOT_RELEASES, link["href"])
        found = re.search(r"/pressreleases/(\d{4})/(\d\d)/(\d\d)/", urlsplit(url).path)
        title = link.get_text(" ", strip=True)
        if not found or url in seen or not candidate_text(title) or read >= 8:
            continue
        published = date.fromisoformat("-".join(found.groups()))
        if not 0 <= (today - published).days <= 35:
            continue
        seen.add(url)
        try:
            read += 1
            lead = read_article(capture, "MDOT release", "announcement", url, title, published)
            if lead:
                leads.append(lead)
        except (SourceError, ValueError) as error:
            gaps.append(str(error))
    return leads, read, gaps


def forecast_payload(row, plan, heights, old):
    letting = date.fromisoformat(row["letting"])
    bid_window = {label: (letting - timedelta(days=heights[key])).isoformat()
                  for label, key in (("earliest", "p90"), ("central", "median"), ("latest", "p10"))}
    job = str(plan["JOBNET_ID"])
    counties = [part.strip() for part in re.split("[,;]", plan["CNTY_DESC"] or "") if part.strip()]
    if old:
        counties = old["counties"]
    return {"job": job, "id": old["id"] if old else "mdot-" + job,
            "title": old["title"] if old else f"{row['route']} · {row['location']}",
            "counties": counties, "letting": row["letting"], "window": bid_window,
            "reason": f"MDOT lists a {row['letting']} letting for this scope. The approved STIP links "
                      f"the same route, location and work to construction JobNet {job}.",
            "estimate": old.get("estimate") if old else None,
            "sources": [row["source"], plan["source"]]}


def scope_key(schedule):
    return [route(schedule["route"]), direction(schedule["route"]),
            words(schedule["location"]), sorted(work_groups(schedule["work"]))]


def reconcile(baseline, previous, matching, seen_ads, cutoff, scopes):
    baseline_rows = {row["job"]: row for row in baseline["projects"]}
    latest = dict(previous)
    versions = []
    for job, (schedule, plan) in sorted(matching.items()):
        old = latest.get(job) or baseline_rows.get(job)
        if job in seen_ads or job in REVIEW_HOLDS or (old and old["letting"] == schedule["letting"]):
            continue
        identity = scope_key(schedule)
        if old and (old.get("scope_key") or scopes.get(job)) != identity:
            continue
        row = forecast_payload(schedule, plan, baseline["lag"], old)
        if not row["counties"] or row["window"]["earliest"] <= cutoff[:10]:
            continue
        row.update(issued_at=cutoff, scope_key=identity, prior_window=old["window"] if old else None)
        versions.append(row)
        latest[job] = row
    return latest, versions


def refresh_discovery(folder, baseline, ads, started, *, complete_notice_scan):
    from road_forecast.schedule_tracker import atomic_json, json_bytes

    today = started.date()
    old_path = folder / "discovery.json"
    previous = json.loads(old_path.read_bytes()) if old_path.exists() else {}
    latest = previous.get("latest", {})
    history = previous.get("history", [])
    prior_jobs = set(previous.get("advertised_jobs", []))
    observed = dict(previous.get("observed", {}))
    for ad in ads:
        if ad.get("ad_day") and ad["ad_day"] > today.isoformat():
            continue
        prior_jobs.update(ad["jobs"])
        if ad.get("ad_date_basis") != "advertised" or not ad.get("ad_day"):
            continue
        for job in ad["jobs"]:
            if job not in latest:
                continue
            if job not in observed or ad["ad_day"] < observed[job]["day"]:
                observed[job] = {"day": ad["ad_day"], "url": ad["evidence"]["final_url"], "page": ad["ad_page"]}
    gaps, counts = [], {}
    plans = Capture(folder / "discovery-sources", hosts=HOSTS)
    known = {}
    report = previous.get("report")
    holds = previous.get("holds", [])
    scopes = previous.get("scopes", {})
    try:
        new_report, schedule = read_schedule(plans, today)
        if report and new_report < report:
            raise ValueError("The publisher returned an older letting report")
        program = read_stip(plans, today)
        known = matches(schedule, program)
        report = new_report
        counts.update(schedule_rows=len(schedule), program_rows=len(program), matched_jobs=len(known))
        for original in baseline["projects"]:
            job = original["job"]
            if job in known and known[job][0]["letting"] == original["letting"]:
                scopes.setdefault(job, scope_key(known[job][0]))
        original_rows = {row["job"]: row for row in baseline["projects"]}
        tracked = {**original_rows, **latest}
        holds = []
        for job, old in tracked.items():
            identity = old.get("scope_key") or scopes.get(job)
            pick = known.get(job)
            if not identity and report > baseline["schedule_day"]:
                holds.append(job)
            elif identity and (not pick or scope_key(pick[0]) != identity):
                holds.append(job)
            elif pick and pick[0]["letting"] != old["letting"]:
                earliest = date.fromisoformat(pick[0]["letting"]) - timedelta(days=baseline["lag"]["p90"])
                if not complete_notice_scan or earliest <= today:
                    holds.append(job)
    except (OSError, SourceError, RuntimeError, ValueError, KeyError) as error:
        gaps.append({"source": "MDOT plans", "reason": str(error)})
    if not complete_notice_scan:
        gaps.append({"source": "MDOT bid archive", "reason": "Incomplete scan; no revised or new windows issued"})
    cutoff = datetime.now(started.tzinfo).isoformat()
    latest, versions = reconcile(baseline, latest, known if complete_notice_scan else {},
                                 prior_jobs, cutoff, scopes)
    archives = folder / "forecast-versions"
    archives.mkdir(exist_ok=True)
    for row in versions:
        identifier = sha256(json_bytes(row)).hexdigest()
        archive = archives / (identifier + ".json")
        if not archive.exists():
            atomic_json(archive, row)
        history.append({"version": identifier, **row})

    leads = []
    for label, reader in [
        ("Ann Arbor minutes", lambda: recent_meetings(Capture(folder / "discovery-sources", hosts=HOSTS), today)),
        ("MDOT releases", lambda: recent_mdot(Capture(folder / "discovery-sources", hosts=HOSTS), today)),
        *((label, lambda label=label, kind=kind, url=url: recent_feed(
            Capture(folder / "discovery-sources", hosts=HOSTS), label, kind, url, today))
          for label, (kind, url) in FEEDS.items()),
    ]:
        try:
            found, read, errors = reader()
            leads.extend(found)
            counts[label] = read
            gaps.extend({"source": label, "reason": error} for error in errors)
        except (OSError, SourceError, RuntimeError, ValueError, KeyError, TypeError, ElementTree.ParseError) as error:
            gaps.append({"source": label, "reason": str(error)})
    for row in history:
        ad = observed.get(row["job"])
        if ad:
            row["outcome"] = {"actual": ad, "state": "predates issue" if ad["day"] <= row["issued_at"][:10]
                              else "early" if ad["day"] < row["window"]["earliest"]
                              else "late" if ad["day"] > row["window"]["latest"] else "in window"}
        else:
            row["outcome"] = {"actual": None, "state": "unresolved"}
    active = [row for job, row in latest.items()
              if job not in prior_jobs and job not in holds and row["window"]["latest"] >= today.isoformat()]
    snapshot = {"schema": DISCOVERY_SCHEMA, "checked_at": started.isoformat(), "counts": counts, "gaps": gaps, "report": report,
                "latest": latest, "history": history, "leads": leads, "holds": holds,
                "review_holds": REVIEW_HOLDS, "scopes": scopes,
                "advertised_jobs": sorted(prior_jobs), "observed": observed,
                "projects": sorted(active, key=lambda row: (row["window"]["central"], row["job"]))}
    atomic_json(old_path, snapshot)
    print(f"Weekly discovery: {len(versions)} new or revised windows, {len(leads)} text leads, {len(gaps)} source gaps.")
