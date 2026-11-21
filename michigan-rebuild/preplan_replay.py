"""Hold out early-source projects and compare bid ranks before formal programming."""

from __future__ import annotations

import argparse
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

import dependency_replay as prior
from graph_model import fit_predict

MODELS = ("flat", "graph")
HORIZONS = (180, 365)
FIRST_YEAR = 2018
LAST_ORIGIN = date(2025, 12, 31)
OUTCOME_THROUGH = date(2026, 6, 30)
ENDPOINTS = ("outcome", "opening")


def days_between(later, earlier):
    return (date.fromisoformat(later) - date.fromisoformat(earlier)).days


def load_cases(paths):
    cases = {}
    jobs = set()
    contracts = set()
    for path in paths:
        batch = prior.read(path)
        for case in batch:
            key = case["id"]
            identifiers = set(case["jobs"])
            signal = case["signal"]
            plan = case["plan"]
            edge = case["edge"]
            endpoints = [case[field] for field in ENDPOINTS if case.get(field)]
            case_contracts = {endpoint["id"] for endpoint in endpoints}
            if key in cases or identifiers & jobs or case_contracts & contracts:
                raise ValueError(f"duplicate held-out identity: {key}")
            if not signal["url"] or not signal["quote"]:
                raise ValueError(f"missing early evidence: {key}")
            date.fromisoformat(signal["day"])
            if plan and (not plan["prior_checks"] or not plan["url"] or not plan["quote"]
                         or days_between(plan["day"], signal["day"]) <= 0):
                raise ValueError(f"missing plan evidence or pre-plan ordering: {key}")
            cutoff = case.get("early_cutoff")
            if cutoff and (not plan or not cutoff["url"] or not cutoff["quote"]
                           or not 0 < days_between(cutoff["day"], signal["day"])
                           <= days_between(plan["day"], signal["day"])):
                raise ValueError(f"invalid earlier funding cutoff: {key}")
            if any(not item["url"] or not item["id"]
                   or days_between(item["day"], signal["day"]) <= 0 for item in endpoints):
                raise ValueError(f"missing or misdated procurement evidence: {key}")
            if edge and (not edge["url"] or not edge["quote"] or not edge["upstream"]
                         or type(edge["relation"]) is not int or edge["relation"] not in range(4)):
                raise ValueError(f"invalid edge evidence: {key}")
            if edge:
                date.fromisoformat(edge["day"])
            cases[key] = case
            jobs.update(identifiers)
            contracts.update(case_contracts)
    return cases


def separate(projects, cases, training_cases, ad_rows):
    """Purge held-out projects, alternate IDs and every job sharing the tender."""
    held_jobs = {job for case in cases.values() for job in case["jobs"]}
    held_contracts = {case[field]["id"] for case in cases.values() for field in ENDPOINTS if case.get(field)}
    while True:
        before = len(held_jobs), len(held_contracts)
        for row in ad_rows:
            if held_jobs.intersection(row["jobs"]) or row["contract"] in held_contracts:
                held_contracts.add(row["contract"])
                held_jobs.update(row["jobs"])
        if before == (len(held_jobs), len(held_contracts)):
            break
    held_keys = held_jobs | cases.keys() | {
        case["id"] for case in training_cases if set(case["jobs"]) & held_jobs
    }
    excluded = {
        key for key, project in projects.items() if key in held_keys
        or project["outcome"] and project["outcome"]["id"] in held_contracts
    }
    background = {key: project for key, project in projects.items() if key not in excluded}
    return background, sorted(excluded)


def test_projects(cases):
    return {
        key: {
            **case,
            "plans": [case["plan"]] if case["plan"] else [],
            # The original snapshot builder creates a source row for every signal.
            # snapshot() removes candidate-to-context edges without evidence.
            "relation": case["edge"]["relation"] if case["edge"] else 0,
        }
        for key, case in cases.items()
    }


def snapshot(projects, origin):
    rows, batch = prior.snapshot(projects, origin)
    stamp = origin.isoformat()
    active = []
    linked_features = [[0.0, 0.0] for _ in batch["features"]]
    for source, target, relation in batch["edges"]:
        project = projects[rows[target]["id"]]
        proof = project.get("edge", project["signal"])
        if proof and proof["day"] <= stamp:
            age = min(days_between(stamp, proof["day"]), 730) / 730
            linked_features[source] = [1.0, age]
            # The no-edge model receives the same dated relation signal as node data.
            linked_features[target] = [1.0, age]
            active.append((source, target, relation))
    features = [row + extra for row, extra in zip(batch["features"], linked_features, strict=True)]
    return rows, {"features": features, "edges": active}


