"""Review exact-job exclusions and reporting coverage for Michigan public projects."""

from argparse import ArgumentParser
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
import json
import re

from forecast import DEFAULT_STORE, DETROIT, ROOT, atomic_json, effective_rows, fiscal_year, rank, read_json
from road_forecast.sources import (
    Capture, SourceError, digest, evidence, load_ad_parser, parse_plan, pdf_text, reconciled_ad_rows,
)

AEC_PLANS = "https://umaec.umich.edu/projects/all-projects/"
AEC_BIDS = "https://umaec.umich.edu/for-vendors/bids-proposals/"
AEC_ID = re.compile(r"\bP\d{8}\b")


class AECTables(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.section = None
        self.collect_heading = False
        self.heading = []
        self.row = None
        self.tables = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "h2":
            self.collect_heading = True
            self.heading = []
        if tag == "tr":
            self.row = []

    def handle_endtag(self, tag):
        if tag == "h2":
            self.collect_heading = False
            self.section = " ".join(" ".join(self.heading).split())
        if tag == "tr" and self.row is not None:
            row = " ".join(self.row)
            self.tables.setdefault(self.section, set()).update(AEC_ID.findall(row))
            self.row = None

    def handle_data(self, text):
        if self.collect_heading:
            self.heading.append(text)
        if self.row is not None:
            self.row.append(text)


def source_blob(store, receipt):
    checksum = receipt["sha256"]
    if not re.fullmatch(r"[a-f0-9]{64}", checksum):
        raise SourceError("Malformed receipt hash")
    blob = store / "blobs" / checksum[:2] / checksum
    if digest(blob.read_bytes()) != checksum:
        raise SourceError(f"Source blob hash mismatch for {receipt['url']}")
    return blob


def retained_road_records(store, attempt_path, config):
    attempt = read_json(attempt_path)
    if not attempt or attempt.get("state") != "partial":
        raise SourceError("The source-readiness audit requires a retained partial road attempt")
    if pointer := attempt.get("extracted_data"):
        relative = Path("attempt-data") / attempt_path.name
        path = store / relative
        if pointer["path"] != relative.as_posix() or digest(path.read_bytes()) != pointer["sha256"]:
            raise SourceError("Stored attempt data did not match its receipt")
        return read_json(path)
    plans_by_url = {row["url"]: (publisher, row) for publisher, row in config["plans"].items()}
    rows, ads, let_days = [], [], set()
    archive = load_ad_parser()
    for receipt in attempt["inputs"]:
        url = receipt["url"]
        if "sha256" not in receipt:
            continue
        if url in plans_by_url:
            publisher, setting = plans_by_url[url]
            if receipt["sha256"] != setting["sha256"]:
                raise SourceError(f"{publisher} plan does not match the reviewed edition")
            body = pdf_text(source_blob(store, receipt), setting["mode"])
            rows.extend(parse_plan(body, publisher, receipt, setting["effective"]))
        letting = re.search(r"[?&]fileName=(\d{4}-\d\d-\d\d)/ads\.pdf$", url)
        if letting:
            let_days.add(letting[1])
            body = pdf_text(source_blob(store, receipt), "-layout")
            ads.extend({**row, "evidence": evidence(receipt, row["ad_page"], row["ad_day"],
                                                    "MDOT advertisement", row["scope"])}
                       for row in reconciled_ad_rows(body, letting[1], archive))
    if len(let_days) != attempt["lettings_checked"] or len(rows) != attempt["plans_parsed"]:
        raise SourceError("Road capture counts did not reconcile to the attempt")
    return {"plans": rows, "advertisements": ads, "notice_lettings": sorted(let_days)}


def reconcile_road(store, attempt_path, config, *, data_out=None):
    data = retained_road_records(store, attempt_path, config)
    if data_out is not None:
        atomic_json(data_out, data)
    as_of = data.get("as_of") or read_json(attempt_path)["finished_at"]
    at = datetime.fromisoformat(as_of)
    cutoff = at.astimezone(DETROIT).date()
    rows, ads, let_days = (data[key] for key in ("plans", "advertisements", "notice_lettings"))
    current, conflicts = effective_rows(rows)
    opening = fiscal_year(cutoff + timedelta(days=1))
    closing = fiscal_year(cutoff + timedelta(days=365))
    jobs = {job for (job, phase), row in current.items()
            if phase == "CON" and row["job_type"] == "trunkline"
            and row["status"] in ("programmed", "active", "obligated")
            and opening <= row["year"] <= closing}
    matched_docs = []
    for ad in ads:
        joined = sorted(jobs.intersection(ad["jobs"]))
        if joined and ad["ad_day"] and ad["ad_day"] <= cutoff.isoformat():
            matched_docs.append({"contract": ad["contract"], "advertised": ad["ad_day"],
                                 "jobs": joined, "page": ad["ad_page"], "url": ad["evidence"]["url"],
                                 "sha256": ad["evidence"]["sha256"]})
    _, counts, _ = rank(rows, ads, cutoff, {}, config["notice_start"])
    if len(set(job for ad in matched_docs for job in ad["jobs"])) != counts["excluded_advertised"]:
        raise SourceError("Exclusion counts did not reconcile to the forecast gate")
    return {
        "reviewed_at": at.isoformat(), "scope": "SEMCOG and WATS trunkline construction",
        "plan_rows": len(rows), "audited_let_days": len(let_days), "notice_history_start": config["notice_start"],
        "earliest_report": min(let_days, default=None), "latest_report": max(let_days, default=None),
        "advertisement_rows": len(ads),
        "undated_advertisement_rows": sum(not row["ad_day"] for row in ads),
        "construction_conflicts": len(conflicts), "plan_window_jobs": len(jobs),
        "excluded_ads": counts["excluded_advertised"], "withheld": counts["quarantined"],
        "jobs_admitted_in_source_review": counts["eligible"], "prior_ad_evidence": matched_docs,
    }


def reconcile_aec(capture):
    plan_blob, plan = capture.get(AEC_PLANS)
    bids_blob, bids = capture.get(AEC_BIDS)
    planned_tables = AECTables(plan_blob.read_text(encoding="utf-8"))
    posting_tables = AECTables(bids_blob.read_text(encoding="utf-8"))
    planned = set().union(*planned_tables.tables.values())
    advertised = posting_tables.tables.get("Contractor Advertisement (if applicable) and Invitation to Bid")
    bid_tabs = posting_tables.tables.get("Bid Tabulations")
    if not planned or advertised is None or bid_tabs is None:
        raise SourceError("University source table layout has changed")
    return {
        "plan_ids": len(planned),
        "advertised_ids": len(advertised), "bid_tab_ids": len(bid_tabs),
        "exact_current_ad_matches": sorted(planned & advertised),
        "exact_bid_tab_matches": sorted(planned & bid_tabs),
        "source_receipts": [plan, bids], "prior_route_complete": False,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path, required=True)
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--road-data-out", type=Path, help="Save the reparsed road rows with source provenance")
    args = parser.parse_args()
    result = {"road": reconcile_road(args.store, args.attempt, read_json(ROOT / "road_forecast/sources.json"),
                                     data_out=args.road_data_out)}
    capture = Capture(args.store / "statewide-audit")
    try:
        result["university"] = reconcile_aec(capture)
    except (SourceError, UnicodeError) as error:
        result["university"] = {"prior_route_complete": False, "source_error": str(error),
                                "source_receipts": capture.receipts}
    if args.out:
        atomic_json(args.out, result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
