"""Rank source-checked bid expectations and preserve weekly issues."""

import argparse
from datetime import date, datetime, timedelta
from functools import partial
from hashlib import sha256
import re
from pathlib import Path
from math import isfinite
from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup
import fitz

from road_forecast.industry_forecast import load
from road_forecast.alternate_notices import collect_alternates, pdf, text_at
from road_forecast.dependency_rank import (
    DEFAULT_DEPENDENCY_FIT, RANKING_METHOD, load_dependency_fit, rank_with_dependencies,
)
from road_forecast.municipal_bid_tracking import EGR, THREE_RIVERS, municipal_tracking
from road_forecast.plan_text_model import explain_prediction, fiscal_inputs, load_model
from road_forecast.public_pipeline_sources import (
    EUNA, MUSKEGON, MUSKEGON_PRIOR_AD, clean, glwa_document, glwa_table, json_response,
    normalize, read_muskegon, record, source,
)
from road_forecast.schedule_tracker import DETROIT, atomic_json, json_bytes, next_monday, original
from road_forecast.sources import Capture, SourceError
from road_forecast.weekly_discovery import STIP, read_schedule


CONNER_BOARD = "https://glwater.legistar.com/LegislationDetail.aspx?GUID=75BAA127-AF0E-424D-A676-F5FDB3D10D7C&ID=7984522&Options=&Search="
CONNER_STORM = "https://glwater.legistar.com/LegislationDetail.aspx?FullText=1&GUID=9F45825C-5B61-4FD4-BC3C-66D4400A76C4&ID=7255522"
LAKE_DESIGN = "https://glwater.legistar.com/LegislationDetail.aspx?FullText=1&GUID=FE8EE7AB-7710-4B45-9805-DD38F5A0E53F&ID=5028192&Options=&Search="
WRRF_PRIOR = "https://glwater.legistar.com/View.ashx?GUID=4C5A199B-4F1A-46C3-A513-DA9BD6CF8580&ID=12417927&M=F"
MUSK_BIDS = "https://muskegon-mi.gov/business-engagement/bid-opportunities/"
MUSK_DESIGN = "https://www.muskegon-mi.gov/documents/view/3/7381/"
MUSK_NEWS = "https://www.wgvunews.org/news/2026-10-14/muskegon-seeks-public-feedback-on-proposed-third-street-wharf-waterfront-park-designs"
NOVI_JOB = "223735"
NOVI_PROJECT = "https://www.cityofnovi.org/betterroadsahead/11-mile-taft-roundabout/"
NOVI_PRESENTATION = "https://www.cityofnovi.org/media/fann4ke3/260309presentation.pdf"
GLWA_SCOPES = (
    ("232002", "Conner Creek Sanitary Pump Station", r"conner creek.*(?:pump|sanitary)|\b232002\b"),
    ("111012", "Lake Huron Water Treatment Plant Flocculation Improvements",
     r"(?:lake huron|lhwtp).*floccul|\b111012\b"),
    ("260803", "WRRF Roof Improvements - Phase II", r"(?:wrrf|water resource recovery facility).*roof|roof.*wrrf|\b260803\b"),
)


def html(capture, url):
    path, receipt = capture.get(url)
    page = BeautifulSoup(path.read_bytes(), "html.parser")
    return page, clean(page.get_text(" ")), receipt


def passage(capture, url, label, text, day=None, kind="official", required=()):
    _, content, receipt = html(capture, url)
    if any(clean(fragment).casefold() not in content.casefold() for fragment in (text, *required)):
        raise SourceError(f"Reviewed scope missing from {label}")
    start = content.casefold().index(text.casefold())
    return {**source(receipt, label, content[start:start + len(text)], day=day), "kind": kind}


