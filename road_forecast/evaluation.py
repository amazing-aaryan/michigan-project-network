"""Adjudicate published shortlists against a separate, dated MDOT evidence set."""

from argparse import ArgumentParser
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
import json

from forecast import DETROIT, json_bytes


def evaluate(issues, ads, observed_through, coverage=None):
    """Each issue has its verified publication time and each ad has matched exact jobs."""
    def published_datetime(entry):
        return datetime.fromisoformat(entry["published_at"])

    if coverage and not coverage[0] <= coverage[1] <= observed_through:
        raise ValueError("Invalid complete observation interval")
    ordered = sorted(issues, key=lambda entry: (published_datetime(entry), entry["id"]))
    published = {}
    resolved = {}
    for issue in ordered:
        stamp = published_datetime(issue)
        receipt_day = stamp.astimezone(DETROIT).date()
        if (stamp < datetime.fromisoformat(issue["cutoff"]) or receipt_day > observed_through
                or len(issue["shortlist"]) > 10 or issue["id"] in published):
            raise ValueError(f"Invalid publication receipt or queue for {issue['id']}")
        jobs = {row["job"] for row in issue["shortlist"]}
        if len(jobs) != len(issue["shortlist"]):
            raise ValueError(f"Duplicate shortlisted job in {issue['id']}")
        published[issue["id"]] = (issue, receipt_day, jobs)
        matured = (coverage is not None
                   and coverage[0] <= date.fromisoformat(issue["window_start"])
                   and coverage[1] >= date.fromisoformat(issue["window_end"]))
        resolved[issue["id"]] = dict.fromkeys(jobs, "miss" if matured else "pending")

    contracts = {}
    first_ad_by_job = {}
    unknown_jobs = set()
    for event in ads:
        if not event.get("ad_day") or not event.get("source_verified"):
            unknown_jobs.update(event["jobs"])
            continue
        event_day = date.fromisoformat(event["ad_day"])
        if event_day > observed_through:
            raise ValueError("Advertisement postdates the evaluator observation cutoff")
        for job in event["jobs"]:
            current = first_ad_by_job.get(job)
            key = (event["ad_day"], event["contract"])
            if current is None or key < current:
                first_ad_by_job[job] = key
    for job, key in first_ad_by_job.items():
        day, contract = key
        grouped = contracts.setdefault(key, {"ad_day": day, "contract": contract, "jobs": []})
        grouped["jobs"].append(job)
    hits = []
    credited_contracts = set()
    for (ad_day, contract), event in sorted(contracts.items()):
        if contract in credited_contracts:
            continue
        advertised = date.fromisoformat(event["ad_day"])
        for issue, receipt_day, jobs in published.values():
            selected = jobs.intersection(event["jobs"])
            if receipt_day >= advertised or not selected:
                continue
            if not issue["window_start"] <= event["ad_day"] <= issue["window_end"]:
                continue
            credited_contracts.add(contract)
            hits.append({"contract": contract, "issue": issue["id"], "jobs": sorted(selected),
                         "advertised": event["ad_day"], "lead_days": (advertised - receipt_day).days})
            for job in selected:
                resolved[issue["id"]][job] = "hit"
            break

    # A later weekly issue can show an observed event while credit stays with
    # the first qualifying issue. Earlier exposures are distinct from misses.
    for issue_id, (issue, receipt_day, jobs) in published.items():
        for job in jobs:
            if resolved[issue_id][job] == "hit":
                continue
            if any(job in ad["jobs"] and date.fromisoformat(ad["ad_day"]) > receipt_day
                   and issue["window_start"] <= ad["ad_day"] <= issue["window_end"]
                   for ad in contracts.values()):
                resolved[issue_id][job] = "observed_credited_elsewhere"
            elif job in unknown_jobs:
                resolved[issue_id][job] = "unknown"
            elif job in first_ad_by_job and date.fromisoformat(first_ad_by_job[job][0]) <= receipt_day:
                resolved[issue_id][job] = "advertised_before_or_on_receipt"
    return {"credited_events": hits, "outcomes_by_issue": resolved}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("evidence", type=Path, help="Reviewed evaluator-only ad evidence JSON")
    args = parser.parse_args()
    evidence = json.loads(args.evidence.read_bytes())
    observed = date.fromisoformat(evidence["observed_through"])
    complete = evidence.get("complete_interval")
    coverage = tuple(date.fromisoformat(complete[key]) for key in ("start", "end")) if complete else None
    issues = []
    for receipt_path in sorted((args.store / "publication").glob("*.json")):
        receipt = json.loads(receipt_path.read_bytes())
        issue_path = args.store / "issues" / receipt_path.stem / "issue.json"
        body = issue_path.read_bytes()
        issue = json.loads(body)
        if sha256(body).hexdigest() != receipt["sha256"] or issue["id"] != receipt_path.stem:
            parser.error(f"Publication receipt digest mismatch for {receipt_path.name}")
        issues.append({**issue, "published_at": receipt["published_at"]})
    print(json_bytes(evaluate(issues, evidence["ads"], observed, coverage)).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
