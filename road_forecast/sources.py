"""Bounded capture and conservative parsing for the live road forecast."""

from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPException
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import json
import re
import subprocess
import time

SEMCOG = "https://www.semcog.org/regional-planning-and-projects/transportation-mobility/regional-plans-programs/transportation-improvement-program-tip/"
WATS = "https://www.miwats.org/tip/"
MDOT = "https://mdotjboss.state.mi.us/BidLetting/"
HOSTS = {"www.semcog.org", "www.miwats.org", "static1.squarespace.com", "mdotjboss.state.mi.us", "umaec.umich.edu"}
MAX_BODY = 64 * 1024 * 1024
PHASE = r"CON|PE|PE-S|PES|ROW|UTL"
SEM_ROW = re.compile(
    rf"^\s*(20\d\d)\s+(Trunkline|Local(?: Bridge)?)\s+(\d{{5,7}})\s+({PHASE})\s+"
    r"(Programmed|Obligated|Active|Abandoned)(?:\s+(.*))?$"
)
WATS_ROW = re.compile(
    r"^\s*(20\d\d)\s+(Trunkline|Local(?: Bridge)?)\s+(\d{5,7})\s+"
    r"Southeast Michigan\s+Washtenaw\s+(.+?)\s{2,}(.+)$"
)
WATS_PHASE = re.compile(rf"\b({PHASE})\s+(Programmed|Obligated|Active|Abandoned)\s+\d\d-\d\d\b")


class SourceError(Exception):
    """An input could not be verified."""


def utc_now():
    return datetime.now(timezone.utc)


def digest(data):
    return sha256(data).hexdigest()


def safe_url(url, hosts=HOSTS):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.hostname not in hosts or parts.username
            or parts.password or parts.port not in (None, 443)):
        raise SourceError(f"Unsupported publisher URL: {url}")
    return url


class Redirects(HTTPRedirectHandler):
    max_redirections = 4
    max_repeats = 2

    def __init__(self, before_request, hosts):
        super().__init__()
        self.before_request = before_request
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe_url(newurl, self.hosts)
        redirect = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirect:
            self.before_request()
        return redirect


class Capture:
    def __init__(self, root, *, hosts=HOSTS):
        self.root = root
        self.receipts = []
        self.last_request = 0.0
        self.request_count = 0
        self.stop_reason = None
        self.hosts = hosts
        self.opener = build_opener(Redirects(self.before_request, hosts))

    def before_request(self):
        if self.stop_reason or self.request_count >= 500:
            raise SourceError(self.stop_reason or "Publisher request limit reached")
        time.sleep(max(0, self.last_request + 1 - time.monotonic()))
        self.last_request = time.monotonic()
        self.request_count += 1

    def get(self, url, *, pdf=False, data=None, headers=None):
        safe_url(url, self.hosts)
        self.before_request()
        request = Request(url, data=data, headers={
            "User-Agent": "Michigan Project Network public records research",
            **(headers or {}),
        })
        try:
            with self.opener.open(request, timeout=45) as response:
                final_url = safe_url(response.geturl(), self.hosts)
                if response.status != 200 or response.headers.get("Content-Range"):
                    raise SourceError(f"Unexpected HTTP {response.status}")
                data = response.read(MAX_BODY + 1)
                length = response.headers.get("Content-Length")
                if not data or len(data) > MAX_BODY or (length and int(length) != len(data)):
                    raise SourceError("Incomplete or oversized response")
        except HTTPError as error:
            if error.code in (429, 503):
                self.stop_reason = f"Publisher requested backoff (HTTP {error.code})"
            self.receipts.append({"url": url, "observed_at": utc_now().isoformat(), "http": error.code})
            raise SourceError(f"HTTP {error.code} from {url}") from None
        except (OSError, ValueError, HTTPException) as error:
            self.receipts.append({"url": url, "observed_at": utc_now().isoformat(),
                                  "error": type(error).__name__})
            raise SourceError(f"Could not read complete response from {url} ({type(error).__name__})") from None

        blob, receipt = self.save(url, final_url, data)
        if pdf and not data.startswith(b"%PDF-"):
            raise SourceError(f"Expected PDF from {url}")
        return blob, receipt

    def save(self, url, final_url, data):
        safe_url(final_url, self.hosts)
        checksum = digest(data)
        blob = self.root / "blobs" / checksum[:2] / checksum
        blob.parent.mkdir(parents=True, exist_ok=True)
        seen = blob.with_suffix(".first-seen")
        observed_at = utc_now().isoformat()
        if blob.exists() and digest(blob.read_bytes()) != checksum:
            raise SourceError(f"Stored source failed hash verification: {checksum}")
        if not blob.exists():
            blob.write_bytes(data)
        if not seen.exists():
            seen.write_text(observed_at, encoding="ascii")
        receipt = {"url": url, "final_url": final_url, "sha256": checksum, "bytes": len(data),
                   "observed_at": observed_at, "known_public_by": seen.read_text(encoding="ascii")}
        self.receipts.append(receipt)
        return blob, receipt


