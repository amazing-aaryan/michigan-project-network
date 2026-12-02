"""Read official Michigan buyer schedules and their public notice sources."""

import calendar
from datetime import date, datetime, timedelta
from hashlib import sha256
import gzip
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.parse import urljoin
from uuid import uuid4

from road_forecast.sources import Capture, Index, SourceError

DTMB = "https://www.michigan.gov/dtmb/procurement/contractconnect/vendor-opportunity-dashboard"
SIGMA = "https://sigma.michigan.gov/webapp/PRDVSS1X1/Advantage4"
DTMB_EMBED_KEY = "598a462d-24a1-4d71-ba02-ca76d051a0e8"
DTMB_QUERY = "https://wabi-us-gov-iowa-api.analysis.usgovcloudapi.net/public/reports/querydata?synchronous=true"
GLWA = "https://www.glwater.org/vendors/"
EUNA = "https://glwater.bonfirehub.com"
TAYLOR = "https://www.taylorschools.net/bond"
MUSKEGON = "https://engage.zencity.io/muskegon-mi/en-US/projects/new-park/updates/medc-grant-extended-for-waterfront-park"
MUSKEGON_PRIOR_AD = "https://muskegon-mi.gov/bid-public-access-path-and-amenities/"
SOCRRA = "https://socrra-recycling-srpr.squarespace.com/board-information"
SOCRRA_OCTOBER = "https://socrra-recycling-srpr.squarespace.com/s/2610-RA-October-Agenda-Index.pdf"
DTMB_COLUMNS = [
    "tblProject.ProjectName", "tblProject.BidStat", "tblProject.BuyerInformation",
    "tblProject.ID", "tblProject.DisplayEstPostDate_Month", "Sum(tblProject.DisplayEstPostDate_Year)",
]
SECTORS = [
    ("Aviation", r"aircraft|airport|aeronautic|aviation"),
    ("Public transit", r"transit|bus fleet|passenger rail|commuter rail"),
    ("Broadband and telecom", r"broadband|telecom|michnet|data communications|wireless voice|wide area network"),
    ("Drinking water", r"drinking water|water treatment|water main|liquid chlorine"),
    ("Wastewater and stormwater", r"wastewater|stormwater|\bsewer\b|biosolids"),
    ("Parks and recreation", r"\bpark(s)?\b|playground|recreational safety|recreation"),
    ("Solid waste and recycling", r"recycl|solid waste|landfill|refuse"),
    ("Public safety and justice", r"correctional|offender|\bmdoc\b|fire suppression|\bng911\b|criminal justice|emergency staffing|law enforcement|\bmcoles\b"),
    ("Health and human services", r"\bhealth\b|medical|medicaid|hospital|dental|\bmdhhs\b|clinical|child welfare|\bwic\b"),
    ("Education", r"\bschool\b|\bschools\b|\bstudent\b|\blibrary\b|\beducation\b|\bmileap\b|university|learning management"),
    ("Energy and utilities", r"\benergy\b|\butilities\b|power plant|natural gas|switchgear"),
    ("Public facilities and property", r"construction|roofing|abatement|housing|building|\bhvac\b|janitorial"),
    ("IT and software", r"software|application|platform|data management|licens|\bsystem\b|cyber|web|\bai\b|hosting|digital"),
    ("Environment and conservation", r"conservation|forestry|pesticid|natural heritage|groundwater"),
]


def clean(value):
    return " ".join((value or "").split())


def normalize(value):
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def month_shift(day, offset):
    year, month = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, month + 1, 1)


def range_of_months(first, center, last):
    return {"earliest": first.isoformat(), "central": center.isoformat(),
            "latest": (month_shift(last, 1) - timedelta(days=1)).isoformat()}


def sector(title, default="Goods and professional services"):
    return next((name for name, pattern in SECTORS if re.search(pattern, title, re.I)), default)


