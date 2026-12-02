"""Score equal-capacity Monday road-bid queues on the retained historical records."""

import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import median

import dependency_replay as regional
from evidence_replay import (
    KINDS, SEEDS, active_graph, admit_press, attach_press, distinct, features, matched, old_tools,
)
from graph_model import fit_predict
from press_sources import write_json

HERE = Path(__file__).resolve().parent
RUNS = regional.RUNS
REBUILD = RUNS / "rebuild-2026-11-21"
LOCAL = REBUILD / "legacy" / "monthly-eight-years"
MEDIA = REBUILD / "media"
GRAPH = RUNS.parent / "network" / "reviewed-relationships.json"
LINKS = HERE.parent / "michigan-meeting-backtest" / "REVIEWED-LINKS.json"
FIRST = date(2018, 1, 1)
LAST = date(2025, 12, 31)
HORIZON = timedelta(days=180)
SLOTS = 5


def mondays(first=FIRST, last=LAST):
    day = first + timedelta(days=(-first.weekday()) % 7)
    while day <= last:
        yield day
        day += timedelta(days=7)


def new_hits(legacy, snapshots, queues):
    hits = {arm: {} for arm in ("plan", "plan_model", "text", "graph")}
    years = {str(year): {arm: set() for arm in hits} for year in range(2018, 2026)}
    slots = {str(year): Counter() for year in range(2018, 2026)}
    for origin, arms in sorted(queues.items()):
        cohort = snapshots[origin]
        for arm, picks in arms.items():
            slots[str(origin.year)][arm] += len(picks)
            for candidate in picks:
                project = cohort["nodes"][candidate]
                for ad in cohort["outcomes"][project["id"]]:
                    if not legacy.covered_label(ad, origin):
                        continue
                    identity = ad["base_id"]
                    years[str(origin.year)][arm].add(identity)
                    hits[arm].setdefault(identity, {
                        "origin": origin.isoformat(), "ad_day": ad["ad_day"],
                        "lead_days": (ad["_ad"] - origin).days,
                        "project": project["names"][0], "id": project["id"],
                        "source": ad["ad_url"], "page": ad["ad_page"],
                        "date_basis": ad["ad_date_basis"], "had_plan": bool(project["plan"]),
                        "notes": [note["id"] for note in project["events"]],
                        "news": [item["id"] for item in project["press"]],
                    })
    return hits, {year: {arm: len(bids) for arm, bids in arms.items()} for year, arms in years.items()}, slots


def compare(hits, challenger, baseline):
    left, right = hits[challenger], hits[baseline]
    deltas = {key: left[key]["lead_days"] - right[key]["lead_days"] for key in sorted(left.keys() & right.keys())}
    return {
        "shared": len(deltas), "earlier": sum(value > 0 for value in deltas.values()),
        "tied": sum(value == 0 for value in deltas.values()), "later": sum(value < 0 for value in deltas.values()),
        "median_gain_days": median(deltas.values()) if deltas else None,
        "added": sorted(left.keys() - right.keys()), "lost": sorted(right.keys() - left.keys()),
        "paired_days": deltas,
    }


def summarize(hits, first_plan=None):
    summary = {}
    for arm, rows in hits.items():
        days = [row["lead_days"] for row in rows.values()]
        entry = {"hits": len(rows), "median_days": median(days) if days else None,
                 "at_least_30_days": sum(day >= 30 for day in days), "at_least_90_days": sum(day >= 90 for day in days)}
        if first_plan is not None:
            entry["before_matched_plan"] = sorted(key for key, row in rows.items()
                                                 if key in first_plan and row["origin"] < first_plan[key])
            entry["no_matched_plan"] = sorted(key for key in rows if key not in first_plan)
        summary[arm] = entry
    return summary


def ensemble(train, test, mode, epochs):
    fitted = [fit_predict(train, test, mode, seed=seed, epochs=epochs) for seed in SEEDS]
    return [[sum(values) / len(SEEDS) for values in zip(*runs, strict=True)]
            for runs in zip(*fitted, strict=True)]


def ranked(values, ids, indices, limit):
    return sorted(indices, key=lambda index: (-values[index], ids[index]))[:limit]


