"""Issue immutable, source-checked Michigan construction bid forecasts."""

from argparse import ArgumentParser
from collections import defaultdict
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo
import json
import os
import sys

from road_forecast import gemini
from road_forecast.sources import Capture, SourceError, capture_ads, capture_plans, read_config, utc_now

ROOT = Path(__file__).resolve().parent
DEFAULT_STORE = ROOT / "michigan-dependency-backtest" / "live-runs"
DETROIT = ZoneInfo("America/Detroit")
METHOD = "plan-fiscal-year/v1"
SCHEMA = 1


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def read_json(path):
    return json.loads(path.read_bytes()) if path.exists() else None


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(json_bytes(value))
        stream.flush()
        os.fsync(stream.fileno())
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def immutable_json(path, value):
    if path.exists():
        if path.read_bytes() != json_bytes(value):
            raise SourceError(f"Immutable file collision: {path.name}")
    else:
        atomic_json(path, value)


@contextmanager
def writer(store):
    store.mkdir(parents=True, exist_ok=True)
    lock = store / ".writer.lock"
    try:
        with lock.open("x", encoding="ascii") as stream:
            stream.write(f"{os.getpid()} {utc_now().isoformat()}\n")
    except FileExistsError:
        raise SourceError("A writer owns the store. Verify its process has exited before removing its lock.") from None
    try:
        yield
    finally:
        lock.unlink()


def fiscal_year(day):
    return day.year + (day.month >= 10)


def effective_rows(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["job"], row["phase"]].append(row)
    effective, conflicts = {}, set()
    for key, versions in groups.items():
        job, phase = key
        newest = max(row["effective"] for row in versions)
        latest = [row for row in versions if row["effective"] == newest]
        by_publisher = {}
        for version in sorted(versions, key=lambda item: item["effective"]):
            by_publisher[version["publisher"]] = version
        comparable = latest + list(by_publisher.values())
        identities = {(v["year"], v["status"], v["job_type"], v["scope"].casefold())
                      for v in comparable}
        if len(identities) > 1:
            if phase == "CON":
                conflicts.add(job)
            continue
        effective[key] = sorted(latest, key=lambda v: (v["publisher"], v["evidence"]["page"]))[0]
    return effective, conflicts


def in_forecast_window(row, first_year, last_year):
    return (row["phase"] == "CON" and row["status"] in ("programmed", "active", "obligated")
            and row["job_type"] == "trunkline" and first_year <= row["year"] <= last_year)


def ranking_score(row, cutoff, progress=False):
    return -4 * (row["year"] - fiscal_year(cutoff)) + int(progress)


def rank(rows, ads, cutoff, proof, notice_start, signals=None):
    first_year = fiscal_year(cutoff + timedelta(days=1))
    last_year = fiscal_year(cutoff + timedelta(days=365))
    current, conflicts = effective_rows(rows)
    candidates, unknown, ads_by_job = [], {}, defaultdict(list)
    for ad in ads:
        for job in ad["jobs"]:
            ads_by_job[job].append(ad)
    counts = {"eligible": 0, "excluded_advertised": 0, "cutoff_ambiguous": 0, "quarantined": 0}
    for job, phase in sorted(current):
        r = current[job, phase]
        if not in_forecast_window(r, first_year, last_year):
            continue
        prior = ads_by_job[job]
        dated = [ad["ad_day"] for ad in prior if ad["ad_day"] and ad["ad_day"] <= cutoff.isoformat()]
        if dated:
            counts["excluded_advertised"] += 1
            counts["cutoff_ambiguous"] += cutoff.isoformat() in dated
            continue
        if any(not ad["ad_day"] for ad in prior):
            unknown[job] = "Advertisement archive contains an undated exact-job record"
        elif job not in proof or proof[job]["document_date"] < notice_start:
            unknown[job] = "Earliest possible advertisement date lacks a verified source within the covered notice history"
        else:
            related = [v["evidence"] for (key, role), v in current.items()
                       if key == job and role != "CON" and v["status"] != "removed"]
            score = ranking_score(r, cutoff, progress=bool(signals and job in signals))
            candidates.append({**r, "supporting_evidence": [r["evidence"], proof[job], *related],
                               "score": score, "outcome": "pending"})
    unknown.update(dict.fromkeys(conflicts, "Conflicting current construction records"))
    candidates.sort(key=lambda row: (-row["score"], row["job"]))
    counts.update(eligible=len(candidates), quarantined=len(unknown))
    shortlist = [{**row, "rank": i} for i, row in enumerate(candidates[:10], 1)]
    return shortlist, counts, unknown


