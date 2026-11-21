"""Verify the preview response against the local issue and retain the publication time."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import os
import re
from urllib.error import URLError
from urllib.request import urlopen

from forecast import atomic_json, immutable_json, read_json
from road_forecast.sources import utc_now

PREVIEW = "https://michigan-project-network-production.up.railway.app"


def restore_pointer(store, public_state):
    """Use the actually served issue as the baseline, after matching the private freeze."""
    pointer = public_state.get("pointer")
    if pointer is None:
        (store / "latest.json").unlink(missing_ok=True)
        return
    issue_id = pointer["id"]
    if not re.fullmatch(r"[a-f0-9]{64}", issue_id):
        raise ValueError("Invalid hosted issue ID")
    issue = store / "issues" / issue_id / "issue.json"
    if not issue.is_file() or sha256(issue.read_bytes()).hexdigest() != pointer["sha256"]:
        raise ValueError("Hosted last-good issue is absent from the restored private archive")
    atomic_json(store / "latest.json", pointer)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("--deployment", help="Railway deployment ID or URL")
    parser.add_argument("--restore-pointer", type=Path, help="Reconcile local last-good state with hosted status")
    args = parser.parse_args()
    if args.restore_pointer:
        try:
            restore_pointer(args.store, read_json(args.restore_pointer))
        except (OSError, KeyError, ValueError) as error:
            parser.error(str(error))
        return
    if not args.deployment:
        parser.error("--deployment is required when verifying a publication")
    pointer = read_json(args.store / "latest.json")
    if not pointer:
        parser.exit(2, "No verified issue to publish\n")
    receipt = args.store / "publication" / f"{pointer['id']}.json"
    if receipt.exists():
        print(receipt.read_text(encoding="utf-8"), end="")
        return
    url = PREVIEW + "/forecast/issue.json"
    try:
        with urlopen(url, timeout=20) as response:
            if response.geturl() != url:
                parser.exit(2, "Unexpected forecast redirect\n")
            checksum = sha256(response.read(2 * 1024 * 1024 + 1)).hexdigest()
    except URLError as error:
        parser.exit(2, f"Could not verify the public issue: {error}\n")
    if checksum != pointer["sha256"]:
        parser.exit(2, "Public issue does not match the last-good digest\n")
    immutable_json(receipt, {"url": url, "sha256": checksum, "published_at": utc_now().isoformat(),
                             "deployment": args.deployment,
                             "trigger": "schedule" if os.environ.get("GITHUB_EVENT_NAME") == "schedule" else "manual"})
    print(receipt.read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()
