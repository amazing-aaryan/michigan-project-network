"""Capture public Michigan publisher feeds and article versions for Luna review."""

import argparse
import json
import re
import sys
from datetime import date
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree

import fitz
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from road_forecast.sources import Capture, SourceError  # noqa: E402

FEEDS = {
    "Michigan Daily": "https://www.michigandaily.com/news/ann-arbor/feed/",
    "WEMU": "https://www.wemu.org/tags/ann-arbor.rss",
    "Michigan Public": "https://www.michiganpublic.org/tags/ann-arbor.rss",
    "Ann Arbor Observer": "https://annarborobserver.com/category/news/government-news/feed/",
    "Ann Arbor Independent": "https://a2independent.com/feed/",
    "Bridge Michigan": "https://www.bridgemi.com/rss.xml",
}
OFFICIAL_INDEXES = {
    "Ann Arbor": ("https://www.a2gov.org/news/", "/news/"),
    "Detroit": ("https://detroitmi.gov/news", "/news/"),
    "Grand Rapids": ("https://www.grandrapidsmi.gov/government/news/", "/news/"),
    "MDOT": ("https://www.michigan.gov/mdot/news-outreach/pressreleases", "/pressreleases/"),
}
PUBLISHERS = {
    "a2gov.org", "detroitmi.gov", "grandrapidsmi.gov", "michigan.gov", "michigandaily.com",
    "wemu.org", "michiganpublic.org", "annarborobserver.com", "a2independent.com", "bridgemi.com",
    "bridgedetroit.com", "axios.com", "concentratemedia.com", "mlive.com", "clickondetroit.com",
    "fox2detroit.com", "woodtv.com", "wxyz.com", "michiganadvance.com", "regents.umich.edu",
    "theride.org", "wcroads.org", "miwats.org", "semcog.org", "375detroit.org",
    "a2dda.org", "wgvunews.org", "wgrd.com", "content.govdelivery.com",
}
HOSTS = set(PUBLISHERS) | {"www." + name for name in PUBLISHERS}
TOPICS = re.compile(r"construct|infrastructure|capital |street|road|bridge|renovation|water main|"
                    r"watermain|wastewater|sewer|transit|rail|airport|school|redevelop|mayor", re.I)
IRRELEVANT = {"sponsored content", "obituaries"}


def write_json(path, item):
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    scratch.replace(path)


def canonical(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in HOSTS or parts.username or parts.password:
        raise ValueError("Unexpected publisher URL")
    query = "&".join(part for part in parts.query.split("&") if not part.startswith(("utm_", "fbclid=")))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def pub_day(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10]).isoformat()
    except ValueError:
        try:
            return parsedate_to_datetime(value).date().isoformat()
        except (ValueError, TypeError, OverflowError):
            return None


def parse_feed(raw, publisher):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Unexpected XML document declaration")
    feed = ElementTree.fromstring(raw)
    for entry in feed.findall(".//item"):
        url = entry.findtext("link")
        if not url:
            continue
        try:
            url = canonical(url.strip())
        except ValueError:
            continue
        title = unescape(entry.findtext("title") or "").strip()
        description = entry.findtext("description") or ""
        summary = " ".join(BeautifulSoup(description, "html.parser").stripped_strings)
        yield {"url": url, "publisher": publisher, "title": title,
               "feed_published": pub_day(entry.findtext("pubDate")), "retrieval_excerpt": summary[:240],
               "kind": "independent_news", "via": "publisher_rss"}


def parse_index(raw, url, publisher, prefix):
    soup = BeautifulSoup(raw, "html.parser")
    main = soup.find("main") or soup
    for link in main.find_all("a", href=True):
        title = " ".join(link.stripped_strings)
        if not TOPICS.search(title) or title.lower() in IRRELEVANT:
            continue
        try:
            article = canonical(urljoin(url, link["href"]))
        except ValueError:
            continue
        if urlsplit(article).hostname == urlsplit(url).hostname and prefix in urlsplit(article).path:
            yield {"url": article, "publisher": publisher, "title": title,
                   "feed_published": None, "kind": "official_press", "via": "publisher_index"}


def linked_data(data):
    if isinstance(data, dict):
        yield data
        for node in data.values():
            yield from linked_data(node)
    elif isinstance(data, list):
        for node in data:
            yield from linked_data(node)


