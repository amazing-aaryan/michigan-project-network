"""Compare date-gated municipal bid rankings with whole-city holdouts."""

import argparse
from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

from dependency_replay import HORIZON, SLOTS, keep_relations, read, trained_relations
from multi_sector_replay import bid_dates, snapshots, training_batches
from press_sources import write_json
from weekly_replay import compare, ensemble, mondays, summarize


PROJECT_RELATION = 0
CITY_RELATION = 1
ARMS = ("flat", "project_graph", "city_graph")
FIRST = date(2018, 1, 1)
LAST = date(2025, 12, 31)
OUTCOME_LIMIT = date(2026, 6, 30)


def prepare(data, review):
    """Restrict the replay to sourced place identities and apply reviewed corrections."""
    places = {key: frozenset(value) for key, value in review["places"].items()}
    aliases = review.get("aliases", {})
    plans = data["plans"] + review["plans"]
    signals = [{**row, "project": aliases.get(row["project"], row["project"])}
               for row in data["signals"] + review["signals"]]
    for plan in plans:
        series = plan.get("series", "ann-arbor-cip")
        if series in review["plan_series_places"]:
            places.setdefault(plan["id"], frozenset(review["plan_series_places"][series]))
        if series == "egle-fy2024-draft":
            for city in review["cities_in_egle"]:
                if plan["scope"].casefold().startswith(("City of " + city + " ").casefold()):
                    places.setdefault(plan["id"], frozenset((city,)))
    for signal in signals:
        if signal.get("body") == "City Council":
            places.setdefault(signal["project"], frozenset(("Ann Arbor",)))
    for edge in review["city_edges"]:
        if edge["peer"] not in places[edge["target"]] or len(places[edge["target"]]) < 2:
            raise ValueError(f"Unverified peer membership for {edge['target']}")
    by_bid_id = {bid["id"]: bid for bid in data["bids"]}
    by_bid_id.update({bid["id"]: bid for bid in review["bids"]})
    return {
        "plans": [p for p in plans if p["id"] in places],
        "signals": [s for s in signals if s["project"] in places],
        "edges": [e for e in data["edges"] + review["city_edges"] if e["target"] in places],
        "bids": [b for b in by_bid_id.values() if b["project"] in places],
    }, places


def fold_inputs(data, places, held_out):
    train_ids = {key for key, cities in places.items() if cities.isdisjoint(held_out)}
    test_ids = {key for key, cities in places.items() if cities <= held_out}
    excluded = set(places) - train_ids - test_ids

    def subset(identities):
        fields = {"plans": "id", "signals": "project", "edges": "target", "bids": "project"}
        return {field: [row for row in data[field] if row[key] in identities] for field, key in fields.items()}

    return subset(train_ids), subset(test_ids), excluded


def dated_outcomes(bids):
    """Use at most one first retained dated notice per exact project."""
    first = {}
    for identity, candidates in bid_dates(bids, "advertised").items():
        eligible = [
            row for row in candidates
            if str(row.get("notice_round", "")).lower() not in {"rebid", "readvertisement", "re-advertisement"}
        ]
        if eligible:
            first[identity] = [min(eligible, key=lambda row: (row["day"], row["id"]))]
    return defaultdict(list, first)


def frames(data, origins, places, peer_records=()):
    # Reuse the established cutoff and feature construction. Build shared
    # relationship nodes separately so a peer is represented once per origin.
    result = snapshots({**data, "edges": []}, bid_dates(data["bids"], "closing"), origins)
    for origin, (rows, batch) in result.items():
        eligible = {row["id"]: index for index, row in enumerate(rows)}
        seen = {}
        active_peers = defaultdict(list)
        for row in rows:
            involved = places[row["id"]]
            if len(involved) == 1:
                active_peers[next(iter(involved))].append(row)
        batch["peer_context_nodes"] = []
        stamp = (origin - timedelta(days=1)).isoformat()
        for edge in sorted(data["edges"], key=lambda row: row["day"]):
            if edge["target"] not in eligible or edge["day"] > stamp:
                continue
            kind = edge["relation"]
            key = (kind, edge["source"])
            if key not in seen:
                age = min(((origin - timedelta(days=1)) - date.fromisoformat(edge["day"])).days, 730) / 730
                seen[key] = len(batch["features"])
                peer_rows = active_peers[edge["peer"]] if kind == CITY_RELATION else []
                context = [row for row in peer_records if kind == CITY_RELATION and row["city"] == edge["peer"]
                           and row["day"] <= stamp <= row["through"]]
                peer_plans = sum(row["plan"] for row in peer_rows)
                peer_plans += sum(row["kind"] == "plan" for row in context)
                peer_signals = {tag: sum(signal["kind"] == tag for row in peer_rows for signal in row["signals"])
                                + sum(row["kind"] == tag for row in context)
                                for tag in ("minutes", "news")}
                batch["features"].append([0., 1., min(peer_plans, 10) / 10, 0., 0., 0.,
                                          min(peer_signals["minutes"], 5) / 5, min(peer_signals["news"], 5) / 5,
                                          age, float(kind == CITY_RELATION)])
                if peer_rows or context:
                    batch["peer_context_nodes"].append(seen[key])
            triple = (seen[key], eligible[edge["target"]], kind)
            if triple not in batch["edges"]:
                batch["edges"].append(triple)
    return result


