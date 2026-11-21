"""Retroactively replay source-dated plan, meeting, press, and graph arms."""

import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re
from statistics import median
import sys

import torch

from graph_model import fit_predict, shuffled_edges
from press_sources import canonical, write_json

REPO = Path(__file__).resolve().parents[1]
MEETING = REPO / "michigan-meeting-backtest"
YEARS = tuple(range(2018, 2026))
KINDS = ("official_press", "mayor_statement", "independent_news")
RELATIONS = {"enables": 0, "required_for": 1, "prerequisite": 2, "dependent_on": 3}
MODES = ("plan", "minutes", "official_press", "all_press", "graph", "zero", "shuffled")
SEEDS = (41, 42, 43)


def old_tools():
    sys.path.insert(0, str(MEETING))
    spec = spec_from_file_location("prior_meeting_replay", MEETING / "replay.py")
    legacy = module_from_spec(spec)
    spec.loader.exec_module(legacy)
    from method import embeddings, normalize

    return legacy, embeddings, normalize


def quote_text(text):
    return " ".join(text.replace("’", "'").replace("–", "-").split()).casefold()


def admit_press(reviewed, captures, cutoff):
    observed = {}
    for row in captures:
        if row.get("sha256"):
            observed[canonical(row["url"])] = row
    accepted, audit = [], []
    for review in reviewed:
        decision = {"id": review["id"], "url": review["url"]}
        try:
            captured = observed.get(canonical(review["url"]))
        except ValueError:
            captured = None
        if review["status"] != "signal" or review["kind"] not in KINDS:
            status = "review_did_not_admit"
        elif not captured:
            status = "publisher_bytes_unavailable"
        elif not review.get("published") or not review.get("quote") or not review.get("project"):
            status = "missing_review_date_quote_or_project"
        elif quote_text(review["quote"]) not in quote_text(" ".join(captured["passages"])):
            status = "quotation_not_in_capture"
        else:
            versions = [value for value in (review["published"], review.get("published_modified"),
                                           captured.get("modified"), captured.get("public_by")) if value]
            public_by = max(versions)
            if captured.get("published") and captured["published"] != review["published"]:
                status = "conflicting_publisher_dates"
            elif public_by > cutoff:
                status = "later_version"
            else:
                status = "admitted"
                accepted.append({**review, "public_by": public_by, "sha256": captured["sha256"],
                                 "observed_at": captured["observed_at"]})
        audit.append({**decision, "status": status})
    return accepted, audit


def scope_name(text, normalize):
    text = re.sub(r"\b(?:rfp|itb)\s+(?:no\.?\s*)?[\d-]+\b.*$", "", text, flags=re.I)
    text = re.split(r"\band\s+appropriate\b|\bto\s+appropriate\b", text, maxsplit=1, flags=re.I)[0]
    return normalize(text)


def distinct(projects, normalize):
    groups = {}
    for project in projects:
        if project["plan"] is None:
            key = scope_name(project["names"][0], normalize)
            # A short corridor name alone is insufficient for identity.
            alias = "mention:" + key if len(key.split()) >= 5 else project["id"]
        else:
            alias = project["id"]
        if alias not in groups:
            groups[alias] = {**project, "variants": [project], "events": list(project["events"])}
        else:
            keep = groups[alias]
            keep["variants"].append(project)
            matched = {event["file_number"] for event in keep["events"]}
            keep["events"].extend(event for event in project["events"] if event["file_number"] not in matched)
    return list(groups.values())


