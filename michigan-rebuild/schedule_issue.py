"""Publish conditional Michigan ad windows from reviewed projects and a fresh notice scan."""

import argparse
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from forecast_windows import lag_distribution, load, window

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from forecast import atomic_json, json_bytes  # noqa: E402

DETROIT = ZoneInfo("America/Detroit")
METHOD = "mdot_schedule_historical_lag_v1"


def read(path):
    return json.loads(path.read_bytes())


def build_issue(review, notices, history):
    cutoff = datetime.fromisoformat(notices["as_of"])
    day = cutoff.astimezone(DETROIT).date()
    issue_day = day.isoformat()
    letting_dates = sorted(set(notices["notice_lettings"]))
    if not letting_dates or date.fromisoformat(letting_dates[-1]) < day - timedelta(days=7):
        raise ValueError("A current official letting archive scan is required")
    report_day = date.fromisoformat(review["schedule"]["day"])
    if not report_day <= date.fromisoformat(review["reviewed_on"]) <= day or (day - report_day).days > 45:
        raise ValueError("Review a current projected lettings report before publishing")

    stats = lag_distribution(history)
    observations = [ad for ad in [*notices["advertisements"], *history]
                    if not ad.get("ad_day") or ad["ad_day"] <= issue_day]
    prior_jobs = {str(job) for ad in observations for job in ad["jobs"]}
    latest_ad = max((ad["ad_day"] for ad in observations if ad.get("ad_day")), default=None)
    published, withheld = [], []
    seen_jobs, seen_ids = set(), set()
    for row in review["projects"]:
        job = row["job"]
        if not job.isdecimal() or job in seen_jobs or row["id"] in seen_ids or not row["counties"]:
            raise ValueError(f"Invalid or duplicate identity for {row['id']}")
        seen_jobs.add(job)
        seen_ids.add(row["id"])
        if job in prior_jobs:
            withheld.append({"id": row["id"], "job": job, "reason": "Matching dated or undated advertisement found"})
            continue
        projection = window({**row, "ad_status": "not_matched_in_captured_ads"}, stats, {}, issue_day)
        ad_window = projection["conditional_ad_window"]
        if ad_window["latest"] <= issue_day or ad_window["earliest"] > "2027-12-31":
            withheld.append({"id": row["id"], "job": job, "reason": "Ad window lies outside the forecast period"})
            continue
        program = review["programs"][row["program"]]
        program_detail = f"MDOT program row for JobNet {job}, construction phase."
        if row.get("estimate") is not None:
            program_detail += f" Published construction-phase cost ${row['estimate']:,}."
        sources = [
            {**review["schedule"], "page": row["schedule_page"],
             "passage": f"Projected letting {row['letting']}. {row['title']}."},
            {**program, "url": row.get("program_url", program["url"]),
             "page": row.get("program_page"), "passage": program_detail},
        ]
        if row.get("additional_source"):
            sources.append(row["additional_source"])
        if any(not source["url"].startswith("https://www.michigan.gov/") or
               (source.get("day") or issue_day) > issue_day for source in sources):
            raise ValueError(f"Unexpected publisher or date for {job}")
        published.append({key: row[key] for key in ("id", "job", "title", "counties", "letting", "reason")} |
                         {"estimate": row.get("estimate"), "window": ad_window, "sources": sources})

    payload = {
        "method": METHOD,
        "cutoff": cutoff.isoformat(),
        "cutoff_day": issue_day,
        "schedule_day": review["schedule"]["day"],
        "lag": stats,
        "scope": "Selected Michigan MDOT trunkline projects",
        "notice_review": {
            "index_url": "https://mdotjboss.state.mi.us/BidLetting/getLettingInfo.htm?letting=2026-11-06&index=3",
            "lettings_checked": len(letting_dates),
            "latest_letting": letting_dates[-1],
            "latest_ad": latest_ad,
            "archive_rows": len(history),
        },
        "projects": sorted(published, key=lambda row: (row["window"]["central"], row["title"])),
        "withheld": withheld,
    }
    identifier = sha256(json_bytes(payload)).hexdigest()
    issue = {**payload, "id": identifier}
    return {"issue": issue, "pointer": {"id": identifier, "sha256": sha256(json_bytes(issue)).hexdigest()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Retained MDOT 2018–2025 ad archive")
    parser.add_argument("notice_scan", type=Path, help="attempt-data JSON from today's forecast.py refresh")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    recent = read(args.notice_scan)
    if datetime.fromisoformat(recent["as_of"]).astimezone(DETROIT).date() != datetime.now(DETROIT).date():
        parser.error("Run forecast.py --refresh for today's notice scan first")
    review = read(Path(__file__).with_name("reviewed") / "schedule-forecast.json")
    history = load(args.archive, list(range(2018, 2026)))["records"]
    result = build_issue(review, recent, history)
    atomic_json(args.output, result)
    issue = result["issue"]
    print(f"Published candidate issue {issue['id']}: {len(issue['projects'])} projects, "
          f"{len(issue['withheld'])} withheld")


if __name__ == "__main__":
    main()