def changes(previous, shortlist, cutoff):
    before = {r["job"]: r for r in (previous or {}).get("shortlist", [])}
    after = {r["job"]: r for r in shortlist}
    result = []
    for job in sorted(before.keys() | after.keys()):
        old, new = before.get(job), after.get(job)
        if old is None or new is None:
            result.append({"job": job, "date": cutoff, "kind": "entered" if new else "left",
                           "rank_before": old and old["rank"], "rank_after": new and new["rank"],
                           "evidence": (new or old)["evidence"]})
            continue
        updated = old["supporting_evidence"] != new["supporting_evidence"] and {
            (e["url"], e["sha256"], e["page"]) for e in old["supporting_evidence"]
        } != {(e["url"], e["sha256"], e["page"]) for e in new["supporting_evidence"]}
        if updated or (old["score"], old["rank"]) != (new["score"], new["rank"]):
            reason = ("New source version" if updated else "Fiscal-year rollover"
                      if old["score"] != new["score"] else "Queue order changed")
            result.append({"job": job, "date": cutoff, "kind": "updated", "reason": reason,
                           "rank_before": old["rank"], "rank_after": new["rank"],
                           "score_before": old["score"], "score_after": new["score"],
                           "evidence": new["evidence"] if updated else None})
    return result


def service_verified(store, previous):
    if not previous:
        return False
    by_cutoff = []
    for path in (store / "publication").glob("*.json"):
        receipt = read_json(path)
        if receipt.get("trigger") != "schedule":
            continue
        issue = read_json(store / "issues" / path.stem / "issue.json")
        if issue and sha256(json_bytes(issue)).hexdigest() == receipt["sha256"]:
            by_cutoff.append(date.fromisoformat(issue["cutoff_day"]))
    if len(by_cutoff) < 2:
        return False
    earlier, later = sorted(by_cutoff)[-2:]
    return (later - earlier).days == 7 and previous["cutoff_day"] == later.isoformat()


def make_issue(rows, ads, cutoff, proof, config, receipts, days, previous):
    local_day = cutoff.astimezone(DETROIT).date()
    shortlist, counts, unknown = rank(rows, ads, local_day, proof, config["notice_start"])
    inputs = {
        "configuration": sha256(json_bytes(config)).hexdigest(),
        "sources": list({(rec["url"], rec["sha256"]) for rec in receipts if "sha256" in rec}),
    }
    inputs["sources"].sort()
    seed = {"schema": SCHEMA, "method": METHOD, "cutoff": cutoff.isoformat(), "inputs": inputs}
    issue = {**seed, "id": sha256(json_bytes(seed)).hexdigest(), "cutoff_day": local_day.isoformat(),
             "window_start": (local_day + timedelta(days=1)).isoformat(),
             "window_end": (local_day + timedelta(days=365)).isoformat(),
             "coverage": {"region": "SEMCOG and WATS trunkline projects",
                          "notice_start": config["notice_start"], "checked_lettings": len(days),
                          "supplemental_lettings": [day for day in days if day < config["notice_start"]]},
             "counts": counts, "shortlist": shortlist,
             "changes": changes(previous, shortlist, local_day.isoformat())}
    return issue, unknown


def verify_origins(config, capture, cutoff):
    """Capture publisher evidence that establishes a lower bound for each listed exact scope."""
    from road_forecast.sources import evidence, pdf_text

    confirmed = {}
    for job, witness in config.get("job_origins", {}).items():
        day = date.fromisoformat(witness["document_date"])
        if day > cutoff:
            raise SourceError(f"Job origin for {job} postdates the cutoff")
        path, receipt = capture.get(witness["url"], pdf=True)
        if receipt["sha256"] != witness["sha256"]:
            raise SourceError(f"Job origin for {job} changed")
        pages = pdf_text(path, "-layout").split("\f")
        page = witness["page"]
        excerpt = " ".join(witness["excerpt"].split())
        if (not 1 <= page <= len(pages) or not excerpt or job not in excerpt.split()
                or excerpt not in " ".join(pages[page - 1].split())):
            raise SourceError(f"Job origin for {job} lacks a matching source passage")
        confirmed[job] = evidence(receipt, page, day.isoformat(), "Earliest possible advertisement evidence", excerpt)
    return confirmed