def attach_press(projects, press, origin, normalize):
    names = {}
    for p in projects:
        p["press"] = []
        for name in p["names"]:
            names.setdefault(scope_name(name, normalize), []).append(p)
    for record in press:
        day = date.fromisoformat(record["public_by"])
        if not 0 <= (origin - day).days <= 900:
            continue
        key = scope_name(record["project"], normalize)
        identifiers = {"mdot:" + str(n) for n in record.get("job_ids", [])}
        exact_ids = [p for p in projects if p["id"] in identifiers]
        matches = exact_ids if len(exact_ids) == 1 else names.get(key, [])
        if len(matches) == 1:
            matches[0]["press"].append(record)
        elif not matches and len(key.split()) >= 3:
            identity = "press:" + sha256((record["geography"] + ":" + key).encode()).hexdigest()[:16]
            new = {"id": identity, "names": [record["project"]], "plan_score": 0.0,
                   "plan": None, "events": [], "planned_phases": [],
                   "variants": [], "press": [record], "job_ids": list(identifiers)}
            projects.append(new)
            names.setdefault(key, []).append(new)


def active_graph(projects, relationships, origin, normalize):
    known = {row["id"]: row for row in relationships["projects"]}
    title_index = {}
    for i, project in enumerate(projects):
        for name in project["names"]:
            title_index.setdefault(scope_name(name, normalize), []).append(i)
    endpoints, edges, graph_nodes = {}, [], []
    for row in relationships["relationships"]:
        public_by = row["source"]["date"]
        if public_by > origin.isoformat() or row["kind"] not in RELATIONS:
            continue
        pair = []
        for identity in (row["from"], row["to"]):
            if identity not in endpoints:
                item = known[identity]
                name = item["title"]
                matches = title_index.get(scope_name(name, normalize), [])
                if len(matches) == 1:
                    endpoints[identity] = matches[0]
                else:
                    endpoints[identity] = len(projects) + len(graph_nodes)
                    graph_nodes.append({"id": "edge:" + identity, "names": [name], "plan_score": 0.0,
                                        "plan": None, "events": [], "press": [], "planned_phases": []})
            pair.append(endpoints[identity])
        if pair[0] != pair[1]:
            edges.append((pair[0], pair[1], RELATIONS[row["kind"]]))
    return projects + graph_nodes, sorted(set(edges))


def features(project, origin, embeddings, enabled):
    flat, phases = embeddings(project, origin)
    notes = [value for row in phases for value in row]
    press = []
    for kind in KINDS:
        signals = [date.fromisoformat(row["public_by"]) for row in project["press"] if row["kind"] == kind]
        if kind not in enabled:
            signals = []
        press.extend((float(bool(signals)), min(3, len(signals)) / 3,
                      max(0.0, 1 - (origin - max(signals)).days / 900) if signals else 0.0))
    return flat + notes + press


def matched(project, ads, legacy, reviewed):
    seen = {}
    for variant in project["variants"]:
        for _, outcome in legacy.verified_ads(variant, ads, reviewed):
            seen[outcome["base_id"]] = outcome
    job_ids = {identity.split(":", 1)[1] for identity in project.get("job_ids", [])}
    for ad in ads:
        if job_ids.intersection(ad["jobs"]):
            seen.setdefault(ad["base_id"], ad)
    return list(seen.values())


def prediction_pool(projects, date_key, outcomes):
    return [project for project in projects if not any(row["_known"] <= date_key for row in outcomes[project["id"]])]


def prepare_batches(snapshots, origins, press, graph, legacy, embeddings, normalize, ads, links):
    result = {}
    for origin in origins:
        assert all(item["date"] <= origin.isoformat() for p in snapshots[origin] for item in p["events"])
        rows = distinct(snapshots[origin], normalize)
        attach_press(rows, press, origin, normalize)
        outcomes = {p["id"]: matched(p, ads, legacy, links) for p in rows}
        rows = prediction_pool(rows, origin, outcomes)
        nodes, edges = active_graph(rows, graph, origin, normalize)
        result[origin] = {
            "eligible": len(rows), "nodes": nodes, "edges": edges, "outcomes": outcomes,
            "features": {
                "minutes": [features(p, origin, embeddings, ()) for p in nodes],
                "official_press": [features(p, origin, embeddings, KINDS[:2]) for p in nodes],
                "all_press": [features(p, origin, embeddings, KINDS) for p in nodes],
            },
        }
    return result


