"""Dated features and CPU rankers for the combined bid experiment."""

from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sys

from sklearn.linear_model import LogisticRegression

from graph_model import fit_predict, predict_checkpoint

# Historical runners are also invoked directly from this directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from road_forecast.plan_text_model import encode_features, fiscal_inputs  # noqa: E402


HORIZON = 180
SEEDS = (41, 42)
EDGE_TYPES = {0: "project prerequisite", 1: "municipal relationship", 2: "same-job phase"}
TEXT_FEATURES = (
    r"\bdesign\b|engineering|geotechnical|site plan",
    r"\bconstruct\w*\b|reconstruct|rehab|replacement|resurfac",
    r"approv\w*|adopt\w*|authoriz\w*",
    r"appropriat|\bgrant\b|\bfund\w*\b|bond",
    r"easement|right.of.way|permit",
    r"bid document|bid package|plans and specifications|solicitation",
    r"\bbridge\b|\broad\b|pavement|corridor|sidewalk",
    r"water|\bsewer\b|\bstorm\w*\b",
    r"\bpark\b|\btrail\b|pavilion",
    r"defer|cancel|pending|draft",
)
BASE = ("candidate", "source", "has_plan", "has_schedule", "days_to_projected_ad",
        "fiscal_distance", "planned_amount", "record_age", "minutes", "news")
LOCAL_DIM = len(BASE) + len(TEXT_FEATURES)
EDGE_STATS = ("count", "mean_age", "mean_plans", "mean_minutes", "mean_news", "mean_records")
FEATURES = (*BASE, *TEXT_FEATURES, *(f"relation_{kind}_{stat}" for kind in EDGE_TYPES for stat in EDGE_STATS))
ARMS = ("plans", "text", "same_inputs_flat", "project_graph", "all_graph",
        "blend_no_graph", "combined")


def digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


def grouped(rows, key):
    result = defaultdict(list)
    for row in rows:
        result[row[key]].append(row)
    return result


def active_plan(row, before):
    current, amount, gap = fiscal_inputs(row.get("funds", {}), before, row.get("fiscal_start_month", 7))
    scheduled = row.get("scheduled_let")
    if scheduled and scheduled < before.isoformat():
        scheduled = None
    if current is None and not scheduled and not row.get("window"):
        return None
    return {**row, "scheduled_let": scheduled, "gap": gap, "amount": amount or 0}


def date_due(row, origin):
    if not row:
        return None
    # Buyer-published ad windows already refer to advertisements.
    if row.get("window"):
        return (date.fromisoformat(row["window"]["central"]) - origin).days
    if row.get("scheduled_let"):
        return (date.fromisoformat(row["scheduled_let"]) - origin).days - 28
    return None


def date_versions(plans):
    return [grouped(rows, "day") for rows in grouped(plans, "series").values()]


def plans_on(versions, stamp, before):
    selected = {}
    for dates in versions:
        newest = max((day for day in dates if day <= stamp), default=None)
        for row in dates.get(newest, []):
            current = active_plan(row, before)
            if current and (row["id"] not in selected or newest > selected[row["id"]]["day"]):
                selected[row["id"]] = current
    return selected


