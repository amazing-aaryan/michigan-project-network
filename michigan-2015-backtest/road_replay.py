"""Freeze and score a 2015 Michigan MDOT corridor recurrence backtest."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import mean, median


ORIGIN = date(2015, 12, 31)
ARCHIVE = "https://mdotjboss.state.mi.us/BidLetting/"
COUNTIES = (
    "Alcona Alger Allegan Alpena Antrim Arenac Baraga Barry Bay Benzie Berrien Branch Calhoun "
    "Cass Charlevoix Cheboygan Chippewa Clare Clinton Crawford Delta Dickinson Eaton Emmet "
    "Genesee Gladwin Gogebic Grand-Traverse Gratiot Hillsdale Houghton Huron Ingham Ionia "
    "Iosco Iron Isabella Jackson Kalamazoo Kalkaska Kent Keweenaw Lake Lapeer Leelanau Lenawee "
    "Livingston Luce Mackinac Macomb Manistee Marquette Mason Mecosta Menominee Midland Missaukee "
    "Monroe Montcalm Montmorency Muskegon Newaygo Oakland Oceana Ogemaw Ontonagon Osceola Oscoda "
    "Otsego Ottawa Presque-Isle Roscommon Saginaw Sanilac Schoolcraft Shiawassee St-Clair St-Joseph "
    "Tuscola Van-Buren Washtenaw Wayne Wexford"
).replace("St-", "St.-").split()
COUNTY_NAMES = {name.replace("-", " ").lower(): name.replace("-", " ") for name in COUNTIES}
COUNTY = re.compile(
    r"\b(" + "|".join(re.escape(name).replace(r"\.", r"\.?") for name in COUNTY_NAMES) + r")\s+County\b",
    re.I,
)
PLACE = re.compile(r"\b(city|village|township) of ([A-Z][\w.' -]+?)(?=,|\s+in\s|\s+and\s|$)")
ROUTE = re.compile(
    r"(?<![\w-])(I|US|M)[ -]?(\d{1,3})(?:[ -]?(business route|business loop|business spur|"
    r"business|connector|BL|BR|BUS|BS|CONN|SPUR|LOOP))?"
    r"(?:[ -]?(?:EB|WB|NB|SB))?(?![\w-])", re.I
)
ROAD_SUFFIX = r"road|street|avenue|drive|boulevard|lane|highway|parkway|trail|way|court|place|circle"
MAIN = re.compile(
    r"\b(?:on|along)\s+([^,;]+?)(?=\s+(?:from|between|at|over|under|across|near|in|"
    r"(?:north|south|east|west) of)\s+|[,;.]|$)", re.I
)
CLASSES = {
    "bridge": r"\b(?:bridge|deck (?:patching|replacement|overlay)|superstructure|substructure|beam repair|bearings)",
    "road_reconstruction": r"\b(?:road(?:way)? reconstruction|reconstruction|pavement replacement|"
    r"roundabout|new roadway|full depth|realignment)",
    "road_preservation": r"\b(?:resurfacing|resurface|cold milling|crack (?:seal|treatment)|"
    r"chip seal|microsurfac|thin overlay|asphalt overlay|pavement (?:repair|patching)|"
    r"pavement removal|concrete pavement repairs|pavement markings)",
    "water_and_drainage": r"\b(?:water\s*main|sanitary|storm sewer|drainage|culvert|"
    r"retention|water quality)",
    "traffic_and_safety": r"\b(?:traffic signals?|signal upgrades|guardrail|lighting|signing|"
    r"rumble strips|intelligent transportation)",
    "walking_and_cycling": r"\b(?:sidewalk|shared[ -]use|multi[ -]use|pedestrian|bike|bicycle|"
    r"non[ -]motorized|boardwalk)",
}
CLASS_RULES = {name: re.compile(pattern, re.I) for name, pattern in CLASSES.items()}
KINDS = sorted([*CLASSES, "other"])
AD_ID = re.compile(r"^\s*(\d{3})\s+(\d{4,6}-\d{5,7})\b", re.M)
RESULT_ID = re.compile(r"^\s*Project:\s*[^\n]*?\b(\d{4,6}-\d{5,7})\b", re.M)
JOB = re.compile(r"\b(\d{5,7})[A-Z]\b")
AD_BODY = re.compile(
    r"Description:\s*(.*?)(?=\b(?:Required (?:DBE|SBP)|Net Classification|"
    r"Estimated Pages|Completion Date|See proposal)\b|\Z)", re.S
)
RESULT_BODY = re.compile(
    r"Description:\s*(.*?)(?=\n\s*(?:[\d.]+\s*%\s*(?:DBE|SBP)|"
    r"No (?:DBE|SBP)|Bidder|Total Number of Bidders)\b|\Z)", re.S
)


def compact(value):
    return " ".join(value.split())


def normalize(value):
    value = re.sub(r"[^a-z0-9 -]", " ", value.lower())
    replacements = {
        "rd": "road", "st": "street", "ave": "avenue", "blvd": "boulevard",
        "hwy": "highway", "dr": "drive", "ln": "lane", "pkwy": "parkway",
        "n": "north", "s": "south", "e": "east", "w": "west",
    }
    return " ".join(replacements.get(word, word) for word in value.split())


def work_kind(description):
    matches = []
    for kind, pattern in CLASS_RULES.items():
        match = pattern.search(description)
        if match:
            matches.append((match.start(), kind))
    return min(matches)[1] if matches else "other"


def route_key(match):
    aliases = {"business route": "br", "business loop": "bl", "business spur": "bs",
               "business": "br", "bus": "br", "connector": "conn"}
    variant = match[3].lower() if match[3] else ""
    suffix = f"-{aliases.get(variant, variant)}" if variant else ""
    return f"{match[1].lower()}-{match[2]}{suffix}"


def corridor_fields(description):
    matches = list(COUNTY.finditer(description))
    counties = sorted({COUNTY_NAMES[m[1].lower().replace("st ", "st. ")] for m in matches})
    places = {f"{m[1]} of {normalize(m[2])}" for m in PLACE.finditer(description)}
    place = next(iter(places)) if len(places) == 1 else ""
    main = MAIN.search(description)
    if len(counties) != 1 or re.search(r"\bcounties\b", description, re.I) or not main:
        return counties, place, "", "", ""
    facility = normalize(main[1])
    routes = {route_key(match) for match in ROUTE.finditer(main[1])}
    if len(routes) > 1:
        return counties, place, "", "", ""
    if routes:
        facility = next(iter(routes))
        area = ""
    else:
        if not place or not re.fullmatch(rf"[a-z0-9 -]+ (?:{ROAD_SUFFIX})", facility):
            return counties, place, "", "", ""
        if re.search(r"\b(?:various|multiple|several|and)\b", facility):
            return counties, place, "", "", ""
        area = place
    tail = description[main.end():]
    tail = re.split(r"\s+in (?:the )?|\s+and\s+(?:on|along)\s+|[,;]\s*" + re.escape(counties[0]),
                    tail, maxsplit=1, flags=re.I)[0]
    if not re.match(r"\s+(?:from|between|at|over|under|across)\b", tail, re.I):
        tail = ""
    tail = ROUTE.sub(route_key, normalize(tail))
    key = "|".join((counties[0], area, facility))
    return counties, place, facility, key, tail


def load_year(cache, year, kind):
    index = (cache / "mdot-index.capture").read_text(encoding="utf-8")
    days = sorted(set(re.findall(rf'title="({year}-\d\d-\d\d)"', index)))
    records = []
    coverage = []
    id_pattern, text_pattern = (AD_ID, AD_BODY) if kind == "ads" else (RESULT_ID, RESULT_BODY)
    for day in days:
        stem = f"{day}-{kind}.pdf"
        source = cache / stem
        transcript = cache / f"{stem}.txt"
        urls = f"{ARCHIVE}getFileByName.htm?fileName={day}/{kind}.pdf"
        receipt = {"day": day, "url": urls, "kind": kind}
        coverage.append(receipt)
        if not source.exists() or not transcript.exists() or not source.read_bytes().startswith(b"%PDF-"):
            receipt["status"] = "missing_or_invalid"
            continue
        receipt["sha256"] = sha256(source.read_bytes()).hexdigest()
        txt = transcript.read_text(encoding="utf-8")
        stamp = re.search(r"Update date:\s*(\d{1,2}/\d{1,2}/\d{4})", txt, re.I)
        if stamp:
            month, day_of_month, yyyy = (int(token) for token in stamp[1].split("/"))
            receipt["updated"] = date(yyyy, month, day_of_month).isoformat()
        receipt["headers"] = len(list(id_pattern.finditer(txt)))
        count = 0
        for page, text in enumerate(txt.split("\f"), 1):
            ids = list(id_pattern.finditer(text))
            for idx, match in enumerate(ids):
                block = text[match.start():ids[idx+1].start() if idx+1 < len(ids) else len(text)]
                scope = text_pattern.search(block)
                if not scope:
                    continue
                description = compact(scope[1])
                if not description:
                    continue
                contract = match[2] if kind == "ads" else match[1]
                jobs = sorted({contract.split("-")[1], *JOB.findall(block[:scope.start()])})
                counties, place, facility, key, tail = corridor_fields(description)
                # Checked report headers place the bid before the Project line. Abstain
                # if several project records share a page and binding is ambiguous.
                bid = re.search(r"Low Bid:\s*\$([\d,.]+)", text, re.I) if kind != "ads" and len(ids) == 1 else None
                advertised = re.search(r"Date Advertised:\s*(\d{1,2}/\d{1,2}/\d{4})", block)
                if not advertised and kind == "ads":
                    advertised = re.search(r"Notice of Advertisement\s+(\d{1,2}/\d{1,2}/\d{4})", text)
                records.append({
                    "contract": contract, "jobs": jobs, "day": day, "page": page, "url": urls,
                    "scope": description, "counties": counties, "place": place,
                    "facility": facility, "corridor": key, "connections": tail,
                    "class": work_kind(description), "publisher_update": receipt.get("updated"),
                    "ad_date_text": advertised[1] if advertised else None,
                    "bid": float(bid[1].replace(",", "")) if bid else None,
                })
                count += 1
        receipt.update(parsed=count, status="parsed" if count else "no_parseable_rows")
    return records, coverage


def unique_projects(records):
    found = {}
    for row in sorted(records, key=lambda r: (r["day"], r["contract"], r["page"])):
        found.setdefault(row["contract"], row)
    return list(found.values())


def road_graph(rows):
    by_county = defaultdict(list)
    nodes = defaultdict(list)
    for row in rows:
        if row["corridor"]:
            nodes[row["corridor"]].append(row)
    for key in nodes:
        by_county[key.split("|")[0]].append(key)
    edges = {}
    for key, events in nodes.items():
        for row in events:
            if not row["connections"]:
                continue
            for target in by_county[key.split("|")[0]]:
                _, place, road = target.split("|")
                if target == key or (place and place != row["place"]):
                    continue
                pattern = rf"(?<![\w-])(?<!north )(?<!south )(?<!east )(?<!west ){re.escape(road)}(?![\w-])"
                if re.search(pattern, row["connections"]):
                    pair = tuple(sorted((key, target)))
                    edges.setdefault(pair, {"corridors": pair, "contract": row["contract"],
                        "kind": "named_endpoint_or_crossing", "source": row["url"], "page": row["page"]})
    return nodes, list(edges.values())


def distribution(rows):
    counts = Counter(row["class"] for row in rows)
    return {kind: counts[kind] / len(rows) for kind in KINDS}


def amount_for(kind, tiers):
    for label, rows, required in tiers:
        prices = [row["bid"] for row in rows if row["class"] == kind]
        if len(prices) >= required:
            return {"nominal_low_bid": round(median(prices)), "cost_pool": label, "cost_comparables": len(prices)}
    return {"nominal_low_bid": None, "cost_pool": None, "cost_comparables": 0}


def freeze(cache, destination):
    ads, coverage = load_year(cache, 2015, "ads")
    checked, costs_coverage = load_year(cache, 2015, "resultac")
    rows = unique_projects(ads)
    nodes, edges = road_graph(rows)
    links = defaultdict(list)
    for edge in edges:
        lhs, rhs = edge["corridors"]
        links[lhs].append(rhs)
        links[rhs].append(lhs)
    prices = []
    ads_by_id = {row["contract"]: row for row in rows}
    for row in unique_projects(checked):
        advertised = ads_by_id.get(row["contract"])
        if advertised and row["bid"] and row["publisher_update"] and row["publisher_update"] <= str(ORIGIN):
            prices.append({**advertised, "bid": row["bid"]})
    overall = distribution(rows)
    state_kind = max(KINDS, key=overall.get)
    by_county = defaultdict(list)
    price_county = defaultdict(list)
    price_corridor = defaultdict(list)
    for row in rows:
        if len(row["counties"]) == 1:
            by_county[row["counties"][0]].append(row)
    for row in prices:
        if len(row["counties"]) == 1:
            price_county[row["counties"][0]].append(row)
        price_corridor[row["corridor"]].append(row)
    predictions = []
    for key, local in sorted(nodes.items()):
        county, _, road = key.split("|")
        neighbors = sorted(links[key])
        county_counts = Counter(row["class"] for row in by_county[county])
        local_counts = Counter(row["class"] for row in local)
        local_prior = {
            kind: (county_counts[kind] + 2 * overall[kind]) / (len(by_county[county]) + 2)
            for kind in KINDS
        }
        local_scores = {kind: local_counts[kind] + 2 * local_prior[kind] for kind in KINDS}
        linked_mix = [distribution(nodes[neighbor]) for neighbor in neighbors]
        graph_scores = {kind: value + (2 * mean([mix[kind] for mix in linked_mix]) if linked_mix else 0)
                        for kind, value in local_scores.items()}
        year = 2016 if len(local) >= 2 else 2017
        tiers = [("corridor", price_corridor[key], 3), ("county", price_county[county], 5), ("state", prices, 1)]
        methods = {}
        for method, scores in (("history", local_scores), ("graph", graph_scores)):
            predicted = max(KINDS, key=scores.get)
            methods[method] = {"class": predicted, "year": year, **amount_for(predicted, tiers)}
        methods["statewide"] = {"class": state_kind, "year": 2017, **amount_for(state_kind, [("state", prices, 1)])}
        count = len(local)
        graph_priority = count + (0.5 * mean([len(nodes[n]) for n in neighbors]) if neighbors else 0)
        predictions.append({"corridor": key, "county": county, "road": road, "neighbors": neighbors,
            "n_2015": count, "graph_priority": graph_priority, "anchor_contracts": [row["contract"] for row in local],
            "places_2015": sorted({row["place"] for row in local} - {""}), "forecast": methods})
    if not ads or not prices or not predictions:
        raise ValueError("No usable 2015 forecast frame or pre-cutoff bid prices")
    write(destination / "ROAD-SOURCES.json", {"advertisements": coverage, "price_sources": costs_coverage,
        "distinct_advertisements": len(rows), "cost_comparables": len(prices),
        "counties_named": sorted({county for row in rows for county in row["counties"]})})
    write(destination / "ROAD-GRAPH.json", {"cutoff": str(ORIGIN), "projects": rows, "edges": edges,
        "all_2015_job_numbers": sorted({job for row in ads for job in row["jobs"]})})
    write(destination / "ROAD-FORECASTS.json", {"cutoff": str(ORIGIN), "forecasts": predictions})


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8", newline="\n")


def read(path):
    return json.loads(path.read_bytes())


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("cache", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    if (args.output / "ROAD-FORECASTS.json").exists():
        raise SystemExit("Forecast file already exists. Use a different staging directory to reproduce it.")
    args.output.mkdir(parents=True, exist_ok=True)
    freeze(args.cache, args.output)


if __name__ == "__main__":
    main()