def glwa_inventory(capture, day):
    records, receipts = [], []
    for section in ("Open", "Past"):
        path, receipt = capture.get(f"{EUNA}/PublicPortal/get{section}PublicOpportunitiesSectionData")
        result = json_response(path)
        rows = result["payload"]["projects"]
        if result["success"] != 1 or not isinstance(rows, (dict, list)):
            raise SourceError(f"GLWA's {section.lower()} inventory was unavailable")
        rows = list(rows.values()) if isinstance(rows, dict) else rows
        if section == "Past" and not any(str(item.get("DateClose") or "").startswith(
                tuple(str(year) for year in range(day.year - 15, day.year))) for item in rows):
            raise SourceError("GLWA's past listing no longer includes older notices")
        records.extend(rows)
        receipts.append({**source(receipt, f"GLWA {section.lower()} public opportunities",
                                  f"{len(rows)} listed solicitations", day=day.isoformat()), "count": len(rows)})
    return {item["ProjectID"]: item for item in records}, receipts


def glwa_predictions(folder, day):
    capture = Capture(folder, hosts={"www.glwater.org", "glwater.bonfirehub.com", "glwater.legistar.com"})
    month, pdf, receipt = glwa_document(capture, day)
    rows = glwa_table(pdf, receipt, month)
    inventory, notices = glwa_inventory(capture, day)
    predictions, withheld = [], {}
    edition = month.isoformat()
    for reference, title, query in GLWA_SCOPES:
        candidates = [row for row in rows if row["reference"] == reference and row["title"] == title
                      and row["stage"] == "Construction" and row["window"]]
        if len(candidates) != 1:
            continue
        row, = candidates
        evidence, signals, exclusions, dependencies = [], [], set(), []
        try:
            if reference == "232002":
                signals.append(passage(capture, CONNER_BOARD, "GLWA board resolution 2026-111",
                                       "construction of a new sanitary pump station", "2026-04-22", "minutes",
                                       required=("Final action: 4/22/2026", "CIP #232002", "Status: Passed")))
                evidence.append(passage(capture, CONNER_STORM, "Older storm-pump contract",
                                        "Conner Creek Pump Station Storm Water Pump Replacements",
                                        "2025-03-26", required=("0001210", "adjacent Conner Creek Sanitary Pump Station")))
                exclusions.add("0001210")
            elif reference == "111012":
                design = passage(capture, LAKE_DESIGN, "Earlier flocculator design contract",
                                 "technical assistance to GLWA during public bidding of the construction contract",
                                 "2021-07-28", required=("2004549", "design phase services"))
                evidence.append(design)
                dependencies.append(dependency_edge("glwa-contract-2004549", design))
                exclusions.add("2004549")
            elif reference == "260803":
                pdf_path, prior_receipt = capture.get(WRRF_PRIOR, pdf=True)
                with fitz.open(pdf_path) as report:
                    award = clean(report[0].get_text())
                if not all(fragment in award for fragment in ("2300394", "260802", "7/31/23", "Select Roofs")):
                    raise SourceError("GLWA's older roof package could not be distinguished")
                evidence.append(source(prior_receipt, "GLWA procurement board report · CIP 260802",
                                       "Contract 2300394, CIP 260802. Advertised July 31, 2023.", day="2023-07-31", page=1))
                exclusions.add("2300394")
            matches = [item for item in inventory.values() if re.search(
                query, normalize(item["ProjectName"] + " " + item["ReferenceID"]))]
            unresolved = [item for item in matches if not exclusions.intersection(normalize(item["ReferenceID"]).split())]
            if unresolved:
                withheld[row["id"]] = {"reason": "Check possible same-scope GLWA notices",
                                       "matches": [dict(title=item["ProjectName"], reference=item["ReferenceID"],
                                                        url=f"{EUNA}/opportunities/{int(item['ProjectID'])}",
                                                        close=item.get("DateClose")) for item in unresolved]}
                continue
            row["sources"][0]["day"] = edition
            predictions.append({**row, "plan_day": edition, "event": "construction solicitation",
                                "dependency_edges": dependencies,
                                "sources": [*row["sources"], *signals, *evidence], "signals": signals,
                                "notice_checks": notices,
                                "notice_status": "No same-scope match in GLWA's public open and past listings."})
        except (SourceError, OSError, ValueError) as error:
            withheld[row["id"]] = {"reason": str(error)}
    return predictions, withheld, notices


