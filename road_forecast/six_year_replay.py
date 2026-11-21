"""Re-run the road queue comparison across six requested calendar years."""

import re
import sys
from argparse import ArgumentParser
from datetime import date
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from math import ceil
from pathlib import Path
from statistics import median

from forecast import atomic_json, json_bytes, read_json
from road_forecast.sources import pdf_text

ROOT = Path(__file__).resolve().parents[1]
BACKTEST = ROOT / "michigan-dependency-backtest"
sys.path.insert(0, str(BACKTEST))
import dependency_replay as road
from phases import COUNTIES, compact, dollars

CROSS_SPEC = spec_from_file_location("six_year_cross_project", BACKTEST / "cross-project" / "replay.py")
cross = module_from_spec(CROSS_SPEC)
CROSS_SPEC.loader.exec_module(cross)

YEARS = (2018, 2020, 2022, 2023, 2024, 2025)
ARMS = ("plan", "own_phase", "route_local", "phase_and_route")
LATER = (2023, 2024, 2025)
PHASE = re.compile(r"\b(CON|PE|PES|PE-S|ROW|UTL)\s+(?=\$)")
BASE_ROW = re.compile(r"^\s*\*?\d+\*?\s+(20(?:20|21|22|23))\s+(\d{5,7})\*?\s+(.*)$")
AMEND_ROW = re.compile(r"^\s*\d+\s+(?:(?:TIP|RTP and)\s+)?(\d{5,7})\s+(20(?:20|21|22|23))\s+(.*)$")
MONEY = re.compile(r"\$\s*\d[\d,]*(?:\.\d{2})?")
ROUTE = re.compile(r"\b(I|US|M)[ -](\d{1,3})\b", re.IGNORECASE)
REMOVE = re.compile(r"\b(?:delete|deletion|abandoned|move to future TIP|move to out of current TIP)\b", re.IGNORECASE)

SOURCE_SPECS = {
    "semcog-2019-tip": ("2019-07-31", range(41, 148), BASE_ROW,
                         "51dc0fe45d0691e0b96c9d5564275e2b56eee2fbaa012212b75b60efd26d2059"),
    "semcog-2020-fall": ("2020-12-04", range(14, 16), AMEND_ROW,
                         "7875b364498ef20b6e798e18bd44ec9ab189f077f45718c3cb5bb31e0b4bd415"),
    "semcog-2021-summer": ("2021-07-22", range(12, 15), AMEND_ROW,
                           "589c31129e76c6f9cd66dd4051bfbae57178b1a6edc5a66018a083b4aff1c4c8"),
}


def source_rows(cache, key):
    as_of, page_numbers, pattern, expected_hash = SOURCE_SPECS[key]
    receipt = read_json(cache / (key + ".json"))
    blob = cache / "blobs" / expected_hash[:2] / expected_hash
    if receipt["sha256"] != expected_hash or sha256(blob.read_bytes()).hexdigest() != expected_hash:
        raise ValueError(f"Publisher document does not match captured version: {key}")
    layout = pdf_text(blob, "-layout")
    pages = layout.split("\f")
    rows = []
    for number in page_numbers:
        for line_number, line in enumerate(pages[number - 1].splitlines(), 1):
            match = pattern.match(line)
            if not match:
                continue
            first, second, tail = match.groups()
            year, job = (first, second) if pattern is BASE_ROW else (second, first)
            phase = PHASE.search(tail)
            if not phase:
                continue
            subtotal = tail[phase.end():]
            money = list(MONEY.finditer(subtotal))
            if len(money) < 2:
                continue
            scope = compact(tail[:phase.start()])
            if not scope:
                continue
            county = next((value for value in COUNTIES if scope.startswith(value + " ")
                           and not scope.startswith(value + " Region ")), "")
            action = subtotal[money[-1].end():]
            rows.append({
                "job": job, "year": int(year), "phase": phase[1].replace("PE-S", "PES"),
                "status": "removed" if pattern is AMEND_ROW and REMOVE.search(action) else "programmed",
                "scope": scope, "county": county, "plan_cost": dollars(subtotal)[-2],
                "page": number, "line": line_number, "source": key, "as_of": as_of,
            })
    if not rows:
        raise ValueError(f"No usable plan rows: {key}")
    return rows, {"id": key, "url": receipt["url"], "sha256": receipt["sha256"],
                  "as_of": as_of, "pages": sorted({row["page"] for row in rows}), "rows": len(rows),
                  "layout_sha256": sha256(layout.encode("utf-8")).hexdigest()}


