"""Read public minute bodies and dated program rows into auditable forecast inputs."""

import argparse
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

import fitz
from collect_minutes import get, write_json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from road_forecast.sources import pdf_text

ITEM = re.compile(r"(?m)^\s*(?:[A-Z]{1,3}-\d+\s*)?(\d{2}-\d{4})\s+")
PAGE_FOOT = re.compile(r"\bCity of Ann Arbor\s+Page\s+\d+.*", re.IGNORECASE)
PUBLIC_WORK = re.compile(
    r"\b(?:roads?|streets?|avenues?|boulevards?|parkways?|corridors?|roundabouts?|sidewalks?|bikeways?|crosswalks?|"
    r"traffic signals?|bridge|pavement|resurfac\w+|intersection|streetscape|greenway)\b", re.IGNORECASE
)
EXCLUDE = re.compile(
    r"\b(?:award (?:a |the )?(?:construction )?contract|bid tabulation|"
    r"street clos(?:ing|ure)|dta? dda board|liquor license|event permit|annexation|rezon\w+|"
    r"change order|closeout|emergency repair|on.call|granting of easement|"
    r"site plan|planned unit development|brownfield)\b", re.IGNORECASE
)
STAGES = {
    "right_of_way": r"\b(?:easements?|right.of.way)\b",
    "construction_agreement": r"\b(?:michigan department of transportation|MDOT)\b.*\b(?:agreement|contract)\b"
                              r"|\b(?:agreement|contract)\b.*\b(?:michigan department of transportation|MDOT)\b",
    "design": r"\b(?:design|engineering services|preliminary engineering|engineering agreement)\b",
    "funding": r"\b(?:grant|funding|appropriat\w+|cost.shar\w+|millage)\b",
    "proposal": r"\b(?:plans?|propos\w+|study|recommend\w+|presentation|update|public hearing|concept\w+)\b",
}
LEGISLATIVE = re.compile(
    r"(?:^|\n)[ \t]*(?P<title>Resolution\b|Communication\b|Presentation\b|Public Hearing\b|Discussion\b|Update\b)",
    re.IGNORECASE,
)
WATS_ROW = re.compile(
    r"^\s*(20\d{2})\s+Local(?: Bridge)?\s+(\d{5,7})\s+.*?Washtenaw\s+Ann Arbor\s{2,}"
    r"(.+?)\s{2,}.*?\b(CON|PE|PES|ROW|UTL)\s+(Programmed|Active|Abandoned)\b", re.IGNORECASE
)


def checked_pdf(cache, record):
    path = cache / record["file"]
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError(f"Changed PDF at {path}")
    return raw


def compact(value):
    return " ".join(value.split())


def classify(text):
    if not PUBLIC_WORK.search(text) or EXCLUDE.search(text):
        return None
    if re.search(r"\bconstruction contract\b", text, re.IGNORECASE) and not re.search(
        r"\b(?:MDOT|Michigan Department of Transportation)\b", text, re.IGNORECASE
    ):
        return None
    if re.search(r"\bITB[\s.-]*\d", text, re.IGNORECASE):
        return None
    return next((key for key, pattern in STAGES.items() if re.search(pattern, text, re.IGNORECASE)), None)


