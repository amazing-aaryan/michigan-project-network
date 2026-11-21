"""Check the first Michigan forecast against later official advertisements."""

import argparse
from datetime import date, datetime, time, timedelta
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zoneinfo import ZoneInfo

from road_forecast.sources import Capture, capture_ads, utc_now

DETROIT = ZoneInfo("America/Detroit")
ORIGINAL_SHA = "8bf2f5db1fd7852aaa77969855fea785490c7c2051ed854e08c3560d9eba6bc7"
NOTICE_INDEX = "https://mdotjboss.state.mi.us/BidLetting/getLettingInfo.htm?letting=2026-11-06&index=3"


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def atomic_json(path, value):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(json_bytes(value))
    Path(temp.name).replace(path)


def original(path):
    envelope = json.loads(path.read_bytes())
    issue = envelope["issue"]
    if (sha256(json_bytes(issue)).hexdigest() != ORIGINAL_SHA
            or envelope["pointer"] != {"id": issue["id"], "sha256": ORIGINAL_SHA}):
        raise ValueError("The original seven-project forecast failed its published digest check")
    return issue


def next_monday(now):
    local = now.astimezone(DETROIT)
    day = local.date() + timedelta(days=(-local.weekday()) % 7)
    scheduled = datetime.combine(day, time(hour=9), DETROIT)
    return scheduled if scheduled > local else scheduled + timedelta(days=7)


def collect_matches(jobs, ads, cutoff_day, checked_at):
    matches = []
    for ad in ads:
        if ad["ad_day"] and ad["ad_day"] > cutoff_day:
            continue
        for job in sorted(jobs.intersection(ad["jobs"])):
            source = ad["evidence"]
            matches.append({
                "job": job,
                "ad_day": ad["ad_day"] if ad["ad_date_basis"] == "advertised" else None,
                "contract": ad["contract"],
                "letting": ad["day"],
                "source_url": source["final_url"],
                "source_sha256": source["sha256"],
                "page": ad["ad_page"],
                "first_seen": checked_at,
            })
    return matches


def merge_matches(previous, incoming):
    merged = {}
    for ad in [*previous, *incoming]:
        key = (ad["job"], ad["contract"], ad["ad_day"])
        merged.setdefault(key, ad)
    return list(merged.values())


def results(issue, matches, day):
    outcomes = []
    for row in issue["projects"]:
        candidates = [ad for ad in matches if ad["job"] == row["job"]]
        dated = [ad for ad in candidates if ad["ad_day"]]
        actual = min(dated, key=lambda ad: (ad["ad_day"], ad["contract"])) if dated else None
        win = row["window"]
        if actual:
            advertised = actual["ad_day"]
            if advertised <= issue["cutoff_day"]:
                state = "preexisting"
            elif advertised < win["earliest"]:
                state = "early"
            elif advertised > win["latest"]:
                state = "late"
            else:
                state = "in_window"
        elif candidates:
            state = "date_unknown"
        elif day > win["latest"]:
            state = "window_elapsed_unresolved"
        else:
            state = "pending"
        outcomes.append({
            **{key: row[key] for key in ("id", "job", "title", "counties", "letting", "window")},
            "state": state,
            "actual": actual,
            "undated_match": candidates[0] if candidates and not dated else None,
        })
    return outcomes


def refresh(folder, baseline, previous):
    started = utc_now()
    day = started.astimezone(DETROIT).date()
    first = date.fromisoformat(baseline["cutoff_day"])
    # Overlap recent checks and backfill from the last complete scan after downtime.
    last = date.fromisoformat(previous["last_complete_day"]) if previous.get("last_complete_day") else first
    lower = min(day - timedelta(days=390), max(first - timedelta(days=21), min(day, last) - timedelta(days=42)))
    jobs = {row["job"] for row in baseline["projects"]}
    with TemporaryDirectory() as temp:
        capture = Capture(Path(temp))
        ads, lettings, gaps = capture_ads(capture, {"notice_index": NOTICE_INDEX,
                                                   "notice_start": lower.isoformat()}, day)
        observed = utc_now()
        stamp = observed.isoformat()
        incoming = collect_matches(jobs, ads, day.isoformat(), stamp)
        matches = merge_matches(previous.get("matches", []), incoming)
        # The volume retains only notices that mention a tracked job, plus weekly receipts.
        evidence = folder / "notices"
        evidence.mkdir(exist_ok=True)
        for checksum in {ad["source_sha256"] for ad in incoming}:
            local = evidence / (checksum + ".pdf")
            if not local.exists():
                copyfile(capture.root / "blobs" / checksum[:2] / checksum, local)

    scheduled = next_monday(observed)
    status = {
        "issue_id": baseline["id"],
        "original_sha256": ORIGINAL_SHA,
        "issue_day": baseline["cutoff_day"],
        "checked_at": stamp,
        "scan_from_letting": lower.isoformat(),
        "lettings_checked": lettings,
        "notice_index": NOTICE_INDEX,
        "gaps": gaps,
        "state": "partial" if gaps else "checked",
        "last_complete_day": previous.get("last_complete_day") if gaps else day.isoformat(),
        "next_check_at": scheduled.isoformat(),
        "retry_after": min(scheduled, observed + timedelta(hours=6)).isoformat() if gaps else None,
        "outcomes": results(baseline, matches, day.isoformat()),
        "matches": matches,
    }
    snapshots = folder / "checks"
    snapshots.mkdir(exist_ok=True)
    atomic_json(snapshots / f"{observed.strftime('%Y%m%dT%H%M%S%fZ')}.json", status)
    atomic_json(folder / "tracking.json", status)
    print(f"Schedule tracker {status['state']}: {len(lettings)} reports, {len(gaps)} gaps, "
          f"{len(incoming)} matched notices. Next weekly check: {status['next_check_at']}.")
    from road_forecast.weekly_discovery import refresh_discovery

    refresh_discovery(folder, baseline, ads, observed.astimezone(DETROIT), complete_notice_scan=not gaps)


def main():
    from road_forecast.weekly_discovery import DISCOVERY_SCHEMA

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("original_issue", type=Path)
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    latest = args.folder / "tracking.json"
    previous = json.loads(latest.read_bytes()) if latest.is_file() else {}
    baseline = original(args.original_issue)
    if previous and previous["issue_id"] != baseline["id"]:
        raise ValueError("Stored results belong to another issue")
    due = previous.get("retry_after") or previous.get("next_check_at")
    discovery_path = args.folder / "discovery.json"
    schema = json.loads(discovery_path.read_bytes()).get("schema") if discovery_path.exists() else None
    if not due or schema != DISCOVERY_SCHEMA or utc_now() >= datetime.fromisoformat(due):
        refresh(args.folder, baseline, previous)


if __name__ == "__main__":
    main()