def record(identity, reference, title, industry, buyer, counties, window, reason, sources, *,
           estimate=None, stage="Buyer schedule", cycle=None):
    return dict(id=identity, reference=reference, title=title, sector=industry, buyer=buyer, counties=counties,
                window=window, reason=reason, sources=sources, estimate=estimate, stage=stage, cycle=cycle)


def source(receipt, label, passage, *, url=None, day=None, page=None):
    return dict(label=label, url=url or receipt["final_url"], day=day, page=page, passage=passage,
                sha256=receipt["sha256"], observed_at=receipt["observed_at"])


def json_response(path):
    with path.open("rb") as handle:
        signature = handle.read(2)
        handle.seek(0)
        if signature == b"\x1f\x8b":
            with gzip.GzipFile(fileobj=handle) as zipped:
                data = zipped.read(8_000_001)
        else:
            data = handle.read(8_000_001)
    if len(data) > 8_000_000:
        raise SourceError("Public table response exceeded capture limit")
    return json.loads(data)


def powerbi_data(payload):
    data = payload["results"][0]["result"]["data"]
    table, = data["dsr"]["DS"]
    primary, = table["PH"]
    return [col["Name"] for col in data["descriptor"]["Select"]], table, primary["DM0"]


def decode_dtmb(payload):
    columns, table, rows = powerbi_data(payload)
    if columns != DTMB_COLUMNS or not rows or len(rows) >= 500:
        raise SourceError("Vendor dashboard table changed or was incomplete")
    schema = rows[0]["S"]
    if [col["N"] for col in schema] != [f"G{i}" for i in range(len(columns))]:
        raise SourceError("Unexpected vendor dashboard row schema")
    previous = [None] * len(columns)
    for row in rows:
        if "S" in row and row["S"] != schema:
            raise SourceError("Inconsistent vendor dashboard row schema")
        values = iter(row.get("C", []))
        cells = []
        for i, spec in enumerate(schema):
            bit = 1 << i
            cell = (previous[i] if row.get("R", 0) & bit
                    else None if row.get("Ø", 0) & bit else next(values))
            if "DN" in spec and type(cell) is int:
                # Repeated cells in this schema refer to the previous raw value.
                decoded = table["ValueDicts"][spec["DN"]][cell]
            else:
                decoded = cell
            previous[i] = cell
            cells.append(decoded)
        if next(values, ...) is not ...:
            raise SourceError("Unexpected vendor dashboard row values")
        title, stage, _, identity, month, year = cells
        yield clean(title), stage, identity, month, year


def dtmb_projects(payload, receipt, report_day, today, previous=()):
    records = []
    future = month_shift(today, 1)
    horizon = today + timedelta(days=365)
    existing = {row["id"] for row in previous}
    for title, stage, identity, month, year in decode_dtmb(payload):
        if not title or type(identity) is not int or stage not in {"New Bid", "Re-Bid"}:
            continue
        if title.lower().endswith("_copy") or type(year) is not int or month not in list(calendar.month_name)[1:]:
            continue
        posting = date(year, list(calendar.month_name).index(month), 1)
        if posting > horizon or posting < month_shift(today, -1):
            continue
        # DTMB says opportunities may post in the preceding or following month.
        window = range_of_months(month_shift(posting, -1), posting.replace(day=15), month_shift(posting, 1))
        if posting < future and f"dtmb-{identity}" not in existing:
            window = None
        evidence = source(receipt, "DTMB Vendor Opportunity Dashboard",
                          f"{identity} · {title} · {month} {year} · {stage}", url=DTMB, day=report_day.isoformat())
        records.append(record(
            f"dtmb-{identity}", str(identity), title, sector(title), "State of Michigan (DTMB)", [], window,
            f"DTMB estimates a {month} {year} posting. It says projects can post in either adjacent month.",
            [evidence], stage=stage,
        ))
    return records


