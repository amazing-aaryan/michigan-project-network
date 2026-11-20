"""Retrieve and transcribe MDOT bid reports after the target forecast is committed."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import re
import subprocess
from urllib.request import Request, urlopen

from dependency_replay import verify_committed_lock

BASE = "https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName="
MAX_BYTES = 20 * 1024 * 1024


def download(url):
    request = Request(url, headers={"User-Agent": "Michigan historical project research"})
    with urlopen(request, timeout=20) as response:
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("Report exceeds maximum size")
    return payload


def capture(cache, day, kind):
    pdf = cache / f"{day}-{kind}.pdf"
    for attempt in range(2):
        try:
            data = pdf.read_bytes() if pdf.exists() else download(f"{BASE}{day}/{kind}.pdf")
            if data.startswith(b"%PDF-"):
                pdf.write_bytes(data)
                process = subprocess.run(
                    ["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), f"{pdf}.txt"],
                    capture_output=True,
                )
                return day, kind, "pdf" if not process.returncode else "text_failed"
            if kind == "resultac":
                raw = download(f"{BASE}{day}/resultac.txt")
                if re.search(rb"LETTING OF", raw, re.I):
                    (cache / f"{day}-resultac.txt").write_bytes(raw)
                    return day, kind, "txt"
            return day, kind, "unavailable_format"
        except (OSError, ValueError) as error:
            if attempt:
                return day, kind, str(error)
    raise RuntimeError("No acquisition attempts ran")


def run(year, cache):
    verify_committed_lock(year)
    index = (cache / "mdot-index.capture").read_text(encoding="utf-8")
    dates = sorted(set(re.findall(rf'title="({year}-\d\d-\d\d)"', index)))
    if not dates:
        raise ValueError(f"No {year} letting dates in the archived MDOT calendar")
    with ThreadPoolExecutor(max_workers=8) as pool:
        captures = list(pool.map(
            lambda item: capture(cache, *item),
            ((day, kind) for day in dates for kind in ("ads", "resultac")),
        ))
    (cache / f"dependency-{year}-acquisition.json").write_text(json.dumps(captures, indent=2), encoding="utf-8")
    missing = [row for row in captures if row[2] not in ("pdf", "txt")]
    print(year, "sessions", len(dates), "unavailable captures", missing)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("year", type=int, choices=(2023, 2024, 2025))
    cli.add_argument("archive", type=Path)
    args = cli.parse_args()
    run(args.year, args.archive)
