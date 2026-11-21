"""Export the county map and public project facts from the retained November issue."""

import argparse
import json
from math import cos, radians
from pathlib import Path

NETWORK = Path(__file__).resolve().parent
REPO = NETWORK.parents[1]
RUN = NETWORK.parent / "live-runs" / "rebuild-2026-11-21"
CENSUS_URL = "https://www.census.gov/geographies/mapping-files/2024/geo/carto-boundary-file.html"
MDOT = "Michigan Department of Transportation"
STIP_11 = (
    "https://www.michigan.gov/mdot/-/media/Project/Websites/MDOT/Programs/Planning/STIP/"
    "2026-2029-STIP-Amendment-Package.pdf?hash=48A97D4112FA6A04B4944B356F4DAE9C"
    "&rev=46c53ac5b95f4011bcb8c6545ba1336e"
)

# Explicitly reviewed locations which are absent from the letting table's columns.
WATCH_COUNTIES = {
    "2027-north-us23-outer-island": "Alpena",
    "2027-north-us31-mercer-campdaggett": "Emmet",
    "2027-grand-us131-100th": "Kent",
    "2027-bay-m21-swartz-bridge": "Genesee",
    "2027-superior-us2-wakefield": "Gogebic",
    "2027-metro-m153-rouge-bridge": "Wayne",
    "2027-superior-us2-escanaba": "Delta",
}
# Total Phase Cost for the exact CON rows in MDOT's FY 26–29 STIP amendment 11.
WATCH_BUDGETS = {
    "2027-north-us23-outer-island": ("221601", 1_445_833),
    "2027-superior-us2-wakefield": ("201228", 5_007_236),
    "2027-superior-us2-escanaba": ("219531", 24_171_764),
}
WORK_TYPES = {
    "bridge": "Bridge work",
    "road_preservation": "Road preservation",
    "road_reconstruction": "Road reconstruction",
    "safety": "Safety improvements",
}


def read(path):
    return json.loads(path.read_bytes())


def write(name, value):
    (NETWORK / name).write_text(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8", newline="\n",
    )


def map_data(archive):
    import shapefile

    def project(point):
        lon, lat = point[:2]
        return round((lon + 91) * 100 * cos(radians(44)), 2), round((49 - lat) * 100, 2)

    counties = []
    with shapefile.Reader(str(archive)) as source:
        for row in source.iterShapeRecords():
            if row.record.STATEFP != "26":
                continue
            shape = row.shape
            points = [project(point) for point in shape.points]
            offsets = [*shape.parts, len(points)]
            paths = [
                "M" + " ".join(f"{x},{y}" for x, y in points[start:end]) + "Z"
                for start, end in zip(offsets[:-1], offsets[1:], strict=True)
            ]
            x, y = zip(*points, strict=True)
            counties.append({
                "id": row.record.GEOID,
                "name": row.record.NAME,
                "path": "".join(paths),
                "bounds": [min(x), min(y), max(x), max(y)],
            })
    if len(counties) != 83 or len({row["id"] for row in counties}) != 83:
        raise ValueError("Expected all 83 Michigan county boundaries")
    return {"source": CENSUS_URL, "counties": sorted(counties, key=lambda row: row["name"])}


def evidence(label, url, day=None, page=None, passage=None):
    return {"label": label, "url": url, "day": day, "page": page, "passage": passage}


def current_projects(ads, as_of):
    rows = {}
    for ad in ads:
        if ad.get("ad_date_basis") != "advertised" or not ad["ad_day"] <= as_of <= ad["day"]:
            continue
        if not ad["county"]:
            continue
        route = ad["corridor"].split("|")[-1].upper()
        work_type = WORK_TYPES.get(ad["class"], "Public road work")
        place = ad["place"].removeprefix("city of ").removeprefix("township of ").title()
        title = " · ".join(part for part in (route or work_type, place) if part)
        if route:
            title += " — " + work_type.lower()
        row = {
            "id": "ad-" + ad["contract"],
            "jobs": ad["jobs"],
            "county": ad["county"],
            "title": title,
            "scope": ad["scope"],
            "kind": "current",
            "status": "Advertised",
            "letting": ad["day"],
            "agency": None if "local agency project" in ad["scope"].lower() else MDOT,
            "reason": "MDOT published a construction advertisement for this contract.",
            "sources": [evidence("MDOT construction advertisement", ad["ad_url"], ad["ad_day"],
                                 ad["ad_page"], ad["scope"])],
        }
        existing = rows.get(row["id"])
        if not existing or ad["ad_day"] < existing["sources"][0]["day"]:
            rows[row["id"]] = row
    return sorted(rows.values(), key=lambda row: (row["letting"], row["id"]))


def outlook_projects(issue, watch):
    candidates = []
    for row in issue["schedule_candidates"]:
        crosswalk = row["crosswalk"]
        sources = [evidence("MDOT projected lettings report", row["source_url"],
                            watch["schedule_source"]["report_date"], row["source_page"], row["scope"])]
        if crosswalk["url"] and (crosswalk["page"] or row["id"] == "2027-north-us23-outer-island"):
            sources.append(evidence("MDOT scope cross-check", crosswalk["url"],
                                    "2026-07-23" if not crosswalk["page"] else None,
                                    crosswalk["page"], crosswalk["scope"]))
        window = row["conditional_ad_window"] if not crosswalk["phase_timing_conflict"] else None
        jobs = row["jobs"]
        estimate = None
        if row["id"] in WATCH_BUDGETS:
            job, estimate = WATCH_BUDGETS[row["id"]]
            jobs = sorted({*jobs, job})
            sources.append(evidence("MDOT STIP construction budget", STIP_11,
                                    passage=f"Job {job} · CON total phase cost ${estimate:,}."))
        candidates.append({
            "id": row["id"],
            "jobs": jobs,
            "estimate": estimate,
            "county": WATCH_COUNTIES[row["id"]],
            "title": row["project"],
            "scope": row["scope"],
            "kind": "outlook",
            "status": "Timing under review" if crosswalk["phase_timing_conflict"] else "Schedule watch",
            "agency": MDOT,
            "letting": row["letting"],
            "window": [window["earliest"], window["latest"]] if window else None,
            "reason": crosswalk["phase_timing_conflict"] or
            "The draft MDOT schedule lists this letting. The window applies the historical 21–35 day ad-to-letting interval.",
            "sources": sources,
        })
    for row in issue["emerging"]:
        candidates.append({
            "id": row["id"],
            "county": "Washtenaw",
            "title": row["project"],
            "kind": "outlook",
            "status": "Early signal",
            "agency": MDOT if row["id"] == "annarbor-washtenaw-ave-design" else "City of Ann Arbor",
            "reason": row["stage"],
            "sources": [evidence("WEMU report", row["source_url"], row["published"],
                                 passage=row["source_quote"])],
        })
    return candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("county_shapefile_zip", type=Path)
    args = parser.parse_args()
    geography = map_data(args.county_shapefile_zip)
    watch = read(REPO / "michigan-rebuild" / "reviewed" / "live-watch.json")
    issue = read(RUN / "ISSUE-2026-11-21.json")
    notice_archive = read(RUN / "ADS-CUTOFF.json")
    as_of = issue["issued"]
    projects = current_projects(notice_archive["advertisements"], as_of) + outlook_projects(issue, watch)
    county_ids = {row["name"]: row["id"] for row in geography["counties"]}
    for row in projects:
        row["county"] = county_ids[row["county"]]
    write("michigan-counties.json", geography)
    write("county-projects.json", {"as_of": as_of, "projects": projects})


if __name__ == "__main__":
    main()
