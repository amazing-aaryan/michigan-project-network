"""Read dated MDOT archive captures without mutating the earlier replay."""

from collections import Counter
from datetime import date
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re


_base = Path(__file__).resolve().parent.parent / "michigan-2015-backtest" / "road_replay.py"
_spec = spec_from_file_location("_frozen_road_replay", _base)
_frozen = module_from_spec(_spec)
_spec.loader.exec_module(_frozen)

CONTRACT = r"\d{4,6}-[Mm]?\d{5,7}(?:-\d+)?"
AD_ID = re.compile(rf"^[ \t]*(?:\d{{4}}[ \t]+)?(\d{{3}})[ \t]+({CONTRACT})\b", re.M)
RESULT_ID = re.compile(rf"^[ \t]*Project\s*:?[ \t]+[^\n]*?\b({CONTRACT})\b", re.M | re.I)
JOB = re.compile(r"\b([Mm]?\d{5,7})[A-Z](?!\w)|\b([Mm]\d{5,7})\b")
DATE_TEXT = r"(\d{1,2}/\d{1,2}/(?:\d{4}|\d{2}))\b"
AD_DATE = [
    (re.compile(r"\bDate Advertised:\s*" + DATE_TEXT, re.I), "advertised"),
    (re.compile(r"\bNotice of Advertisement[ \t]+" + DATE_TEXT, re.I), "notice_header"),
    (re.compile(r"^[ \t]*Dated:\s*" + DATE_TEXT, re.I | re.M), "notice_dated"),
]
CHECKED_DATE = re.compile(r"\b(?:Update date|Updated):\s*" + DATE_TEXT, re.I)
REVISION = re.compile(r"^[ \t]*(?:\d{4}[ \t]+)?(\d{3})[ \t]+[^\n]*?" + DATE_TEXT + r"[ \t]*$", re.M)
ADVERTISEMENT_STOP = re.compile(
    r"\b(?:Required (?:DBE|SBP)|Net classification|Estimated pages for plans|"
    r"See proposal|Completion date|Railroad Protective Liability|Date Advertised:|Dated:)", re.I
)
LOW_BID = re.compile(r"\bLow Bid:\s*\$[ \t]*([\d,]+\.\d{2})\b", re.I)
MONEY = re.compile(r"\$[ \t]*([\d,]+\.\d{2})\b")
LEGACY_CHECKED_HEADER = re.compile(r"^[ \t]*LETTING OF[^\n]*ENG\.\s*EST\.[ \t]+LOW BID\b", re.M | re.I)
LEGACY_PRICE_LINE = re.compile(r"^[ \t]*(?:PROPOSAL|PROJECT)\b[^\n]*", re.M | re.I)
OLD_ROUTE = re.compile(r"\b(?:old|former|historic)\s+(?:US|I|M)[ -]?\d", re.I)


def parse_date(raw: str) -> str | None:
    month, day, year = map(int, raw.split("/"))
    try:
        return date(year + 2000 if year < 100 else year, month, day).isoformat()
    except ValueError:
        return None


def advertisement_date(block: str, page: str) -> tuple[str | None, str | None]:
    for marker, basis in AD_DATE:
        match = marker.search(block) if basis == "advertised" else marker.search(page)
        if match and (parsed := parse_date(match[1])):
            return parsed, basis
    return None, None


def advertisement_scope(block: str) -> tuple[str, str]:
    """Return body and header separately so scope numbers cannot become job IDs."""
    named = _frozen.AD_BODY.search(block)
    if named:
        body = re.split(r"\b(?:Date Advertised|Dated):", named[1], maxsplit=1, flags=re.I)[0]
        return _frozen.compact(body), block[:named.start()]
    # Older page formats put a prose paragraph after the bare project rows.
    parts = re.split(r"\n[ \t]*\n", block, maxsplit=1)
    if len(parts) != 2:
        return "", block
    header, body = parts
    lead = ADVERTISEMENT_STOP.split(body, maxsplit=1)[0]
    lead = re.split(r"(?im)^[ \t]*[\d.]+\s*%\s*(?:DBE|SBP)\b", lead, maxsplit=1)[0]
    scope = _frozen.compact(lead.split("\n\n", 1)[0])
    if not re.search(r"\b[A-Za-z]{3,}\s+[a-z]{2,}\b", scope):
        return "", header
    return scope, header


