"""Extract conservative project-phase rows from dated regional TIP records."""

from hashlib import sha256
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent
PHASE = r"(CON|PE|PES|PE-S|ROW|UTL)"
EARLY = re.compile(rf"^\s*\d+\s+TIP.*?\s(202[2-6])\s+(\d{{5,7}})\s+{PHASE}\s+")
LATE = re.compile(rf"^\s*\d+\s+(\d{{5,7}})\s+{PHASE}\s+(202[2-6])\s+")
WATS = re.compile(r"^\s*(202[0-3])\s+(?:Local(?: Bridge)?|Trunkline)\s+(\d{5,7})\s+")
STATUS = re.compile(rf"\b{PHASE}\s+(Programmed|Active|Abandoned)\s+\d{{2}}-\d{{2}}\b")
LENGTH = re.compile(r"(?<!\S)\d{1,3}\.\d{1,3}(?!\S)")
MONEY = re.compile(r"\$\s*(\d[\d,]*(?:\.\d{2})?)")
CHANGES = re.compile(
    r"\b(?:add(?:ition)?|cost(?:\s+change)?|scope(?:[,\s]+(?:schedule|change))?"
    r"|length(?:[,\s]+(?:cost|change))?|fiscal year|schedule(?:\s+change)?|other"
    r"|move to future tip|delet(?:e|ion))\b", re.I
)
REMOVED = {"delete", "deletion", "move to future tip"}
COUNTIES = ("Livingston", "Macomb", "Monroe", "Oakland", "St. Clair", "Washtenaw", "Wayne",
            "Jackson", "Ingham", "Saginaw", "Bay", "Lapeer", "Genesee")


def compact(text):
    return " ".join(text.split())


def dollars(text):
    return [float(match.replace(",", "")) for match in MONEY.findall(text)]


def semcog_rows(page):
    # Restrict to project-list pages with phase and phase-amount columns.
    if not re.search(r"Fiscal[^\f]{0,1800}?(?:Total\s+Phase|Phase\s+Cost)\b", page, re.I):
        return
    late_layout = re.search(r"Job(?:\s*#|\s+no\.)\s+Phase", page, re.I)
    for line_number, line in enumerate(page.splitlines(), 1):
        if late_layout:
            match = LATE.match(line)
            if not match:
                continue
            job, phase, year = match.groups()
        else:
            match = EARLY.match(line)
            if not match:
                continue
            year, job, phase = match.groups()
        phase = phase.replace("PE-S", "PES")
        tail = line[match.end():]
        costs = dollars(tail)
        money = MONEY.search(tail)
        if not money:
            continue
        action = CHANGES.search(tail, list(MONEY.finditer(tail))[-1].end())
        if not action:
            continue
        change = action[0].lower()
        county = next((county for county in COUNTIES if tail.startswith(county)), "")
        # Keep explicit native IDs on removal rows even where prose has wrapped.
        if change in REMOVED:
            yield dict(job=job, year=int(year), phase=phase, status="removed", line=line_number)
            continue
        scope = tail[:money.start()].strip()
        length = LENGTH.search(scope)
        if not county or not length or len(costs) < (1 if late_layout else 2):
            continue
        if late_layout:
            scope = scope[length.end():].strip()
            price = costs[-1]
        else:
            price = costs[-2]
        if not scope or not re.search(r"[A-Za-z]{4}", scope) or price <= 0:
            continue
        yield dict(job=job, year=int(year), phase=phase, status="programmed", county=county,
                   scope=compact(scope), plan_cost=price, line=line_number)


def wats_rows(page):
    lines = page.splitlines()
    indexed = [(i, match) for i, line in enumerate(lines) if (match := WATS.match(line))]
    for (start, match), end in zip(indexed, [i for i, _ in indexed[1:]] + [len(lines)]):
        year, job = match.groups()
        group = lines[start:end]
        use = [(i, match) for i, line in enumerate(group) if (match := STATUS.search(line))]
        roles = {match[1] for _, match in use}
        if len(roles) != 1:
            continue
        offset, status = use[0]
        phase = status[1].replace("PE-S", "PES")
        if status[2] == "Abandoned":
            yield dict(job=job, year=int(year), phase=phase, status="removed", line=start + offset + 1)
            continue
        if "Washtenaw" not in "\n".join(group[:2]):
            continue
        # The layout wraps agency, work type and scope into neighboring columns.
        # Keep the native phase anchor and withhold unsupported cost/scope cells.
        scope_line = group[offset][:status.start()]
        length = LENGTH.search(scope_line)
        scope = scope_line[length.end():].strip() if length else ""
        if not scope or len(scope) < 12:
            scope = " ".join(
                line[length.end():STATUS.search(line).start()].strip()
                for line in group[:3]
                if (length := LENGTH.search(line)) and STATUS.search(line)
            )
        yield dict(job=job, year=int(year), phase=phase, status=status[2].lower(),
                   county="Washtenaw", scope=compact(scope), plan_cost=None, line=start + offset + 1)


def inputs(plan_cache, cutoff):
    receipts, rows = [], []
    for source in json.loads((ROOT / "sources.json").read_text(encoding="utf-8")):
        if source["as_of"] > cutoff:
            continue
        pdf = plan_cache / f'{source["file"]}.pdf'
        text = pdf.with_suffix(".pdf.txt")
        raw, layout = pdf.read_bytes(), text.read_bytes()
        if not raw.startswith(b"%PDF-"):
            raise ValueError(f"{pdf} is not a PDF")
        parser = wats_rows if source["format"] == "wats" else semcog_rows
        pages = layout.decode("utf-8").replace("\r\n", "\n").split("\f")
        extracted = [
            {**row, "page": page_number, "source": source["id"], "as_of": source["as_of"]}
            for page_number, page in enumerate(pages, 1)
            for row in parser(page)
        ]
        if not extracted:
            raise ValueError(f"No auditable phase records from {source['id']}")
        receipts.append({
            **source, "sha256": sha256(raw).hexdigest(), "layout_sha256": sha256(layout).hexdigest(),
            "rows": len(extracted), "pages": sorted({row["page"] for row in extracted}),
        })
        rows.extend(extracted)
    return receipts, rows