def graph_for(lock):
    source_map = {source["id"]: source for source in lock["plan_sources"]}
    nodes, links = [], []
    for job, entry in lock["forecasts"].items():
        nodes.append({"kind": "project", "job": job})
        routes = set()
        for row in [entry["construction"], *(edge["from"] for edge in entry["edges"])]:
            source = source_map[row["source"]]
            for name, number in ROUTE.findall(row["scope"]):
                route = f"{name.upper()}-{number}"
                if route in routes:
                    continue
                routes.add(route)
                links.append({"type": "route", "source": "job:" + job, "target": "route:" + route,
                              "proof": {"url": source["url"], "page": row["page"],
                                        "date": row["as_of"], "sha256": source["sha256"]}})
    return {"cutoff": lock["cutoff"], "nodes": nodes, "links": links}


def freeze(archive, plans, legacy, output):
    legacy_path = legacy / "LOCK.json"
    legacy_lock = read_json(legacy_path)
    legacy_plan = legacy_lock["sources"]["gvmc-mdot.pdf"]
    row = legacy_lock["roads"]
    old_rows = [part for entry in row["forecasts"].values()
                for part in [entry["construction"], *(edge["from"] for edge in entry["edges"])]]
    locks = {2018: {**row, "plan_sources": [{"id": "gvmc-mdot.pdf", **legacy_plan,
                                           "as_of": legacy_plan["dated_by"],
                                           "pages": sorted({part["page"] for part in old_rows})}]}}
    old_route = read_json(BACKTEST / "cross-project" / "LOCK.json")["years"]
    parsed = {name: source_rows(plans, name) for name in SOURCE_SPECS}
    forecasts_by_year = {}
    for year in YEARS:
        if year in LATER:
            forecast = road.verify_committed_lock(year)
            record = old_route[str(year)]
            if record["slate_sha256"] != road.digest(BACKTEST / "runs" / str(year) / "LOCK.json"):
                raise ValueError(f"{year}: original phase and route locks disagree")
            forecasts_by_year[str(year)] = {"plan_lock": forecast, "routes": record["forecasts"]}
            continue
        origin = road.cutoff(year - 1)
        if year != 2018:
            names = ["semcog-2019-tip"] if year == 2020 else list(SOURCE_SPECS)
            sources = [parsed[name][1] for name in names]
            if any(source["as_of"] > origin for source in sources):
                raise ValueError("A plan source postdates the origin")
            history = road.load(archive, list(range(2009, year)))
            records = history["records"]
            listings = [line for name in names for line in parsed[name][0]]
            slate = road.forecasts(listings, records, year)
            if not slate:
                raise ValueError(f"{year}: empty planned cohort")
            locks[year] = {"target": year, "cutoff": origin, "plan_sources": sources,
                           "statewide": road.state_forecast(records, year),
                           "review_slots": ceil(len(slate) / 4), "forecasts": slate,
                           "history_receipt_sha256": sha256(json_bytes(history["sources"])).hexdigest()}
        locked = locks[year]
        prior = road.load(archive, [year - 1])
        forecasts_by_year[str(year)] = {
            "plan_lock": locked, "routes": cross.forecast(graph_for(locked), locked, prior),
            "route_history_receipt_sha256": sha256(json_bytes(prior["sources"])).hexdigest(),
        }
        print(year, "frozen", len(locked["forecasts"]), "candidates;", locked["review_slots"], "slots", flush=True)
    payload = {"years": forecasts_by_year, "method_sha256": road.digest(Path(__file__)),
               "legacy_2018_input_sha256": road.digest(legacy_path)}
    if output.exists():
        raise ValueError("Choose a new output path for the freeze")
    road.save(output, payload)
    print("Freeze SHA-256", road.digest(output), flush=True)