def geography(scope: str) -> tuple[str, str, str, str]:
    counties, place, _, corridor, connections = _frozen.corridor_fields(scope)
    primary = _frozen.MAIN.search(scope)
    if primary and OLD_ROUTE.search(primary[1]):
        corridor, connections = "", ""
    county = counties[0] if len(counties) == 1 else ""
    return corridor, county, place, connections


def ad_rows(txt: str, letting_day: str) -> list[dict]:
    pages = txt.split("\f")
    revision_dates: dict[str, str] = {}
    # A cover sheet can make the archived prose newer than the original ad.
    cover = pages[0].split("Letting of:", 1)[0] if AD_ID.search(pages[0]) else pages[0]
    if re.search(r"corrected|revised|date effective", cover, re.I):
        for call, raw_date in REVISION.findall(cover):
            if parsed := parse_date(raw_date):
                revision_dates[call] = max(revision_dates.get(call, ""), parsed)
    rows: dict[str, dict] = {}
    for page_no, page in enumerate(pages, 1):
        identifiers = list(AD_ID.finditer(page))
        for i, match in enumerate(identifiers):
            call, contract = match[1], match[2].upper()
            block = page[match.start(): identifiers[i + 1].start() if i + 1 < len(identifiers) else len(page)]
            scope, header = advertisement_scope(block)
            ad_day, basis = advertisement_date(block, page)
            if ad_day and ad_day > letting_day:
                ad_day, basis = None, None
            corridor, county, place, connections = geography(scope)
            jobs = {contract.split("-")[1], *((left or right).upper() for left, right in JOB.findall(header))}
            row = {
                "contract": contract, "jobs": sorted(jobs), "day": letting_day,
                "ad_day": ad_day, "ad_date_basis": basis, "ad_revision_day": revision_dates.get(call),
                "corridor": corridor, "county": county, "place": place, "scope": scope,
                "connections": connections, "class": _frozen.work_kind(scope), "ad_page": page_no,
            }
            if contract in rows:
                # The last archive entry gives the retained scope. Keep all known
                # linked jobs and the earliest evidenced advertisement date.
                old = rows[contract]
                row["jobs"] = sorted(set(old["jobs"]) | set(row["jobs"]))
                if old["ad_day"] and (not ad_day or old["ad_day"] < ad_day):
                    row["ad_day"] = old["ad_day"]
                    row["ad_date_basis"] = old["ad_date_basis"]
                row["ad_revision_day"] = max(
                    old["ad_revision_day"] or "", row["ad_revision_day"] or ""
                ) or None
                if old["scope"] != row["scope"]:
                    row["ad_revision_day"] = max(row["ad_revision_day"] or "", ad_day or "") or None
                    if not row["ad_revision_day"]:
                        # Without a publication date for the retained body, this ID is
                        # useful for exposure exclusion but unsafe for scope matching.
                        row.update(corridor="", connections="", unresolved_scope_revision=True)
            rows[contract] = row
    return list(rows.values())