def gemini_plan_records(rows, ads, cutoff):
    current, _ = effective_rows(rows)
    day = cutoff.astimezone(DETROIT).date()
    first_year = fiscal_year(day + timedelta(days=1))
    last_year = fiscal_year(day + timedelta(days=365))
    excluded = {job for ad in ads if not ad["ad_day"] or ad["ad_day"] <= day.isoformat()
                for job in ad["jobs"]}
    projects = {}
    for (job, phase), row in sorted(current.items()):
        source = row["evidence"]
        if (job not in excluded and in_forecast_window(row, first_year, last_year)
                and datetime.fromisoformat(source["known_public_by"]) <= cutoff):
            projects[job] = {"year": row["year"], "excerpt": source["detail"][:1200], "phases": {}}
    for (job, phase), row in current.items():
        source = row["evidence"]
        if (job in projects and phase in gemini.PHASES and row["status"] != "removed"
                and datetime.fromisoformat(source["known_public_by"]) <= cutoff):
            projects[job]["phases"][phase] = {
                "year": row["year"], "status": row["status"],
                "excerpt": source["detail"][:1200], "evidence": source,
            }
    return projects


def extract_gemini(store, records, api_key, summary):
    verified = {}
    items = list(records.items())
    for offset in range(0, len(items), gemini.BATCH_SIZE):
        batch = dict(items[offset:offset + gemini.BATCH_SIZE])
        payload = gemini.batch_payload(batch)
        request_id = sha256(json_bytes([gemini.EXTRACTOR, gemini.MODEL, payload])).hexdigest()
        cache_path = store / "gemini-extractions" / f"{request_id}.json"
        response = read_json(cache_path)
        cached = response is not None
        if not cached:
            if summary["requests"] >= gemini.MAX_REQUESTS:
                raise SourceError("Gemini per-refresh request limit reached")
            summary["requests"] += 1
            response = gemini.request_batch(payload, api_key)
        verified.update(gemini.validate_batch(batch, response))
        if not cached:
            immutable_json(cache_path, response)
        summary["projects_processed"] += len(batch)
        summary["verified_signals"] = len(verified)
        summary["batches"].append(request_id)
    return verified


def gemini_comparison(store, rows, ads, cutoff, proof, config, baseline, source_complete, api_key):
    summary = {"state": "complete", "model": gemini.MODEL, "extractor": gemini.EXTRACTOR,
               "requests": 0, "projects_available": 0, "projects_processed": 0, "verified_signals": 0,
               "batches": [], "comparison": "withheld"}
    archive = {}
    try:
        if not api_key:
            raise SourceError("GEMINI_API_KEY is missing")
        records = gemini_plan_records(rows, ads, cutoff)
        summary["projects_available"] = len(records)
        signals = extract_gemini(store, records, api_key, summary)
        archive["signals"] = signals
        if source_complete:
            shadow, _, _ = rank(rows, ads, cutoff.astimezone(DETROIT).date(), proof,
                                config["notice_start"], signals)
            archive["method"] = "gemini-phase-progress-shadow/v1"
            archive["baseline_top10"] = [{"job": r["job"], "rank": r["rank"], "score": r["score"]}
                                         for r in baseline["shortlist"]]
            archive["gemini_top10"] = [{"job": r["job"], "rank": r["rank"], "score": r["score"],
                                       "progress_point": int(r["job"] in signals)} for r in shadow]
            summary["comparison"] = "archived"
    except SourceError as error:
        summary.update(state="partial", reason=str(error))
    except (OSError, ValueError, KeyError, TypeError):
        summary.update(state="partial", reason="Gemini inputs or cached results failed validation")
    archive["batch_ids"] = summary.pop("batches")
    summary["archive_sha256"] = sha256(json_bytes(archive)).hexdigest()
    return summary, archive


