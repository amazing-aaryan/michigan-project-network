"""Tune, freeze, and score consecutive year-ahead Michigan MDOT forecasts."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from math import exp, log
from pathlib import Path
import re
from statistics import mean, median

from archive import load


ROOT = Path(__file__).resolve().parent
FIRST_YEAR = 2009
FIRST_FOLD = 2012
REVIEW_SLOTS = 50
RECENCY = 0.8
WEIGHTS = (0.0, 0.5, 1.0, 2.0)
FAMILIES = ("named_endpoint", "shared_route_other_municipality")
ARMS = ("statewide", "frozen_2015", "single_year", "history", "fixed_links", "learned_links")
ROUTE = re.compile(r"(?:i|us|m)-\d+(?:-[a-z]+)?$")
METHOD_FILES = ("archive.py", "replay.py", "PROTOCOL.md", "../michigan-2015-backtest/road_replay.py")


def cutoff(year):
    return f"{year}-12-31"


def key(row):
    if not row["corridor"]:
        return ""
    county, area, facility = row["corridor"].split("|")
    return "|".join((county, row["place"] or area, facility))


def available_day(row):
    if not row["ad_day"]:
        return None
    return max(row["ad_day"], row.get("ad_revision_day") or row["ad_day"])


def observed_prices(rows, origin):
    limit = cutoff(origin)
    visited = set()
    for row in rows:
        when = row["checked_public_day"]
        if (row["bid"] and row["bid"] > 0 and when and when <= limit
                and row["day"] <= limit and row["contract"] not in visited
                and available_day(row) and available_day(row) <= limit):
            visited.add(row["contract"])
            yield row


def approved_ads(rows, origin):
    limit = cutoff(origin)
    return [row for row in rows if row["day"] <= limit and available_day(row)
            and available_day(row) <= limit]


def slate_at(rows, origin):
    return sorted({key(row) for row in approved_ads(rows, origin)
                   if int(row["day"][:4]) >= origin - 2 and key(row)})


def next_records(rows, target, slate, public_limit=None):
    origin = cutoff(target - 1)
    published = [row for row in rows if available_day(row) and available_day(row) <= origin]
    seen_jobs = {job for row in rows if row["ad_day"] and row["ad_day"] <= origin for job in row["jobs"]}
    seen_scopes = {(key(row), " ".join(row["scope"].lower().split())) for row in published if key(row)}
    found = {}
    for row in rows:
        corridor = key(row)
        if (not row["day"].startswith(f"{target}-") or corridor not in slate
                or not row["bid"] or row["bid"] <= 0 or not row["ad_day"]
                or (public_limit and available_day(row) > public_limit)
                or not origin < row["ad_day"] <= row["day"]
                or seen_jobs.intersection(row["jobs"])
                or (corridor, " ".join(row["scope"].lower().split())) in seen_scopes):
            continue
        found.setdefault(corridor, row)
    if public_limit:
        return {item: row for item, row in found.items() if row["checked_public_day"]
                and row["checked_public_day"] <= public_limit}
    return found


def weighted_classes(rows, origin):
    counts = Counter()
    for row in rows:
        age = origin - int(row["day"][:4])
        counts[row["class"]] += RECENCY ** age
    return counts


def normalize(counts, classes):
    total = sum(counts.values())
    return {kind: counts.get(kind, 0) / total for kind in classes} if total else dict.fromkeys(classes, 0)


def connections(local, work):
    county_place = defaultdict(list)
    shared = defaultdict(list)
    for target in local:
        county, place, road = target.split("|")
        county_place[county, place].append((target, re.compile(
            rf"(?<![\w-])(?<!north )(?<!south )(?<!east )(?<!west ){re.escape(road)}(?![\w-])")))
        if place and ROUTE.fullmatch(road):
            shared[county, road].append(target)
    endpoint = defaultdict(dict)
    for source, records in local.items():
        county, place, _ = source.split("|")
        for row in records:
            tail = row["connections"]
            if not tail:
                continue
            for target, pattern in county_place[county, place]:
                if target != source and pattern.search(tail):
                    ref = {"source_contract": row["contract"], "ad_url": row["ad_url"], "page": row["ad_page"]}
                    endpoint[source].setdefault(target, ref)
                    endpoint[target].setdefault(source, ref)
    return {
        item: (endpoint.get(item, {}), [
            other for other in shared[county, road] if other != item and place
        ])
        for item in work for county, place, road in [item.split("|")]
    }


def snapshot(rows, origin, slate=None, history_years=6):
    first_year = origin - history_years + 1
    visible = [row for row in approved_ads(rows, origin) if int(row["day"][:4]) >= first_year]
    distinct = {}
    for row in visible:
        distinct.setdefault(row["contract"], row)
    recent = list(distinct.values())
    if slate is None:
        slate = slate_at(rows, origin)
    by_key = defaultdict(list)
    by_county = defaultdict(list)
    classes = sorted({row["class"] for row in recent})
    if not classes:
        raise ValueError(f"No dated historical cohorts for {origin}")
    state_counts = weighted_classes(recent, origin)
    state = normalize({kind: count + 1 for kind, count in state_counts.items()}, classes)
    for row in recent:
        if row["county"]:
            by_county[row["county"]].append(row)
        corridor = key(row)
        if corridor:
            by_key[corridor].append(row)
    graph = connections(by_key, slate)
    historical = {item: weighted_classes(records, origin) for item, records in by_key.items()}
    mixes = {item: normalize(counts, classes) for item, counts in historical.items()}
    activity = {item: sum(RECENCY ** (origin - int(row["day"][:4])) for row in records
                          if int(row["day"][:4]) >= origin - 2)
                for item, records in by_key.items()}
    local_cost = defaultdict(list)
    county_cost = defaultdict(list)
    state_cost = defaultdict(list)
    for row in observed_prices(rows, origin):
        if int(row["day"][:4]) < first_year:
            continue
        kind = row["class"]
        state_cost[kind].append(row["bid"])
        county_cost[row["county"], kind].append(row["bid"])
        local_cost[key(row), kind].append(row["bid"])
    base = []
    for item in slate:
        county, _, _ = item.split("|")
        own = historical.get(item, Counter())
        county_mix = weighted_classes(by_county[county], origin)
        pool = normalize({kind: county_mix[kind] + 2 * state[kind] for kind in classes}, classes)
        scores = {kind: own[kind] + 2 * pool[kind] for kind in classes}
        endpoints, shared = graph[item]
        links = (list(endpoints), shared)
        class_feats = [
            {kind: mean(mixes[other][kind] for other in group) for kind in classes}
            if group else dict.fromkeys(classes, 0) for group in links
        ]
        events = [mean(activity[other] for other in group) if group else 0 for group in links]
        local_estimates = {}
        statewide_estimates = {}
        for kind in classes:
            prices = local_cost[item, kind]
            if len(prices) < 3:
                prices = county_cost[county, kind]
            if len(prices) < 5 and len(local_cost[item, kind]) < 3:
                prices = state_cost[kind]
            local_estimates[kind] = round(median(prices)) if prices else None
            statewide_estimates[kind] = round(median(state_cost[kind])) if state_cost[kind] else None
        base.append({
            "corridor": item, "history": scores, "state": state, "linked": class_feats,
            "priority": activity.get(item, 0), "linked_priority": events,
            "endpoint_edges": endpoints, "shared_route_edges": {
                other: {field: by_key[other][-1][field] for field in ("contract", "ad_url", "ad_page", "scope")}
                for other in shared
            },
            "historical_examples": [
                {field: row[field] for field in ("contract", "day", "scope", "ad_url", "ad_page")}
                for row in by_key[item][-3:]
            ],
            "prices": local_estimates, "state_prices": statewide_estimates,
        })
    return base


def distribution(row, weights):
    counts = {kind: value + sum(w * mix[kind] for w, mix in zip(weights, row["linked"]))
              for kind, value in row["history"].items()}
    return normalize(counts, list(counts))


def priority(row, weights):
    return row["priority"] + sum(w * value for w, value in zip(weights, row["linked_priority"]))


def fit(rows, origin):
    weights = sorted(product(WEIGHTS, repeat=len(FAMILIES)), key=lambda pair: (sum(pair), pair))
    losses = Counter()
    hits = Counter()
    folds = []
    for target in range(FIRST_FOLD, origin + 1):
        past = snapshot(rows, target - 1)
        held = next_records(rows, target, {row["corridor"] for row in past}, cutoff(origin))
        folds.append({"target": target, "slate": len(past), "known_checked_first_bids": len(held)})
        if not held:
            continue
        for w in weights:
            for row in past:
                if row["corridor"] in held:
                    estimated = distribution(row, w).get(held[row["corridor"]]["class"], 0)
                    losses[w] -= log(max(1e-8, estimated))
            ranked = sorted(past, key=lambda row: (-priority(row, w), row["corridor"]))[:REVIEW_SLOTS]
            hits[w] += sum(row["corridor"] in held for row in ranked)
    scope_weight = min(weights, key=losses.get) if losses else weights[0]
    queue_weight = max(weights, key=hits.get) if hits else weights[0]
    return {"scope": scope_weight, "queue": queue_weight, "folds": folds,
            "scope_loss": {str(w): losses[w] for w in weights}, "queue_hits": {str(w): hits[w] for w in weights}}


def prediction(row, scope_weight, queue_weight, statewide=False):
    evidence = row["state"] if statewide else distribution(row, scope_weight)
    kind = max(evidence, key=evidence.get)
    return {"class": kind, "nominal_low_bid": (row["state_prices"] if statewide else row["prices"])[kind],
            "priority": 0 if statewide else priority(row, queue_weight)}


def freeze(cache, destination, target, static=None):
    if (destination / "LOCK.json").exists():
        raise ValueError("Forecast already frozen")
    origin = target - 1
    data = load(cache, list(range(FIRST_YEAR, target)))
    rows = sorted(data["records"], key=lambda row: (row["day"], row["contract"]))
    frozen_roster = sorted(static) if static is not None else slate_at(rows, min(origin, 2015))
    current = snapshot(rows, origin, frozen_roster)
    one_year = {row["corridor"]: row for row in snapshot(rows, origin, frozen_roster, history_years=1)}
    tuned = fit(rows, origin)
    predictions = []
    for row in current:
        item = row["corridor"]
        history = prediction(row, (0, 0), (0, 0))
        predictions.append({
            "corridor": item,
            "endpoint_edges": row["endpoint_edges"], "shared_route_edges": row["shared_route_edges"],
            "historical_examples": row["historical_examples"],
            "forecast": {
                "statewide": prediction(row, (0, 0), (0, 0), statewide=True),
                "frozen_2015": static[item] if static is not None else history, "history": history,
                "single_year": prediction(one_year[item], (0, 0), (0, 0)),
                "fixed_links": prediction(row, (1, 1), (1, 1)),
                "learned_links": prediction(row, tuned["scope"], tuned["queue"]),
            },
        })
    destination.mkdir(parents=True, exist_ok=True)
    write(destination / "FORECASTS.json", {"origin": origin, "target": target, "forecasts": predictions, "fit": tuned})
    write(destination / "INPUT-SOURCES.json", data["sources"])
    files = {name: digest(destination / name) for name in ("FORECASTS.json", "INPUT-SOURCES.json")}
    write(destination / "LOCK.json", {"cutoff": cutoff(origin), "target": target, "files": files,
         "method": {name: digest(ROOT / name) for name in METHOD_FILES}})


def metrics(pairs, method):
    comparisons = [(row, bid) for row, bid in pairs if all(row["forecast"][arm]["nominal_low_bid"] for arm in ARMS)]
    factor = [abs(log(row["forecast"][method]["nominal_low_bid"] / bid["bid"])) for row, bid in comparisons]
    dollars = [abs(row["forecast"][method]["nominal_low_bid"] - bid["bid"]) for row, bid in comparisons]
    return {"matches": len(pairs), "correct_scope": sum(row["forecast"][method]["class"] == bid["class"]
                                                       for row, bid in pairs),
            "common_priced": len(comparisons), "median_cost_factor": exp(median(factor)) if factor else None,
            "median_abs_dollars": round(median(dollars)) if dollars else None}


def score(cache, destination):
    lock = read(destination / "LOCK.json")
    for where, values in ((destination, lock["files"]), (ROOT, lock["method"])):
        for name, checksum in values.items():
            if digest(where / name) != checksum:
                raise ValueError(f"Frozen artifact changed: {name}")
    target = lock["target"]
    data = load(cache, list(range(FIRST_YEAR, target + 1)))
    earlier_sources = [row for row in data["sources"] if row["day"][:4] < str(target)]
    if earlier_sources != read(destination / "INPUT-SOURCES.json"):
        raise ValueError("Historical archive receipts differ from the frozen forecast")
    rows = sorted(data["records"], key=lambda row: (row["day"], row["contract"]))
    frame = read(destination / "FORECASTS.json")["forecasts"]
    held = next_records(rows, target, {row["corridor"] for row in frame})
    pairs = [(row, held[row["corridor"]]) for row in frame if row["corridor"] in held]
    subsets = {
        "all": pairs,
        "explicit_municipality": [(row, bid) for row, bid in pairs if bid["place"]],
        "excluding_ann_arbor": [(row, bid) for row, bid in pairs if "ann arbor" not in bid["place"]],
        "endpoint_link": [(row, bid) for row, bid in pairs if row["endpoint_edges"]],
        "other_municipality": [(row, bid) for row, bid in pairs if row["shared_route_edges"]],
    }
    scores = {group: {arm: metrics(matches, arm) for arm in ARMS} for group, matches in subsets.items()}
    queue = {}
    for arm in ARMS:
        if arm == "statewide":
            continue
        ranked = sorted(frame, key=lambda row: (-row["forecast"][arm]["priority"], row["corridor"]))[:REVIEW_SLOTS]
        queue[arm] = {"slots": len(ranked), "hit": sum(row["corridor"] in held for row in ranked),
                      "correct_scope": sum(row["corridor"] in held
                                           and row["forecast"][arm]["class"] == held[row["corridor"]]["class"]
                                           for row in ranked)}
    write(destination / "MATCHES.json", held)
    write(destination / "OUTCOME-SOURCES.json", [r for r in data["sources"] if r["day"].startswith(f"{target}-")])
    write(destination / "SCORES.json", {
        "target": target, "roster": len(frame), "unresolved": len(frame) - len(pairs),
        "scores": scores, "queue": queue,
        "scope_history_only_correct": sum(row["forecast"]["history"]["class"] == bid["class"]
                                         and row["forecast"]["learned_links"]["class"] != bid["class"]
                                         for row, bid in pairs),
        "scope_learned_only_correct": sum(row["forecast"]["learned_links"]["class"] == bid["class"]
                                         and row["forecast"]["history"]["class"] != bid["class"]
                                         for row, bid in pairs),
    })


def digest(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("freeze", "score"))
    cli.add_argument("cache", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("year", type=int)
    args = cli.parse_args()
    destination = args.output / str(args.year)
    if args.action == "score":
        score(args.cache, destination)
        return
    static = None
    if args.year > 2016:
        reference = args.output / "2016" / "FORECASTS.json"
        reference_lock = read(reference.with_name("LOCK.json"))
        if digest(reference) != reference_lock["files"][reference.name]:
            raise ValueError("The frozen 2015 baseline changed")
        static = {row["corridor"]: row["forecast"]["history"] for row in read(reference)["forecasts"]}
    freeze(args.cache, destination, args.year, static)


if __name__ == "__main__":
    main()
