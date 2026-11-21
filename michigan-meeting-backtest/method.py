"""Point-in-time candidate construction and conservative scope matching."""

import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256

from prepare import STAGES

ALIASES = {
    "st": "street", "streets": "street", "rd": "road", "ave": "avenue", "blvd": "boulevard", "pkwy": "parkway",
    "seventh": "7th", "fifth": "5th", "fourth": "4th", "first": "1st", "second": "2nd",
    "third": "3rd", "sixth": "6th", "eighth": "8th", "scio church": "sciochurch",
    "ann arbor saline": "annarborsaline", "state st": "state street",
}
STREET = r"(?:street|road|avenue|boulevard|parkway|drive|lane|court|trail|bikeway|corridor|bridge)"
DIRECTIONS = {"north", "south", "east", "west", "n", "s", "e", "w"}
STOP_WORDS = """
a an and are as at by city ann arbor for from in inc information is it of on or the to washtenaw
county street streets road roads avenue boulevard parkway drive lane highway trail paths sidewalk
sidewalks contract agreement construction design phase project projects program projects
improvement improvements reconstruct reconstruction rehabilitation rehab work pavement paving
resurfacing resurfacing restoration replacement restoration replace maintenance study services
engineer engineering easement easements traffic signal signals connection system resolution
authorizing authorize approve approving related funds fund art public amend amendment cost
allocation request department transportation michigan budget mdot grant plan plans apply
receive discussion presentation meeting commission select vote votes required updated update
local agency including with amount various locations unknown site citywide city-wide section
limits greenway lane lanes bikeway corridor bridge roundabout roundabouts crossings crosswalk
crosswalks railroad advanced transportation new installation capital preventive cpm removal
access intersection intersections mixed mix asphalt federal concrete parking zone permanent
temporary authorize compensation acquisition accept acceptances communication council center
area author authority reconsider enactment repairs repair filling curb ramp ramps series
enhancements projects expense finance allocation dollars improve upgrades limited shares due
share final page requirements consultant consulting proposed recommendation professional services
recommend approval awarding authorization requesting extension streetlight widening terms funding
"""
STOP = set(STOP_WORDS.split()) | DIRECTIONS
DESCRIPTOR = {
    "traffic_signals": r"\b(?:signals?|RRFB|intelligent transportation system|crosswalk lighting|arterial traffic)\b",
    "bridge": r"\bbridge\b",
    "street_renewal": r"\b(?:resurfac\w+|pavement|mill(?:ing)?|CPM|reconstruct\w+|rehabilitat\w+|"
                      r"road improvements?)\b",
    "pedestrian": r"\b(?:sidewalks?|bikeway|greenway|non.motorized|pedestrian bridge|shared.use)\b",
}
YEAR = re.compile(r"\b20\d{2}\b")
STAGE_KEYS = tuple(STAGES)
CONFLICT = {frozenset(("bridge", "traffic_signals")), frozenset(("bridge", "street_renewal"))}


def normalize(value):
    value = unicodedata.normalize("NFKC", value).lower()
    value = re.sub(r"[^a-z0-9 ]", " ", value)
    for alias in sorted(ALIASES, key=len, reverse=True):
        value = re.sub(r"\b" + alias + r"\b", ALIASES[alias], value)
    return " ".join(value.split())


def signature(value):
    text = normalize(value)
    streets = {word for word in re.findall(rf"\b(\w+) {STREET}\b", text) if word not in STOP}
    words = {word for word in text.split()
             if word not in STOP and (word.isalpha() and len(word) >= 3 or word.endswith("th"))}
    classes = {role for role, pat in DESCRIPTOR.items() if re.search(pat, text, re.IGNORECASE)}
    years = set(YEAR.findall(text))
    return streets, words, classes, years


def strength(left, right):
    roads_a, words_a, classes_a, years_a = left
    roads_b, words_b, classes_b, years_b = right
    if years_a and years_b and not years_a & years_b:
        return 0.0
    if classes_a and classes_b and all(frozenset((a, b)) in CONFLICT for a in classes_a for b in classes_b):
        return 0.0
    common = words_a & words_b
    road = roads_a & roads_b
    if not (road or len(common) > 1):
        return 0.0
    if roads_a and roads_b and not road and not (roads_a & words_b or roads_b & words_a):
        return 0.0
    # A corridor alone is insufficient for a confident cross-source scope link.
    if len(common) < 2 and not (road and classes_a & classes_b):
        return 0.0
    return (2 * len(road) + len(common) / max(1, min(len(words_a), len(words_b)))
            + 0.35 * min(len(common), 4) + 0.5 * bool(classes_a & classes_b))


def title_of(quote):
    quote = re.sub(r"\([^)]*\)", "", quote)
    quote = re.split(r"\b(?:and to (?:appropriate|authorize|amend)|\$[\d,]+)\b", quote, maxsplit=1, flags=re.IGNORECASE)[0]
    candidates = re.split(r"\b(?:for the|for|along|at the|associated with)\s+", quote, flags=re.IGNORECASE)
    for candidate in reversed(candidates):
        roads, words, classes, _ = signature(candidate)
        if roads or len(words) > 1 and classes:
            return candidate.strip(" ,:;-")
    return quote.strip(" ,:;-")


def fiscal_year(day):
    return day.year + int(day.month >= 10)