def minutes_signals(cache):
    index = json.loads((cache / "index.json").read_bytes())
    signals = {}
    for record in index["minutes"]:
        if "file" not in record:
            continue
        raw = checked_pdf(cache, record)
        published = record["published_utc"][:10]
        if published < record["meeting"]:
            print(f"Excluded meeting {record['id']} with inconsistent publication date", flush=True)
            continue
        with fitz.open(stream=raw, filetype="pdf") as pdf:
            for page_number, page in enumerate(pdf, 1):
                page_text = page.get_text(sort=True)
                anchors = list(ITEM.finditer(page_text))
                for i, match in enumerate(anchors):
                    stop = anchors[i + 1].start() if i + 1 < len(anchors) else len(page_text)
                    original = page_text[match.end():stop]
                    title_start = LEGISLATIVE.search(original)
                    if not title_start and record["body"] == "City Council":
                        continue
                    prefix = compact(original[:title_start.start("title")]) if title_start else ""
                    if prefix and not re.match(r"^(?:\d+ |Enactment No:|Approved|A motion)", prefix, re.IGNORECASE):
                        continue
                    excerpt = original[title_start.start("title"):] if title_start else original
                    lines = []
                    for line in excerpt.splitlines()[:11]:
                        line = line.strip()
                        if lines and (not line or PAGE_FOOT.match(line)
                                      or line.startswith(("A motion", "Enactment", "Approved", "Amended"))):
                            break
                        if line:
                            lines.append(line)
                    quote = compact(" ".join(lines))
                    stage = classify(quote)
                    if not stage or len(quote) < 30:
                        continue
                    key = f"{record['id']}:{match[1]}"
                    if key not in signals:
                        signals[key] = {
                            "id": key, "file_number": match[1], "stage": stage, "quote": quote,
                            "date": published, "page": page_number, "meeting": record["meeting"],
                            "url": record["url"], "sha256": record["sha256"], "body": record["body"],
                            "motion_evidence": bool(re.search(r"\b(?:Enactment No:|motion carried|Approved)\b",
                                                              original, re.IGNORECASE)),
                        }
    return sorted(signals.values(), key=lambda x: (x["date"], x["id"]))


def city_plan_rows(cohorts, vectors):
    metadata = {item["cohort_id"]: item for item in json.loads(cohorts.read_bytes())["cohorts"]}
    rows = []
    for vintage in json.loads(vectors.read_bytes())["cohorts"]:
        detail = metadata[vintage["cohort_id"]]
        pin = detail["source_pdf_pin"]
        if sha256(Path(pin["path"]).read_bytes()).hexdigest() != pin["sha256"]:
            raise ValueError("City plan source digest mismatch")
        for row in vintage["rows"]:
            identity = row["project_id_printed"]
            if not identity.startswith(("TR-SC-", "TR-AT-", "TR-BR-", "TR-OT-")):
                continue
            dollars = {year: float(cell["usd"]) for year, cell in row["money"].items()
                       if year.isdigit() and cell.get("usd") is not None}
            rows.append({
                "id": "cip:" + identity, "date": detail["cutoff"], "names": [row["name_printed"]],
                "phase": "CON", "fiscal_amounts": dollars, "status": "programmed",
                "url": detail["source_url"], "page": row["pdf_page"], "sha256": pin["sha256"],
            })
    return rows


def regional_rows(early, amendment_cache):
    from road_forecast.six_year_replay import source_rows

    rows = []
    for slug in ("semcog-2019-tip", "semcog-2020-fall", "semcog-2021-summer"):
        batch, receipt = source_rows(early, slug)
        for row in batch:
            if not re.search(r"\bWashtenaw\s+Ann Arbor\b", row["scope"], re.IGNORECASE):
                continue
            rows.append({
                "id": "mdot:" + row["job"], "date": row["as_of"], "names": [row["scope"]],
                "phase": row["phase"], "year": row["year"], "status": row["status"],
                "url": receipt["url"], "page": row["page"], "sha256": receipt["sha256"],
            })
    phases = sys.modules["phases"]
    receipts, later = phases.inputs(amendment_cache, "2025-12-31")
    by_source = {row["id"]: row for row in receipts}
    layouts = {row["id"]: (amendment_cache / (row["file"] + ".pdf.txt")).read_text(
        encoding="utf-8").split("\f") for row in receipts}
    for row in later:
        if row["source"] == "wats-2022" or not row.get("scope"):
            continue
        meta = by_source[row["source"]]
        page_line = layouts[meta["id"]][row["page"] - 1].splitlines()[row["line"] - 1]
        if not re.search(r"\bWashtenaw[ ,]+Ann Arbor\b", page_line, re.IGNORECASE):
            continue
        rows.append({
            "id": "mdot:" + row["job"], "date": row["as_of"], "names": [row["scope"]],
            "phase": row["phase"], "year": row["year"], "status": row["status"],
            "url": meta["url"], "page": row["page"], "sha256": meta["sha256"],
        })
    rows.extend(wats_rows(layouts["wats-2022"], by_source["wats-2022"]))
    return rows


