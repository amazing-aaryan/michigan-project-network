"""Refit the retained Michigan ranking models at three observation horizons."""

import argparse
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import platform
from statistics import median
import sys

from sklearn import __version__ as sklearn_version
from sklearn.linear_model import LogisticRegression
import torch

HERE = Path(__file__).resolve().parent
REBUILD = HERE.parents[1] / "michigan-rebuild"
sys.path.insert(0, str(REBUILD))
import combined_replay as archive
from combined_model import EDGE_TYPES, LOCAL_DIM, digest, prepare_frames
from graph_model import fit_predict

HORIZONS = (180, 365, 730)
SEEDS = (41, 42)
EPOCHS = 12
BUDGET = 5
ARMS = ("plans_text", "same_inputs_flat", "gnn")
START = date(2021, 1, 1)
END = date(2024, 6, 30)


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def mature_batches(frames, outcomes, cutoff, horizon):
    batches = []
    labeled = set()
    notices = [set(), set()]
    for origin, (rows, raw) in frames.items():
        if origin + timedelta(days=horizon) > cutoff:
            continue
        labels = []
        for row in rows:
            outcome = outcomes.get(row["id"])
            ad_day = date.fromisoformat(outcome["day"]) if outcome else None
            label = None
            if ad_day and origin < ad_day <= cutoff:
                label = int((ad_day - origin).days <= horizon)
                notices[label].add(outcome["notice"])
                labeled.add(row["id"])
            labels.append(label)
        if any(label is not None for label in labels):
            batches.append({**raw, "labels": labels + [None] * (len(raw["features"]) - len(rows))})
    return batches, labeled, (len(notices[0]), len(notices[1]))


def neural_scores(train, validation, mode):
    receipts, predictions = [], []
    for seed in SEEDS:
        receipt = {}
        predictions.append(fit_predict(train, validation, mode, seed=seed, epochs=EPOCHS,
                                       fold_weighting=True, receipt=receipt))
        receipts.append(receipt)
    means = [[sum(per_seed) / len(SEEDS) for per_seed in zip(*batch, strict=True)]
             for batch in zip(*predictions, strict=True)]
    return means, receipts


def fit(train, snapshots):
    pairs = [(features[:LOCAL_DIM], label) for batch in train
             for features, label in zip(batch["features"], batch["labels"], strict=True)
             if label is not None]
    x, y = zip(*pairs, strict=True)
    text = LogisticRegression(C=1., class_weight="balanced", max_iter=600, random_state=41)
    text.fit(x, y)
    dates = list(snapshots)
    validation = [raw for _, raw in snapshots.values()]
    supported = {kind for batch in train for _, target, kind in batch["edges"]
                 if batch["labels"][target] is not None}
    graph_validation = [{**batch, "edges": [edge for edge in batch["edges"] if edge[2] in supported]}
                        for batch in validation]
    flat, flat_fit = neural_scores(train, validation, "flat")
    if supported:
        graph_training = [{**batch, "edges": [edge for edge in batch["edges"] if edge[2] in supported]}
                          for batch in train]
        gnn, gnn_fit = neural_scores(graph_training, graph_validation, "graph")
    else:
        gnn, gnn_fit = flat, []
    result = {}
    for index, origin in enumerate(dates):
        rows, raw = snapshots[origin]
        ids = [row["id"] for row in rows]
        plan_text = text.predict_proba([features[:LOCAL_DIM] for features in raw["features"][:len(ids)]])[:, 1]
        values = dict(zip(ARMS, [plan_text, flat[index], gnn[index]], strict=True))
        active = sorted({ids[target] for _, target, _ in graph_validation[index]["edges"]})
        slot_count = min(BUDGET, len(ids))
        picks = {}
        for arm, scores in values.items():
            selected = sorted(range(len(ids)), key=lambda i: (-scores[i], ids[i]))[:slot_count]
            picks[arm] = [{"project": ids[i], "score": float(scores[i])} for i in selected]
        result[origin.isoformat()] = {"slots": slot_count, "candidates": ids,
                                      "active_edge_targets": active, "picks": picks}
    receipt = {"plans_text_weights": digest([text.coef_.tolist(), text.intercept_.tolist()]),
               "supported_relations": sorted(supported), "flat_fits": flat_fit, "gnn_fits": gnn_fit,
               "train_sha256": digest(train), "inference_sha256": digest(validation)}
    return result, receipt


def build_lane(name, data, outcomes):
    months = [date(year, month, 1) for year in range(2017, END.year + 1)
              for month in range(1, 13) if date(year, month, 1) <= END]
    weeks = [origin for origin in archive.mondays(START, END)
             if origin + timedelta(days=max(HORIZONS)) <= archive.STOP]
    training = prepare_frames(data, months)
    validation = prepare_frames(data, weeks)
    queues = {str(horizon): {} for horizon in HORIZONS}
    fits = {str(horizon): {} for horizon in HORIZONS}
    for year in range(START.year, END.year + 1):
        cutoff = date(year - 1, 12, 31)
        inference = {day: frame for day, frame in validation.items() if day.year == year}
        for horizon in HORIZONS:
            batches, labeled, (late, within) = mature_batches(training, outcomes, cutoff, horizon)
            receipt = {"fit_cutoff": cutoff.isoformat(), "distinct_positive_ads": within,
                       "distinct_known_late_ads": late, "training_snapshots": len(batches)}
            fits[str(horizon)][str(year)] = receipt
            if within < 2 or not late or not inference:
                receipt["state"] = "insufficient historical support"
                continue
            test_ids = {row["id"] for rows, _ in inference.values() for row in rows}
            if train_overlap := labeled & test_ids:
                raise ValueError(f"Already labeled projects in test queue: {sorted(train_overlap)}")
            forecasts, model_receipt = fit(batches, inference)
            queues[str(horizon)].update(forecasts)
            receipt.update(model_receipt, state="fitted")
            print(f"{name} | {year} | {horizon}d | {len(forecasts)} forecast weeks", flush=True)
    common = sorted(set.intersection(*(set(frames) for frames in queues.values())))
    if not common:
        raise ValueError(f"No common scored weeks for {name}")
    return {"fits": fits, "queues": queues, "common_weeks": common}