def prepare_frames(data, origins, *, after_capture=False):
    versions = date_versions(data["plans"])
    signals = grouped(data["signals"], "project")
    relationships = grouped(data["edges"], "target")
    peer = grouped(data.get("peer_records", []), "city")
    frames = {}
    for origin in origins:
        before = origin if after_capture else origin - timedelta(days=1)
        stamp = before.isoformat()
        older = (before - timedelta(days=730)).isoformat()
        plans = plans_on(versions, stamp, before)
        rows = []
        for identity in sorted(plans.keys() | signals.keys()):
            if data["known_notices"].get(identity, "9999-12-31") <= stamp:
                continue
            plan = plans.get(identity)
            evidence = [row for row in signals[identity] if older <= row["day"] <= stamp]
            if not plan and not evidence:
                continue
            newest = max(evidence, key=lambda row: row["day"], default=None)
            scope = (plan or newest)["scope"]
            due = date_due(plan, origin)
            local = encode_features(TEXT_FEATURES, scope, before, plan["day"] if plan else None, due, evidence,
                                    amount=plan["amount"] if plan else 0, fiscal_gap=plan["gap"] if plan else 5)
            rows.append({"id": identity, "scope": scope,
                         "sector": (plan or newest).get("sector", "Public procurement"),
                         "plan": plan, "evidence": evidence, "due": due, "local": local,
                         "scheduled": due is not None})
        if not rows:
            continue
        features, triples, nodes = [], [], {}
        for position, row in enumerate(rows):
            eligible = [edge for edge in relationships[row["id"]] if edge["day"] <= stamp]
            row["edges"] = eligible
            contexts = {}
            for edge in eligible:
                contexts[edge["source"]] = [
                    item for item in peer.get(edge.get("peer"), [])
                    if item["day"] <= stamp <= item["through"]
                ]
            neighbor_features = defaultdict(list)
            for edge in eligible:
                relation = edge["relation"]
                key = (edge["source"], relation, edge["day"])
                if key not in nodes:
                    age = min((before - date.fromisoformat(edge["day"])).days, 730) / 730
                    context = contexts[edge["source"]]
                    source = [0.] * len(FEATURES)
                    source[1] = 1.
                    source[7] = age
                    source[8] = min(sum(item["kind"] == "minutes" for item in context), 5) / 5
                    source[9] = min(sum(item["kind"] == "news" for item in context), 5) / 5
                    source[LOCAL_DIM + relation * len(EDGE_STATS)] = min(len(context), 10) / 10
                    source[2] = min(sum(item["kind"] == "plan" for item in context), 5) / 5
                    nodes[key] = (len(rows) + len(nodes), source)
                triple = (nodes[key][0], position, relation)
                if triple not in triples:
                    triples.append(triple)
                    source = nodes[key][1]
                    neighbor_features[relation].append([
                        source[7], source[2], source[8], source[9],
                        source[LOCAL_DIM + relation * len(EDGE_STATS)],
                    ])
            features.append(row["local"] + [
                value
                for relation in EDGE_TYPES
                for neighbors in [neighbor_features[relation]]
                for value in ([min(len(neighbors), 5) / 5,
                               *(sum(column) / len(neighbors) for column in zip(*neighbors, strict=True))]
                              if neighbors else [0.] * len(EDGE_STATS))
            ])
        features.extend(node for _, node in nodes.values())
        frames[origin] = rows, {"features": features, "edges": triples}
    return frames


def train_batches(frames, outcomes, cutoff):
    selected, positives, negatives = [], set(), set()
    for origin, (rows, raw) in frames.items():
        if origin + timedelta(days=HORIZON) > cutoff:
            continue
        labels = []
        for row in rows:
            ad = outcomes.get(row["id"])
            if not ad or date.fromisoformat(ad["day"]) > cutoff:
                labels.append(None)
                continue
            lead = (date.fromisoformat(ad["day"]) - origin).days
            if lead <= 0:
                labels.append(None)
                continue
            positive = lead <= HORIZON
            (positives if positive else negatives).add(ad["notice"])
            labels.append(int(positive))
        if any(label is not None for label in labels):
            selected.append({
                **raw, "labels": labels + [None] * (len(raw["features"]) - len(rows)),
                "origin": origin.isoformat(), "candidate_ids": [row["id"] for row in rows],
            })
    return selected, positives, negatives


def permitted_graph(raw, types, keep_city=True):
    features = raw["features"]
    if not keep_city:
        start = LOCAL_DIM + len(EDGE_STATS)
        end = start + len(EDGE_STATS)
        features = [row[:start] + [0.] * len(EDGE_STATS) + row[end:] for row in features]
    return {**raw, "features": features, "edges": [edge for edge in raw["edges"] if edge[2] in types]}


