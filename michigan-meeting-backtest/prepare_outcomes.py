"""Parse independent MDOT advertisement outcome records and archive coverage."""

import argparse
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode

import requests
from collect_minutes import write_json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "michigan-rolling-backtest"))
sys.path.insert(0, str(ROOT))
from archive import ad_rows, load
from road_forecast.sources import pdf_text

CITY = re.compile(r"\b(?:in|within) (?:the )?cit(?:y|ies) of Ann Arbor\b", re.IGNORECASE)
ENDPOINT = "https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName="


def later_report(folder, letting):
    url = ENDPOINT.split("?")[0] + "?" + urlencode({"fileName": letting + "/ads.pdf"})
    path = folder / f"{letting}-ads.pdf"
    try:
        if not path.exists():
            response = requests.get(url, timeout=22)
            response.raise_for_status()
            raw = response.content
            if not raw.startswith(b"%PDF-") or len(raw) > 12_000_000:
                raise ValueError("Missing notice PDF")
            path.write_bytes(raw)
        extracted = ad_rows(pdf_text(path, "-layout"), letting)
        status = "parsed" if extracted else "no_parseable_rows"
        return ([{**row, "ad_url": url} for row in extracted],
                {"day": letting, "kind": "ads", "url": url, "status": status,
                 "sha256": sha256(path.read_bytes()).hexdigest(), "rows": len(extracted)})
    except (OSError, ValueError, RuntimeError, requests.RequestException) as error:
        return [], {"day": letting, "kind": "ads", "url": url, "status": str(error)}


def first_ads(rows):
    first = {}
    for row in sorted(rows, key=lambda row: (row["ad_day"] or row["day"], row["day"])):
        if not CITY.search(row["scope"]) or row["county"] != "Washtenaw":
            continue
        identity = row["contract"].split("-")[:2]
        contract = "-".join(identity)
        first.setdefault(contract, {**row, "base_id": contract})
    return list(first.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("reused", type=Path)
    args = parser.parse_args()
    newer = args.cache / "mdot-new"
    newer.mkdir(exist_ok=True, parents=True)
    older = load(args.reused, list(range(2015, 2026)))
    index = (args.reused / "mdot-index.capture").read_bytes()
    days = sorted(set(re.findall(rb'title="(2026-\d\d-\d\d)"', index)))
    days = [day.decode() for day in days if day <= b"2026-08-31"]
    with ThreadPoolExecutor(max_workers=5) as pool:
        for outcomes, source in pool.map(lambda day: later_report(newer, day), days):
            older["records"].extend(outcomes)
            older["sources"].append(source)
    first = first_ads(older["records"])
    sources = [row for row in older["sources"] if row["kind"] == "ads"]
    write_json(args.cache / "OUTCOMES.json",
               {"coverage": sources, "index_sha256": sha256(index).hexdigest(), "ads": first})
    print(f"{len(first)} original Ann Arbor contract families in {len(sources)} indexed reports", flush=True)
    print(f"{sum(row['ad_day'] is not None for row in first)} with printed advertisement dates", flush=True)


if __name__ == "__main__":
    main()