def article(raw):
    if raw.startswith(b"%PDF-"):
        with fitz.open(stream=raw, filetype="pdf") as pdf:
            pages = [" ".join(page.get_text(sort=True).split()) for page in pdf]
        return {"published": None, "modified": None, "clock_basis": None, "public_by": None,
                "passages": [page for page in pages if len(page) > 30]}
    soup = BeautifulSoup(raw, "html.parser")
    published, modified, basis = None, None, None
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or "")
        except (TypeError, ValueError):
            continue
        for record in linked_data(data):
            candidate_date = record.get("datePublished")
            candidate_modified = record.get("dateModified")
            if isinstance(candidate_modified, str):
                modified = pub_day(candidate_modified) or modified
            if day := pub_day(candidate_date if isinstance(candidate_date, str) else None):
                published = day
                basis = "publisher_jsonld"
                break
        if published:
            break
    if not published:
        meta = soup.find("meta", property="article:published_time")
        published = pub_day(meta.get("content", "")) if meta else None
        meta = soup.find("meta", property="article:modified_time")
        modified = (pub_day(meta.get("content", "")) or modified) if meta else modified
        basis = "publisher_article_metadata" if published else None
    body = soup.find("article") or soup.find("main")
    if body is None:
        body = soup.body or soup
    if not published:
        for tag in body.find_all("time"):
            if tag.get("itemprop") == "dateModified":
                modified = modified or pub_day(tag.get("datetime", ""))
            elif tag.get("itemprop") in (None, "datePublished"):
                published = published or pub_day(tag.get("datetime", ""))
        basis = "publisher_article_time_element" if published else None
    for tag in body.find_all(["script", "style", "nav", "aside", "footer", "form"]):
        tag.decompose()
    passages = [" ".join(tag.stripped_strings) for tag in body.find_all(["h1", "h2", "p", "li", "blockquote"])]
    dates = [value for value in (published, modified) if value]
    return {"published": published, "modified": modified, "clock_basis": basis,
            "public_by": max(dates) if dates else None,
            "passages": [item for item in passages if len(item) > 30]}


def acquire(store, seeds, extras):
    sources, articles, failures = {}, {}, []
    captures = {}

    def download(url):
        host = urlsplit(url).hostname
        if host not in captures:
            captures[host] = Capture(store, hosts=HOSTS)
        return captures[host].get(url)

    candidates = {}
    for publisher, url in FEEDS.items():
        try:
            path, receipt = download(url)
            rows = list(parse_feed(path.read_bytes(), publisher))
            sources[url] = {**receipt, "entries": len(rows)}
            for row in rows:
                if TOPICS.search(row["title"] + " " + row["retrieval_excerpt"]):
                    candidates.setdefault(row["url"], row)
        except (SourceError, ValueError, ElementTree.ParseError) as error:
            failures.append({"url": url, "phase": "feed", "error": str(error)})
    for publisher, (url, prefix) in OFFICIAL_INDEXES.items():
        try:
            path, receipt = download(url)
            rows = list(parse_index(path.read_bytes(), url, publisher, prefix))
            sources[url] = {**receipt, "entries": len(rows)}
            for row in rows:
                candidates.setdefault(row["url"], row)
        except (SourceError, ValueError) as error:
            failures.append({"url": url, "phase": "index", "error": str(error)})
    eligible = {}
    for seed in seeds:
        try:
            url = canonical(seed["url"])
            eligible[url] = {**candidates.get(url, {}), "url": url,
                             "publisher": seed["publisher"], "kind": seed["kind"], "via": "review_seed"}
        except ValueError as error:
            failures.append({"url": seed["url"], "phase": "seed", "error": str(error)})
    recent = [row for row in candidates.values() if row["url"] not in eligible]
    eligible.update((row["url"], row) for row in recent[:extras])
    write_json(store / "DISCOVERY.json", {"sources": list(sources.values()), "candidates": list(candidates.values())})
    for url, item in eligible.items():
        try:
            path, receipt = download(url)
            extracted = article(path.read_bytes())
            if not extracted["passages"]:
                raise ValueError("No article passages in public response")
            articles[url] = {**item, **receipt, **extracted}
        except (SourceError, ValueError, RuntimeError) as error:
            failures.append({"url": url, "phase": "article", "error": str(error)})
    write_json(store / "ARTICLES.json", list(articles.values()))
    write_json(store / "FAILURES.json", failures)
    return len(sources), len(candidates), len(articles), len(failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("--seed", type=Path)
    parser.add_argument("--recent", type=int, default=12)
    args = parser.parse_args()
    seeds = json.loads(args.seed.read_bytes()) if args.seed else []
    print("Source indexes, topic leads, article bodies, failed reads:", *acquire(args.store, seeds, args.recent))


if __name__ == "__main__":
    main()