def fit_components(train, test, epochs, checkpoint_dir=None):
    # The flat network and graph see identical row features, including the
    # relationship and peer summary columns. Messages are the only difference.
    outcomes = [(features, label) for batch in train
                for features, label in zip(batch["features"], batch["labels"], strict=True) if label is not None]
    x, y = zip(*outcomes, strict=True)
    text = LogisticRegression(C=1., class_weight="balanced", max_iter=600, random_state=41)
    text.fit([row[:LOCAL_DIM] for row in x], y)
    out = {"text": [text.predict_proba([value[:LOCAL_DIM] for value in batch["features"]])[:, 1].tolist()
                    for batch in test]}
    text_state = {"coefficient": text.coef_.tolist(), "intercept": text.intercept_.tolist(),
                  "feature_names": FEATURES[:LOCAL_DIM], "classes": text.classes_.tolist()}
    fits = {"text": {"weights_sha256": digest(text_state), **text_state}}
    types = {kind for batch in train for _, target, kind in batch["edges"] if batch["labels"][target] == 1}
    scalars = {}
    for arm, allowed, keep_city in (("same_inputs_flat", set(), True), ("project_graph", {0, 2}, False),
                                    ("all_graph", {0, 1, 2}, True)):
        active = tuple(sorted(types & allowed))
        key = active, keep_city
        if key in scalars:
            original = scalars[key]
            out[arm] = out[original]
            fits[arm] = {"same_as": original, "active_relations": active}
            continue
        scalars[key] = arm
        reports, variants = [], []
        validation = [permitted_graph(batch, active, keep_city) for batch in test]
        for seed in SEEDS:
            receipt = {}
            file = checkpoint_dir / f"{arm}-{seed}.pt" if checkpoint_dir else None
            result = fit_predict([permitted_graph(batch, active, keep_city) for batch in train], validation,
                                 "graph" if active else "flat", seed=seed, epochs=epochs,
                                 fold_weighting=True, receipt=receipt, checkpoint=file)
            if file:
                verified = predict_checkpoint(file, validation[0])
                if max(abs(a - b) for a, b in zip(verified, result[0], strict=True)) > 1e-6:
                    raise ValueError("Current checkpoint does not reproduce inference")
                receipt["checkpoint_sha256"] = sha256(file.read_bytes()).hexdigest()
                receipt["checkpoint_reproduced"] = True
            variants.append(result)
            reports.append(receipt)
        out[arm] = [[sum(values) / len(SEEDS) for values in zip(*seeds, strict=True)]
                    for seeds in zip(*variants, strict=True)]
        fits[arm] = {"active_relations": active, "city_features": keep_city, "fits": reports}
    return out, fits


def plan_order(row):
    plan = row["plan"]
    due = row["due"]
    if not plan:
        return 2, 0, 0, row["id"]
    if due is not None:
        return 0, abs(due) + max(0, -due), -plan["amount"], row["id"]
    return 1, plan["gap"], -plan["amount"], row["id"]


def percentile(order, key):
    ties = defaultdict(list)
    for index in order:
        ties[key(index)].append(index)
    result = {}
    position = 0
    last = max(len(order) - 1, 1)
    for indices in ties.values():
        rank = position + (len(indices) - 1) / 2
        result.update({index: (last - rank) / last for index in indices})
        position += len(indices)
    return result


def queue(rows, scores, capacity=5):
    order = sorted(range(len(rows)), key=lambda index: plan_order(rows[index]))
    ranks = {"plans": percentile(order, lambda index: plan_order(rows[index])[:-1])}
    for index, row in enumerate(rows):
        if not row["plan"]:
            ranks["plans"][index] = .5
    for arm, values in scores.items():
        rank = sorted(range(len(rows)), key=lambda index: (-values[index], rows[index]["id"]))
        ranks[arm] = percentile(rank, lambda index: values[index])
    for arm, key in (("blend_no_graph", "same_inputs_flat"), ("combined", "all_graph")):
        ranks[arm] = {index: (ranks["plans"][index] + ranks["text"][index] + ranks[key][index]) / 3
                      for index in range(len(rows))}
    selected = {}
    for arm, values in ranks.items():
        rank = sorted(range(len(rows)), key=lambda index: (-values[index], rows[index]["id"]))
        # Unplanned records are common candidates, but the plan baseline can
        # abstain. Its empty slots still count against the matched budget.
        if arm == "plans":
            rank = [index for index in rank if rows[index]["plan"]]
        selected[arm] = [rows[index]["id"] for index in rank[:capacity]]
    return selected, ranks