def queue_stats(registered, audit, arm):
    lock, predictions = registered["plan_lock"], registered["routes"]
    slots = lock["review_slots"]
    queue = cross.ranking(predictions, arm)[:slots]
    hits = {}
    for job in queue:
        record = audit[job]
        if record["status"] == "new_checked_bid":
            hit = record["outcome"]
            key = hit["contract"]
            if key in hits and hits[key]["advertised"] != hit["ad_day"]:
                raise ValueError("Discordant dates for one contract")
            lead = (date.fromisoformat(hit["ad_day"]) - date.fromisoformat(lock["cutoff"])).days
            if lead <= 0:
                raise ValueError("Prior notice cannot earn lead credit")
            hits[key] = {"advertised": hit["ad_day"], "lead": lead, "url": hit["ad_url"],
                         "page": hit["ad_page"], "basis": hit["ad_date_basis"]}
    printed = [item["lead"] for item in hits.values() if item["basis"] == "advertised"]
    return {"queue": queue, "hits": hits, "known_ads_in_queue": sum(
        audit[job]["status"] == "known_ad" for job in queue),
        "median_printed_lead": median(printed) if printed else None}


def score(archive, legacy, frozen, output):
    registration = read_json(frozen)
    if registration["method_sha256"] != road.digest(Path(__file__)):
        raise ValueError("Comparison code changed after freezing")
    old_scores = read_json(BACKTEST / "cross-project" / "SCORES.json")
    results = {}
    for year in YEARS:
        entry = registration["years"][str(year)]
        lock = entry["plan_lock"]
        outcomes = road.load(archive, [year])
        parsed = {kind: sum(x["kind"] == kind and x["status"] == "parsed" for x in outcomes["sources"])
                  for kind in ("ads", "resultac")}
        if not all(parsed.values()):
            raise ValueError(f"{year}: no usable archive")
        baseline = road.evaluate(lock, outcomes)
        if year == 2018 or year in LATER:
            expected = (read_json(legacy / "SCORES.json")["roads"] if year == 2018
                        else read_json(BACKTEST / "runs" / str(year) / "SCORE.json"))
            if baseline["queues"] != expected["queues"] or baseline["hit_contracts"] != expected["hit_contracts"]:
                raise ValueError(f"{year}: historical plan and phase outputs failed to reproduce")
        arms = {arm: queue_stats(entry, baseline["job_audit"], arm) for arm in ARMS}
        if year in LATER:
            old = old_scores[str(year)]["arms"]
            for arm in ARMS:
                if arms[arm]["queue"] != old[arm]["queue"] or set(arms[arm]["hits"]) != set(old[arm]["hit_contracts"]):
                    raise ValueError(f"{year}: historical route outputs failed to reproduce")
        results[str(year)] = {
            "slots": lock["review_slots"], "candidates": baseline["candidates"], "phase_linked": baseline["linked_jobs"],
            "route_name": sum(bool(pred["routes"]) for pred in entry["routes"].values()),
            "prior_route": sum(pred["historical"]["route_local"]["count"] > 0 for pred in entry["routes"].values()),
            "known_ads": baseline["known_ads"], "unresolved": baseline["unresolved"],
            "archive_parsed": parsed, "archive_expected": len(outcomes["sources"]) // 2,
            "plans": lock["plan_sources"], "arms": arms,
        }
        print(year, "scored", lock["review_slots"], {arm: len(row["hits"]) for arm, row in arms.items()}, flush=True)
    atomic_json(output, {"freeze_sha256": road.digest(frozen), "years": results})


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "score"))
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--plans", type=Path)
    parser.add_argument("--legacy", type=Path, required=True)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "freeze":
        if not args.plans:
            parser.error("freeze needs --plans")
        freeze(args.archive, args.plans, args.legacy, args.lock)
    else:
        if not args.out:
            parser.error("score needs --out")
        score(args.archive, args.legacy, args.lock, args.out)


if __name__ == "__main__":
    main()