def supervised(snapshots, cutoff):
    train = []
    edge_positive = set()
    outcome_ids = set()
    for origin, (rows, batch) in snapshots.items():
        if origin + prior.HORIZON > cutoff:
            break
        labels = [prior.label(row, origin, cutoff) for row in rows]
        if all(label is None for label in labels):
            continue
        outcome_ids.update(row["outcome"]["id"] for row, label in zip(rows, labels, strict=True) if label == 1)
        edge_positive.update(rows[target]["id"] for _, target, _ in batch["edges"] if labels[target] == 1)
        train.append({**batch, "labels": labels + [None] * (len(batch["features"]) - len(rows))})
    return train, outcome_ids, edge_positive


def month_ends(last):
    for year in range(FIRST_YEAR, last.year + 1):
        for month in range(1, 13):
            origin = date(year, month, monthrange(year, month)[1])
            if origin <= last:
                yield origin


def preplan(case, origin):
    plan = case["plan"]
    stamp = origin.isoformat()
    cutoff = case.get("early_cutoff") or plan
    return bool(cutoff and case["signal"]["day"] <= stamp < cutoff["day"])


def test_folds(test, cases):
    folds = defaultdict(list)
    for origin, (rows, _) in test.items():
        if not any(row["id"] in cases and preplan(cases[row["id"]], origin) for row in rows):
            continue
        quarter_month = 1 + 3 * ((origin.month - 1) // 3)
        cutoff = date(origin.year, quarter_month, 1) - timedelta(days=1)
        folds[cutoff].append(origin)
    return folds


def scores(train, test, mode, epochs):
    runs = [fit_predict(train, test, mode, seed=seed, epochs=epochs) for seed in prior.SEEDS]
    return [[sum(item) / len(item) for item in zip(*month, strict=True)]
            for month in zip(*runs, strict=True)]


def replay(training, test, cases, epochs):
    receipts = {}
    result = {}
    for cutoff, origins in test_folds(test, cases).items():
        train, positives, edge_positives = supervised(training, cutoff)
        relations = prior.trained_relations(train)
        fit = len(positives) >= 2 and any(0 in batch["labels"] for batch in train)
        batches = [test[origin][1] for origin in origins]
        receipts[cutoff.isoformat()] = {
            "fit": fit, "origins": [origin.isoformat() for origin in origins],
            "training_positive_contracts": len(positives),
            "training_positive_edge_projects": sorted(edge_positives),
            "trained_relations": sorted(relations),
        }
        if not fit:
            continue
        # Filter unsupported types in the same inputs for both models.
        train, batches = prior.keep_relations(train, relations), prior.keep_relations(batches, relations)
        flat = scores(train, batches, "flat", epochs)
        graph = scores(train, batches, "graph", epochs) if relations else flat
        print(cutoff, len(origins), "origins;", len(edge_positives), "positive graph training cases", flush=True)
        for origin, flat_values, graph_values, batch in zip(origins, flat, graph, batches, strict=True):
            rows, _ = test[origin]
            active = {rows[target]["id"] for _, target, _ in batch["edges"]}
            result[origin.isoformat()] = {
                "active_heldout_edges": sorted(active & cases.keys()),
                "queues": {},
                "ranks": {},
            }
            for mode, values in zip(MODELS, (flat_values, graph_values), strict=True):
                ordered = sorted(range(len(rows)), key=lambda i: (-values[i], rows[i]["id"]))
                ids = [rows[i]["id"] for i in ordered]
                result[origin.isoformat()]["queues"][mode] = ids[:prior.SLOTS]
                result[origin.isoformat()]["ranks"][mode] = {
                    key: rank for rank, key in enumerate(ids, 1) if key in cases and preplan(cases[key], origin)
                }
    return receipts, result


def summarize(cases, rankings, endpoint="outcome"):
    results = {}
    for key, case in cases.items():
        plan = case["plan"]
        outcome = case.get(endpoint)
        samples = [
            {
                "origin": stamp, "counts_for_horizon": {},
                "active_edge": key in item["active_heldout_edges"],
                **{mode: item["ranks"][mode][key] for mode in MODELS},
            }
            for stamp, item in rankings.items() if key in item["ranks"]["flat"]
        ]
        results[key] = {
            "source_days_before_plan": days_between(plan["day"], case["signal"]["day"]) if plan else None,
            "scored_preplan_months": samples,
            "first_alerts": {},
        }
        for horizon in HORIZONS:
            labelable = []
            for sample in samples:
                origin = date.fromisoformat(sample["origin"])
                window_end = origin + timedelta(days=horizon)
                bid_day = date.fromisoformat(outcome["day"]) if outcome else None
                eligible = bool(bid_day and origin < bid_day <= min(window_end, OUTCOME_THROUGH))
                sample["counts_for_horizon"][horizon] = eligible
                if eligible:
                    labelable.append(sample)
            results[key]["first_alerts"][horizon] = {
                mode: next((row["origin"] for row in labelable if row[mode] <= prior.SLOTS), None)
                for mode in MODELS
            }
    return results


def metrics(results):
    result = {}
    for horizon in HORIZONS:
        candidates = [key for key, row in results.items()
                      if any(m["counts_for_horizon"][horizon] for m in row["scored_preplan_months"])]
        hits = {mode: {key for key in candidates if results[key]["first_alerts"][horizon][mode]} for mode in MODELS}
        deltas = {
            key: days_between(results[key]["first_alerts"][horizon]["flat"], results[key]["first_alerts"][horizon]["graph"])
            for key in hits["flat"] & hits["graph"]
        }
        graph_exposure = [
            key for key in candidates if any(
                row["active_edge"] and row["counts_for_horizon"][horizon]
                for row in results[key]["scored_preplan_months"]
            )
        ]
        ranks = {
            key: {mode: next(row[mode] for row in results[key]["scored_preplan_months"]
                             if row["counts_for_horizon"][horizon]) for mode in MODELS}
            for key in candidates
        }
        result[horizon] = {
            "verified_bid_cases_with_preplan_window": sorted(candidates),
            "positive_edge_cases_with_preplan_window": sorted(graph_exposure),
            "hits": {mode: sorted(keys) for mode, keys in hits.items()},
            "graph_only": sorted(hits["graph"] - hits["flat"]),
            "flat_only": sorted(hits["flat"] - hits["graph"]),
            "paired_lead_gain_days": deltas,
            "median_lead_gain_days": median(deltas.values()) if deltas else None,
            "ranks_at_first_eligible_origin": ranks,
            "rank_wins": sum(item["graph"] < item["flat"] for item in ranks.values()),
            "rank_ties": sum(item["graph"] == item["flat"] for item in ranks.values()),
            "rank_losses": sum(item["graph"] > item["flat"] for item in ranks.values()),
        }
    return result


def run(cache, case_paths, output, epochs):
    pins = {path.name: sha256(path.read_bytes()).hexdigest() for path in (
        *case_paths, prior.LOCK, prior.CASES, prior.ARCHIVE, prior.FOLLOWUP,
        cache / "mdot-index.capture", Path(__file__), Path(prior.__file__),
        Path(__file__).with_name("graph_model.py"),
    )}
    cases = load_cases(case_paths)
    if not cases:
        raise ValueError("at least one reviewed candidate required")
    lock = prior.read(prior.LOCK)
    training_cases = prior.read(prior.CASES)
    ads = prior.load_ads(cache)
    ad_lookup = prior.earliest_ads(ads["records"])
    projects = prior.projects_from(lock, training_cases, ad_lookup)
    for key, case in cases.items():
        for job in case["jobs"]:
            for period in lock["years"].values():
                item = period["plan_lock"]["forecasts"].get(job)
                if item and case["plan"] and item["construction"]["as_of"] < case["plan"]["day"]:
                    raise ValueError(f"frozen baseline documents earlier programming for {key} ({job})")
    background, excluded = separate(projects, cases, training_cases, ads["records"])
    test_universe = {**background, **test_projects(cases)}
    train = {origin: snapshot(background, origin) for origin in month_ends(LAST_ORIGIN)}
    test = {origin: snapshot(test_universe, origin) for origin in month_ends(LAST_ORIGIN)}
    folds, rankings = replay(train, test, cases, epochs)
    results = summarize(cases, rankings)
    openings = summarize(cases, rankings, "opening")
    report = {
        "kind": "retrospective_reviewed_project_holdout",
        "horizon_days": HORIZONS, "trained_target_horizon_days": prior.HORIZON.days,
        "outcome_through": OUTCOME_THROUGH.isoformat(), "epochs": epochs,
        "seeds": prior.SEEDS, "slots_per_model_per_origin": prior.SLOTS,
        "background_projects": len(background), "purged_training_keys": excluded,
        "cases": cases, "folds": folds, "rankings": rankings, "results": results,
        "metrics": metrics(results),
        "bid_opening_results": openings,
        "bid_opening_metrics": metrics(openings),
        "pins": pins,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print("Publication:", report["metrics"])
    print("Opening:", report["bid_opening_metrics"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cases", type=Path, nargs="+", required=True)
    parser.add_argument("--epochs", type=int, default=25)
    args = parser.parse_args()
    run(args.cache, args.cases, args.output, args.epochs)
