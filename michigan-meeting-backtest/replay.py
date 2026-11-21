"""Fit rolling monthly plan/notes/graph ranks and score verified advert retrieval."""

import argparse
import json
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from statistics import median

import torch
from collect_minutes import write_json
from method import (
    STAGE_KEYS,
    ad_signature,
    embeddings,
    proposed_links,
    slates,
)
from torch import nn

HORIZON = timedelta(days=180)
BUDGET = 5
YEARS = (2018, 2020, 2022, 2023, 2024, 2025)
ARMS = ("plan", "notes", "graph")
MAX_MONTH = date(2025, 12, 31)
SEEDS = (41, 42, 43)


def dates(first, last):
    for year in range(first.year, last.year + 1):
        for month in range(1, 13):
            origin = date(year, month, monthrange(year, month)[1])
            if first <= origin <= last:
                yield origin


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def corpus_ads(cache):
    ads = []
    for row in read(cache / "OUTCOMES.json")["ads"]:
        # An undated or revised copy can only prove the archive held a bid by
        # the letting date. Scope from that copy cannot be backdated.
        ad_day = row["ad_day"] if row["ad_date_basis"] in {"advertised", "notice_header", "notice_dated"} else None
        if row["ad_revision_day"] and ad_day and row["ad_revision_day"] > ad_day:
            identity_day = None
        else:
            identity_day = date.fromisoformat(ad_day) if ad_day else None
        ads.append({**row, "_signature": ad_signature(row), "_ad": identity_day,
                    "_known": identity_day or date.fromisoformat(row["day"])})
    return ads


def corpus(cache):
    inputs = read(cache / "INPUTS.json")
    months = list(dates(date(2015, 7, 1), MAX_MONTH))
    return inputs, corpus_ads(cache), dict(zip(months, slates(inputs, months), strict=True))


def link_review_rows(snapshots, ads):
    pairs = {}
    seen = set()
    for origin, projects in snapshots.items():
        for project in projects:
            identifier = project["id"]
            if identifier.startswith("mdot:"):
                continue
            names = tuple(project["names"])
            if (identifier, names) in seen:
                continue
            seen.add((identifier, names))
            for score, ad in proposed_links(project, ads):
                key = identifier, ad["base_id"], names
                pairs[key] = {
                    "project": identifier, "names": list(names), "ad": ad["base_id"],
                    "ad_day": ad["ad_day"], "ad_scope": ad["scope"], "ad_page": ad["ad_page"],
                    "ad_url": ad["ad_url"], "similarity": round(score, 3),
                    "first_candidate": origin.isoformat(),
                    "source": project["plan"] or {
                        key: project["events"][0][key] for key in ("date", "page", "quote", "url", "sha256")
                    },
                }
    return sorted(pairs.values(), key=lambda row: (row["ad"], -row["similarity"], row["project"]))


def verified_ads(project, ads, reviewed):
    if project["id"].startswith("mdot:"):
        return proposed_links(project, ads)
    identity, name = project["id"], tuple(project["names"])
    return [(1, ad) for ad in ads if (identity, name, ad["base_id"]) in reviewed]


def covered_label(ad, origin):
    return ad["_ad"] is not None and origin < ad["_ad"] <= origin + HORIZON


class Ranker(nn.Module):
    def __init__(self, graph):
        super().__init__()
        self.graph = graph
        self.context = nn.Sequential(nn.Linear(2 + len(STAGE_KEYS) * 5, 16), nn.Tanh())
        if graph:
            self.messages = nn.ModuleList(nn.Linear(5, 16, bias=False) for _ in STAGE_KEYS)
        self.output = nn.Linear(16, 1)

    def forward(self, flat, nodes):
        state = self.context(torch.cat((flat, nodes.flatten(start_dim=1)), dim=1))
        if self.graph:
            # Typed stage nodes send messages into their own construction node.
            active = (nodes[:, :, 0] + nodes[:, :, 4]).clamp(max=1)
            messages = torch.stack([torch.tanh(layer(nodes[:, i])) * active[:, i:i + 1]
                                    for i, layer in enumerate(self.messages)], dim=1)
            state = state + messages.sum(dim=1) / active.sum(dim=1, keepdim=True).clamp(min=1)
        return self.output(state).squeeze(-1)


