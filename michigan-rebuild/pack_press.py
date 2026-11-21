"""Verify retained publisher bytes and assemble the versioned review run inputs."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from press_sources import article, canonical, write_json


def pack(ledgers, captures, output):
    reviews = {}
    for path in ledgers:
        for entry in json.loads(path.read_bytes()):
            reviews[entry["id"]] = entry
    articles = {}
    for root in captures:
        for entry in json.loads((root / "ARTICLES.json").read_bytes()):
            pin = entry["sha256"]
            blob = root / "blobs" / pin[:2] / pin
            payload = blob.read_bytes()
            if sha256(payload).hexdigest() != pin:
                raise ValueError(f"Changed publisher capture: {entry['url']}")
            key = canonical(entry["url"])
            current = articles.get(key)
            if not current or current["observed_at"] < entry["observed_at"]:
                articles[key] = {**entry, **article(payload)}
    write_json(output / "PRESS-REVIEW.json", list(reviews.values()))
    write_json(output / "PRESS-ARTICLES.json", list(articles.values()))
    print(f"Packed {len(reviews)} reviewed observations and {len(articles)} verified original article versions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ledger", type=Path, action="append", required=True)
    parser.add_argument("--capture", type=Path, action="append", required=True)
    args = parser.parse_args()
    pack(args.ledger, args.capture, args.output)


if __name__ == "__main__":
    main()
