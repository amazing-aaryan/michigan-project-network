"""Replay weekly bids from date-gated Michigan public procurement archives."""

import argparse
from collections import defaultdict
from datetime import date, timedelta
from math import log1p
from pathlib import Path

from dependency_replay import ARMS, HORIZON, SLOTS, keep_relations, read, trained_relations
from press_sources import write_json
from weekly_replay import compare, ensemble, mondays, summarize


def bid_dates(bids, endpoint):
    outcomes = defaultdict(list)
    for row in bids:
        if endpoint == "advertised" and row["advertisement"] is None:
            continue
        day = row["advertisement"]["day"] if endpoint == "advertised" else row["close"]
        outcomes[row["project"]].append({**row, "day": day})
    return outcomes


def group(items, key):
    result = defaultdict(list)
    for item in items:
        result[item[key]].append(item)
    return result


def snapshots(data, outcomes, origins):
    series = defaultdict(list)
    for plan in data["plans"]:
        series[plan.get("series", "ann-arbor-cip")].append(plan)
    versions = [group(plans, "day") for plans in series.values()]
    signals = group(data["signals"], "project")
    edges = group(data["edges"], "target")
    result = {}
    for origin in origins:
        before = origin - timedelta(days=1)
        stamp = before.isoformat()
        plan_by_id = {}
        for archive in versions:
            known_version = max((day for day in archive if day <= stamp), default=None)
            current = {row["id"]: row for row in archive.get(known_version, [])}
            if plan_by_id.keys() & current.keys():
                raise ValueError("A project belongs to multiple active plan series")
            plan_by_id.update(current)
        rows, features, messages = [], [], []
        for identity in sorted(plan_by_id.keys() | signals.keys()):
            plan = plan_by_id.get(identity)
            notes = [s for s in signals[identity] if s["kind"] == "minutes" and s["day"] <= stamp
                     and (before - date.fromisoformat(s["day"])).days <= 730]
            news = [s for s in signals[identity] if s["kind"] == "news" and s["day"] <= stamp
                    and (before - date.fromisoformat(s["day"])).days <= 730]
            fiscal_year = before.year + int(before.month >= (plan or {}).get("fiscal_start_month", 7))
            funding = {int(year): amount for year, amount in (plan or {}).get("funds", {}).items()}
            next_year = min((year for year in funding if year >= fiscal_year), default=None)
            if next_year is None and not notes and not news:
                continue
            if any((ad["advertisement"] or {}).get("day", ad.get("public_by", ad["day"])) <= stamp
                   for ad in outcomes.get(identity, [])):
                continue
            money = funding.get(next_year, 0)
            gap = next_year - fiscal_year if next_year is not None else 9
            evidence = max([*notes, *news], key=lambda item: item["day"], default=None)
            row = {"id": identity, "priority": (gap, -money, identity), "plan": next_year is not None,
                   "sector": plan["sector"] if plan else (evidence or {}).get("sector", "Other municipal capital"),
                   "signals": [*notes, *news], "scope": plan["scope"] if plan else (evidence or {}).get("scope", identity)}
            current = before - date.fromisoformat(evidence["day"]) if evidence else None
            features.append([
                1., 0., float(row["plan"]), min(gap, 5) / 5, log1p(money) / 20,
                float(fiscal_year == next_year), min(len(notes), 5) / 5, min(len(news), 5) / 5,
                current.days / 730 if current is not None else 1., float(evidence is not None),
            ])
            for edge in edges[identity]:
                if edge["day"] <= stamp:
                    age = (before - date.fromisoformat(edge["day"])).days
                    messages.append((len(rows), edge["relation"], min(age, 730) / 730))
            rows.append(row)
        triples = []
        for target, relation, age in messages:
            triples.append((len(features), target, relation))
            features.append([0., 1., 0., 0., 0., 0., 0., 0., age, 0.])
        result[origin] = rows, {"features": features, "edges": triples}
    return result


def training_batches(origin_data, outcomes, cutoff):
    training = []
    positives = set()
    for origin, (rows, features) in origin_data.items():
        if origin + HORIZON > cutoff or not rows:
            continue
        labels = []
        for row in rows:
            matured = [ad for ad in outcomes[row["id"]] if ad["day"] <= cutoff.isoformat()]
            inside = [ad for ad in matured if origin < date.fromisoformat(ad["day"]) <= origin + HORIZON]
            labels.append(int(bool(inside)) if matured else None)
            positives.update(ad["id"] for ad in inside)
        if any(label is not None for label in labels):
            training.append({**features, "labels": labels + [None] * len(features["edges"])})
    return training, positives