def refresh(store, config, publish_path=None, *, gemini_key=None):
    with writer(store):
        capture = Capture(store)
        started = utc_now()
        day = started.astimezone(DETROIT).date()
        previous_state = read_json(store / "latest.json") or {}
        previous = None
        if previous_state:
            prior_run = store / "issues" / previous_state["id"] / "issue.json"
            previous = read_json(prior_run)
            if previous is None or sha256(prior_run.read_bytes()).hexdigest() != previous_state["sha256"]:
                raise SourceError("Last-good pointer failed digest verification")
        rows, ads, days, proof, gaps = [], [], [], {}, []
        try:
            rows, gaps = capture_plans(capture, config)
            ads, days, notice_gaps = capture_ads(capture, config, day)
            gaps.extend(notice_gaps)
            proof = verify_origins(config, capture, day)
            if config.get("notice_inventory_reviewed") is not True:
                gaps.append({"source": "MDOT", "reason": "Prior-ad inventory coverage lacks independent reconciliation"})
        except (SourceError, ValueError, KeyError) as error:
            gaps.append({"source": "Refresh", "reason": str(error)})
        cutoff = utc_now()
        if cutoff.astimezone(DETROIT).date() != day:
            gaps.append({"source": "Refresh", "reason": "Refresh crossed Detroit midnight. Retry for the new cutoff."})
        issue, unknown = make_issue(rows, ads, cutoff, proof, config, capture.receipts, days, previous)
        if previous is None and not issue["shortlist"]:
            gaps.append({"source": "Forecast", "reason": "No eligible job has verified pre-advertisement coverage"})
        gemini_summary, gemini_archive = None, None
        if gemini_key is not None:
            gemini_summary, gemini_archive = gemini_comparison(
                store, rows, ads, cutoff, proof, config, issue, not gaps, gemini_key)
        attempt = {"started_at": started.isoformat(), "finished_at": utc_now().isoformat(),
                   "state": "partial" if gaps else "success", "gaps": gaps,
                   "request_count": capture.request_count, "plans_parsed": len(rows),
                   "lettings_checked": len(days), "jobs_quarantined": len(unknown)}
        if gemini_summary is not None:
            attempt["gemini"] = gemini_summary
        verified_schedule = service_verified(store, previous)
        attempt_id = sha256(json_bytes(attempt)).hexdigest()
        data_path = store / "attempt-data" / f"{attempt_id}.json"
        immutable_json(data_path, {"as_of": cutoff.isoformat(), "plans": rows, "advertisements": ads,
                                   "notice_lettings": days, "origin_evidence": proof})
        attempt_record = {**attempt, "inputs": capture.receipts, "quarantine": unknown,
                          "extracted_data": {"path": data_path.relative_to(store).as_posix(),
                                             "sha256": sha256(data_path.read_bytes()).hexdigest()},
                          "issue_id": None if gaps else issue["id"]}
        if gemini_archive is not None:
            attempt_record["gemini_evidence"] = gemini_archive
        immutable_json(store / "attempts" / f"{attempt_id}.json", attempt_record)
        if not gaps:
            path = store / "issues" / issue["id"] / "issue.json"
            immutable_json(path, issue)
            immutable_json(path.with_name("inputs.json"),
                           {"sources": capture.receipts, "plans": rows,
                            "pre_cutoff_ads": [ad for ad in ads if ad["ad_day"] and ad["ad_day"] <= day.isoformat()],
                            "notice_lettings": days, "config": config})
            pointer = {"id": issue["id"], "sha256": sha256(path.read_bytes()).hexdigest()}
            atomic_json(store / "latest.json", pointer)
            previous, previous_state = issue, pointer
        status = {"latest_attempt": attempt, "issue": previous, "pointer": previous_state or None,
                  "scheduled_service_verified": verified_schedule}
        atomic_json(store / "status.json", status)
        if publish_path:
            atomic_json(publish_path, status)
        return status


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cutoff", choices=("now",), default="now")
    parser.add_argument("--horizon-days", choices=(365,), type=int, default=365)
    parser.add_argument("--refresh", action="store_true", required=True)
    parser.add_argument("--gemini", action="store_true",
                        help="Extract phase progress and archive a private forecast comparison")
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    parser.add_argument("--config", type=Path, default=ROOT / "road_forecast" / "sources.json")
    parser.add_argument("--export", type=Path, help="Write the public status and last-good issue as one atomic JSON file")
    args = parser.parse_args(argv)
    try:
        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip() if args.gemini else None
        status = refresh(args.store, read_config(args.config), args.export, gemini_key=gemini_key)
    except (SourceError, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(json_bytes(status["latest_attempt"]).decode("utf-8").strip())
    return 0 if status["latest_attempt"]["state"] == "success" else 2


if __name__ == "__main__":
    sys.exit(main())
