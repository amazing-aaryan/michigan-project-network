"""Audit the frozen viewer's route variants against the bid parser's route rules."""

from argparse import ArgumentParser
from collections import defaultdict
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re

spec = spec_from_file_location("cross_project_replay", Path(__file__).with_name("replay.py"))
replay = module_from_spec(spec)
spec.loader.exec_module(replay)
from dependency_replay import _frozen, inputs, job_phases


def normalize_variants(graph, lock):
    corrected = deepcopy(graph)
    changes = []
    links = []
    for edge in corrected["links"]:
        if edge["type"] != "route":
            links.append(edge)
            continue
        job = edge["source"].removeprefix("job:")
        name = edge["target"].removeprefix("route:")
        prefix, number = name.split("-", 1)
        entry = lock["forecasts"][job]
        rows = [entry["construction"], *(item["from"] for item in entry["edges"])]
        printed = next((row for row in rows if re.search(
            rf"\b{prefix}[- ]{number}\b", row["scope"], re.I)), None)
        if printed is None or (printed["as_of"], printed["page"]) != (edge["proof"]["date"], edge["proof"]["page"]):
            raise ValueError(f"Could not recover the viewer's printed route source for {job}")
        variants = {
            _frozen.route_key(match).upper()
            for match in _frozen.ROUTE.finditer(printed["scope"])
            if f"{match[1].upper()}-{match[2]}" == name
        }
        if variants and variants != {name}:
            changes.append({"job": job, "viewer_route": name, "exact_routes": sorted(variants),
                            "printed_scope": printed["scope"], "proof": edge["proof"]})
            links.extend({**edge, "target": f"route:{variant}"} for variant in sorted(variants))
        else:
            links.append(edge)
    corrected["links"] = links
    return corrected, changes


def with_earlier_jobs(forecasts, lock, plans):
    receipts, rows = inputs(plans, lock["cutoff"])
    if receipts != lock["plan_sources"]:
        raise ValueError("Captured project plans differ from the original lock")
    peers = defaultdict(dict)
    for job, phases in job_phases(rows).items():
        construction = phases.get("CON")
        if not construction:
            continue
        for phase in phases.values():
            for match in _frozen.ROUTE.finditer(phase["scope"]):
                route = _frozen.route_key(match).upper()
                peers[construction["county"].lower(), route][job] = {
                    "construction": construction, "route_source": phase,
                }

    expanded = deepcopy(forecasts)
    for job, forecast in expanded.items():
        current = lock["forecasts"][job]["construction"]
        linked = {
            peer: row for name in forecast["routes"]
            for peer, row in peers[current["county"].lower(), name].items()
            if peer != job and row["construction"]["year"] < current["year"]
        }
        forecast["planned_peers"] = linked
        forecast["scores"]["planned_neighbor"] = forecast["scores"]["plan"] + int(bool(linked))
    return expanded


def run(cache, plans, output):
    graphs = replay.network()
    base = replay.read(replay.ROOT / "LOCK.json")["years"]
    original_scores = replay.read(replay.ROOT / "SCORES.json")
    findings = {}
    for year in replay.YEARS:
        token = str(year)
        lock = replay.verify_committed_lock(year)
        fixed, changes = normalize_variants(graphs[year], lock)
        previous = replay.load(cache, [year - 1])
        if previous["sources"] != base[token]["history_sources"]:
            raise ValueError(f"Historical archive changed for {year}")
        if replay.forecast(graphs[year], lock, previous) != base[token]["forecasts"]:
            raise ValueError(f"Uncorrected forecast differs from the lock for {year}")
        forecasts = replay.forecast(fixed, lock, previous)
        observed = replay.read(replay.ROOT.parent / "runs" / token / "SCORE.json")
        score = replay.assess({**base[token], "forecasts": forecasts}, observed)
        expanded = with_earlier_jobs(forecasts, lock, plans)
        expanded_score = replay.assess({**base[token], "forecasts": expanded}, observed)
        findings[token] = {
            "corrected_edges": changes,
            "changed_queues": [arm for arm, values in score["arms"].items()
                               if values["queue"] != original_scores[token]["arms"][arm]["queue"]],
            "corrected_hit_contracts": {arm: row["hit_contracts"] for arm, row in score["arms"].items()},
            "expanded_early_plan": expanded_score["arms"]["planned_neighbor"],
            "expanded_planned_peers": {job: row["planned_peers"] for job, row in expanded.items()
                                       if row["planned_peers"]},
        }
    replay.save(output, findings)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("plans", type=Path)
    parser.add_argument("--output", type=Path, default=replay.ROOT / "ROUTE-AUDIT.json")
    args = parser.parse_args()
    run(args.archive, args.plans, args.output)