def wats_rows(pages, meta):
    rows = []
    for page_number, page in enumerate(pages, 1):
        for line in page.splitlines():
            match = WATS_ROW.match(line)
            if match:
                year, job, name, phase, status = match.groups()
                rows.append({
                    "id": "mdot:" + job, "date": meta["as_of"], "names": [compact(name)],
                    "phase": phase.upper(), "year": int(year), "status": status.lower(),
                    "url": meta["url"], "page": page_number, "sha256": meta["sha256"],
                })
    return rows


def later_wats(cache):
    snapshots = [
        ("2024-08-08", ("https://static1.squarespace.com/static/524e0929e4b093015db69c07/t/"
                        "66b4d491488a320119835f09/1723126932686/stipTotalProposedViewReport.rpt_8_5_2024.pdf")),
        ("2025-02-28", "https://www.miwats.org/s/2023-2026-TIP-Feb-28-2025.pdf"),
    ]
    rows = []
    for as_of, url in snapshots:
        path = cache / f"wats-{as_of}.pdf"
        if not path.exists():
            raw = get(url)
            if not raw.startswith(b"%PDF-"):
                raise ValueError(f"Missing WATS PDF {as_of}")
            path.write_bytes(raw)
        meta = {"as_of": as_of, "url": url, "sha256": sha256(path.read_bytes()).hexdigest()}
        batch = wats_rows(pdf_text(path, "-layout").split("\f"), meta)
        if not batch:
            print(f"No date-safe scope rows matched the layout in WATS {as_of}", flush=True)
        rows.extend(batch)
    return rows


def modern_city_plan(source):
    """Use the exact FY24–29 public draft identified in the December 2023 staff report."""
    table = json.loads((source / "PRINTED-ROWS-473.json").read_bytes())
    pin = table["source_check"]["PDF_sha256"]
    archive = json.loads((source / "EXACT-ATTACHMENT-SELECTION.json").read_bytes())["attachment"]
    url = archive["MatterAttachmentHyperlink"]
    if not any(sha256(path.read_bytes()).hexdigest() == pin for path in (source / "raw").iterdir()
               if path.is_file()):
        raise ValueError("Missing pinned PDF for the December city CIP")
    rows = []
    for row in table["rows"]:
        key = row["project_id"]
        if not key.startswith(("TR-SC-", "TR-AT-", "TR-BR-", "TR-OT-")):
            continue
        rows.append({
            "id": "cip:" + key, "date": "2023-12-05", "names": [row["name"]], "phase": "CON",
            "fiscal_amounts": {str(year): row["printed_values"][f"FY{year}_printed"]
                               for year in range(2024, 2030)},
            "status": "programmed", "url": url, "page": row["source_pdf_page"], "sha256": pin,
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("regional", type=Path)
    parser.add_argument("previous_city", type=Path)
    args = parser.parse_args()
    prior = args.previous_city
    plans = city_plan_rows(prior / "COHORTS.json", prior / "execution/vector-rows-v1.json")
    plans += regional_rows(args.archive, args.regional)
    plans += later_wats(args.cache)
    plans += modern_city_plan(prior.parent / "phase-19/planning-source")
    notes = minutes_signals(args.cache / "minutes")
    write_json(args.cache / "INPUTS.json", {"plans": plans, "notes": notes})
    print("Plan rows by date", Counter(row["date"] for row in plans))
    print("Meeting signals by stage", Counter(row["stage"] for row in notes))


if __name__ == "__main__":
    main()