def bidnet_inventory(capture, day):
    root, text, receipt = html(capture, MUSK_BIDS)
    links = {a["href"] for a in root.find_all("a", href=True) if
             a["href"].rstrip("/") == "https://www.bidnetdirect.com/mitn/muskegonmi"}
    if len(links) != 1 or "special third st wharf project bid" not in text.casefold():
        raise SourceError("Muskegon's official bid routes changed")
    special = {urljoin(MUSK_BIDS, a["href"]) for a in root.find_all("a", href=True)
               if "special third st wharf" in normalize(a.get_text(" "))}
    if special != {MUSKEGON_PRIOR_AD}:
        raise SourceError("Muskegon published a different special wharf notice")
    url, = links
    page, _, _ = html(capture, url)
    receipts, matches = [source(receipt, "Muskegon official bid index", "Special Third Street Wharf bid route")], {}
    for state in ("Open", "Closed", "Awarded"):
        targets = {urljoin(url, a["href"]) for a in page.find_all("a", href=True)
                   if clean(a.get_text(" ")) == f"{state} Solicitations"}
        if len(targets) != 1:
            raise SourceError(f"Muskegon's {state.lower()} BidNet list is missing")
        listing, text, receipt = html(capture, targets.pop())
        if "City of Muskegon, MI" not in text or f"{state} Solicitations" not in text:
            raise SourceError("BidNet did not return the city's notice list")
        items = listing.select(".sol-title a[href]")
        if not items and "there are no" not in text.casefold():
            raise SourceError("BidNet returned no recognizable bids or empty-list message")
        if listing.select('a[rel="next"], .pagination a[href*="page"]'):
            raise SourceError("Muskegon BidNet list gained additional pages")
        receipts.append({**source(receipt, f"Muskegon BidNet · {state.lower()}",
                                  f"{len(items)} visible titles", day=day.isoformat()), "count": len(items)})
        for item in items:
            title = clean(item.get_text(" "))
            link = urljoin(url, item["href"])
            if re.search(r"(?:third|3rd) (?:st|street)|wharf|public access path", normalize(title)):
                matches[link] = title
    return receipts, matches


def muskegon_predictions(folder, day):
    _, rows, _ = read_muskegon(folder / "plan", day)
    capture = Capture(folder / "notice", hosts={
        "muskegon-mi.gov", "www.muskegon-mi.gov", "www.bidnetdirect.com",
        "www.wgvunews.org", "engage.zencity.io",
    })
    notices, matches = bidnet_inventory(capture, day)
    row, = rows
    prior_design = passage(capture, MUSK_DESIGN, "Muskegon commission packet · design scope",
                           "for design services at Third Street Wharf", "2026-08-25",
                           required=("Third Street Wharf Consulting Services", "$96,621"))
    unresolved = [dict(title=value, url=link) for link, value in matches.items() if "/0000429174?" not in link]
    if unresolved:
        return [], {row["id"]: {"reason": "Check possible same-scope Muskegon notices", "matches": unresolved}}, notices
    signals = [passage(capture, MUSK_NEWS, "WGVU · Third Street Wharf designs",
                       "multiple design plans for the Third Street Wharf project", "2026-10-14", "news")]
    cancellation = passage(capture, MUSKEGON, "Muskegon City · earlier construction round canceled",
                           "the city stopped the bidding process and returned the unopened bids")
    # The city confirms the designer must prepare bid documents before the re-advertisement.
    dependencies = []
    try:
        handoff = passage(capture, MUSKEGON, "Muskegon City · design to rebid",
                          "prepare the plans and documents needed to put the project out to bid",
                          day.isoformat(), required=("Progressive Companies", "Third St Park Project Update"))
        dependencies.append(dependency_edge("muskegon-third-street-wharf-design", handoff))
    except SourceError:
        # Keep the existing schedule if the supporting dependency copy changes.
        pass
    row["sources"][0]["day"] = day.isoformat()
    return [{**row, "plan_day": day.isoformat(), "event": "construction rebid",
             "signals": signals, "sources": [*row["sources"], cancellation, prior_design, *signals],
             "dependency_edges": dependencies,
             "notice_checks": notices, "notice_status": "October construction round canceled. Public bid routes showed no replacement posting."}], {}, notices