def compare(hits, baseline):
    graph, reference = hits["gnn"], hits[baseline]
    shared = graph.keys() & reference.keys()
    days = [graph[key]["lead_days"] - reference[key]["lead_days"] for key in shared]
    return {"added": len(graph.keys() - reference.keys()), "missed": len(reference.keys() - graph.keys()),
            "earlier": sum(delta > 0 for delta in days), "tied": sum(delta == 0 for delta in days),
            "later": sum(delta < 0 for delta in days), "median_paired_gain_days": median(days) if days else None}


def score(lane, horizon, outcomes):
    frames = lane["queues"][str(horizon)]
    hits = {arm: {} for arm in ARMS}
    selections = Counter()
    active_weeks = 0
    verified_eligible = set()
    for raw_day in lane["common_weeks"]:
        origin = date.fromisoformat(raw_day)
        frame = frames[raw_day]
        active = set(frame["active_edge_targets"])
        active_weeks += bool(active)
        for identity in frame["candidates"]:
            outcome = outcomes.get(identity)
            if outcome and 0 < (date.fromisoformat(outcome["day"]) - origin).days <= horizon:
                verified_eligible.add(outcome["notice"])
        if {len(queue) for queue in frame["picks"].values()} != {frame["slots"]}:
            raise ValueError(f"Unequal review budget: {raw_day}")
        for arm, queue in frame["picks"].items():
            selections[arm] += len(queue)
            for pick in queue:
                identity = pick["project"]
                outcome = outcomes.get(identity)
                if not outcome:
                    continue
                lead = (date.fromisoformat(outcome["day"]) - origin).days
                if 0 < lead <= horizon:
                    notice = outcome["notice"]
                    hit = {"project": identity, "first_alert": raw_day, "lead_days": lead,
                           "ad_date": outcome["day"], "advertisement": outcome["advertisement"],
                           "active_incoming_edge": identity in active}
                    hits[arm].setdefault(notice, hit)
                    if hits[arm][notice]["first_alert"] == raw_day and identity in active:
                        hits[arm][notice]["active_incoming_edge"] = True
    return {
        "review_slots": dict(selections),
        "distinct_verified_ads_eligible": len(verified_eligible),
        "distinct_hits": {arm: len(found) for arm, found in hits.items()},
        "gnn_vs_plans_text": compare(hits, "plans_text"),
        "gnn_vs_same_inputs_flat": compare(hits, "same_inputs_flat"),
        "weeks_with_active_edges": active_weeks,
        "gnn_first_hits_with_active_edge": sum(hit["active_incoming_edge"] for hit in hits["gnn"].values()),
        "hits": hits,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    roads = REBUILD / "combined-study/road-input.json"
    data, outcomes, _, _, dispositions = archive.source_facts(archive.read(roads))
    source_paths = [roads, archive.WAVE, archive.REVIEW, archive.LOCK,
                    archive.MEDIA / "PRESS-REVIEW.json", archive.MEDIA / "PRESS-ARTICLES.json",
                    REBUILD / "combined_replay.py", REBUILD / "combined_model.py", REBUILD / "graph_model.py",
                    Path(__file__), HERE / "PROTOCOL.md"]
    write(args.output / "manifest.json", {
        "input_sha256": {str(path.relative_to(HERE.parents[1])): sha(path) for path in source_paths},
        "facts_sha256": digest(data), "outcomes_sha256": digest(outcomes),
        "library_versions": {"python": platform.python_version(), "torch": torch.__version__, "sklearn": sklearn_version},
        "epochs": EPOCHS, "seeds": SEEDS, "horizons_days": HORIZONS, "review_budget": BUDGET,
        "edge_types": EDGE_TYPES, "archive_followup": archive.STOP.isoformat(), "dispositions": dispositions,
    })
    strict, _ = archive.filter_facts(data, strict=True)
    locks = {}
    for name, facts in (("independently_dated", strict), ("reconstructed", data)):
        path = args.output / f"{name}-queues.json"
        write(path, build_lane(name, facts, outcomes))
        locks[name] = path
    results = {}
    for name, path in locks.items():
        lane = archive.read(path)
        weeks = lane["common_weeks"]
        for raw_day in weeks:
            snapshots = [lane["queues"][str(horizon)][raw_day] for horizon in HORIZONS]
            if any(frame["candidates"] != snapshots[0]["candidates"] for frame in snapshots):
                raise ValueError(f"Candidates differ across horizons: {raw_day}")
        results[name] = {"queue_sha256": sha(path), "weeks": len(weeks), "first_week": weeks[0],
                         "last_week": weeks[-1], "horizons": {str(h): score(lane, h, outcomes) for h in HORIZONS}}
    write(args.output / "results.json", results)


if __name__ == "__main__":
    main()