def batch(snapshot, arm, labels=None):
    source_features = arm if arm in {"minutes", "official_press"} else "all_press"
    record = {"ids": [p["id"] for p in snapshot["nodes"]], "edges": snapshot["edges"],
              "features": snapshot["features"][source_features]}
    if labels is not None:
        record["labels"] = labels
    return record


def possible_swaps(snapshot):
    if not snapshot["edges"]:
        return 0
    edges = torch.tensor(snapshot["edges"], dtype=torch.long).T.contiguous()
    _, audit = shuffled_edges(edges, num_nodes=len(snapshot["nodes"]), seed=41)
    return int(audit["swaps"])


def month_summary(snapshot, origin, queues, hits, legacy, plan_by_outcome):
    for arm, selection in queues.items():
        for i in selection:
            project = snapshot["nodes"][i]
            for ad in snapshot["outcomes"][project["id"]]:
                if legacy.covered_label(ad, origin):
                    contract = ad["base_id"]
                    hits[arm].setdefault(contract, {
                        "alert": origin.isoformat(), "lead_days": (ad["_ad"] - origin).days,
                        "ad": ad["ad_day"], "url": ad["ad_url"], "page": ad["ad_page"],
                        "project": project["names"][0], "press": [row["id"] for row in project["press"]],
                        "outside_plan": contract not in plan_by_outcome or plan_by_outcome[contract] > origin.isoformat(),
                    })