def road_notice_inventory(folder, day, now):
    tracking = load(folder / "tracking.json", {})
    discovery = load(folder / "discovery.json", {})
    checked = tracking.get("last_complete_day")
    tracking_stamp = tracking.get("checked_at")
    discovery_stamp = discovery.get("checked_at")
    next_check = tracking.get("next_check_at")
    if (not checked or not 0 <= (day - date.fromisoformat(checked)).days < 8
            or tracking.get("state") != "checked" or not tracking_stamp or not discovery_stamp
            or datetime.fromisoformat(tracking_stamp) != datetime.fromisoformat(discovery_stamp)
            or (now and (not next_check or datetime.fromisoformat(next_check) <= now))
            or any(row["source"] in {"MDOT plans", "MDOT bid archive"} for row in discovery.get("gaps", []))
            or not tracking.get("lettings_checked")):
        raise SourceError("Current MDOT discovery and completed notice scan could not be paired")
    blocked = {str(job) for job in (*discovery["advertised_jobs"], *discovery["holds"], *discovery["review_holds"])}
    notice = {"label": "MDOT checked letting reports", "url": tracking["notice_index"], "day": checked,
              "passage": f"{len(tracking['lettings_checked'])} report editions checked from letting "
                         f"{tracking['scan_from_letting']} through the latest indexed sessions."}
    return discovery, blocked, notice


def road_predictions(folder, day, *, now=None):
    discovery, blocked, notice = road_notice_inventory(folder, day, now)
    rows = []
    for row in discovery["projects"]:
        if str(row["job"]) in blocked or row["window"]["earliest"] <= day.isoformat():
            continue
        schedule, plan = row["sources"]
        rows.append({**row, "sector": "Roads, bridges and pathways", "buyer": "Michigan Department of Transportation",
                     "reference": "JobNet " + row["job"], "event": "construction solicitation",
                     "plan_day": schedule["day"], "scope_text": plan["passage"], "signals": [],
                     "stip_funding_job": str(row["job"]), "stip_funding_type": "T",
                     "window_source": "Projected letting and historical advertisement lag", "notice_checks": [notice],
                     "notice_status": "No matching JobNet in the retained MDOT notice scan.",
                     })
    return rows, {}, [notice]