def as_tensor(features):
    return tuple(torch.tensor(values, dtype=torch.float32) for values in zip(*features, strict=True))


def fit(features, labels, graph, seed):
    torch.manual_seed(seed)
    inputs = as_tensor(features)
    targets = torch.tensor(labels, dtype=torch.float32)
    weights = torch.where(targets > 0, (len(labels) - sum(labels)) / sum(labels), 1.0)
    model = Ranker(graph)
    solver = torch.optim.AdamW(model.parameters(), lr=0.008, weight_decay=0.03)
    for _ in range(90):
        solver.zero_grad()
        loss = nn.functional.binary_cross_entropy_with_logits(model(*inputs), targets, weight=weights)
        loss.backward()
        solver.step()
    model.eval()
    return model


def eligible(projects, origin, ads, reviewed):
    for project in projects:
        previous = any(ad["_known"] <= origin for _, ad in verified_ads(project, ads, reviewed))
        if not previous:
            yield project


def frozen_queue(projects, origin, models):
    results = {"plan": [p for p in projects if p["plan"] is not None][:BUDGET]}
    if models and projects:
        tensor = as_tensor([embeddings(project, origin) for project in projects])
        with torch.no_grad():
            for arm, fits in models.items():
                scores = torch.stack([model(*tensor) for model in fits]).mean(dim=0).tolist()
                ranking = sorted(zip(scores, projects, strict=True), key=lambda x: (-x[0], x[1]["id"]))
                results[arm] = [p for _, p in ranking[:BUDGET]]
    return {arm: [freeze_candidate(p, include_notes=arm != "plan") for p in queue]
            for arm, queue in results.items()}


def freeze_candidate(project, *, include_notes):
    return {
        "id": project["id"], "names": project["names"], "plan": project["plan"],
        "evidence": [{k: value for k, value in event.items() if not k.startswith("_")}
                     for event in project["events"]] if include_notes else [],
        "planned_phases": project["planned_phases"],
    }


def freeze(cache, ads, snapshots, reviewed, review_path):
    training, locks = {}, {}
    for year in YEARS:
        train_by = date(year, 1, 1) - timedelta(days=1)
        known = [ad for ad in ads if ad["_known"] <= train_by]
        features, labels, positives = [], [], set()
        for origin, projects in snapshots.items():
            if origin + HORIZON > train_by:
                break
            for project in eligible(projects, origin, known, reviewed):
                hits = [ad["base_id"] for _, ad in verified_ads(project, known, reviewed) if covered_label(ad, origin)]
                features.append(embeddings(project, origin))
                labels.append(int(bool(hits)))
                positives.update(hits)
        models = {}
        training[str(year)] = {"outcome_cutoff": train_by.isoformat(),
                               "project_months": len(labels), "positive_project_months": sum(labels),
                               "distinct_verified_training_ads": len(positives), "seeds": list(SEEDS)}
        if len(positives) >= 2 and 0 < sum(labels) < len(labels):
            models = {
                arm: [fit(features, labels, arm == "graph", seed) for seed in SEEDS] for arm in ("notes", "graph")
            }
        for origin, projects in snapshots.items():
            if origin.year != year:
                continue
            recent = [ad for ad in ads if ad["_known"] <= origin]
            slate = list(eligible(projects, origin, recent, reviewed))
            locks[origin.isoformat()] = frozen_queue(slate, origin, models)
        print(year, training[str(year)], "trained" if models else "insufficient training positives", flush=True)
    lock = cache / "LOCK.json"
    if lock.exists():
        raise FileExistsError("Use a fresh run directory or retain the previous lock under a different name")
    write_json(lock, {"queues": locks, "training": training,
                      "pins": {"inputs_sha256": digest(cache / "INPUTS.json"),
                               "outcomes_sha256": digest(cache / "OUTCOMES.json"),
                               "review_sha256": digest(review_path),
                               "method_sha256": digest(Path(__file__).with_name("method.py")),
                               "runner_sha256": digest(Path(__file__))}})
    return lock