def run(legacy_store, media_review, articles, graph_path, output, epochs):
    legacy, embeddings, normalize = old_tools()
    inputs, ads, snapshots = legacy.corpus(legacy_store)
    links = legacy.read_links(MEETING / "REVIEWED-LINKS.json")
    reviewed = legacy.read(media_review)
    press, media_audit = admit_press(reviewed, legacy.read(articles), "2026-11-21")
    local_press = [row for row in press if re.search(r"\bAnn Arbor\b", row["geography"], re.I)]
    graph = legacy.read(graph_path)
    days = sorted(snapshots)
    built = prepare_batches(snapshots, days, local_press, graph, legacy, embeddings, normalize, ads, links)
    plan_by_outcome = {}
    for source in sorted(inputs["plans"], key=lambda row: row["date"]):
        for _, match in legacy.verified_ads(source, ads, links):
            plan_by_outcome.setdefault(match["base_id"], source["date"])
    training_stats, all_queues, yearly, common = {}, {}, {}, {}
    for year in YEARS:
        train_by = date(year - 1, 12, 31)
        predict_days = [day for day in days if day.year == year]
        train_days = []
        positives = set()
        for day in days:
            if day + legacy.HORIZON > train_by:
                break
            ss = built[day]
            if not ss["eligible"]:
                continue
            labels = []
            for p in ss["nodes"]:
                known = [ad for ad in ss["outcomes"].get(p["id"], ()) if ad["_known"] <= train_by]
                positive = [ad["base_id"] for ad in known if legacy.covered_label(ad, day)]
                positives.update(positive)
                # An unmatched row is a weak zero for observed-archive retrieval,
                # never a verified negative for whether a purchase happened.
                labels.append(int(bool(positive)) if p["id"] in ss["outcomes"] else None)
            if any(label is not None for label in labels):
                train_days.append((day, labels))
        predictions = {}
        test = [day for day in predict_days if built[day]["eligible"]]
        training_stats[str(year)] = {
            "label_cutoff": train_by.isoformat(), "months": len(train_days), "positive_contracts": len(positives),
            "test_cross_edges": sum(len(built[day]["edges"]) for day in test),
            "test_edges_into_road_candidates": sum(
                target < built[day]["eligible"] for day in test for _, target, _ in built[day]["edges"]),
            "training_edges_into_labeled_positives": sum(
                labels[target] == 1 for day, labels in train_days for _, target, _ in built[day]["edges"]),
            "shuffle_swaps_available": sum(possible_swaps(built[day]) for day in test),
        }
        if len(positives) >= 2 and test:
            for arm in MODES[1:]:
                mode = "flat" if arm in {"minutes", "official_press", "all_press"} else arm
                enabled = set(KINDS if arm not in {"minutes", "official_press"} else
                              KINDS[:2] if arm == "official_press" else ())
                rows = []
                for day, labels in train_days:
                    ss = built[day]
                    active = [
                        y if not p["id"].startswith("press:") or any(row["kind"] in enabled for row in p["press"])
                        else None for p, y in zip(ss["nodes"], labels, strict=True)
                    ]
                    rows.append(batch(ss, arm, active))
                inference = [batch(built[day], arm) for day in test]
                ensemble = [fit_predict(rows, inference, mode, seed=seed, epochs=epochs) for seed in SEEDS]
                per_day = zip(*ensemble, strict=True)
                averages = [[sum(scores) / len(SEEDS) for scores in zip(*runs, strict=True)] for runs in per_day]
                predictions[arm] = dict(zip(test, averages, strict=True))
        hits = {arm: {} for arm in MODES}
        slots = Counter()
        for origin in predict_days:
            ss = built[origin]
            projects = ss["nodes"][:ss["eligible"]]
            queues = {"plan": [i for i, p in enumerate(projects) if p["plan"] is not None][:legacy.BUDGET]}
            for arm, values in predictions.items():
                scores = values.get(origin, [])
                eligible = [i for i in range(min(len(scores), len(projects)))
                            if arm != "minutes" or not projects[i]["id"].startswith("press:")]
                if arm == "official_press":
                    eligible = [i for i in eligible if not projects[i]["id"].startswith("press:")
                                or any(row["kind"] in KINDS[:2] for row in projects[i]["press"])]
                queues[arm] = sorted(eligible, key=lambda i: (-scores[i], projects[i]["id"]))[:legacy.BUDGET]
            all_queues[origin.isoformat()] = {arm: [projects[i]["id"] for i in selected]
                                               for arm, selected in queues.items()}
            for arm, queue in queues.items():
                slots[arm] += len(queue)
            month_summary(ss, origin, queues, hits, legacy, plan_by_outcome)
        yearly[str(year)] = {arm: {"hits": len(picks), "slots": slots[arm], "matches": picks}
                             for arm, picks in hits.items()}
        if predictions:
            for arm, picks in hits.items():
                entry = common.setdefault(arm, {})
                for key, value in picks.items():
                    entry.setdefault(key, value)
        print(year, {arm: len(picks) for arm, picks in hits.items()}, training_stats[str(year)], flush=True)
    write_json(output, {
        "mode": "retrospective_as_of_content", "source_admission": media_audit,
        "admitted_press": press, "ann_arbor_press": [row["id"] for row in local_press],
        "training": training_stats, "years": yearly, "queues": all_queues,
        "common": {arm: {"hits": len(picks), "median_lead_days": median(p["lead_days"] for p in picks.values())
                         if picks else None, "matches": picks} for arm, picks in common.items()},
        "pins": {path.name: legacy.digest(path) for path in (
            legacy_store / "INPUTS.json", legacy_store / "OUTCOMES.json", MEETING / "REVIEWED-LINKS.json",
            media_review, articles, graph_path, Path(__file__), Path(__file__).with_name("graph_model.py"))},
        "horizon_days": legacy.HORIZON.days, "monthly_slots": legacy.BUDGET,
        "seeds": SEEDS, "epochs": epochs,
        "unknown_policy": "Unmatched rows are weak zeros for ranking; no inferred non-purchases.",
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy_store", type=Path)
    parser.add_argument("media_review", type=Path)
    parser.add_argument("articles", type=Path)
    parser.add_argument("graph", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=40)
    args = parser.parse_args()
    run(args.legacy_store, args.media_review, args.articles, args.graph, args.output, args.epochs)


if __name__ == "__main__":
    main()