def novi_predictions(folder, day, *, now, baseline):
    discovery, blocked, notice = road_notice_inventory(folder, day, now)
    key = "novi-roundabout-" + NOVI_JOB
    if NOVI_JOB in blocked or any(str(row["job"]) == NOVI_JOB for row in discovery["projects"]):
        return [], {key: {"reason": "JobNet already appears in the MDOT inventory or requires review."}}, [notice]

    capture = Capture(folder / "plans-text-sources" / "Novi",
                      hosts={"www.cityofnovi.org", "cityofnovi.org", "mdotgis.state.mi.us", "www.michigan.gov"})
    schedule = text_at(*pdf(capture, NOVI_PRESENTATION), "Novi council presentation",
                       r"March 2027\s*[–-]\s*MDOT Bid Letting", day=date(2026, 3, 9),
                       required=("Final package submittal to MDOT", "June 2027"))
    progress = passage(capture, NOVI_PROJECT, "Novi project update",
                       "Start: June 2027", "2026-10-13",
                       required=("Updated: October 13, 2026", "Current Status: Project Planning",
                                 "11 Mile & Taft Roundabout", "$1.4 million federal grant"))
    fields = ("AGN_NAME", "CNTY_DESC", "RPT_WK_DESC", "STIP_FSCL_YR", "STIP_STAT_DESC", "PHASE_STATUS")
    query = urlencode({"where": f"JOBNET_ID={NOVI_JOB} AND PHASE_TYPE_ABBRV='CON' AND JOB_TYPE_CD='L'",
                       "outFields": ",".join(fields), "returnGeometry": "false", "f": "json"})
    path, receipt = capture.get(f"{STIP}/4/query?{query}")
    table = json_response(path)
    scopes = {tuple(row["attributes"][field] for field in fields) for row in table["features"]}
    scope = "Install Roundabout at Taft Rd and 11 Mile Road intersection"
    if table.get("exceededTransferLimit") or scopes != {("Novi", "Oakland", scope, 2027, "Approved", "Programmed")}:
        raise SourceError("Novi's approved local construction scope or status changed")
    stip = source(receipt, "MDOT approved STIP · JobNet " + NOVI_JOB, scope, day=day.isoformat())

    _, projected = read_schedule(capture, day)
    matches = [row for row in projected if all(term in normalize(" ".join((
        row["route"], row["location"], row["work"]))) for term in ("11 mile", "taft", "roundabout"))]
    letting_days = {date.fromisoformat(row["letting"]) for row in matches}
    if len(letting_days) > 1:
        raise SourceError("Conflicting MDOT projected letting dates for the Novi roundabout")
    # Where MDOT has no matched date, use the full buyer-published letting month.
    anchors = [min(letting_days)] * 3 if letting_days else [date(2027, 3, number) for number in (1, 16, 31)]
    evidence = [schedule, progress, stip]
    timing = "City letting month and historical MDOT advertisement lag"
    reason = "Novi schedules a March 2027 MDOT bid opening."
    if matches:
        evidence.append(matches[0]["source"])
        timing = "MDOT projected letting and historical advertisement lag"
        reason = f"MDOT projects a bid opening on {anchors[0]:%B %d, %Y} for this scope."
    lag = original(baseline)["lag"]
    window = {label: (letting - timedelta(days=lag[percentile])).isoformat()
              for label, letting, percentile in zip(("earliest", "central", "latest"), anchors,
                                                    ("p90", "median", "p10"), strict=True)}
    if window["earliest"] <= day.isoformat():
        return [], {key: {"reason": "The modeled advertisement window has already begun."}}, [notice]
    row = record(key, "JobNet " + NOVI_JOB, "11 Mile Road and Taft Road roundabout",
                 "Roads, bridges and pathways", "City of Novi / MDOT", ["Oakland"], window,
                 reason + " Novi’s October update retains a June construction target "
                 "and $1.4 million federal grant. The approved STIP identifies this exact construction scope.",
                 evidence, stage="Approved STIP · local project")
    return [{**row, "plan_day": schedule["day"], "scope_text": scope, "signals": [progress],
             "stip_funding_job": NOVI_JOB, "stip_funding_type": "L",
             "event": "construction solicitation", "window_source": timing,
             "notice_checks": [notice], "notice_status": "No matching JobNet in the retained MDOT notice scan."}], {}, [notice]


def stip_funding(folder, rows, day):
    """Use unique approved cost records for the exact construction job and fiscal year."""
    jobs = {row["stip_funding_job"]: row["stip_funding_type"] for row in rows if row.get("stip_funding_job")}
    if not jobs:
        return
    if any(not job.isdecimal() or kind not in {"L", "T"} for job, kind in jobs.items()):
        raise SourceError("Invalid construction job identifier for program funding lookup")
    capture = Capture(folder, hosts={"mdotgis.state.mi.us"})
    endpoint = f"{STIP}/4/query?"
    filter_text = (f"STIP_FSCL_YR BETWEEN {day.year} AND {day.year + 3} AND "
                   "PHASE_TYPE_ABBRV = 'CON' AND STIP_STAT_DESC = 'Approved' "
                   "AND PHASE_STATUS IN ('Programmed','Active','Obligated')")
    fields = "JOBNET_ID,JOB_TYPE_CD,STIP_FSCL_YR,TOT_PRJ_COST"
    options = {"outFields": fields, "returnDistinctValues": "true", "returnGeometry": "false", "f": "json"}
    query = urlencode({**options, "where": "JOBNET_ID IN (" + ",".join(sorted(jobs)) + ") AND " + filter_text})
    path, receipt = capture.get(endpoint + query)
    table = json_response(path)
    if not isinstance(table.get("features"), list) or table.get("exceededTransferLimit"):
        raise SourceError("Incomplete approved MDOT construction funding response")
    candidates = {}
    for feature in table["features"]:
        attrs = feature["attributes"]
        job = str(attrs["JOBNET_ID"])
        year, amount = attrs["STIP_FSCL_YR"], attrs["TOT_PRJ_COST"]
        if jobs.get(job) != attrs["JOB_TYPE_CD"] or not isinstance(year, int):
            continue
        if type(amount) not in (int, float) or not isfinite(amount) or amount < 0:
            amount = None
        candidates.setdefault(job, {}).setdefault(year, set()).add(amount)
    for row in rows:
        job = row.get("stip_funding_job")
        if job is None:
            continue
        row["fiscal_start_month"] = 10
        row["funds"] = {str(year): next(iter(values)) if len(values) == 1 else None
                        for year, values in candidates.get(job, {}).items()}
        year, amount, _ = fiscal_inputs(row["funds"], day, 10)
        if year is None:
            continue
        label = "Approved MDOT construction program funding"
        detail = urlencode({**options, "where": f"JOBNET_ID = {job} AND ({filter_text})"})
        passage = f"JobNet {job} · Construction FY {year}"
        passage += f" · Program cost ${amount:,.0f}" if amount is not None else " · Unique amount unavailable"
        row["sources"] = [*row["sources"], source(receipt, label, passage, url=endpoint + detail, day=day.isoformat())]