def checked_rows(txt: str, letting_day: str) -> list[dict]:
    dates = [d for raw in CHECKED_DATE.findall(txt) if (d := parse_date(raw)) and d >= letting_day]
    published_by = max(dates, default=None)
    rows = []
    source_line = 1
    for page_no, page in enumerate(txt.split("\f"), 1):
        starts = [match.start() for match in LEGACY_CHECKED_HEADER.finditer(page)]
        bounds = list(zip(starts, starts[1:] + [len(page)])) if starts else [(0, len(page))]
        for start, end in bounds:
            block = page[start:end]
            records = list(RESULT_ID.finditer(block))
            if len(records) != 1:
                continue
            match = records[0]
            header = re.split(r"\b(?:Description|Design[- ]Build Project)\s*:", block, maxsplit=1, flags=re.I)[0]
            price_strings = LOW_BID.findall(header)
            if starts and not price_strings:
                amounts = [amount for line in LEGACY_PRICE_LINE.findall(header) for amount in MONEY.findall(line)]
                if len(amounts) == 2:
                    price_strings = amounts[-1:]
            bid = float(price_strings[0].replace(",", "")) if len(price_strings) == 1 else None
            rows.append({
                "contract": match[1].upper(), "checked_public_day": published_by, "checked_page": page_no,
                "checked_line": source_line + page.count("\n", 0, start + match.start()),
                "bid": bid if bid and bid > 0 else None,
            })
        source_line += page.count("\n")
    return rows


def read_report(cache: Path, day: str, kind: str) -> tuple[str | None, dict]:
    stem = f"{day}-{kind}.pdf"
    source = cache / stem
    transcript = cache / f"{stem}.txt"
    url = f"{_frozen.ARCHIVE}getFileByName.htm?fileName={day}/{kind}.pdf"
    receipt = {"day": day, "kind": kind, "url": url, "status": "missing_or_invalid"}
    payload = source.read_bytes() if source.is_file() else b""
    if payload.startswith(b"%PDF-") and transcript.is_file():
        derived = transcript.read_bytes()
        receipt["format"] = "pdf"
    elif kind == "resultac" and (plain := cache / f"{day}-resultac.txt").is_file():
        payload = plain.read_bytes()
        if not re.search(rb"LETTING OF", payload, re.I):
            return None, receipt
        derived = payload
        receipt.update(format="txt", url=f"{_frozen.ARCHIVE}getFileByName.htm?fileName={day}/resultac.txt")
    else:
        return None, receipt
    receipt.update(
        status="parsed", sha256=sha256(payload).hexdigest(),
        transcript_sha256=sha256(derived).hexdigest(),
    )
    text = derived.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return text, receipt


def load(cache: Path, years: list[int]) -> dict:
    """Return ad records and report receipts for only the requested letting years."""
    index = (cache / "mdot-index.capture").read_text(encoding="utf-8")
    calendar = set(re.findall(r'title="(\d{4}-\d\d-\d\d)"', index))
    days = sorted(day for day in calendar if int(day[:4]) in years)
    sources = []
    records = []
    for day in days:
        ad_txt, ad_receipt = read_report(cache, day, "ads")
        checked_txt, checked_receipt = read_report(cache, day, "resultac")
        sources.extend((ad_receipt, checked_receipt))
        ads = ad_rows(ad_txt, day) if ad_txt is not None else []
        checked = checked_rows(checked_txt, day) if checked_txt is not None else []
        unique = Counter(row["contract"] for row in checked)
        checked_by_id = {row["contract"]: row for row in checked if unique[row["contract"]] == 1}
        for receipt, rows in ((ad_receipt, ads), (checked_receipt, checked)):
            receipt["rows"] = len(rows)
            if receipt["status"] == "parsed" and not rows:
                receipt["status"] = "no_parseable_rows"
        checked_receipt["priced_rows"] = sum(row["bid"] is not None for row in checked)
        checked_receipt["ambiguous_ids"] = sorted(key for key, count in unique.items() if count > 1)
        for ad in ads:
            result = checked_by_id.get(ad["contract"])
            records.append({
                **ad, "ad_url": ad_receipt["url"],
                "checked_public_day": result["checked_public_day"] if result else None,
                "checked_url": checked_receipt["url"] if result else None,
                "checked_page": result["checked_page"] if result and checked_receipt["format"] == "pdf" else None,
                "checked_line": result["checked_line"] if result and checked_receipt["format"] == "txt" else None,
                "bid": result["bid"] if result else None,
            })
    return {"records": records, "sources": sources}