def scored_queues(train, test, train_ads, epochs):
    by_quarter = defaultdict(list)
    for day, (rows, batch) in test.items():
        if rows:
            quarter = date(day.year, 1 + 3 * ((day.month - 1) // 3), 1)
            by_quarter[quarter].append((day, rows, batch))
    queues, trace = {}, {}
    for quarter, entries in sorted(by_quarter.items()):
        # A connected source node can fan out, so pad labels by node count.
        batches, positives = training_batches(train, train_ads, quarter - timedelta(days=1))
        for batch in batches:
            batch["labels"] = (batch["labels"] + [None] * len(batch["features"]))[:len(batch["features"])]
        if len(positives) < 2 or not any(0 in batch["labels"] for batch in batches):
            continue
        seen = trained_relations(batches)
        inputs = [batch for _, _, batch in entries]
        available = {tag for batch in inputs for _, _, tag in batch["edges"]}
        flat = ensemble(batches, inputs, "flat", epochs)
        scores = {"flat": flat}
        graph_scores = {frozenset(): flat}
        for arm, allow in (("project_graph", {PROJECT_RELATION}), ("city_graph", {PROJECT_RELATION, CITY_RELATION})):
            types = frozenset(seen & allow & available)
            if types not in graph_scores:
                graph_scores[types] = ensemble(keep_relations(batches, types), keep_relations(inputs, types), "graph", epochs)
            scores[arm] = graph_scores[types]
        for idx, (day, rows, batch) in enumerate(entries):
            queues[day] = {
                arm: [rows[j]["id"] for j in sorted(range(len(rows)), key=lambda j: (-scores[arm][idx][j], rows[j]["id"]))[:SLOTS]]
                for arm in ARMS
            }
            trace[day] = {"cutoff": (quarter - timedelta(days=1)).isoformat(),
                          "training_bids": len(positives), "trained_relations": sorted(seen),
                          "city_edges": sum(tag == CITY_RELATION for _, _, tag in batch["edges"]),
                          "city_edges_with_peer_context": sum(src in batch["peer_context_nodes"]
                                                              for src, _, _ in batch["edges"])}
    return queues, trace


def outcomes_for_queues(queues, ads, first_plan, horizon):
    hits = {arm: {} for arm in ARMS}
    for day, by_arm in sorted(queues.items()):
        if day + horizon > OUTCOME_LIMIT:
            continue
        for arm, identities in by_arm.items():
            for identity in identities:
                for bid in ads[identity]:
                    lead = (date.fromisoformat(bid["day"]) - day).days
                    if 0 < lead <= horizon.days:
                        hits[arm].setdefault(bid["id"], {
                            "project": identity, "origin": day.isoformat(), "bid_day": bid["day"],
                            "lead_days": lead, "first_matched_plan": first_plan.get(identity),
                            "advertisement": bid["advertisement"],
                        })
    plan_days = {key: row["first_matched_plan"] for values in hits.values() for key, row in values.items()
                 if row["first_matched_plan"]}
    scored = [pools for day, pools in queues.items() if day + horizon <= OUTCOME_LIMIT]
    return {"summary": summarize(hits, plan_days), "hits": hits, "scored_weeks": len(scored),
            "slots_per_arm": sum(len(pools["flat"]) for pools in scored),
            "city_graph_vs_flat": compare(hits, "city_graph", "flat"),
            "city_graph_vs_project_graph": compare(hits, "city_graph", "project_graph")}


def run(archive, review, epochs):
    data, places = prepare(archive, review)
    cohorts = [set(group) for group in review["holdouts"]]
    if sum(map(len, cohorts)) != len(set().union(*cohorts)):
        raise ValueError("Holdout groups must be disjoint")
    first_plan = {}
    for row in sorted(data["plans"], key=lambda plan: plan["day"]):
        # Use the earlier documented date where formal action predates the
        # archive's conservative public-availability date.
        plan_day = min(row.get("plan_entered_on", row["day"]), row["day"])
        first_plan[row["id"]] = min(first_plan.get(row["id"], plan_day), plan_day)
    for row in review.get("planning_benchmarks", []):
        identity, plan_day = row["project"], row["day"]
        first_plan[identity] = min(first_plan.get(identity, plan_day), plan_day)
    weeks = list(mondays(FIRST, LAST))
    train_days = [date(year, month, 1) for year in range(2017, 2026) for month in range(1, 13)]
    reports, overall = [], {180: {arm: {} for arm in ARMS}, 365: {arm: {} for arm in ARMS}}
    city_projects = {row["target"] for row in review["city_edges"]}
    peer_records = review.get("peer_records", [])
    for held_out in cohorts:
        train, test, excluded = fold_inputs(data, places, held_out)
        test_ads = dated_outcomes(test["bids"])
        train_peers = [row for row in peer_records if row["city"] not in held_out]
        test_peers = [row for row in peer_records if row["city"] in held_out]
        scores, trace = scored_queues(frames(train, train_days, places, train_peers),
                                      frames(test, weeks, places, test_peers), dated_outcomes(train["bids"]), epochs)
        if any(len({len(picks) for picks in pools.values()}) != 1 for pools in scores.values()):
            raise ValueError("Unequal alert capacity")
        campaign = {"held_out": sorted(held_out), "straddling_projects_removed": sorted(excluded),
                    "eligible_test_project_ids": sorted({p["id"] for p in test["plans"]}
                                                        | {s["project"] for s in test["signals"]}),
                    "dated_outcomes": len(test_ads), "compared_weeks": len(scores),
                    "scored_slots_per_arm": sum(len(picks["flat"]) for picks in scores.values()),
                    "city_edge_weeks": sum(row["city_edges"] > 0 for row in trace.values()),
                    "supported_city_edge_weeks": sum(row["city_edges"] > 0 and CITY_RELATION in row["trained_relations"]
                                                     for row in trace.values()),
                    "supported_peer_context_weeks": sum(row["city_edges_with_peer_context"] > 0
                                                         and CITY_RELATION in row["trained_relations"]
                                                         for row in trace.values()),
                    "cross_city_outcomes": {key: values[0] for key, values in test_ads.items() if key in city_projects},
                    "schedule": {day.isoformat(): {"queues": picks, **trace[day]} for day, picks in scores.items()},
                    "windows": {}}
        for days, hits in overall.items():
            result = outcomes_for_queues(scores, test_ads, first_plan, timedelta(days=days))
            campaign["windows"][str(days)] = result
            for arm in ARMS:
                if hits[arm].keys() & result["hits"][arm].keys():
                    raise ValueError("Bid appears in multiple holdouts")
                hits[arm].update(result["hits"][arm])
        print("Held out", ", ".join(sorted(held_out)), campaign["compared_weeks"], "weeks,", campaign["supported_city_edge_weeks"], "with trained city edges", flush=True)
        reports.append(campaign)
    summaries = {}
    for days, hits in overall.items():
        plan_days = {key: row["first_matched_plan"] for values in hits.values() for key, row in values.items()
                     if row["first_matched_plan"]}
        city_hits = {arm: {key: row for key, row in values.items() if row["project"] in city_projects}
                     for arm, values in hits.items()}
        summaries[str(days)] = {"all": summarize(hits, plan_days), "cross_city_only": summarize(city_hits, plan_days),
                                "city_graph_vs_flat": compare(hits, "city_graph", "flat"),
                                "city_graph_vs_project_graph": compare(hits, "city_graph", "project_graph"),
                                "city_only_vs_project_graph": compare(city_hits, "city_graph", "project_graph")}
    return {"epochs": epochs, "alerts_per_week_per_split": SLOTS, "folds": reports, "summary": summaries}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=25)
    args = parser.parse_args()
    result = run(read(args.archive), read(args.review), args.epochs)
    result["inputs"] = {path.name: sha256(path.read_bytes()).hexdigest() for path in (args.archive, args.review)}
    write_json(args.output, result)
