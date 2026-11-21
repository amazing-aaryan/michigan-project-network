"""Capture dated Ann Arbor public meeting records with PDF receipts."""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import urlopen

import fitz
from bs4 import BeautifulSoup

API = "https://webapi.legistar.com/v1/a2gov/Events"
BODIES = ("City Council", "Transportation Commission")


def get(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=22) as response:
                raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                raise ValueError("Response exceeded 8 MB")
            return raw
        except OSError:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def write_json(path, payload):
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    scratch.replace(path)


def save_capture(path, raw):
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


def fetch_year(cache, year, kind):
    condition = (f"EventDate ge datetime'{year}-01-01' and "
                 f"EventDate lt datetime'{year + 1}-01-01' and EventBodyName eq '{kind}'")
    url = API + "?" + urlencode({"$filter": condition, "$top": 250, "$orderby": "EventDate asc"})
    filename = cache / f"events-{year}-{kind.lower().replace(' ', '-')}.json"
    if not filename.exists():
        save_capture(filename, get(url))
    raw = filename.read_bytes()
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) >= 250:
        raise ValueError(f"Truncated or invalid event index for {year}, {kind}")
    for event in rows:
        if event["EventBodyName"] != kind or event["EventDate"][:4] != str(year):
            raise ValueError(f"Event escaped requested cohort: {event['EventId']}")
    return rows, {"url": url, "file": filename.name, "sha256": sha256(raw).hexdigest(), "events": len(rows)}


def capture(cache, event, earlier_pdfs):
    identity = event["EventId"]
    record = {
        "id": identity, "body": event["EventBodyName"], "meeting": event["EventDate"][:10],
        "published_utc": event["EventMinutesLastPublishedUTC"], "url": event["EventMinutesFile"],
        "status": event["EventMinutesStatusName"], "calendar_url": event["EventInSiteURL"],
    }
    if record["status"] != "Final" or not record["published_utc"] or not record["url"]:
        return {**record, "error": "No dated final minutes"}
    path = cache / f"minutes-{identity}.pdf"
    try:
        previous = earlier_pdfs.get(identity)
        url = (previous["url"] if previous else record["url"]).replace("http://", "https://", 1)
        if urlsplit(url).hostname not in {"a2gov.legistar1.com", "a2gov.legistar.com"}:
            calendar = record["calendar_url"]
            if urlsplit(calendar).hostname != "a2gov.legistar.com":
                raise ValueError("Unexpected public meeting page")
            page = BeautifulSoup(get(calendar), "html.parser")
            link = page.find("a", id="ctl00_ContentPlaceHolder1_hypMinutes", href=True)
            if not link or link.get_text(strip=True) != "Minutes":
                raise ValueError("Meeting page has no public minutes link")
            url = urljoin(calendar, link["href"])
            if urlsplit(url).hostname != "a2gov.legistar.com":
                raise ValueError("Unexpected public minutes link")
        if path.exists():
            raw = path.read_bytes()
        elif previous:
            raw = Path(previous["path"]).read_bytes()
            if sha256(raw).hexdigest() != previous["sha256"]:
                raise ValueError("Prior capture digest mismatch")
        else:
            raw = get(url)
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Not a PDF")
        with fitz.open(stream=raw, filetype="pdf") as doc:
            pages = [page.get_text(sort=True) for page in doc]
        header = " ".join(pages[0].split())
        day = datetime.fromisoformat(record["meeting"])
        if record["body"] not in header or f"{day:%B} {day.day}, {day.year}" not in header:
            raise ValueError("Meeting identity unavailable in PDF header")
        save_capture(path, raw)
        write_json(cache / f"minutes-{identity}-pages.json", pages)
        return {**record, "url": url, "file": path.name, "sha256": sha256(raw).hexdigest(), "pages": len(pages)}
    except (OSError, ValueError, RuntimeError) as error:
        return {**record, "error": str(error)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--first", type=int, default=2016)
    parser.add_argument("--last", type=int, default=2025)
    parser.add_argument("--prior-index", type=Path, action="append", default=[])
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    earlier_pdfs = {}
    for index in args.prior_index:
        for row in json.loads(index.read_bytes()):
            source = row.get("pdf_source", {})
            if row.get("pdf_pages") and source.get("complete") and Path(source["path"]).is_file():
                earlier_pdfs[row["event_id"]] = source
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = [pool.submit(fetch_year, args.cache, year, kind)
                for year in range(args.first, args.last + 1) for kind in BODIES]
        events, indexes = [], []
        for job in jobs:
            rows, receipt = job.result()
            events.extend(rows)
            indexes.append(receipt)
        print(f"Located {len(events)} meetings", flush=True)
        results = []
        for result in pool.map(lambda event: capture(args.cache, event, earlier_pdfs), events):
            results.append(result)
            if len(results) % 25 == 0:
                print(f"Checked {len(results)}/{len(events)} meetings", flush=True)
    write_json(args.cache / "index.json", {"collected_utc": datetime.now(timezone.utc).isoformat(),
                                         "event_indexes": indexes, "minutes": results})
    print(f"Captured {sum('file' in row for row in results)}/{len(results)} source PDFs", flush=True)


if __name__ == "__main__":
    main()