class Index(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.lettings = {}
        self.link = None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.link = (attrs["href"], [])
        if tag == "input":
            match = re.search(r"getLettingInfo\.htm\?letting=(\d{4}-\d\d-\d\d)&index=(\d+)",
                              attrs.get("onclick", ""))
            if match and attrs.get("title") == match[1]:
                self.lettings[date.fromisoformat(match[1])] = int(match[2])

    def handle_data(self, data):
        if self.link:
            self.link[1].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.link:
            self.links.append((self.link[0], " ".join(" ".join(self.link[1]).split())))
            self.link = None


def pdf_text(path, mode):
    try:
        process = subprocess.run(["pdftotext", mode, "-enc", "UTF-8", str(path), "-"],
                                 check=True, capture_output=True, timeout=45)
        result = process.stdout.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except (OSError, subprocess.SubprocessError, UnicodeError) as error:
        raise SourceError(f"Cannot extract source PDF: {error}") from None
    if not result.strip():
        raise SourceError("Publisher PDF has no extractable text")
    return result


def evidence(receipt, page, document_date, kind, detail):
    return {**receipt, "page": page, "document_date": document_date, "kind": kind, "detail": detail}


def parse_plan(text, publisher, receipt, source_date):
    rows = []
    for page, content in enumerate(text.split("\f"), 1):
        if publisher == "SEMCOG":
            content = re.sub(r"(?m)^(\d{4} Trunklin)\ne\n", r"\1e ", content)
            content = re.sub(r"\bProgram\nmed\b", "Programmed", content)
            lines = re.split(r"(?m)(?=^20\d\d\s+(?:Trunkline|Local|Multi-))", content)
        else:
            lines = content.splitlines()
        for line in lines:
            if publisher == "SEMCOG":
                raw = " ".join(line.split())
                match = SEM_ROW.match(raw)
                if not match:
                    continue
                year, kind, job, phase, status, detail = match.groups()
                if not detail:
                    continue
                # Capture the project-name/limits/description span, stopping before the
                # length field. Keep raw scope provenance for later manual review.
                length = re.search(r"(?<!\S)\d{1,3}\.\d{3}(?!\S)", detail)
                if not length:
                    continue
                county_match = re.search(
                    r"\b(Livingston|Macomb|Monroe|Oakland|St\.\s*Clair|Washten\s*aw|Wayne)\b"
                    r"(?=\s+(?:S/TIP|Local|[A-Z]{2}\b|$))", detail[length.end():]
                )
                county = county_match[1].replace("Washten aw", "Washtenaw") if county_match else None
                detail = re.sub(r"^MDOT\s+MDOT\s+", "", detail[:length.start()])
            else:
                match = WATS_ROW.match(line)
                if not match or not (phase_match := WATS_PHASE.search(line)):
                    continue
                year, kind, job, _, detail = match.groups()
                detail_start = match.start(4)
                detail = line[detail_start:phase_match.start()].strip()
                phase, status = phase_match.groups()
                county = "Washtenaw"
            detail = " ".join(detail.split())
            if not detail:
                continue
            rows.append({"job": job, "year": int(year), "phase": phase.replace("PE-S", "PES"),
                         "status": status.lower(), "job_type": kind.lower(), "county": county,
                         "scope": detail, "publisher": publisher, "effective": source_date,
                         "evidence": evidence(receipt, page, source_date, "TIP listing", detail)})
    if not any(row["phase"] == "CON" and row["job_type"] == "trunkline" for row in rows):
        raise SourceError(f"No recognizable trunkline construction rows in {publisher} plan")
    return rows



def capture_amendment(capture, publisher, amendment):
    """Apply a reviewed explicit revision or removal only at the cited publisher passage."""
    path, receipt = capture.get(amendment["url"], pdf=True)
    if receipt["sha256"] != amendment["sha256"]:
        raise SourceError("Approved amendment bytes changed")
    pages = pdf_text(path, "-layout").split("\f")
    for item in amendment["changes"]:
        excerpt = " ".join(item["excerpt"].split())
        page = item["page"]
        if (not 1 <= page <= len(pages) or not re.search(rf"\b{re.escape(item['job'])}\b", excerpt)
                or excerpt not in " ".join(pages[page - 1].split())):
            raise SourceError(f"Approved amendment passage failed for job {item['job']}")
        row = {key: value for key, value in item.items() if key not in ("excerpt", "page")}
        kind = "TIP removal" if row["status"] == "removed" else "Approved TIP amendment"
        yield {**row, "publisher": publisher, "effective": amendment["effective"],
               "evidence": evidence(receipt, page, amendment["effective"], kind, excerpt)}

def capture_plans(capture, config):
    rows, gaps = [], []
    for publisher, url in (("SEMCOG", SEMCOG), ("WATS", WATS)):
        try:
            source = config["plans"][publisher]
            index, _ = capture.get(url)
            links = Index(index.read_text(encoding="utf-8")).links
            absolute = {urljoin(url, path) for path, _ in links}
            if source["url"] not in absolute:
                raise SourceError("Reviewed report disappeared from publisher index")
            pdf, receipt = capture.get(source["url"], pdf=True)
            if receipt["sha256"] != source["sha256"]:
                raise SourceError("Report bytes changed. Review the new edition before using it")
            rows.extend(parse_plan(pdf_text(pdf, source["mode"]), publisher, receipt, source["effective"]))
            for amendment in source.get("amendments", []):
                rows.extend(capture_amendment(capture, publisher, amendment))
            # A new index can contain a superseding list, amendment or removal. Review the
            # publisher-specific list of relevant links before using any affected rows.
            current = sorted(path for path, label in links
                             if re.search(source["watch"], f"{label} {path}", re.I))
            if current != source["reviewed_links"]:
                gaps.append({"source": publisher, "reason": "Planning links changed or lack effective-plan review"})
            if source.get("effective_plan_reviewed") is not True:
                gaps.append({"source": publisher, "reason": "Approved amendments and removals are not reconciled"})
        except (KeyError, SourceError, UnicodeError) as error:
            gaps.append({"source": publisher, "reason": str(error)})
        if capture.stop_reason:
            break
    return rows, gaps


def load_ad_parser():
    path = Path(__file__).resolve().parent.parent / "michigan-rolling-backtest" / "archive.py"
    spec = spec_from_file_location("frozen_md_ad_archive", path)
    archive = module_from_spec(spec)
    spec.loader.exec_module(archive)
    return archive


def reconciled_ad_rows(text, letting, archive):
    """Every advertised call heading must resolve to an expected exact contract."""
    rows = archive.ad_rows(text, letting)
    heading = re.compile(r"\bCall\s+Number\s+Contract\s+ID\b", re.I)
    expected = set()
    for page, body in enumerate(text.split("\f"), 1):
        matches = list(archive.AD_ID.finditer(body))
        if len(heading.findall(body)) != len(matches):
            raise SourceError(f"Unreconciled advertisement call on page {page}")
        expected.update(match[2].upper() for match in matches)
    if not expected or {row["contract"] for row in rows} != expected:
        raise SourceError("Advertisement report contract inventory failed")
    return rows


def capture_ads(capture, config, day):
    gaps, records, days = [], [], []
    start = date.fromisoformat(config["notice_start"])
    end = day + timedelta(days=42)
    try:
        page, _ = capture.get(config["notice_index"])
        index = Index(page.read_text(encoding="utf-8"))
        if (min(index.lettings, default=day) > start
                or max(index.lettings, default=start) < day
                or set(index.lettings.values()) != set(range(len(index.lettings)))):
            raise SourceError("Letting index fails date coverage or consecutive-index checks")
    except (SourceError, UnicodeError, ValueError) as error:
        return records, [], [{"source": "MDOT", "reason": str(error)}]
    parser = load_ad_parser()
    all_current = {day for day in index.lettings if start <= day <= end}
    supplemental = {date.fromisoformat(item["letting"]): item["sha256"]
                    for item in config.get("supplemental_notice_reports", [])}
    if any(day >= start or day not in index.lettings for day in supplemental):
        return records, [], [{"source": "MDOT", "reason": "A supplemental letting is outside the reviewed archive index"}]
    for letting in sorted(all_current | supplemental.keys()):
        iso = letting.isoformat()
        url = f"{MDOT}getFileByName.htm?fileName={iso}/ads.pdf"
        try:
            path, receipt = capture.get(url, pdf=True)
            if letting in supplemental and receipt["sha256"] != supplemental[letting]:
                raise SourceError("Retained historical advertisement report changed")
            text = pdf_text(path, "-layout")
            rows = reconciled_ad_rows(text, iso, parser)
            days.append(iso)
            for row in rows:
                row["evidence"] = evidence(receipt, row["ad_page"], row["ad_day"],
                                           "MDOT advertisement", row["scope"])
                records.append(row)
        except SourceError as error:
            gaps.append({"source": "MDOT", "letting": iso, "reason": str(error)})
        if capture.stop_reason:
            break
    if not days:
        gaps.append({"source": "MDOT", "reason": "No letting advertisement reports were verified"})
    return records, days, gaps


def read_config(path):
    return json.loads(path.read_text(encoding="utf-8"))