def rank(rows, fitted, day):
    end = day + timedelta(days=fitted["horizon_days"])
    result = []
    for row in rows:
        window = row["window"]
        if date.fromisoformat(window["latest"]) < day or date.fromisoformat(window["central"]) > end:
            continue
        fiscal_start = row.get("fiscal_start_month", 7)
        year, amount, gap = fiscal_inputs(row.get("funds", {}), day, fiscal_start)
        calculation = explain_prediction(fitted["fit"], row.get("scope_text", row["title"]),
                                         window, day, row["plan_day"], row["signals"],
                                         amount=amount or 0, fiscal_gap=gap)
        calculation["program"] = {"year": year, "amount": amount, "gap_years": gap if year else None}
        result.append({key: value for key, value in {**row, "model_score": calculation["score"],
                                                    "score_calculation": calculation,
                                                    "window_source": row.get("window_source", "Buyer schedule")}.items()
                       if key not in {"signals", "plan_day", "scope_text", "stip_funding_job", "stip_funding_type"}})
    return sorted(result, key=lambda row: (-row["model_score"], row["id"]))


def dependency_edge(identity, evidence):
    return {"source": identity, "url": evidence["url"], "day": evidence["day"],
            "label": evidence["label"], "quote": evidence["passage"],
            "sha256": evidence["sha256"], "page": evidence["page"]}