def read_dtmb(folder, today, previous=()):
    capture = Capture(folder, hosts={"wabi-us-gov-iowa-api.analysis.usgovcloudapi.net"})
    templates = json.loads(Path(__file__).with_name("dtmb-public-report.json").read_text(encoding="utf-8"))

    def read(visual):
        # Use the published report's exact visual query and filters.
        path, receipt = capture.get(DTMB_QUERY, data=json.dumps(templates[visual]).encode(), headers={
            "Content-Type": "application/json", "X-PowerBI-ResourceKey": DTMB_EMBED_KEY,
            "ActivityId": str(uuid4()), "RequestId": str(uuid4()),
        })
        return json_response(path), receipt

    refresh, _ = read("refresh")
    columns, _, rows = powerbi_data(refresh)
    if columns != ["Min(LastRefreshDate.Last Refreshed)"] or len(rows) != 1:
        raise SourceError("Vendor dashboard last-refresh field changed")
    report_day = datetime.strptime(rows[0]["M0"], "%m/%d/%Y %I:%M:%S %p").date()
    if not today - timedelta(days=14) <= report_day <= today:
        raise SourceError("Vendor dashboard last-refresh date is stale or after the issue date")
    payload, receipt = read("projects")
    return report_day.isoformat(), dtmb_projects(payload, receipt, report_day, today, previous), {}


def glwa_document(capture, today):
    landing, _ = capture.get(GLWA)
    options = []
    for url, label in Index(landing.read_text(encoding="utf-8")).links:
        match = re.search(r"The Procurement Pipeline\s*[–—-]\s*([A-Za-z]+ \d{4})", label, re.I)
        if match:
            stamp = datetime.strptime(match[1].title(), "%B %Y").date()
            if stamp <= today:
                options.append((stamp, urljoin(GLWA, url)))
    if not options:
        raise SourceError("GLWA did not list a dated procurement pipeline")
    stamp, url = max(options)
    if month_shift(stamp, 2) <= today:
        raise SourceError("GLWA procurement pipeline edition is stale")
    path, receipt = capture.get(url, pdf=True)
    return stamp, path, receipt


def glwa_counties(title):
    if "Lake Huron Water Treatment Plant" in title:
        return ["St. Clair"]
    if re.search(r"\bWRRF\b|Conner Creek Sanitary Pump Station|Northeast Water Treatment Plant", title):
        return ["Wayne"]
    return []


def glwa_projects(table, receipt, month, page):
    group, window = "", None
    for cells in table:
        if len(cells) != 4:
            continue
        category, reference, title, amount = map(clean, cells)
        if not reference and not title:
            group = category
            if "next three months" in category.lower():
                # Include the issue month and the following three calendar months.
                window = range_of_months(month, month_shift(month, 1), month_shift(month, 3))
            elif "next four to nine months" in category.lower():
                window = range_of_months(month_shift(month, 3), month_shift(month, 6), month_shift(month, 9))
            else:
                window = None
            continue
        if not title or not reference or not group or "request for information" in title.lower():
            continue
        if group.lower().startswith("water system"):
            industry = "Drinking water"
        elif group.lower().startswith("wastewater"):
            industry = "Wastewater and stormwater"
        else:
            industry = sector(f"{category} {title}", "Water utility operations")
        price = int(amount.replace("$", "").replace(",", "")) if re.fullmatch(r"\$[\d,]+", amount) else None
        cycle = f":fy{month.year + int(month.month >= 7)}" if reference == "O&M" else ""
        key = sha256(f"{reference}:{normalize(title)}{cycle}".encode()).hexdigest()[:16]
        evidence = source(receipt, f"GLWA Procurement Pipeline · {month:%B %Y}",
                          f"{group} · {reference} · {title}", page=page)
        yield record(
            f"glwa-{key}", reference, title, industry, "Great Lakes Water Authority", glwa_counties(title), window,
            f"GLWA lists this scope under {group} in its {month:%B %Y} procurement pipeline.",
            [evidence], estimate=price, stage=category, cycle=cycle or None,
        )


def glwa_table(path, receipt, month):
    import fitz

    with fitz.open(path) as document:
        for page in document:
            if "Upcoming Solicitations" not in page.get_text():
                continue
            for table in page.find_tables().tables:
                cells = table.extract()
                if any(len(row) == 4 and clean(row[1]).startswith("CIP") for row in cells[:3]):
                    content = list(glwa_projects(cells, receipt, month, page.number + 1))
                    if len(content) >= 4 and any(row["window"] for row in content):
                        return content
    raise SourceError("GLWA solicitation schedule table could not be verified")


