"""Replay project-to-route-to-project signals on the original road forecast slates."""

from argparse import ArgumentParser
from collections import defaultdict
from datetime import date
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from dependency_replay import REPO, digest, evaluate, load, observed_prices, save, verify_committed_lock

YEARS = (2023, 2024, 2025)
ARMS = ("plan", "route_local", "route_any", "planned_neighbor", "county_only", "own_phase", "phase_and_route")
PLAN_GRAPH = ROOT.parent / "network" / "snapshots.js"
NUMBERED_ROUTE = re.compile(r"(?:i|us|m)-\d+(?:-[a-z]+)?$", re.I)
HISTORICAL_FIELDS = (
    "contract", "jobs", "scope", "day", "county", "corridor", "ad_day",
    "ad_revision_day", "ad_url", "ad_page", "checked_public_day",
    "checked_url", "checked_page", "checked_line",
)
METHOD = ("replay.py", "PROTOCOL.md", "../network/snapshots.js", "../dependency_replay.py",
          "../../michigan-rolling-backtest/archive.py", "../../michigan-rolling-backtest/replay.py",
          "../../michigan-2015-backtest/road_replay.py")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def network():
    prefix = "globalThis.roadNetworkSnapshots = "
    content = PLAN_GRAPH.read_text(encoding="utf-8").splitlines()
    if len(content) != 2 or not content[1].startswith(prefix) or not content[1].endswith(";"):
        raise ValueError("Unexpected frozen viewer data format")
    return {graph["target"]: graph for graph in json.loads(content[1][len(prefix):-1])}


def routes_at_cutoff(graph, lock):
    jobs = lock["forecasts"]
    if graph["cutoff"] != lock["cutoff"] or {
        node["job"] for node in graph["nodes"] if node["kind"] == "project"
    } != set(jobs):
        raise ValueError("Viewer graph disagrees with the locked cohort")
    manifest = {row["sha256"]: row for row in lock["plan_sources"]}
    indexed = defaultdict(dict)
    for edge in graph["links"]:
        if edge["type"] != "route":
            continue
        job = edge["source"].removeprefix("job:")
        route = edge["target"].removeprefix("route:")
        proof = edge["proof"]
        source = manifest.get(proof["sha256"])
        if (job not in jobs or not NUMBERED_ROUTE.fullmatch(route) or source is None
                or proof["url"] != source["url"] or proof["page"] not in source["pages"]
                or proof["date"] != source["as_of"] or proof["date"] > lock["cutoff"]):
            raise ValueError(f"Invalid route edge in {lock['target']}: {job} {route}")
        indexed[job][route.upper()] = proof
    return indexed


def observed_contracts(records, origin):
    by_county, by_route = defaultdict(list), defaultdict(list)
    for row in observed_prices(records, origin):
        route = row["corridor"].rsplit("|", 1)[-1]
        if not row["county"] or not NUMBERED_ROUTE.fullmatch(route):
            continue
        by_county[row["county"].lower()].append(row)
        by_route[route.upper()].append(row)
    return by_county, by_route


def contract_evidence(items, job):
    hits = {row["contract"]: row for row in items if job not in row["jobs"]}
    latest = max(hits.values(), key=lambda row: (row["day"], row["contract"]), default=None)
    return {"count": len(hits), "example": {name: latest[name] for name in HISTORICAL_FIELDS} if latest else None}


def forecast(graph, lock, previous):
    routes = routes_at_cutoff(graph, lock)
    forecasts = lock["forecasts"]
    by_county, by_route = observed_contracts(previous["records"], lock["target"] - 1)
    schedules = defaultdict(set)
    for job, entry in forecasts.items():
        for route in routes[job]:
            schedules[entry["construction"]["county"].lower(), route].add(job)

    results = {}
    for job, entry in forecasts.items():
        construction = entry["construction"]
        county = construction["county"].lower()
        named_routes = routes[job]
        route_contracts = [row for route in named_routes for row in by_route[route]]
        earlier = {
            peer: {"programmed_year": forecasts[peer]["construction"]["year"],
                   "route_proof": routes[peer][route]}
            for route in sorted(named_routes)
            for peer in sorted(schedules[county, route])
            if peer != job and forecasts[peer]["construction"]["year"] < construction["year"]
        }
        evidence = {
            "route_local": contract_evidence((row for row in route_contracts if row["county"].lower() == county), job),
            "route_any": contract_evidence(route_contracts, job),
            "county_only": contract_evidence(by_county[county] if named_routes else [], job),
        }
        plan = entry["score"]["plan"]
        own_phase = entry["score"]["dependencies"]
        score = {
            "plan": plan,
            "own_phase": own_phase,
            "planned_neighbor": plan + int(bool(earlier)),
            "phase_and_route": own_phase + int(evidence["route_local"]["count"] > 0),
            **{arm: plan + int(item["count"] > 0) for arm, item in evidence.items()},
        }
        results[job] = {"routes": named_routes, "planned_peers": earlier, "historical": evidence, "scores": score}
    return results