def score(cache, inputs, ads, reviewed):
    lock = read(cache / "LOCK.json")
    per_arm, per_year, slots = defaultdict(dict), defaultdict(lambda: defaultdict(set)), Counter()
    opportunities = defaultdict(set)
    common_origins = [origin for origin, arms in lock["queues"].items() if all(arm in arms for arm in ARMS)]
    common_years = sorted({origin[:4] for origin in common_origins})
    for day, arms in lock["queues"].items():
        origin = date.fromisoformat(day)
        year = day[:4]
        for ad in ads:
            if covered_label(ad, origin):
                opportunities[year].add(ad["base_id"])
        for arm, queue in arms.items():
            slots[year, arm] += len(queue)
            for project in queue:
                matches = verified_ads(project, ads, reviewed)
                for _, ad in matches:
                    if not covered_label(ad, origin):
                        continue
                    identity = ad["base_id"]
                    per_year[year][arm].add(identity)
                    if day not in common_origins or identity in per_arm[arm]:
                        continue
                    prior = [row for row in inputs["plans"] if row["date"] <= day and
                             (row["id"] in {"mdot:" + job for job in ad["jobs"]} or
                              (row["id"], tuple(row["names"]), identity) in reviewed)]
                    per_arm[arm][identity] = {
                        "alert": day, "lead_days": (ad["_ad"] - origin).days, "ad_date": ad["ad_day"],
                        "ad_url": ad["ad_url"], "ad_page": ad["ad_page"], "scope": ad["scope"],
                        "candidate": project["id"], "name": project["names"][0],
                        "no_verified_prior_plan_match": not prior, "evidence": project["evidence"],
                    }
    common_plan = per_arm["plan"]
    yearly = {year: {"observed_ads": len(opportunities[year]),
                     **{arm: {"hits": len(per_year[year][arm]), "slots": slots[year, arm]}
                        for arm in ARMS if slots[year, arm]}}
              for year in sorted(opportunities)}
    arms = {}
    for arm in ARMS:
        hits = per_arm[arm] if arm != "plan" else common_plan
        matched = sorted(set(hits) & set(common_plan))
        lead_deltas = [hits[key]["lead_days"] - common_plan[key]["lead_days"] for key in matched]
        arms[arm] = {
            "verified_hits": len(hits), "slots": sum(slots[year, arm] for year in common_years),
            "no_verified_prior_plan_match": sum(row["no_verified_prior_plan_match"] for row in hits.values()),
            "median_lead_days": median(row["lead_days"] for row in hits.values()) if hits else None,
            "paired_lead_delta_days": median(lead_deltas) if lead_deltas else None,
            "paired_vs_plan": dict(zip(("earlier", "same", "later"),
                                       (sum(value > 0 for value in lead_deltas), lead_deltas.count(0),
                                        sum(value < 0 for value in lead_deltas)), strict=True)),
            "hits": hits,
        }
    report = {"common_months": len(common_origins), "matched_years": common_years, "years": yearly,
              "arms": arms, "bound": "First matching source-reviewed MDOT ad in next 180 days",
              "lock_sha256": digest(cache / "LOCK.json")}
    write_json(cache / "RESULTS.json", report)
    print(json.dumps({arm: {k: v for k, v in row.items() if k != "hits"} for arm, row in arms.items()}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("step", choices=("review", "freeze", "score"))
    parser.add_argument("--links", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    if args.step == "score":
        pins = read(args.cache / "LOCK.json")["pins"]
        for key, path in (("inputs", args.cache / "INPUTS.json"), ("outcomes", args.cache / "OUTCOMES.json"),
                          ("review", args.links), ("runner", Path(__file__)),
                          ("method", Path(__file__).with_name("method.py"))):
            if digest(path) != pins[key + "_sha256"]:
                raise ValueError(f"Replay pin changed: {key}")
        inputs = read(args.cache / "INPUTS.json")
        ads = corpus_ads(args.cache)
        reviewed = read_links(args.links)
        score(args.cache, inputs, ads, reviewed)
        return
    inputs, ads, snapshots = corpus(args.cache)
    if args.step == "review":
        pairs = link_review_rows(snapshots, ads)
        write_json(args.cache / "LINK-REVIEW-QUEUE.json", pairs)
        print(f"{len(pairs)} scope pairs for review", flush=True)
        return
    freeze(args.cache, ads, snapshots, read_links(args.links), args.links)


def read_links(path):
    return {(row["project"], tuple(row["names"]), row["ad"]) for row in read(path)}


if __name__ == "__main__":
    main()
