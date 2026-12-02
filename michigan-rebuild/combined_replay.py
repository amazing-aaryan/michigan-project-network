"""Freeze forecasts and evaluate the combined Michigan research rankers."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
import platform
import re

import sklearn
import torch

import city_relationship_replay as city
from combined_model import ARMS, EDGE_TYPES, FEATURES, HORIZON, SEEDS, digest, fit_components, prepare_frames, queue, train_batches
from dependency_replay import LOCK, read
from evidence_replay import admit_press
from press_sources import write_json
from weekly_replay import MEDIA, compare, mondays, summarize

HERE = Path(__file__).resolve().parent
WAVE = HERE / "aviation-recovery-study/WAVE6-INPUTS.json"
REVIEW = HERE / "city-holdout-study/REVIEW.json"
STOP = date(2026, 6, 30)
FIRST = date(2018, 1, 1)
LAST = date(2025, 12, 31)
FIELDS = {"plans": "id", "signals": "project", "edges": "target"}
COMPONENTS = ("combined", "blend_no_graph", "all_graph", "same_inputs_flat", "project_graph", "plans")
STRICT = {"verified", "dated_bound"}


def artifact_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def normalized(text):
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def first_ad_allowed(ad):
    if not ad or not ad.get("day") or not (ad.get("url") or ad.get("source")):
        return False
    basis = (ad.get("basis") or "").casefold()
    if basis in {"advertised", "dated county solicitation notice"}:
        return True
    return any(word in basis for word in ("publication date", "publication field", "publication timestamp",
                                            "posting timestamp", "issue date", "advertised date",
                                            "printed date advertised", "dated advertisement",
                                            "date printed on signed original issuer advertisement",
                                            "report records the advertisement date", "printed original issue",
                                            "cover original issue", "date labeled as the bid ad"))


def outcome_inventories(rows):
    first, known, disposition = {}, {}, Counter()
    for bid in rows:
        identities = bid.get("projects") or [bid.get("project")]
        identities = [identity for identity in identities if identity]
        if not identities:
            disposition["no_exact_project_join"] += 1
            continue
        ad = bid.get("advertisement")
        dated = ad.get("day") if ad else None
        scope = bid.get("scope") or ""
        if re.search(r"\bRFQ\b|qualifications", scope, re.I):
            disposition["qualifications_for_other_scope"] += 1
            continue
        # A listed public invitation is known to exist no later than its own
        # archive's stated close. This bound never becomes an ad-date label.
        known_by = bid.get("known_by")
        if isinstance(known_by, dict):
            known_by = known_by.get("day")
        candidates = [day for day in (known_by, bid.get("public_by"), dated) if day]
        archive_close = (bid.get("close_index") or {}).get("day") or (bid.get("index") and bid.get("close"))
        if archive_close:
            candidates.append(archive_close)
        if archive_close and len(candidates) == 1:
            disposition["used_archive_deadline_as_existence_bound"] += 1
        bound = min(candidates, default=None)
        if bound:
            for identity in identities:
                known[identity] = min(known.get(identity, bound), bound)
        round_name = str(bid.get("notice_round") or "").casefold()
        if re.search(r"re[- ]?bid|re[- ]?ad(?:vert)?", round_name):
            disposition["rebid"] += 1
            continue
        if not first_ad_allowed(ad):
            disposition["missing_exact_original_date"] += 1
            continue
        if date.fromisoformat(dated) > STOP:
            disposition["after_score_followup"] += 1
            continue
        notice = bid.get("notice") or bid["id"]
        for identity in identities:
            record = {"notice": notice, "project": identity, "day": dated, "advertisement": ad}
            if identity not in first or (dated, notice) < (first[identity]["day"], first[identity]["notice"]):
                first[identity] = record
    # An earlier existence bound proves this dated record isn't the earliest
    # retained occurrence. Preserve the exclusion and withhold the score label.
    first = {key: row for key, row in first.items() if known.get(key, row["day"]) >= row["day"]}
    return first, known, dict(disposition)


def source_facts(roads):
    archive, review = read(WAVE), read(REVIEW)
    _, places = city.prepare(archive, review)
    places.update(roads.get("places", {}))
    if "sault" in roads.get("places", {}):
        places["sault"] = frozenset(roads["places"]["sault"])
    parts = {name: [{**row, "date_quality": "reconstructed"} for row in archive[name]] for name in FIELDS}
    for row in parts["plans"]:
        row.setdefault("series", "ann-arbor-cip")
    for row in parts["signals"]:
        if row.get("body") == "City Council" and row.get("sha256") and row.get("date") == row["day"]:
            row["date_quality"] = "verified"
        row["scope"] = row.get("scope") or row.get("quote") or row["project"]
        if row["project"] == "minutes:ann arbor ypsilanti broadband conduit" and row["day"] >= "2021-08-16":
            row["project"] = "broadband-backbone"
    for row in parts["edges"]:
        # Preserve the admitted pre-procurement evidence, never the later
        # outcome-only corroboration sometimes retained beside it.
        row.pop("outcome_only_crosscheck", None)
        row.pop("crosscheck", None)
        row["relation"] = 0
        for prefix, place in (("a2gov", "Ann Arbor"), ("muskegon", "Muskegon"),
                              ("escanaba", "Escanaba"), ("sault", "Sault Ste. Marie"),
                              ("beaverton", "Beaverton")):
            if row["source"].startswith(prefix + ":"):
                row["source_places"] = [place]
    for name in FIELDS:
        extra = review.get("city_edges" if name == "edges" else name, [])
        parts[name].extend({**row, "date_quality": "dated_bound",
                            **({"source_places": [row["peer"]]} if name == "edges" else {})}
                           for row in extra)
        parts[name].extend(roads[name])
    parts["peer_records"] = review["peer_records"]
    # No fuzzy historical join. A news item may be attached only to an
    # exact and unique reviewed scope with a public version at the cutoff.
    press, media_review = admit_press(read(MEDIA / "PRESS-REVIEW.json"), read(MEDIA / "PRESS-ARTICLES.json"), LAST.isoformat())
    by_scope = defaultdict(list)
    for plan in parts["plans"]:
        by_scope[normalized(plan["scope"])].append(plan)
    matched_press = 0
    for record in press:
        matches = {row["id"] for row in by_scope[normalized(record["project"])] if row["day"] <= record["public_by"]}
        if len(matches) == 1:
            matched_press += 1
            parts["signals"].append({"project": next(iter(matches)), "day": record["public_by"], "kind": "news",
                                     "scope": record["project"], "quote": record["quote"], "url": record["url"],
                                     "sha256": record["sha256"], "date_quality": "verified"})
    # The city review supersedes the Beaverton ad-day basis, not its candidate evidence.
    by_id = {b["id"]: b for b in archive["bids"]}
    by_id.update({b["id"]: b for b in review["bids"]})
    outcomes, known, reasons = outcome_inventories([*by_id.values(), *roads["bids"]])
    parts["known_notices"] = known
    first_plans = {}
    for row in parts["plans"]:
        day = row["day"]
        first_plans[row["id"]] = min(first_plans.get(row["id"], day), day)
    for row in review["planning_benchmarks"]:
        identity = row["project"]
        first_plans[identity] = min(first_plans.get(identity, row["day"]), row["day"])
    return parts, outcomes, places, first_plans, {
        "reconciled_labels": len(outcomes), "known_notice_candidates": len(known), "ad_dispositions": reasons,
        "media_dispositions": dict(Counter(row["status"] for row in media_review)),
        "extra_press_exact_dated_matches": matched_press,
    }


def filter_facts(data, *, strict=False, cities=None, places=None, training=False):
    if cities is None:
        identities = None
    else:
        identities = {key for key, members in places.items() if members and
                      (cities.isdisjoint(members) if training else set(members) <= cities)}
    result = {}
    for name, key in FIELDS.items():
        result[name] = [row for row in data[name]
                        if (not strict or row.get("date_quality") in STRICT)
                        and (identities is None or row[key] in identities)]
    if cities is not None:
        # Project and phase source nodes need their own supported geographic
        # membership on either side of the fold, independent of the target.
        result["edges"] = [edge for edge in result["edges"] if edge.get("source_places") and
                           (cities.isdisjoint(edge["source_places"]) if training else set(edge["source_places"]) <= cities)]
    result["known_notices"] = {key: value for key, value in data["known_notices"].items()
                               if identities is None or key in identities}
    result["peer_records"] = [row for row in data["peer_records"] if cities is None or
                              ((row["city"] not in cities) if training else (row["city"] in cities))]
    return result, identities


def snapshots(training, inference, outcomes, epochs, name):
    dates = defaultdict(list)
    for origin, snapshot in inference.items():
        quarter = date(origin.year, ((origin.month - 1) // 3) * 3 + 1, 1)
        dates[quarter - timedelta(days=1)].append((origin, snapshot))
    forecasts, fit_ledger = {}, {}
    for cutoff, entries in sorted(dates.items()):
        train, positives, negatives = train_batches(training, outcomes, cutoff)
        fit_key = cutoff.isoformat()
        if len(positives) < 2 or not negatives:
            fit_ledger[fit_key] = {"weeks": len(entries), "reason": "insufficient mature noticed outcomes",
                                   "positives": len(positives), "outside_window": len(negatives)}
            for origin, (rows, _) in entries:
                forecasts[origin.isoformat()] = baseline_only(rows)
            continue
        raw_test = [batch for _, (_, batch) in entries]
        scores, fits = fit_components(train, raw_test, epochs)
        fit_ledger[fit_key] = {"weeks": len(entries), "positives": len(positives), "outside_window": len(negatives),
                               "training": [{"origin": batch["origin"], "ids": batch["candidate_ids"]}
                                            for batch in train],
                               "train_features_sha256": digest(train), "test_features_sha256": digest(raw_test),
                               "test_candidate_ids": [{"origin": origin.isoformat(), "ids": [row["id"] for row in rows]}
                                                      for origin, (rows, _) in entries],
                               "fits": fits}
        for index, (origin, (rows, batch)) in enumerate(entries):
            forecasts[origin.isoformat()] = forecast_row(rows, {key: value[index] for key, value in scores.items()},
                                                         fit_key, fits, batch)
        print(name, fit_key, len(positives), len(entries), flush=True)
    return {"queues": forecasts, "folds": fit_ledger}


def baseline_only(rows):
    from combined_model import plan_order

    result = {}
    for name, subset in slates(rows).items():
        order = sorted([row for row in subset if row["plan"]], key=plan_order)
        result[name] = {"capacity": min(5, len(subset)), "picks": {"plans": [row["id"] for row in order[:5]]}}
    return {"fitted": False, "slates": result}


def slates(rows):
    return {"all": rows, "scheduled": [row for row in rows if row["scheduled"]],
            "unscheduled": [row for row in rows if not row["scheduled"]]}


def forecast_row(rows, values, cutoff, fits, batch):
    result = {}
    for name, subset in slates(rows).items():
        ids = {row["id"] for row in subset}
        indices = [i for i, row in enumerate(rows) if row["id"] in ids]
        picks, _ = queue(subset, {arm: [scores[i] for i in indices] for arm, scores in values.items()})
        result[name] = {"capacity": min(5, len(subset)), "picks": picks,
                        "source_types": sorted({code for _, target, code in batch["edges"] if target in indices})}
    return {"fitted": True, "fit_cutoff": cutoff, "graph_types": fits["all_graph"]["active_relations"], "slates": result}


def score(queues, outcomes, first_plan, *, horizon, lane):
    hits = {arm: {} for arm in ARMS}
    weeks, capacity, fallback = 0, 0, 0
    slots = Counter()
    annual = defaultdict(lambda: {arm: set() for arm in ARMS})
    plan = {}
    for identity, outcome in outcomes.items():
        if identity in first_plan:
            notice, day = outcome["notice"], first_plan[identity]
            plan[notice] = min(plan.get(notice, day), day)
    for raw_day, frame in sorted(queues.items()):
        origin = date.fromisoformat(raw_day)
        if origin + timedelta(days=horizon) > STOP:
            continue
        slate = frame["slates"][lane]
        if not slate["capacity"]:
            continue
        if not frame["fitted"]:
            fallback += 1
            continue
        weeks += 1
        capacity += slate["capacity"]
        for arm, ranked in slate["picks"].items():
            slots[arm] += len(ranked)
            for identity in ranked:
                notice = outcomes.get(identity)
                if not notice:
                    continue
                delta = (date.fromisoformat(notice["day"]) - origin).days
                if 0 < delta <= horizon:
                    annual[str(origin.year)][arm].add(notice["notice"])
                    hits[arm].setdefault(notice["notice"], {**notice, "origin": raw_day, "lead_days": delta,
                                                           "earliest_matched_plan": plan.get(notice["notice"])})
    return {"weeks": weeks, "fallback_weeks": fallback, "budget_per_arm": capacity,
            "filled": dict(slots), "hits": hits, "summary": summarize(hits, plan),
            "annual_hits": {year: {arm: len(values) for arm, values in cells.items()} for year, cells in annual.items()},
            "comparisons": {name: compare(hits, "combined", name) for name in COMPONENTS if name != "combined"}}


def run_history(data, outcomes, places, first_plan, directory, epochs):
    weeks = list(mondays(FIRST, LAST))
    months = [date(year, month, 1) for year in range(FIRST.year - 1, LAST.year + 1) for month in range(1, 13)]
    historical = {"reconstructed_all": (data, data, outcomes, outcomes)}
    strict_data, _ = filter_facts(data, strict=True)
    historical["independently_dated"] = (strict_data, strict_data, outcomes, outcomes)
    for index, group in enumerate(read(REVIEW)["holdouts"], 1):
        held = set(group)
        train, train_ids = filter_facts(data, cities=held, places=places, training=True)
        test, test_ids = filter_facts(data, cities=held, places=places)
        train_ads = {k: v for k, v in outcomes.items() if k in train_ids}
        test_ads = {k: v for k, v in outcomes.items() if k in test_ids}
        shared = {v["notice"] for v in train_ads.values()} & {v["notice"] for v in test_ads.values()}
        historical[f"city_group_{index}"] = (train, test,
                                             {k: v for k, v in train_ads.items() if v["notice"] not in shared},
                                             {k: v for k, v in test_ads.items() if v["notice"] not in shared})
    findings = {}
    for name, (train, test, train_ads, test_ads) in historical.items():
        result = snapshots(prepare_frames(train, months), prepare_frames(test, weeks), train_ads, epochs, name)
        path = directory / f"{name}-queues.json"
        write_json(path, result)
        locked = read(path)["queues"]
        findings[name] = {"queues_sha256": artifact_hash(path), "outcome_candidates": len(test_ads),
                          "windows": {str(horizon): {lane: score(locked, test_ads, first_plan, horizon=horizon, lane=lane)
                                                      for lane in ("all", "scheduled", "unscheduled")}
                                      for horizon in (180, 365)}}
    return findings


def run_current(path, data, outcomes, directory, epochs):
    intake = read(path)
    records = intake["candidates"]
    cutoff = intake["as_of"][:10]
    origin = date.fromisoformat(cutoff)
    months = [date(year, month, 1) for year in range(2017, 2026) for month in range(1, 13)]
    training, positives, negatives = train_batches(prepare_frames(data, months), outcomes, min(origin, STOP))
    if len(positives) < 2 or not negatives:
        raise ValueError("Current research fit has insufficient verified outcomes")
    plans, signals, edges = [], [], []
    withheld = []
    for row in records:
        identity = row["id"]
        if row.get("notice_status") in {"found", "advertised", "ambiguous"}:
            withheld.append({"id": identity, "scope": row["scope"], "reason": row["notice_status"]})
            continue
        for item in row.get("plans", []):
            plans.append({**item, "id": identity, "series": identity, "scope": row["scope"], "sector": row["sector"]})
        for item in row.get("signals", []):
            signals.append({**item, "project": identity, "scope": row["scope"], "sector": row["sector"]})
        edges.extend(row.get("edges", []))
    dated = {"plans": plans, "signals": signals, "edges": edges, "known_notices": {}, "peer_records": []}
    frames = prepare_frames(dated, [origin], after_capture=True)
    if not frames:
        raise ValueError("No scope-verified data for current research scoring")
    rows, batch = frames[origin]
    weights = directory / "current-weights"
    weights.mkdir()
    scored, fits = fit_components(training, [batch], epochs, weights)
    scores = {key: value[0] for key, value in scored.items()}
    _, ranks = queue(rows, scores)
    lookup = {row["id"]: row for row in records}
    issues = []
    for i in sorted(range(len(rows)), key=lambda i: (-ranks["combined"][i], rows[i]["id"])):
        row = rows[i]
        source = lookup[row["id"]]
        issues.append({"id": row["id"], "scope": row["scope"], "buyer": source["buyer"], "sector": row["sector"],
                       "score": ranks["combined"][i], "component_scores": {arm: value[i] for arm, value in scores.items()},
                       "plan_rank": ranks["plans"][i], "conditional_schedule": row["plan"].get("window") if row["plan"] else None,
                       "notice_status": source.get("notice_status", "unknown"), "notice_checks": source.get("notice_checks", []),
                       "evidence": source.get("sources", []), "edges": row["edges"]})
    official = [
        row for row in issues if row["notice_status"] == "complete_exact_scope_clear"
        and lookup[row["id"]].get("documented_origin") and row["notice_checks"]
    ]
    result = {"issued_at": datetime.now().astimezone().isoformat(), "source_cutoff": cutoff,
              "horizon_end": (origin + timedelta(days=180)).isoformat(), "first_ad_forecasts": official,
              "research_scores": issues, "excluded": withheld, "fits": fits, "input_sha256": artifact_hash(path),
              "candidate_ids": [row["id"] for row in rows], "inference": batch,
              "train_features_sha256": digest(training), "train_positive": len(positives),
              "train_outside_window": len(negatives), "training_cutoff": min(origin, STOP).isoformat()}
    write_json(directory / "current-model-issue.json", {**result, "sha256": digest(result)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roads", type=Path, help="Frozen combined road adapter output")
    parser.add_argument("intake", type=Path, help="Fresh, reviewed current source intake")
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--current-only", action="store_true")
    parser.add_argument("--historical-only", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    data, outcomes, places, plans, dispositions = source_facts(read(args.roads))
    basis = [args.roads, WAVE, REVIEW, LOCK, Path(__file__), HERE / "combined_archive.py",
             MEDIA / "PRESS-REVIEW.json", MEDIA / "PRESS-ARTICLES.json",
             HERE / "combined_model.py", HERE / "graph_model.py"]
    if not args.historical_only:
        basis.append(args.intake)
    manifest = {"files": {path.name: artifact_hash(path) for path in basis}, "model": "combined bid ranking v1",
                "python": platform.python_version(), "sklearn": sklearn.__version__, "torch": torch.__version__,
                "epochs": args.epochs, "seeds": SEEDS, "features": FEATURES, "edge_types": EDGE_TYPES,
                "slots_per_lane_week": 5, "archive_followup": STOP.isoformat(), "dispositions": dispositions,
                "cohort": {key: len(data[key]) for key in (*FIELDS, "peer_records")},
                "facts_sha256": digest(data)}
    write_json(args.output / "manifest.json", manifest)
    if not args.current_only:
        findings = run_history(data, outcomes, places, plans, args.output, args.epochs)
        write_json(args.output / "metrics.json", findings)
    if not args.historical_only:
        run_current(args.intake, data, outcomes, args.output, args.epochs)


if __name__ == "__main__":
    main()