def glwa_notice_matches(capture, records, today):
    known = {}
    for name in ("Open", "Past"):
        path, receipt = capture.get(f"{EUNA}/PublicPortal/get{name}PublicOpportunitiesSectionData")
        result = json_response(path)
        if result["success"] != 1 or not isinstance(result["payload"]["projects"], (dict, list)):
            raise SourceError("GLWA public notice listing could not be verified")
        projects = result["payload"]["projects"]
        projects = list(projects.values()) if isinstance(projects, dict) else projects
        for item in projects:
            title = normalize(item["ProjectName"])
            known.setdefault(title, []).append((item, receipt))
    observations = {}
    for row in records:
        titles = {normalize(row["title"])}
        if row["title"] == "Liquid Chlorine":
            titles.add("delivery of liquid chlorine")
        options = [match for title in titles for match in known.get(title, [])]
        if row["reference"] == "111012" and row["stage"] == "Construction":
            # GLWA's resolution 2021-274 identifies 2004549 as design assistance.
            options = [match for match in options if not re.search(r"\b2004549\b", match[0]["ReferenceID"])]
        # Recurring supply purchases require a notice from the current program cycle.
        if row["reference"] == "O&M":
            options = [match for match in options
                       if (close := match[0].get("DateClose")) and close[:10] >=
                       (today - timedelta(days=60)).isoformat()
                       and row.get("cycle") == f":fy{int(close[:4]) + int(close[5:7] >= '07')}"]
        if len(options) == 1:
            item, receipt = options[0]
            observations[row["id"]] = {
                "by_day": today.isoformat(), "ad_day": None, "reference": item["ReferenceID"],
                "url": f"{EUNA}/opportunities/{int(item['ProjectID'])}", "sha256": receipt["sha256"],
                "title": item["ProjectName"],
            }
    return observations


def read_glwa(folder, today, previous=()):
    capture = Capture(folder, hosts={"www.glwater.org", "glwater.bonfirehub.com"})
    month, path, receipt = glwa_document(capture, today)
    rows = glwa_table(path, receipt, month)
    by_id = {row["id"]: row for row in [*previous, *rows]}
    observations = glwa_notice_matches(capture, by_id.values(), today)
    return month.isoformat(), rows, observations


def read_taylor(folder, today, previous=()):
    import fitz
    from bs4 import BeautifulSoup

    capture = Capture(folder, hosts={"www.taylorschools.net", "taylorschools.net", "drive.google.com",
                                     "drive.usercontent.google.com"})
    path, _ = capture.get(TAYLOR)
    page = BeautifulSoup(path.read_bytes(), "html.parser")
    documents = set()
    for anchor in page.find_all("a", href=True):
        if "Taylor High School Renovation Proposal" in clean(anchor.get_text(" ")):
            match = re.match(r"https://drive\.google\.com/file/d/([A-Za-z0-9_-]+)/view", anchor["href"])
            if match:
                documents.add(match[1])
    if len(documents) != 1:
        raise SourceError("Taylor's high school project presentation is missing or ambiguous")
    file_id, = documents
    public_url = f"https://drive.google.com/file/d/{file_id}/view"
    document, receipt = capture.get(f"https://drive.google.com/uc?export=download&id={file_id}", pdf=True)
    with fitz.open(document) as slides:
        cover = slides[0].get_text()
        published = re.search(r"\b\d{1,2}/\d{1,2}/20\d{2}\b", cover)
        if "Taylor School District" not in cover or "RENOVATION" not in cover or not published:
            raise SourceError("Taylor presentation cover could not be verified")
        meeting_day = datetime.strptime(published[0], "%m/%d/%Y").date()
        if meeting_day > today:
            raise SourceError("Taylor presentation is dated after the check")
        for slide in slides:
            months = re.search(r"Bid through award ([A-Z][a-z]+) to ([A-Z][a-z]+) (20\d{2})", clean(slide.get_text()))
            if months:
                first = datetime.strptime(f"{months[1]} {months[3]}", "%B %Y").date()
                last = datetime.strptime(f"{months[2]} {months[3]}", "%B %Y").date()
                if first > last or month_shift(first, 6) <= last:
                    raise SourceError("Taylor's bid-through-award period is ambiguous")
                timing = source(receipt, "Taylor School District board presentation", months[0], url=public_url,
                                day=meeting_day.isoformat(), page=slide.number + 1)
                break
        else:
            raise SourceError("Taylor presentation does not show a recognizable bid-through-award period")
    return meeting_day.isoformat(), [record(
        "taylor-hs-renovation", "2021 bond", "Taylor High School renovation", "Education",
        "Taylor School District", ["Wayne"],
        range_of_months(first, first.replace(day=15), last),
        f"The board presentation places bidding through award between {first:%B %Y} and {last:%B %Y}. "
        "The buyer gives a combined phase, so the forecast uses that broad window.",
        [timing],
        stage="Board project schedule",
    )], {}