def local_snapshots(inputs, origins, ads, links, press, graph, legacy, embeddings, normalize):
    outcome_cache = {}
    result = {}
    # Source dates are day-level. Use records dated by Sunday for a Monday queue.
    days = [origin - timedelta(days=1) for origin in origins]
    for origin, as_of, projects in zip(origins, days, legacy.slates(inputs, days), strict=True):
        rows = distinct(projects, normalize)
        attach_press(rows, press, as_of, normalize)
        outcomes = {}
        for project in rows:
            identity = project["id"]
            key = (identity, tuple((v["id"], tuple(v["names"])) for v in project["variants"]),
                   tuple(project.get("job_ids", ())))
            if key not in outcome_cache:
                outcome_cache[key] = matched(project, ads, legacy, links)
            outcomes[identity] = outcome_cache[key]
        eligible = [project for project in rows if not any(ad["_known"] <= as_of for ad in outcomes[project["id"]])]
        nodes, edges = active_graph(eligible, graph, as_of, normalize)
        plan_features = [features({**node, "events": []}, as_of, embeddings, ()) for node in nodes]
        result[origin] = {
            "eligible": len(eligible), "nodes": nodes, "outcomes": outcomes, "edges": edges,
            "plan_indices": [i for i, node in enumerate(eligible) if node["plan"]],
            "plan_features": plan_features,
            "text_features": [features(node, as_of, embeddings, KINDS) for node in nodes],
        }
    return result


def local_batch(snapshot, arm):
    return {"features": snapshot[arm + "_features"], "edges": snapshot["edges"]}


