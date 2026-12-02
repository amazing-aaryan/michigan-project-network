"""Refresh and preserve Michigan bid windows outside the MDOT trunkline feed."""

import argparse
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

from road_forecast.local_buyer_schedules import (
    GARFIELD_NOTICES, GARFIELD_PLAN, GR_NOTICES, GR_PLAN, MID_BUYING, MID_PLAN,
    garfield, grand_rapids, mid_michigan,
)

from road_forecast.public_pipeline_sources import (
    DTMB, EUNA, GLWA, MUSKEGON, SIGMA, SOCRRA, TAYLOR,
    read_dtmb, read_glwa, read_muskegon, read_socrra, read_taylor,
)
from road_forecast.schedule_tracker import DETROIT, atomic_json, json_bytes, next_monday
from road_forecast.sources import SourceError

SCHEMA = 1
READERS = {
    "dtmb": (read_dtmb, "Michigan DTMB", DTMB, SIGMA, "Publisher forecast; SIGMA bid postings require separate verification."),
    "glwa": (read_glwa, "Great Lakes Water Authority", GLWA, f"{EUNA}/portal/",
             "Publisher forecast with open and past Euna notices checked by scope."),
    "taylor": (read_taylor, "Taylor School District", TAYLOR, None,
               "Board project schedule; formal bid publication requires separate verification."),
    "muskegon": (read_muskegon, "City of Muskegon", MUSKEGON, None,
                 "City update gives a replacement bid month for its canceled park solicitation."),
    "socrra": (read_socrra, "SOCRRA", SOCRRA, None,
               "Reviewed waste collection board record. No bid window published for this case."),
    "garfield": (garfield, "Charter Township of Garfield", GARFIELD_PLAN, GARFIELD_NOTICES,
                 "Adopted water project plan with a tentative bidding month. Formal bid publication is unconfirmed."),
    "grwater": (grand_rapids, "City of Grand Rapids · Drinking water", GR_PLAN, GR_NOTICES,
                "Draft water system plan retained as a lead pending updated funding and bid timing."),
    "midcollege": (mid_michigan, "Mid Michigan College", MID_PLAN, MID_BUYING,
                   "College capital plan with a combined bidding and approval window. Formal bid publication is unconfirmed."),
}
VERSION_FIELDS = ("reference", "title", "sector", "buyer", "counties", "window", "estimate", "stage", "cycle")


def load(path, default):
    return json.loads(path.read_bytes()) if path.is_file() else default


def save_versions(archives, old, incoming, observed, day, checked_at):
    versions = dict(old)
    issued = {}
    for row in incoming:
        if not row["window"] or row["id"] in observed or row["window"]["latest"] < day:
            continue
        if row["id"] in issued:
            raise SourceError("Duplicate project identity in a buyer schedule")
        fields = {key: row[key] for key in VERSION_FIELDS}
        prior = versions.get(row["id"])
        if prior and fields == {key: prior.get(key) for key in VERSION_FIELDS}:
            version, issued_at = prior["version"], prior["issued_at"]
        else:
            issued_at = checked_at
            document = {**row, "issued_at": issued_at, "previous_version": prior["version"] if prior else None,
                        "previous_window": prior["window"] if prior else None}
            version = sha256(json_bytes(document)).hexdigest()
            path = archives / (version + ".json")
            if not path.is_file():
                atomic_json(path, document)
        latest = {**fields, "id": row["id"], "version": version, "issued_at": issued_at}
        issued[row["id"]] = {**row, **latest,
                             "previous_window": prior["window"] if prior and version != prior["version"]
                             else prior.get("previous_window") if prior else None}
        versions[row["id"]] = {**latest, "previous_window": issued[row["id"]]["previous_window"]}
    return issued, versions


def refresh(folder, now):
    feed_path = folder / "industry.json"
    previous = load(feed_path, {})
    day = now.date()
    stamp = now.isoformat()
    snapshots = folder / "industry-checks"
    archives = folder / "forecast-versions"
    for path in (snapshots, archives):
        path.mkdir(exist_ok=True)
    notices = dict(previous.get("observations", {}))
    states, forecasts, leads = [], [], []
    latest = dict(previous.get("latest", {}))
    history = {row["version"]: row for row in previous.get("history", [])}
    prior_states = {state["id"]: state for state in previous.get("sources", [])}
    for name, (reader, buyer, site, notice_portal, coverage) in READERS.items():
        state = dict(id=name, buyer=buyer, url=site, notice_portal=notice_portal, coverage=coverage,
                     checked_at=stamp)
        known = [row for row in latest.values() if row["id"].startswith(name + "-")]
        try:
            edition, rows, found = reader(folder / "industry-sources" / name, day, known)
            earlier = prior_states.get(name, {}).get("edition")
            if earlier and edition < earlier:
                raise SourceError("Publisher returned an older schedule")
            if len({row["id"] for row in rows}) != len(rows):
                raise SourceError("Publisher returned duplicate schedule lines")
            observed = {**found, **notices}
            active, latest = save_versions(archives, latest, rows, observed, day.isoformat(), stamp)
            notices = observed
            state.update(state="checked", edition=edition, planned=len(rows), active=len(active),
                         already_listed=sum(row["id"] in found for row in rows))
            forecasts.extend({**row, "source_id": name} for row in active.values())
            leads.extend({**row, "source_id": name} for row in rows
                         if not row["window"] and row["id"] not in observed)
            for row in active.values():
                version = row["version"]
                history.setdefault(version, {key: row[key] for key in
                    ("id", "title", "version", "issued_at", "window", "sector")})
        except (SourceError, OSError, RuntimeError, KeyError, ValueError, TypeError, StopIteration, IndexError) as error:
            state.update(state="stale", edition=prior_states.get(name, {}).get("edition"), error=str(error))
            forecasts.extend({**row, "stale": True} for row in previous.get("projects", [])
                             if row["source_id"] == name and row["window"]["latest"] >= day.isoformat())
            leads.extend({**row, "stale": True} for row in previous.get("leads", []) if row["source_id"] == name)
        states.append(state)
    forecasts = [row for row in forecasts if row["id"] not in notices]
    snapshots_day = next_monday(now)
    partial = any(state["state"] != "checked" for state in states)
    result = dict(
        schema=SCHEMA, checked_at=stamp, next_check_at=snapshots_day.isoformat(),
        retry_after=min(snapshots_day, now + timedelta(hours=6)).isoformat() if partial else None,
        projects=sorted(forecasts, key=lambda row: (row["window"]["central"], row["title"])),
        leads=leads, sources=states, latest=latest, observations=notices,
        history=sorted(history.values(), key=lambda row: (row["issued_at"], row["title"]), reverse=True),
    )
    atomic_json(snapshots / (now.strftime("%Y%m%dT%H%M%S%f%z") + ".json"), result)
    atomic_json(feed_path, result)
    print(f"Industry forecasts: {len(forecasts)} active windows, {len(leads)} undated leads, "
          f"{sum(state['state'] == 'checked' for state in states)}/{len(states)} sources refreshed.")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now(DETROIT)
    previous = load(args.folder / "industry.json", {})
    due = previous.get("retry_after") or previous.get("next_check_at")
    known_sources = {row["id"] for row in previous.get("sources", [])}
    if (args.force or previous.get("schema") != SCHEMA or known_sources != READERS.keys()
            or not due or now >= datetime.fromisoformat(due)):
        refresh(args.folder, now)


if __name__ == "__main__":
    main()