def read_muskegon(folder, today, previous=()):
    from bs4 import BeautifulSoup

    capture = Capture(folder, hosts={"engage.zencity.io", "muskegon-mi.gov"})
    path, receipt = capture.get(MUSKEGON)
    text = clean(BeautifulSoup(path.read_bytes(), "html.parser").get_text(" "))
    timing = re.search(r"put the project out to bid in ([A-Z][a-z]+ 20\d\d)", text)
    if not timing or "returned the unopened bids" not in text or "Third St Park Project Update" not in text:
        raise SourceError("The city did not confirm a replacement bid month for Third Street Park")
    month = datetime.strptime(timing[1], "%B %Y").date()
    original, prior = capture.get(MUSKEGON_PRIOR_AD)
    if "Third Street Wharf Grant Construction" not in clean(BeautifulSoup(original.read_bytes(), "html.parser").get_text(" ")):
        raise SourceError("The city's original October advertisement could not be verified")
    return "2026-11", [record(
        "muskegon-third-street-wharf-rebid", "Third Street Wharf", "Third Street Wharf waterfront park rebid",
        "Parks and recreation", "City of Muskegon", ["Muskegon"],
        range_of_months(month, month.replace(day=15), month),
        f"The city canceled its earlier round after a grant extension and now names {timing[1]} for bidding.",
        [source(receipt, "City of Muskegon project update", timing[0]),
         source(prior, "Original advertisement, prior round", "Third Street Wharf Grant Construction", day="2026-10-08")],
        stage="Re-bid",
    )], {}


def read_socrra(folder, today, previous=()):
    import fitz

    capture = Capture(folder, hosts={"socrra-recycling-srpr.squarespace.com", "static1.squarespace.com"})
    path, receipt = capture.get(SOCRRA_OCTOBER, pdf=True)
    statement = "upcoming waste collection Request for Proposal (RFP)"
    meeting_day = date(2026, 10, 14)
    with fitz.open(path) as document:
        for page in document:
            content = clean(page.get_text())
            if "Royal Oak Waste RFP" in content and statement in content:
                evidence = source(receipt, "SOCRRA October board packet", statement,
                                  day=meeting_day.isoformat(), page=page.number + 1)
                break
        else:
            raise SourceError("Royal Oak waste collection passage could not be verified")
    rows = [] if not meeting_day <= today < month_shift(meeting_day, 4) else [record(
        "socrra-royal-oak-waste-collection", "Royal Oak waste RFP", "Royal Oak waste collection procurement",
        "Solid waste and recycling", "SOCRRA and City of Royal Oak", ["Oakland"], None,
        "The October board packet describes an upcoming RFP and a possible split between residential and commercial collection. "
        "It does not specify a publication date.",
        [evidence], stage="Board planning record",
    )]
    return meeting_day.isoformat(), rows, {}