def month_rank(row, origin):
    if "year" in row:
        delta = row["year"] - fiscal_year(origin)
        return {0: 4.0, 1: 2.0, -1: 1.0}.get(delta)
    current = origin.year + int(origin.month >= 7)
    values = row["fiscal_amounts"]
    amounts = [values.get(str(current + offset), 0.0) for offset in (0, 1, -1)]
    for score, amount in zip((3.0, 1.5, 0.75), amounts):
        if amount > 0:
            return score
    return None


def plan_slate(plans, origin):
    latest = {}
    city_vintage = max((row["date"] for row in plans if row["date"] <= origin.isoformat()
                        and row["id"].startswith("cip:")), default=None)
    for row in plans:
        if row["date"] > origin.isoformat():
            break
        if row["id"].startswith("cip:") and row["date"] != city_vintage:
            continue
        latest[row["id"], row["phase"]] = row
    projects = []
    for (identity, phase), row in latest.items():
        active = month_rank(row, origin) if phase == "CON" and row["status"] not in {"removed", "abandoned"} else None
        if active is None:
            continue
        projects.append({
            "id": identity, "names": list(row["names"]), "plan_score": active,
            "plan": row, "events": [],
            "planned_phases": [latest[identity, role] for role in ("PE", "PES", "ROW", "UTL")
                               if (identity, role) in latest and
                               latest[identity, role]["status"] not in {"removed", "abandoned"}],
        })
    return sorted(projects, key=lambda x: (-x["plan_score"], x["id"]))


def admit_notes(projects, notes, origin):
    for note in notes:
        age = (origin - note["_day"]).days
        if age < 0 or age > 900:
            continue
        name, sig, normalized = note["_name"], note["_sig"], note["_normalized"]
        roads, unique, classes, _ = sig
        if not roads and (len(unique) < 2 or not classes):
            continue
        matches = []
        for project in projects:
            plan_sig = project["_signatures"][0]
            # Preserve exact named scopes. A two-word street reference can
            # describe multiple active jobs on the same corridor.
            if project["plan"] and len(plan_sig[1]) >= 3 and f" {project['_normalized']} " in f" {normalized} ":
                matches.append(project)
        if len(matches) == 1:
            matched = matches[0]
        else:
            key = "notes:" + sha256(normalized.encode()).hexdigest()[:16]
            matched = next((row for row in projects if row["id"] == key), None)
            if matched is None:
                matched = {"id": key, "names": [name], "plan_score": 0.0, "plan": None,
                           "planned_phases": [], "events": [], "_signatures": [sig]}
                projects.append(matched)
        if not any(event["file_number"] == note["file_number"] for event in matched["events"]):
            matched["events"].append(note)


def slates(inputs, origins):
    plans = sorted(inputs["plans"], key=lambda row: (row["date"], row["id"], row["page"]))
    notes = []
    for note in inputs["notes"]:
        name = title_of(note["quote"])
        notes.append({**note, "_day": date.fromisoformat(note["date"]), "_name": name,
                      "_sig": signature(name), "_normalized": normalize(name)})
    for origin in origins:
        projects = plan_slate(plans, origin)
        for p in projects:
            p["_signatures"] = [signature(name) for name in p["names"]]
            p["_normalized"] = normalize(p["names"][0])
        admit_notes(projects, notes, origin)
        yield projects


def ad_signature(row):
    body = re.split(r"\b(?:in|within) the cit(?:y|ies) of Ann Arbor\b", row["scope"], maxsplit=1, flags=re.IGNORECASE)[0]
    return signature(body)


def proposed_links(project, ads):
    if project["id"].startswith("mdot:"):
        job = project["id"].split(":", 1)[1]
        return [(10.0, ad) for ad in ads if job in ad["jobs"]]
    matches = []
    for ad in ads:
        score = max(strength(sig, ad["_signature"]) for sig in project["_signatures"])
        if score == 0 and any(sig[0] & ad["_signature"][0] for sig in project["_signatures"]):
            score = 2.6  # Review-only. A shared street requires independent scope confirmation.
        if score >= 2.6:
            matches.append((score, ad))
    return sorted(matches, key=lambda pair: (-pair[0], pair[1]["base_id"]))


def embeddings(project, origin):
    flat = [project["plan_score"] / 4, float(project["plan"] is not None)]
    date_key = origin.isoformat()
    evidence = defaultdict(list)
    for note in project["events"]:
        if note["date"] > date_key:
            raise ValueError("Future evidence entered model inputs")
        days = (origin - note["_day"]).days
        evidence[note["stage"]].append((max(0, 1 - days / 901), float(note["motion_evidence"])))
    counts = Counter({"right_of_way": 0, "design": 0})
    for row in project["planned_phases"]:
        if row["date"] > date_key:
            raise ValueError("Future plan phase entered model inputs")
        mapping = {"PE": "design", "PES": "design", "ROW": "right_of_way"}
        if row["phase"] in mapping:
            counts[mapping[row["phase"]]] += 1
    nodes = []
    for key in STAGE_KEYS:
        signals = sorted(evidence[key], reverse=True)
        recent, adoption_phrase = signals[0] if signals else (0.0, 0.0)
        nodes.append([float(bool(signals)), recent, adoption_phrase, min(len(signals), 5) / 5,
                      float(counts[key] > 0)])
    return flat, nodes