def freeze(cache, output):
    source = network()
    result = {"methods": {file: digest(ROOT / file) for file in METHOD}, "years": {}}
    for year in YEARS:
        lock = verify_committed_lock(year)
        previous = load(cache, [year - 1])
        result["years"][str(year)] = {
            "cutoff": lock["cutoff"],
            "slate_sha256": digest(ROOT.parent / "runs" / str(year) / "LOCK.json"),
            "slots": lock["review_slots"],
            "history_sources": previous["sources"],
            "forecasts": forecast(source[year], lock, previous),
        }
    save(output, result)


def ranking(forecasts, arm):
    return sorted(forecasts, key=lambda job: (-forecasts[job]["scores"][arm], job))


def assess(registered, observed):
    slate = registered["forecasts"]
    audits = observed["job_audit"]
    slots = registered["slots"]
    if set(slate) != set(audits) or slots != observed["slots"]:
        raise ValueError("Evaluation jobs do not match the frozen forecast slate")
    witnessed = {job: info["outcome"] for job, info in audits.items()
                 if info["status"] == "new_checked_bid"}
    if not witnessed:
        raise ValueError("No resolved outcomes in the original slate")
    earliest = min(row["day"] for row in witnessed.values())
    first = sorted({row["contract"] for row in witnessed.values() if row["day"] == earliest})
    origin = date.fromisoformat(registered["cutoff"])

    def outcome_order(order):
        first_ranks = {}
        for rank, job in enumerate(order, 1):
            if job in witnessed:
                first_ranks.setdefault(witnessed[job]["contract"], rank)
        return first_ranks

    ranks = {arm: outcome_order(ranking(slate, arm)) for arm in ARMS}
    plan_hits = {contract for contract, rank in ranks["plan"].items() if rank <= slots}
    plan_queue = set(ranking(slate, "plan")[:slots])

    def yield_at(arm, k):
        return sum(rank <= k for rank in ranks[arm].values())

    arms = {}
    for arm in ARMS:
        order = ranking(slate, arm)
        queue = order[:slots]
        hits = {contract for contract, rank in ranks[arm].items() if rank <= slots}
        deltas = [yield_at(arm, k) - yield_at("plan", k) for k in range(1, len(slate) + 1)]
        base = "own_phase" if arm == "phase_and_route" else "plan"
        days = {row["contract"]: (date.fromisoformat(row["ad_day"]) - origin).days
                for row in witnessed.values() if row["contract"] in hits}
        arms[arm] = {
            "hit_contracts": sorted(hits), "gained": sorted(hits - plan_hits), "lost": sorted(plan_hits - hits),
            "queue": queue, "rank_changed_slots": len(set(queue) - plan_queue),
            "adjusted_jobs": sum(row["scores"][arm] != row["scores"][base] for row in slate.values()),
            "unknown_in_queue": sum(audits[job]["status"] == "unresolved" for job in queue),
            "known_ads_in_queue": sum(audits[job]["status"] == "known_ad" for job in queue),
            "first_observed_bid_rank": min(ranks[arm][contract] for contract in first),
            "ranks_of_confirmed_bids": ranks[arm], "days_from_cutoff_to_notice": days,
            "budgets_with_gain": sum(delta > 0 for delta in deltas),
            "budgets_with_loss": sum(delta < 0 for delta in deltas),
        }

    if (arms["plan"]["hit_contracts"] != observed["hit_contracts"]["plan"]
            or arms["plan"]["queue"] != observed["queues"]["plan"]
            or arms["own_phase"]["queue"] != observed["queues"]["dependencies"]):
        raise ValueError("Could not reproduce the original baseline queues")
    return {"candidates": len(slate), "route_visible": sum(bool(row["routes"]) for row in slate.values()),
            "checked_contracts": len(ranks["plan"]), "review_slots": slots,
            "first_observed_bid": {"date": earliest, "contracts": first},
            "arms": arms}


def score(cache, output):
    path = ROOT / "LOCK.json"
    committed = subprocess.check_output(["git", "show", f"HEAD:{path.relative_to(REPO).as_posix()}"], cwd=REPO)
    if committed.replace(b"\r\n", b"\n") != path.read_bytes().replace(b"\r\n", b"\n"):
        raise ValueError("Modified cross-project lock")
    challenger = read(path)
    if challenger["methods"] != {file: digest(ROOT / file) for file in METHOD}:
        raise ValueError("Forecast method drift")
    result = {}
    for year in YEARS:
        freeze_dir = ROOT.parent / "runs" / str(year)
        registered = challenger["years"][str(year)]
        if registered["slate_sha256"] != digest(freeze_dir / "LOCK.json"):
            raise ValueError("Original slate drift")
        observed = read(freeze_dir / "SCORE.json")
        archive = load(cache, [year])
        rebuilt = evaluate(verify_committed_lock(year), archive)
        if observed != {**rebuilt, "outcome_sources": archive["sources"]}:
            raise ValueError(f"Could not reproduce the archived outcome adjudication for {year}")
        result[str(year)] = assess(registered, observed)
    save(output, result)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "score"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.mode == "freeze":
        freeze(args.archive, args.output or ROOT / "LOCK.json")
    else:
        score(args.archive, args.output or ROOT / "SCORES.json")