def fit(outcomes, train_data, test_data, epochs):
    queues = {}
    folds = {}
    for year in range(2018, 2026):
        cutoff = date(year - 1, 12, 31)
        batches, positives = training_batches(train_data, outcomes, cutoff)
        test = [(day, rows, features) for day, (rows, features) in test_data.items()
                if day.year == year and any(row["plan"] for row in rows)]
        trainable = bool(len(positives) >= 2 and any(0 in batch["labels"] for batch in batches))
        relations = trained_relations(batches) if trainable else set()
        active_days = sum(any(edge[2] in relations for edge in batch["edges"]) for _, _, batch in test)
        folds[year] = {"weeks_with_plans": len(test), "earlier_positives": len(positives),
                       "fit": trainable, "active_graph_weeks": active_days}
        if not test:
            continue
        test_batches = [batch for _, _, batch in test]
        flat = ensemble(batches, test_batches, "flat", epochs) if trainable else None
        graph = ensemble(keep_relations(batches, relations), keep_relations(test_batches, relations),
                         "graph", epochs) if active_days else flat
        for index, (day, rows, _) in enumerate(test):
            plan = sorted((row for row in rows if row["plan"]), key=lambda row: row["priority"])[:SLOTS]
            by_score = {}
            for arm, values in (("flat", flat), ("graph", graph)):
                if values is not None:
                    scored = zip(rows, values[index][:len(rows)], strict=True)
                    by_score[arm] = [r for r, _ in sorted(scored, key=lambda pair: (-pair[1], pair[0]["id"]))[:len(plan)]]
            queues[day] = {"plan": plan, **by_score}
        print("Replay", year, folds[year], flush=True)
    return queues, folds


def score(queues, outcomes, endpoint):
    hits = {arm: {} for arm in ARMS}
    annual = defaultdict(lambda: {arm: set() for arm in ARMS})
    for day, ranked in sorted(queues.items()):
        if len(ranked) != len(ARMS):
            continue
        for arm, rows in ranked.items():
            for row in rows:
                for bid in outcomes[row["id"]]:
                    lead = (date.fromisoformat(bid["day"]) - day).days
                    if not 0 < lead <= HORIZON.days:
                        continue
                    annual[day.year][arm].add(bid["id"])
                    hits[arm].setdefault(bid["id"], {
                        "origin": day.isoformat(), "bid_day": bid["day"], "lead_days": lead,
                        "sector": row["sector"], "scope": bid["scope"], "id": bid["id"],
                        "project": row["id"],
                        "county": bid.get("county", "Washtenaw"),
                        "advertisement": bid["advertisement"], "index": bid["index"],
                        "signals": row["signals"], "had_plan": row["plan"],
                    })
    return {"endpoint": endpoint, "summary": summarize(hits), "hits": hits,
            "distinct_projects": {arm: len({hit["project"] for hit in rows.values()}) for arm, rows in hits.items()},
            "annual": {str(year): {arm: len(ids) for arm, ids in by_arm.items()} for year, by_arm in annual.items()},
            "flat_vs_plan": compare(hits, "flat", "plan"), "graph_vs_flat": compare(hits, "graph", "flat")}


def run(data, output, epochs):
    results = {}
    # Monthly training origins, Monday evaluation origins. Retraining is annual.
    train = [date(year, month, 1) for year in range(2017, 2026) for month in range(1, 13)]
    weeks = list(mondays())
    outcomes = bid_dates(data["bids"], "closing")
    frames = snapshots(data, outcomes, sorted(set(train + weeks)))
    queues, folds = fit(outcomes, {day: frames[day] for day in train},
                        {day: frames[day] for day in weeks}, epochs)
    comparable = {day: ranked for day, ranked in queues.items() if len(ranked) == len(ARMS)}
    for endpoint in ("advertised", "closing"):
        outcomes = bid_dates(data["bids"], endpoint)
        reports = score(queues, outcomes, endpoint)
        # Provide the plan baseline even in periods without enough labels to fit
        # enriched arms. The three-arm metrics are restricted to comparable weeks.
        plan_only = {day: {arm: ranks["plan"] for arm in ARMS} for day, ranks in queues.items()}
        reports["plans_on_all_eligible_weeks"] = score(plan_only, outcomes, endpoint)["summary"]["plan"]
        reports["attempted_weeks"] = len(weeks)
        reports["compared_weeks"] = len(comparable)
        reports["slots_per_arm"] = sum(len(ranks["plan"]) for ranks in comparable.values())
        results[endpoint] = reports
    write_json(output, {"scope": data.get("scope", "Ann Arbor municipal non-road capital and scoped text leads"),
                        "archive": data["summary"], "endpoints": results, "epochs": epochs,
                        "training_endpoint": "listed closing date",
                        "folds": folds, "queues": {
                            day.isoformat(): {arm: [r["id"] for r in rows] for arm, rows in ranks.items()}
                            for day, ranks in queues.items()
                        }})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=25)
    args = parser.parse_args()
    run(read(args.input), args.output, args.epochs)
