"""Freeze plan cohorts, rank at each issue, and score dated solicitation evidence."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
import csv
import hashlib
import json
import re

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.preprocessing import normalize

HERE = Path(__file__).resolve().parent
NONROAD = HERE.parent / "michigan-bid-autoresearch-2026-11-27" / "nonroad"
ROAD = HERE.parent.parent / "michigan-rebuild/combined-study/road-input.json"
FOLLOWUP = {"GLWA": "2026-11-30", "MDOT": "2025-12-31"}
WINDOW = timedelta(days=180)
SLOTS = 5
METHODS = ("plan", "plan_text", "plan_text_walk")
FACILITIES = {
    "Lake Huron treatment plant": r"lake huron (?:water treatment plant|wtp)",
    "Northeast treatment plant": r"northeast (?:water treatment plant|wtp)",
    "Southwest treatment plant": r"southwest (?:water treatment plant|wtp)",
    "Water Resource Recovery Facility": r"\bwrrf\b|water resource recovery facility",
    "Conner Creek pump station": r"conner creek(?: sanitary)? pump station",
}
# Exact shared CIP and same named Inkster corridor or truncated switchgear scope.
ALIASES = {
    "122016:": ("downriver transmission main loop", "122016:inkster-downriver-main"),
    "111001:": ("lh 401 switchgear", "111001:lh-401-switchgear"),
}


def load(path):
    return json.loads(path.read_bytes())


def store(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def cutoff(day):
    return (date.fromisoformat(day) + WINDOW).isoformat()


def glwa_id(package):
    for prefix, (phrase, canonical) in ALIASES.items():
        if package.startswith(prefix) and phrase in package:
            return canonical
    return package


def facilities(title):
    return sorted(name for name, rule in FACILITIES.items() if re.search(rule, title, re.I))


def road_corridor(row):
    if row.get("county") in (None, "", "Metro", "Regionwide"):
        return []
    match = re.search(r"\bMDOT\s+((?:I|US|M)-\d+)\b", row["scope"], re.I)
    return [f'{row["county"]} · {match[1].upper()}'] if match else []


def road_timing(row):
    let = row.get("scheduled_let")
    if let:
        estimate = (date.fromisoformat(let) - date.fromisoformat(row["day"])).days - 28
        return 1.0 if 1 <= estimate <= 180 else .3
    years = [int(year) for year, amount in row["funds"].items() if amount is not None and amount > 0]
    if not years:
        return .15
    lag = min(years) - date.fromisoformat(row["day"]).year
    return .65 if lag <= 1 else .3


def freeze(glwa, roads):
    candidates = {}
    for row in sorted(glwa, key=lambda item: (item["day"], item["id"])):
        package = glwa_id(row["id"])
        if package in candidates:
            if row["id"] not in candidates[package]["source_ids"]:
                candidates[package]["source_ids"].append(row["id"])
            continue
        candidates[package] = {
            "buyer": "GLWA", "id": package, "origin": row["day"],
            "title": row["title"], "reference": row["reference"],
            "family": row["reference"] if row["reference"] != "O&M" else package,
            "groups": facilities(row["title"]), "published_band": row["band"],
            "plan_score": {"handoff": 1.0, "near": .65, "far": .3}[row["band"]],
            "source_ids": [row["id"]],
            "source": {key: row[key] for key in ("url", "page", "sha256")},
        }
    for row in sorted(roads, key=lambda item: (item["day"], item["id"])):
        if row["date_quality"] != "verified" or not row["series"].startswith("six-year-lock:"):
            continue
        candidates.setdefault(row["id"], {
            "buyer": "MDOT", "id": row["id"], "origin": row["day"],
            "title": row["scope"], "family": row["id"], "reference": row["jobnet_id"],
            "groups": road_corridor(row), "plan_score": road_timing(row), "source": row["source"],
        })
    return sorted(candidates.values(), key=lambda row: (row["buyer"], row["origin"], row["id"]))


def evidence(glwa_rows, matters, bids):
    dates = defaultdict(list)
    ambiguous = defaultdict(list)
    for row in glwa_rows:
        package = glwa_id(row["pipeline_id"])
        if row["disposition"] == "rebid":
            ambiguous[package].append(row["board_report"])
        if row["disposition"] not in {"match", "after_followup"}:
            continue
        available = (matters[row["matter_id"]].get("MatterAgendaDate") or "")[:10]
        dates[package].append({
            "day": row["advertised"], "available": max(row["advertised"], available) if available else None,
            "kind": row["kind"], "notice": row["notice"], "source": row["board_report"],
        })
    for bid in bids:
        ad = bid.get("advertisement") or {}
        observed = bid.get("ad_observation") or {}
        available = (bid.get("known_by") or {}).get("day")
        close = (bid.get("close_index") or {}).get("day")
        for package in bid.get("projects", []):
            if (ad.get("day") and ad.get("url") and observed.get("status") == "exact_advertised_date"
                    and ad["day"] >= "2017-01-01" and (not close or ad["day"] <= close)):
                dates[package].append({
                    "day": ad["day"], "available": max(ad["day"], available) if available else None,
                    "kind": "Highway letting", "notice": bid["id"], "source": ad["url"], "page": ad.get("page"),
                })
            elif observed.get("url"):
                ambiguous[package].append(observed["url"])
    return dates, ambiguous


def label(row, occurrences, ambiguous):
    first = min(occurrences, key=lambda ad: (ad["day"], ad["notice"])) if occurrences else None
    origin, end = row["origin"], cutoff(row["origin"])
    if first and first["day"] <= origin:
        status = "already_advertised"
    elif end > FOLLOWUP[row["buyer"]]:
        status = "incomplete_calendar"
    elif first and first["day"] <= end:
        status = "within_180"
    elif ambiguous and not first:
        status = "ambiguous"
    elif first:
        status = "recorded_late"
    else:
        status = "unknown"
    return {"status": status, "window_end": end, "occurrence": first,
            "ambiguous_sources": sorted(set(ambiguous))}


def ranking(rows, targets, prior):
    # All visible nodes and features were in plans dated by the issue.
    vocabulary = CountVectorizer(ngram_range=(1, 2))
    vectors = normalize(vocabulary.fit_transform([row["title"] for row in rows]).astype(float))
    memberships = [set(row["groups"]) for row in rows]
    weights = np.array([[bool(group & other) if i != j else False
                         for j, other in enumerate(memberships)] for i, group in enumerate(memberships)])
    degrees = weights.sum(axis=1, keepdims=True)
    transitions = csr_matrix(np.divide(weights, degrees, out=np.zeros(weights.shape), where=degrees > 0))
    result = []
    for i in targets:
        eligible = [j for j in prior if rows[i]["family"] != rows[j]["family"]]
        similarity = (vectors[i] @ vectors[eligible].T).toarray().ravel().max() if eligible else 0.0
        seeds = np.zeros(len(rows))
        seeds[eligible] = 1
        walk = seeds.copy()
        for _ in range(140):
            updated = .15 * seeds + .85 * (transitions @ walk)
            if np.max(np.abs(updated - walk)) < 1e-10:
                walk = updated
                break
            walk = updated
        base = rows[i]["plan_score"]
        text = base + .35 * float(similarity)
        result.append({
            "id": rows[i]["id"], "plan": base, "plan_text": text,
            "plan_text_walk": text + .25 * float(walk[i]),
            "text_similarity": float(similarity), "walk_relevance": float(walk[i]),
            "eligible_seeds": len(eligible),
        })
    return result


def first_known(occurrences, origin):
    known = [ad for ad in occurrences if ad["available"] and ad["available"] < origin]
    return min(known, key=lambda ad: (ad["day"], ad["notice"])) if known else None


def is_seed(row, occurrence, origin):
    end = cutoff(row["origin"])
    return bool(occurrence and end < origin and row["origin"] < occurrence["day"] <= end)

def run(candidates, dates):
    issues = []
    for buyer in FOLLOWUP:
        cohort = [row for row in candidates if row["buyer"] == buyer]
        for origin in sorted({row["origin"] for row in cohort}):
            if cutoff(origin) > FOLLOWUP[buyer]:
                continue
            visible = [row for row in cohort if row["origin"] <= origin]
            known = [first_known(dates[row["id"]], origin) for row in visible]
            targets = [i for i, row in enumerate(visible) if row["origin"] == origin
                       and not (known[i] and known[i]["day"] <= origin)]
            prior = [i for i, row in enumerate(visible) if is_seed(row, known[i], origin)]
            scores = ranking(visible, targets, prior)
            picks = {method: [row["id"] for row in sorted(scores, key=lambda row: (-row[method], row["id"]))[:SLOTS]]
                     for method in METHODS}
            issues.append({"buyer": buyer, "origin": origin, "prior_seed_count": len(prior),
                           "graph_active": sum(row["walk_relevance"] > 0 for row in scores),
                           "scores": scores, "picks": picks})
    return issues


def summarize(candidates, labels, issues):
    summary = {}
    for buyer in FOLLOWUP:
        cohort = [row for row in candidates if row["buyer"] == buyer]
        selected = [issue for issue in issues if issue["buyer"] == buyer]
        summary[buyer] = {
            "cohort": dict(Counter(labels[row["id"]]["status"] for row in cohort)),
            "issues": len(selected),
            "active_graph_rows": sum(issue["graph_active"] for issue in selected),
            "rankers": {},
        }
        for method in METHODS:
            picks = [package for issue in selected for package in issue["picks"][method]]
            positives = [labels[p]["occurrence"] for p in picks if labels[p]["status"] == "within_180"]
            summary[buyer]["rankers"][method] = {
                "reviews": len(picks), "picks": dict(Counter(labels[p]["status"] for p in picks)),
                "distinct_notices_found": len({ad["notice"] for ad in positives}),
                "rfps_found": len({ad["notice"] for ad in positives if ad["kind"] == "RFP"}),
            }
    return summary


def hashes(paths):
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def main():
    pipeline_path = NONROAD / "sources/glwa-pipeline.json"
    glwa = load(pipeline_path)
    road = load(ROAD)
    candidates = freeze(glwa, road["plans"])
    store(HERE / "candidate-lock.json", {
        "source_sha256": hashes((pipeline_path, ROAD)), "candidates": candidates,
    })
    matter_paths = [NONROAD / "sources" / source for source in ("glwa-matters.json", "glwa-matters-2026.json")]
    matters = {str(row["MatterId"]): row for path in matter_paths for row in load(path)}
    reviewed = NONROAD / "results/glwa-verified-postings.csv"
    with reviewed.open(encoding="utf-8-sig", newline="") as stream:
        dates, ambiguity = evidence(list(csv.DictReader(stream)), matters, road["bids"])
    supplement = HERE / "glwa-supplement.json"
    for row in load(supplement):
        dates[glwa_id(row["id"])].append({k: v for k, v in row.items() if k != "id"})

    portal = HERE / "portal-status.json"
    outcomes = {row["id"]: label(row, dates[row["id"]], ambiguity[row["id"]]) for row in candidates}
    for record in load(portal)["records"]:
        outcomes[record["package"]].setdefault("portal_events", []).append(record)
    issues = run(candidates, dates)
    results = {
        "source_sha256": hashes((ROAD, reviewed, *matter_paths, supplement, portal)),
        "summary": summarize(candidates, outcomes, issues), "outcomes": outcomes, "issues": issues,
    }
    store(HERE / "results.json", results)
    print(json.dumps(results["summary"], indent=2))


if __name__ == "__main__":
    main()