def refresh(folder, now, *, baseline=None, dependency_fit=DEFAULT_DEPENDENCY_FIT):
    day = now.date()
    feed_path = folder / "predictions.json"
    previous = load(feed_path, {})
    fitted = load_model()
    graph_fit = load_dependency_fit(dependency_fit, day)
    rows, excluded, checks, gaps = [], {}, {}, []
    readers = (("GLWA", glwa_predictions, folder / "plans-text-sources" / "GLWA"),
               ("Muskegon", muskegon_predictions, folder / "plans-text-sources" / "Muskegon"),
               ("MDOT", partial(road_predictions, now=now), folder))
    if baseline is not None:
        readers += (("Novi", partial(novi_predictions, now=now, baseline=baseline), folder),)
    for buyer, reader, directory in readers:
        try:
            available, holds, receipts = reader(directory, day)
            rows.extend(available)
            excluded.update(holds)
            checks[buyer] = receipts
        except (SourceError, OSError, RuntimeError, KeyError, ValueError, TypeError) as error:
            gaps.append({"source": buyer, "reason": str(error)})
    extra, posted, holds, fallback_checks, notes, fallback_gaps = collect_alternates(folder / "plans-text-sources", day)
    rows.extend(extra)
    excluded.update(holds)
    checks.update(fallback_checks)
    gaps.extend(fallback_gaps)
    tracking = municipal_tracking(previous, holds, checks, now)
    suppressed = set(holds) | {row["id"] for row in tracking if row["observations"]}
    rows = [row for row in rows if row["id"] not in suppressed]
    for row in rows:
        for identity, name in ((EGR, "Abonmarche"), (THREE_RIVERS, "Fleis & VandenBrink")):
            if row["id"] == identity and checks.get(name):
                row["notice_checks"] = [*row["notice_checks"], *checks[name]]
    try:
        stip_funding(folder / "plans-text-sources" / "MDOT construction funding", rows, day)
    except (OSError, SourceError, ValueError, KeyError, TypeError) as error:
        gaps.append({"source": "MDOT construction funding", "reason": str(error)})
    issue = {"schema": 2, "checked_at": now.isoformat(), "model": fitted["id"],
             "feature_version": "shared-fiscal-program-v1",
             "weights_sha256": fitted["fit"]["weights_sha256"],
             "horizon_end": (day + timedelta(days=fitted["horizon_days"])).isoformat(),
             "scope": "Source-checked upcoming packages and explicitly identified rebids",
             "ranking_method": RANKING_METHOD, "dependency_fit": graph_fit,
             "first_ad_verified": 0, "projects": rank_with_dependencies(rank(rows, fitted, day), graph_fit, day),
             "possible_matches": excluded,
             "posted_notices": posted, "record_checks": notes, "checks": checks, "gaps": gaps,
             "municipal_tracking": tracking}
    versions = folder / "forecast-versions"
    versions.mkdir(parents=True, exist_ok=True)
    key = sha256(json_bytes(issue)).hexdigest()
    atomic_json(versions / f"{key}.json", issue)
    next_check = next_monday(now)
    history = [{"version": key, "checked_at": now.isoformat(), "projects": len(issue["projects"])},
               *previous.get("history", [])]
    retry = timedelta(minutes=15) if any(row["source"] == "MDOT" for row in gaps) else timedelta(hours=6)
    atomic_json(feed_path, {**issue, "version": key, "history": history, "next_check_at": next_check.isoformat(),
                            "retry_after": min(next_check, now + retry).isoformat() if gaps else None})
    affected = sum(bool(row["dependency_ranking"]["edges"]) for row in issue["projects"])
    print(f"Plans, text and dependencies: {len(issue['projects'])} ranked projects, "
          f"{affected} with an eligible prerequisite, {len(gaps)} incomplete sources.")


def restore_issue(folder, seed, now):
    feed_path = folder / "predictions.json"
    if not seed or not seed.is_file():
        return
    first = load(seed, {})
    previous = load(feed_path, {})
    if first.get("version") == previous.get("version"):
        return
    if not 0 <= (now - datetime.fromisoformat(first["checked_at"])).total_seconds() < 8 * 86_400:
        return
    last = previous.get("checked_at")
    if last and datetime.fromisoformat(first["checked_at"]) <= datetime.fromisoformat(last):
        return
    # A release may append to the exact saved public history. If a scheduled
    # run has advanced the live pointer, use that run and let it refresh instead.
    if first["history"][1:] != previous.get("history", []):
        return
    issue = {key: value for key, value in first.items()
             if key not in {"version", "history", "next_check_at", "retry_after"}}
    key = sha256(json_bytes(issue)).hexdigest()
    if first["version"] != key or first["history"][0]["version"] != key:
        raise SourceError("Packaged model issue failed digest verification")
    versions = folder / "forecast-versions"
    versions.mkdir(parents=True, exist_ok=True)
    atomic_json(versions / f"{key}.json", issue)
    atomic_json(feed_path, first)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--seed", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--dependency-fit", type=Path, default=DEFAULT_DEPENDENCY_FIT,
                        help="Use a different historical dependency coefficient")
    args = parser.parse_args()
    now = datetime.now(DETROIT)
    restore_issue(args.folder, args.seed, now)
    previous = load(args.folder / "predictions.json", {})
    due = previous.get("retry_after") or previous.get("next_check_at")
    if (args.force or previous.get("schema") != 2 or previous.get("ranking_method") != RANKING_METHOD
            or previous.get("feature_version") != "shared-fiscal-program-v1"
            or "municipal_tracking" not in previous
            or not due or now >= datetime.fromisoformat(due)):
        refresh(args.folder, now, baseline=args.baseline, dependency_fit=args.dependency_fit)


if __name__ == "__main__":
    main()
