"""Freeze and score Michigan construction-phase forecasts without opening future inputs."""

from argparse import ArgumentParser
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

from phases import inputs

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
sys.path.insert(0, str(REPO / "michigan-rolling-backtest"))
from archive import load, _frozen
from replay import approved_ads, cutoff, observed_prices, weighted_classes

METHOD_FILES = (
    "dependency_replay.py", "phases.py", "acquire.py", "sources.json", "PROTOCOL.md",
    "../michigan-rolling-backtest/replay.py", "../michigan-rolling-backtest/archive.py",
    "../michigan-2015-backtest/road_replay.py",
)
ARMS = ("statewide", "plan", "active_only", "dependencies")
PLAN_TYPES = (
    (r"\bbridge\b|\bdeck replacement\b|\bsubstructure\b", "bridge"),
    (r"\broad rehabilitation\b|\broad capital preventive\b|\bconcrete pavement repair\b", "road_preservation"),
    (r"\btraffic safety\b", "traffic_and_safety"),
    (r"\bmajor widening\b", "road_reconstruction"),
)


def digest(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def save(path, contents):
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(contents, output, indent=2, ensure_ascii=False, sort_keys=True)
        output.write("\n")


def verify_committed_lock(year):
    lock = ROOT / "runs" / str(year) / "LOCK.json"
    rel = lock.relative_to(REPO).as_posix()
    committed = subprocess.check_output(["git", "show", f"HEAD:{rel}"], cwd=REPO)
    if committed.replace(b"\r\n", b"\n") != lock.read_bytes().replace(b"\r\n", b"\n"):
        raise ValueError(f"{rel} differs from the committed forecast")
    data = json.loads(committed)
    if {file: digest(ROOT / file) for file in METHOD_FILES} != data["method_sha256"]:
        raise ValueError("Current replay method differs from the locked method")
    return data


def state_forecast(rows, target):
    origin = target - 1
    six_years = [row for row in rows if int(row["day"][:4]) >= target - 6]
    ads = {row["contract"]: row for row in approved_ads(six_years, origin)}
    counts = weighted_classes(ads.values(), origin)
    work = min(counts, key=lambda kind: (-counts[kind], kind))
    prices = [row["bid"] for row in observed_prices(six_years, origin) if row["class"] == work]
    return {"class": work, "cost": median(prices), "ads": len(ads), "weighted_counts": dict(counts)}


def plan_class(scope):
    result = _frozen.work_kind(scope)
    if result != "other":
        return result
    for pattern, work_kind in PLAN_TYPES:
        if re.search(pattern, scope, re.I):
            return work_kind
    return "other"


def job_phases(rows):
    """Resolve the latest observed phase listing. Ambiguous vintages are withheld."""
    by_job = defaultdict(dict)
    for row in rows:
        phase_rows = by_job[row["job"]].setdefault(row["phase"], [])
        if phase_rows and phase_rows[0]["as_of"] != row["as_of"]:
            phase_rows.clear()
        phase_rows.append(row)
    for phases in by_job.values():
        for phase, records in list(phases.items()):
            if len({(row["year"], row["status"]) for row in records}) != 1:
                del phases[phase]
            elif records[0]["status"] == "removed":
                del phases[phase]
            else:
                if len({(row["county"], row["scope"]) for row in records}) > 1:
                    del phases[phase]
                else:
                    record = records[0].copy()
                    if len({row["plan_cost"] for row in records}) > 1:
                        record["plan_cost"] = None
                    phases[phase] = record
    return by_job


def forecasts(listings, history, target):
    origin = cutoff(target - 1)
    known = {job for row in history if row["ad_day"] and row["ad_day"] <= origin for job in row["jobs"]}
    result = {}
    for job, phases in sorted(job_phases(listings).items()):
        con = phases.get("CON")
        if not con or not con["scope"] or not target <= con["year"] <= target + 1 or job in known:
            continue
        edges = [
            {"from": row, "to_job": job, "to_phase": "CON",
             "relation": {"PE": "design", "PES": "structural_design", "ROW": "right_of_way", "UTL": "utility"}[phase]}
            for phase, row in sorted(phases.items()) if phase != "CON"
        ]
        observed_active = any(edge["from"]["status"] == "active" for edge in edges)
        planned_later = any(edge["from"]["year"] >= con["year"]
                            and edge["from"]["status"] != "active" for edge in edges)
        planned_earlier = any(edge["from"]["year"] < con["year"] for edge in edges)
        readiness = -1 if planned_later else 1 if observed_active or planned_earlier else 0
        plan_score = -4 * (con["year"] - target)
        result[job] = {
            "construction": con,
            "edges": edges,
            "plan_class": plan_class(con["scope"]),
            "score": {
                "statewide": 0, "plan": plan_score, "active_only": plan_score + int(observed_active),
                "dependencies": plan_score + readiness,
            },
        }
    return result


def freeze(cache, plan_cache, year):
    if year > 2023:
        prior = ROOT / "runs" / str(year - 1) / "SCORE.json"
        subprocess.check_output(["git", "cat-file", "-e", f"HEAD:{prior.relative_to(REPO).as_posix()}"], cwd=REPO)
    origin = cutoff(year - 1)
    history = load(cache, list(range(2009, year)))
    sources, listings = inputs(plan_cache, origin)
    slate = forecasts(listings, history["records"], year)
    if not slate:
        raise ValueError(f"No construction forecast candidates for {year}")
    path = ROOT / "runs" / str(year)
    path.mkdir(parents=True, exist_ok=True)
    save(path / "LOCK.json", {
        "cutoff": origin, "target": year,
        "method_sha256": {file: digest(ROOT / file) for file in METHOD_FILES},
        "statewide": state_forecast(history["records"], year),
        "plan_sources": sources,
        "historical_archive_sha256": sha256(json.dumps(history["sources"], sort_keys=True).encode()).hexdigest(),
        "review_slots": ceil(len(slate) / 4),
        "forecasts": slate,
    })
    print(f"{year}: {len(slate)} candidates, {sum(bool(row['edges']) for row in slate.values())} with links")


def primary_outcomes(rows, year):
    output = defaultdict(list)
    for row in rows:
        if not row["day"].startswith(f"{year}-") or not row["bid"] or not row["checked_url"]:
            continue
        for job in row["jobs"]:
            output[job].append(row)
    return output


def evaluate(lock, outcome):
    year, origin = lock["target"], lock["cutoff"]
    indexed = primary_outcomes(outcome["records"], year)
    known = {job for row in outcome["records"] if row["ad_day"] and row["ad_day"] <= origin
             for job in row["jobs"]}
    slate = lock["forecasts"]
    audit = {}
    for job, forecast in slate.items():
        candidates = indexed.get(job, [])
        first = min(candidates, key=lambda row: (row["day"], row["contract"]), default=None)
        status = "known_ad" if job in known else "unresolved"
        if status == "unresolved" and first and first["ad_day"]:
            status = "new_checked_bid"
        audit[job] = {"status": status, "outcome": first, "linked": bool(forecast["edges"])}
    slots = lock["review_slots"]
    queues = {
        arm: sorted(slate, key=lambda job: (-slate[job]["score"][arm], job))[:slots]
        for arm in ARMS
    }
    hits = {
        arm: sorted({audit[job]["outcome"]["contract"] for job in queue
                     if audit[job]["status"] == "new_checked_bid"})
        for arm, queue in queues.items()
    }
    # A lead is the time from the shared cutoff to the earliest documented notice,
    # computed once per newly recovered bid. The arms have one shared alert date.
    lead = {}
    for arm, queue in queues.items():
        days = {}
        for job in queue:
            row = audit[job]
            if row["status"] == "new_checked_bid":
                bid = row["outcome"]
                days[bid["contract"]] = (date.fromisoformat(bid["ad_day"]) - date.fromisoformat(origin)).days
        lead[arm] = median(days.values()) if days else None
    exact = [
        (job, row["outcome"]) for job, row in audit.items()
        if row["status"] == "new_checked_bid" and row["outcome"]["jobs"] == [job]
    ]
    class_scores = {
        "statewide": sum(row["class"] == lock["statewide"]["class"] for _, row in exact),
        "plan_and_graph": sum(row["class"] == slate[job]["plan_class"] for job, row in exact),
    }
    errors = {"statewide": [], "plan_and_graph": []}
    for job, row in exact:
        price = slate[job]["construction"]["plan_cost"]
        if price:
            for arm, estimate in (("statewide", lock["statewide"]["cost"]), ("plan_and_graph", price)):
                errors[arm].append(abs(estimate / row["bid"] - 1))
    return {
        "year": year, "candidates": len(slate), "linked_jobs": sum(row["linked"] for row in audit.values()),
        "active_jobs": sum(any(edge["from"]["status"] == "active" for edge in row["edges"]) for row in slate.values()),
        "ranking_changed_slots": len(set(queues["dependencies"]) - set(queues["plan"])),
        "checked_new_unique": len({row["outcome"]["contract"] for row in audit.values()
                                   if row["status"] == "new_checked_bid"}),
        "checked_new_linked_job_ids": sum(row["linked"] and row["status"] == "new_checked_bid"
                                          for row in audit.values()),
        "known_ads": sum(row["status"] == "known_ad" for row in audit.values()),
        "unresolved": sum(row["status"] == "unresolved" for row in audit.values()),
        "slots": slots, "queues": queues, "hit_contracts": hits, "median_days_until_ad": lead,
        "standalone_class_n": len(exact), "class_correct": class_scores,
        "standalone_linked_class_n": sum(audit[job]["linked"] for job, _ in exact),
        "priced_n": len(errors["statewide"]),
        "median_absolute_percentage_error": {arm: median(values) if values else None for arm, values in errors.items()},
        "paired_absolute_percentage_errors": errors, "job_audit": audit,
    }


def score(cache, year):
    forecast = verify_committed_lock(year)
    outcomes = load(cache, [year])
    if not any(receipt["status"] == "parsed" and receipt["kind"] == "resultac"
               for receipt in outcomes["sources"]):
        raise ValueError(f"No checked bid reports parsed for {year}")
    result = evaluate(forecast, outcomes)
    result["outcome_sources"] = outcomes["sources"]
    save(ROOT / "runs" / str(year) / "SCORE.json", result)
    print({key: value for key, value in result.items() if key not in {"queues", "job_audit", "outcome_sources"}})


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("freeze", "score"))
    cli.add_argument("year", type=int, choices=(2023, 2024, 2025))
    cli.add_argument("archive", type=Path)
    cli.add_argument("--plans", type=Path)
    args = cli.parse_args()
    if args.action == "freeze":
        if args.plans is None:
            cli.error("--plans is required for freeze")
        freeze(args.archive, args.plans, args.year)
    else:
        score(args.archive, args.year)


if __name__ == "__main__":
    main()
