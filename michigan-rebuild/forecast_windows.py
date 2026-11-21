"""Translate reviewed projected lettings into conditional ad windows."""

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import median, quantiles

from press_sources import write_json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "michigan-rolling-backtest"))

from archive import load  # noqa: E402


def lag_distribution(rows):
    first = {}
    for row in rows:
        if not row.get("ad_day") or row.get("ad_date_basis") != "advertised":
            continue
        if row.get("ad_revision_day") and row["ad_revision_day"] > row["ad_day"]:
            continue
        identity = "-".join(row["contract"].split("-")[:2])
        stamp = row["ad_day"], row["day"]
        first[identity] = min(first.get(identity, stamp), stamp)
    lags = [(date.fromisoformat(letting) - date.fromisoformat(ad)).days for ad, letting in first.values()]
    observed = [lag for lag in lags if lag >= 0]
    if len(observed) < 10:
        raise ValueError("Too few dated original advertisement rows for lag estimates")
    tenths = quantiles(observed, n=10, method="inclusive")
    return {"count": len(observed), "p10": round(tenths[0]), "median": round(median(observed)),
            "p90": round(tenths[-1])}


def historical_ad_index(rows, cutoff):
    index = {}
    for row in rows:
        issued = row.get("ad_day")
        if not issued or issued > cutoff:
            continue
        for job in row["jobs"]:
            previous = index.get(job)
            if previous is None or issued < previous["ad_day"]:
                index[job] = row
    return index


def window(pick, stats, index, issue_day):
    dates = {label: (date.fromisoformat(pick["letting"]) - timedelta(days=stats[lag])).isoformat()
             for label, lag in (("earliest", "p90"), ("central", "median"), ("latest", "p10"))}
    matched = [index[str(job)] for job in pick.get("jobs", []) if str(job) in index]
    status = pick["ad_status"]
    if matched:
        status = "already_advertised"
    if status == "already_advertised":
        disposition = "observed_excluded"
    elif (pick.get("crosswalk") or {}).get("phase_timing_conflict"):
        disposition = "publisher_timing_conflict"
    elif dates["latest"] < issue_day:
        disposition = "elapsed_window_verify_notice_or_schedule"
    else:
        disposition = "conditional_watch"
    return {**pick, "ad_status": status, "conditional_ad_window": dates, "disposition": disposition,
            "verified_ads": [{"contract": row["contract"], "ad_day": row["ad_day"],
                              "url": row.get("ad_url"), "page": row["ad_page"]} for row in matched]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("scheduled", type=Path)
    parser.add_argument("recent_ads", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--crosswalk", type=Path)
    parser.add_argument("--issue-day", type=date.fromisoformat, default=date(2026, 11, 21))
    args = parser.parse_args()
    issue_day = args.issue_day.isoformat()
    history = load(args.archive, list(range(2018, 2026)))
    recent = json.loads(args.recent_ads.read_bytes())["advertisements"]
    stats = lag_distribution(history["records"])
    index = historical_ad_index(history["records"] + recent, issue_day)
    review = json.loads(args.scheduled.read_bytes())
    crosswalk = {row["id"]: row for row in json.loads(args.crosswalk.read_bytes())} if args.crosswalk else {}
    rows = []
    for pick in review["schedule_candidates"]:
        identity = crosswalk.get(pick["id"])
        dated_pick = {**pick, "crosswalk": identity, "jobs": (identity or {}).get("jobs", pick.get("jobs", []))}
        rows.append(window(dated_pick, stats, index, issue_day))
    write_json(args.output, {
        "issued": issue_day, "2018_2025_actual_ad_to_actual_letting_days": stats,
        "definition": "Conditional ad timing if projected letting occurs on schedule. Coverage and prior ad status vary.",
        "advertisement_scope": "Michigan MDOT public contracts; evidence coverage varies by year and authority",
        "2026_remainder": {"through": "2026-12-31", "possibly_in_window": [
            row["id"] for row in rows if row["disposition"] == "conditional_watch" and
            row["conditional_ad_window"]["earliest"] <= "2026-12-31"]},
        "2027": {"through": "2027-12-31", "possibly_in_window": [
            row["id"] for row in rows if row["disposition"] == "conditional_watch" and
            row["conditional_ad_window"]["latest"] >= "2027-01-01"]},
        "schedule_candidates": rows, "emerging": review.get("emerging", []),
    })
    print(f"{len(rows)} reviewed projected scopes, historical publish-to-letting lag {stats}")


if __name__ == "__main__":
    main()