def local_run(output, epochs):
    legacy, embeddings, normalize = old_tools()
    inputs = legacy.read(LOCAL / "INPUTS.json")
    ads = legacy.corpus_ads(LOCAL)
    outcome_limit = date(2026, 6, 30)
    ads = [ad for ad in ads if ad["_known"] <= outcome_limit]
    links = legacy.read_links(LINKS)
    press, media_audit = admit_press(legacy.read(MEDIA / "PRESS-REVIEW.json"),
                                     legacy.read(MEDIA / "PRESS-ARTICLES.json"), LAST.isoformat())
    press = [record for record in press if "ann arbor" in record["geography"].lower()]
    graph = legacy.read(GRAPH)
    train_dates = list(legacy.dates(date(2015, 7, 1), LAST))
    weeks = list(mondays())
    snapshots = local_snapshots(inputs, sorted(set(train_dates + weeks)), ads, links, press,
                                graph, legacy, embeddings, normalize)
    first_plan = {}
    for source in sorted(inputs["plans"], key=lambda row: row["date"]):
        if source["phase"] != "CON" or source["status"] in {"removed", "abandoned"}:
            continue
        for _, ad in legacy.verified_ads(source, ads, links):
            first_plan.setdefault(ad["base_id"], source["date"])

    queues, fit_audit = {}, {}
    for year in range(2018, 2026):
        train_cutoff = date(year - 1, 12, 31)
        train = {"plan": [], "text": []}
        positives = {"plan": set(), "text": set()}
        positive_edges = set()
        for origin in train_dates:
            if origin + HORIZON > train_cutoff:
                break
            snapshot = snapshots[origin]
            plan_indices = set(snapshot["plan_indices"])
            if not snapshot["eligible"]:
                continue
            labels = {arm: [None] * len(snapshot["nodes"]) for arm in train}
            for index, node in enumerate(snapshot["nodes"][:snapshot["eligible"]]):
                # Ranking target is retrieval in this captured archive. Weak zeros
                # are training proxies only. They never resolve a procurement outcome.
                found = {ad["base_id"] for ad in snapshot["outcomes"][node["id"]]
                         if ad["_known"] <= train_cutoff and legacy.covered_label(ad, origin)}
                labels["text"][index] = int(bool(found))
                positives["text"].update(found)
                if index in plan_indices:
                    labels["plan"][index] = int(bool(found))
                    positives["plan"].update(found)
            positive_edges.update(relation for _, target, relation in snapshot["edges"] if labels["text"][target] == 1)
            for arm in train:
                if any(label is not None for label in labels[arm]):
                    train[arm].append({**local_batch(snapshot, arm), "labels": labels[arm]})
        days = [day for day in weeks if day.year == year and snapshots[day]["plan_indices"]]
        fitted = {arm: len(items) >= 2 for arm, items in positives.items()}
        active_edges = sum(fitted["text"] and target < snapshots[day]["eligible"] and relation in positive_edges
                           for day in days for _, target, relation in snapshots[day]["edges"])
        fit_audit[str(year)] = {"fit": fitted, "weeks": len(days), "cutoff": train_cutoff.isoformat(),
                                "positives": {arm: len(items) for arm, items in positives.items()},
                                "road_edges_available": sum(target < snapshots[day]["eligible"] for day in days
                                                            for _, target, _ in snapshots[day]["edges"]),
                                "road_edges_active": active_edges}
        if not days:
            continue
        results = {}
        for arm in train:
            if fitted[arm]:
                results[arm] = ensemble(train[arm], [local_batch(snapshots[day], arm) for day in days], "flat", epochs)
        if active_edges:
            results["graph"] = ensemble(
                regional.keep_relations(train["text"], positive_edges),
                regional.keep_relations([local_batch(snapshots[day], "text") for day in days], positive_edges),
                "graph", epochs)
        for index, day in enumerate(days):
            snapshot = snapshots[day]
            cap = min(SLOTS, len(snapshot["plan_indices"]))
            plan = snapshot["plan_indices"][:cap]
            ids = [node["id"] for node in snapshot["nodes"]]
            plan_model = ranked(results["plan"][index], ids, snapshot["plan_indices"], cap) if fitted["plan"] else plan
            text = ranked(results["text"][index], ids, range(snapshot["eligible"]), cap) if fitted["text"] else plan
            graph_queue = ranked(results["graph"][index], ids, range(snapshot["eligible"]), cap) if active_edges else text
            queues[day] = {"plan": plan, "plan_model": plan_model, "text": text, "graph": graph_queue}
        print("Ann Arbor", year, fit_audit[str(year)], flush=True)

    hits, years, slots = new_hits(legacy, snapshots, queues)
    joint_fit_queues = {day: ranks for day, ranks in queues.items()
                        if all(fit_audit[str(day.year)]["fit"].values())}
    joint_hits, _, _ = new_hits(legacy, snapshots, joint_fit_queues)
    report = {
        "scope": "Ann Arbor road-candidate archive, recorded City/SEMCOG/WATS sources",
        "attempted_weeks": len(weeks), "compared_weeks": len(queues), "horizon_days": HORIZON.days,
        "years": years, "slots": {arm: sum(y[arm] for y in slots.values()) for arm in hits},
        "slots_by_year": slots, "fits": fit_audit, "media_admission": media_audit, "media": press,
        "counts": {"source_plan_rows": len(inputs["plans"]), "source_minute_rows": len(inputs["notes"]),
                   "matched_local_media_rows": len(press), "ad_records": len(ads)},
        "summary": summarize(hits, first_plan),
        "exact_printed_date_sensitivity": summarize({arm: {key: row for key, row in records.items()
                                                     if row["date_basis"] == "advertised"}
                                                    for arm, records in hits.items()}, first_plan),
        "joint_model_fits": {"weeks": len(joint_fit_queues), "summary": summarize(joint_hits, first_plan),
                             "text_vs_plan_model": compare(joint_hits, "text", "plan_model")},
        "comparisons": {"text_vs_plan": compare(hits, "text", "plan"),
                        "graph_vs_text": compare(hits, "graph", "text")},
        "hits": hits, "first_plan_by_bid": first_plan, "epochs": epochs, "seeds": SEEDS,
        "queues": {day.isoformat(): {arm: [snapshots[day]["nodes"][i]["id"] for i in ranks]
                                    for arm, ranks in arms.items()} for day, arms in queues.items()},
        "pins": {str(file.relative_to(HERE.parent)): legacy.digest(file) for file in (
            LOCAL / "INPUTS.json", LOCAL / "OUTCOMES.json", LINKS, GRAPH, MEDIA / "PRESS-REVIEW.json",
            MEDIA / "PRESS-ARTICLES.json", Path(__file__), HERE / "evidence_replay.py", HERE / "graph_model.py")},
    }
    write_json(output, report)
    print("Ann Arbor distinct hits", {arm: len(rows) for arm, rows in hits.items()}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=25)
    args = parser.parse_args()
    local_run(args.output, args.epochs)


if __name__ == "__main__":
    main()
