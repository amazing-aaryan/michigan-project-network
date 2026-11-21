"""Replay verified Michigan dependencies against a frozen road-plan candidate pool."""

from __future__ import annotations

import argparse
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import log1p
from pathlib import Path
import re
from statistics import median

from graph_model import fit_predict

REPO = Path(__file__).resolve().parents[1]
RUNS = REPO / "michigan-dependency-backtest" / "live-runs"
LOCK = RUNS / "six-year-archive" / "SIX-YEAR-LOCK.json"
FOLLOWUP = RUNS / "rebuild-2026-11-21" / "ADS-CUTOFF.json"
CASES = Path(__file__).with_name("dependency-study") / "cases.json"
ARCHIVE = REPO / "michigan-rolling-backtest" / "archive.py"
HORIZON = timedelta(days=180)
SLOTS = 5
SEEDS = (41, 42, 43)
ARMS = ("plan", "flat", "graph")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_ads(cache):
    spec = spec_from_file_location("archived_mi_ads", ARCHIVE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    archive = module.load(cache, list(range(2017, 2026)))
    # Ads for early 2026 lettings complete the 2025 forecast horizons.
    for row in read(FOLLOWUP)["advertisements"]:
        if "2026-01-01" <= row["day"] <= "2026-08-07":
            archive["records"].append({
                **row, "ad_url": row["evidence"]["final_url"],
            })
    return archive


def earliest_ads(rows):
    by_job = defaultdict(list)
    for row in rows:
        if row["ad_day"] and row["ad_date_basis"] == "advertised":
            for job in row["jobs"]:
                by_job[job].append(row)
    return {
        job: min(ads, key=lambda row: (row["ad_day"], row["contract"]))
        for job, ads in by_job.items()
    }


def projects_from(lock, cases, ads):
    reviews_by_job = {}
    projects = {}
    for case in cases:
        if case["id"] in projects or any(job in reviews_by_job for job in case["jobs"]):
            raise ValueError(f"duplicate reviewed case or JobNet identity: {case['id']}")
        plan = case["plan"]
        outcome = case["outcome"]
        if outcome and date.fromisoformat(case["signal"]["day"]) >= date.fromisoformat(outcome["day"]):
            raise ValueError(f"no pre-bid signal: {case['id']}")
        projects[case["id"]] = {**case, "plans": [plan] if plan else []}
        for job in case["jobs"]:
            reviews_by_job[job] = case["id"]

    for period in lock["years"].values():
        snapshot = period["plan_lock"]
        for job, forecast in snapshot["forecasts"].items():
            plan = forecast["construction"]
            if plan["as_of"] > snapshot["cutoff"] or plan["phase"] != "CON":
                raise ValueError(f"invalid construction lock row: {job}")
            outcome = ads.get(job)
            key = reviews_by_job.get(job, job)
            if key not in projects:
                projects[key] = {
                    "id": key, "scope": plan["scope"], "plans": [], "signal": None,
                    "outcome": None if not outcome else {
                        "day": outcome["ad_day"], "id": outcome["contract"],
                        "url": outcome["ad_url"], "page": outcome["ad_page"],
                        "basis": "printed Date Advertised, exact JobNet ID",
                    },
                }
            projects[key]["plans"].append({
                "day": snapshot["cutoff"], "document_day": plan["as_of"],
                "cost": plan["plan_cost"], "construction_year": plan["year"],
                "scheduled_let": plan.get("scheduled_let"),
                "source": plan["source"], "page": plan["page"],
                "plan_score": forecast["score"]["plan"], "scope": plan["scope"],
            })
    return projects


def snapshot(projects, origin):
    stamp = origin.isoformat()
    rows, features, edges = [], [], []
    sources = []
    for key, project in sorted(projects.items()):
        outcome = project["outcome"]
        if outcome and outcome["day"] <= stamp:
            continue
        plans = [item for item in project["plans"] if item["day"] <= stamp]
        plan = max(plans, key=lambda item: (item["day"], item.get("document_day", item["day"]))) if plans else None
        public_signal = project["signal"]
        signal = public_signal if public_signal and public_signal["day"] <= stamp else None
        if not plan and not signal:
            continue
        latest = max(item["day"] for item in (plan, signal) if item)
        if (origin - date.fromisoformat(latest)).days > 730 and not (
            plan and (plan.get("construction_year") or 0) >= origin.year
        ):
            continue
        scheduled = plan.get("scheduled_let") if plan else None
        fiscal = plan.get("construction_year") if plan else None
        cost = (plan.get("cost") or 0) if plan else 0
        due = (date.fromisoformat(scheduled) - origin).days - 28 if scheduled else None
        age = (origin - date.fromisoformat(latest)).days
        signal_age = (origin - date.fromisoformat(signal["day"])).days if signal else 0
        scope = (plan.get("scope", project["scope"]) if plan else project["scope"]).lower()
        features.append([
            1.0, 0.0, float(bool(plan)), float(bool(signal)),
            min(age, 730) / 730, min(signal_age, 730) / 730,
            max(-365, min(due, 365)) / 365 if due is not None else 0,
            float(due is not None), max(-3, min(fiscal - origin.year, 3)) / 3 if fiscal else 0,
            float(bool(fiscal)), log1p(max(cost, 0)) / 20,
            float(bool(re.search(r"reconstruct|widen|design-build", scope))),
            float("bridge" in scope),
        ])
        if signal:
            sources.append((len(rows), project["relation"], signal_age))
        rows.append({
            "id": key, "plan": plan, "signal": signal, "outcome": outcome,
            "priority": (
                abs(due) if due is not None else 365,
                -(plan.get("plan_score", 0) if plan else 0), -cost, key,
            ),
        })
    for target, relation, age in sources:
        # A verified source project is a node with evidence age, never a bid candidate.
        edges.append((len(features), target, relation))
        features.append([0.0, 1.0, 0.0, 0.0, min(age, 730) / 730, *([0.0] * 8)])
    return rows, {"features": features, "edges": edges}


def label(row, origin, known_by):
    outcome = row["outcome"]
    if outcome and outcome["day"] <= known_by.isoformat():
        return int(origin < date.fromisoformat(outcome["day"]) <= origin + HORIZON)
    return None


def build_training(snapshots, cutoff):
    batches, positives, edge_positives = [], set(), set()
    for origin, (rows, batch) in snapshots.items():
        if origin + HORIZON > cutoff:
            break
        labels = [label(row, origin, cutoff) for row in rows]
        if 0 not in labels and 1 not in labels:
            continue
        positives.update(row["outcome"]["id"] for row, value in zip(rows, labels, strict=True) if value == 1)
        edge_positives.update(rows[target]["id"] for _, target, _ in batch["edges"] if labels[target] == 1)
        batches.append({**batch, "labels": labels + [None] * len(batch["edges"])})
    return batches, positives, edge_positives


def trained_relations(train):
    return {
        relation for batch in train for _, target, relation in batch["edges"]
        if batch["labels"][target] == 1
    }


def keep_relations(batches, relations):
    return [
        {**batch, "edges": [edge for edge in batch["edges"] if edge[2] in relations]}
        for batch in batches
    ]


def fit_folds(snapshots, epochs):
    quarters = defaultdict(list)
    for origin, (rows, _) in snapshots.items():
        if rows:
            quarter_start = date(origin.year, 1 + 3 * ((origin.month - 1) // 3), 1)
            quarters[quarter_start - timedelta(days=1)].append(origin)
    predictions, stats = {}, {}
    for cutoff, origins in quarters.items():
        train, positives, edge_positives = build_training(snapshots, cutoff)
        test = [snapshots[origin][1] for origin in origins]
        relations = trained_relations(train)
        fit = len(positives) >= 2 and any(0 in batch["labels"] for batch in train)
        stats[cutoff.isoformat()] = {
            "fit": fit, "origins": [origin.isoformat() for origin in origins],
            "train_months": len(train), "train_positive_contracts": len(positives),
            "train_positive_edge_cases": sorted(edge_positives),
            "trained_relations": sorted(relations),
            "test_edge_instances": sum(len(batch["edges"]) for batch in test),
            "test_active_edge_instances": sum(
                edge[2] in relations for batch in test for edge in batch["edges"]
            ) if fit else 0,
            "test_edge_cases": sorted({
                snapshots[day][0][target]["id"] for day in origins
                for _, target, _ in snapshots[day][1]["edges"]
            }),
            "test_positive_edge_cases": sorted({
                snapshots[day][0][target]["id"] for day in origins
                for _, target, _ in snapshots[day][1]["edges"]
                if label(snapshots[day][0][target], day, day + HORIZON) == 1
            }),
        }
        if not fit:
            continue
        predictions.update({origin: {} for origin in origins})
        for arm in ARMS[1:]:
            if arm == "graph" and not relations:
                for origin in origins:
                    predictions[origin][arm] = predictions[origin]["flat"]
                continue
            arm_train = keep_relations(train, relations) if arm == "graph" else train
            arm_test = keep_relations(test, relations) if arm == "graph" else test
            runs = [fit_predict(arm_train, arm_test, arm, seed=seed, epochs=epochs) for seed in SEEDS]
            for origin, scores in zip(origins, zip(*runs, strict=True), strict=True):
                predictions[origin][arm] = [sum(values) / len(SEEDS) for values in zip(*scores, strict=True)]
        print(cutoff, len(train), len(positives), "positive edge cases:", len(edge_positives), flush=True)
    return predictions, stats


def score(snapshots, predictions):
    hits = {arm: {} for arm in ARMS}
    slots = Counter()
    queues = {}
    yearly = defaultdict(lambda: {arm: {"slots": 0, "hits": set()} for arm in ARMS})
    for origin, scores in predictions.items():
        rows, _ = snapshots[origin]
        stamp = origin.isoformat()
        order = sorted((i for i, row in enumerate(rows) if row["plan"]), key=lambda i: rows[i]["priority"])
        selections = {"plan": order[:SLOTS]}
        for arm, values in scores.items():
            selections[arm] = sorted(range(len(rows)), key=lambda i: (-values[i], rows[i]["id"]))[:SLOTS]
        queues[stamp] = {}
        for arm, picks in selections.items():
            queues[stamp][arm] = [rows[i]["id"] for i in picks]
            slots[arm] += len(picks)
            yearly[origin.year][arm]["slots"] += len(picks)
            for i in picks:
                row = rows[i]
                if label(row, origin, origin + HORIZON) != 1:
                    continue
                outcome = row["outcome"]
                yearly[origin.year][arm]["hits"].add(outcome["id"])
                hits[arm].setdefault(outcome["id"], {
                    **outcome, "origin": stamp, "project": row["id"],
                    "lead_days": (date.fromisoformat(outcome["day"]) - origin).days,
                    "had_plan": bool(row["plan"]), "had_edge": bool(row["signal"]),
                })
    by_year = {
        year: {arm: {"slots": values["slots"], "hits": len(values["hits"])} for arm, values in arms.items()}
        for year, arms in yearly.items()
    }
    return hits, dict(slots), by_year, queues


def paired_days(hits, right):
    return {
        key: hits["graph"][key]["lead_days"] - hits[right][key]["lead_days"]
        for key in sorted(hits["graph"].keys() & hits[right].keys())
    }


def run(cache, output, epochs):
    pins = {path.name: sha256(path.read_bytes()).hexdigest() for path in (
        LOCK, FOLLOWUP, CASES, ARCHIVE, Path(__file__), Path(__file__).with_name("graph_model.py"),
        cache / "mdot-index.capture",
    )}
    archive = load_ads(cache)
    cases = read(CASES)
    ads = earliest_ads(archive["records"])
    projects = projects_from(read(LOCK), cases, ads)
    snapshots = {}
    for year in range(2018, 2026):
        for month in range(1, 13):
            origin = date(year, month, monthrange(year, month)[1])
            snapshots[origin] = snapshot(projects, origin)
    predictions, folds = fit_folds(snapshots, epochs)
    hits, slots, yearly, queues = score(snapshots, predictions)
    comparisons = {}
    for control in ARMS[:2]:
        days = paired_days(hits, control)
        comparisons[control] = {
            "earlier": sum(value > 0 for value in days.values()),
            "same": sum(value == 0 for value in days.values()),
            "later": sum(value < 0 for value in days.values()),
            "median_paired_lead_gain_days": median(days.values()) if days else None,
            "paired_lead_gain_days": days,
            "graph_only": sorted(hits["graph"].keys() - hits[control].keys()),
            "control_only": sorted(hits[control].keys() - hits["graph"].keys()),
        }
    for case in cases:
        outcome = case["outcome"]
        if outcome:
            case["first_hits"] = {
                arm: hits[arm].get(outcome["id"], {}).get("origin") for arm in ARMS
            }
            case["plan_days_to_ad"] = (
                date.fromisoformat(outcome["day"]) - date.fromisoformat(case["plan"]["day"])
            ).days
            case["signal_days_to_ad"] = (
                date.fromisoformat(outcome["day"]) - date.fromisoformat(case["signal"]["day"])
            ).days
    payload = {
        "scope": "Historical diagnostic on reviewed dependencies with a frozen, incomplete plan roster.",
        "origins": len(snapshots), "scored_origins": len(predictions),
        "candidate_projects": len(projects), "budget_per_origin": SLOTS,
        "horizon_days": HORIZON.days, "seeds": SEEDS, "epochs": epochs,
        "label": "First retained dated public bid invitation. Unknown job matches masked for training.",
        "archive_ad_rows": len(archive["records"]),
        "archive_ad_coverage": dict(Counter(
            f'{row["day"][:4]} {row["status"]}' for row in archive["sources"] if row["kind"] == "ads"
        )),
        "followup_2026_lettings": sorted({row["day"] for row in archive["records"] if row["day"].startswith("2026")}),
        "historical_ad_receipts": [
            row for row in archive["sources"] if row["kind"] == "ads"
        ],
        "folds": folds, "slots": slots, "yearly": yearly, "comparisons": comparisons,
        "hits": hits, "cases": cases, "queues": queues,
        "pins": pins,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    for arm in ARMS:
        print(arm, len(hits[arm]), slots.get(arm, 0), flush=True)
    print({key: {metric: value[metric] for metric in ("earlier", "same", "later")}
           for key, value in comparisons.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive_cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=25)
    args = parser.parse_args()
    run(args.archive_cache, args.output, args.epochs)
