"""Measure simulated cutoff-to-advertisement time using frozen checked-bid outcomes."""

from argparse import ArgumentParser
from datetime import date
from pathlib import Path
from statistics import median

from forecast import atomic_json, read_json

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "michigan-dependency-backtest" / "runs"
ARMS = ("plan", "dependencies")


def measure(lock, score, arm):
    """Count each confirmed advertised contract once in one frozen top queue."""
    cutoff = date.fromisoformat(lock["cutoff"])
    by_contract = {}
    for job in score["queues"][arm][:score["slots"]]:
        record = score["job_audit"][job]
        if record["status"] != "new_checked_bid":
            continue
        outcome = record["outcome"]
        contract = outcome["contract"]
        row = by_contract.setdefault(contract, {"contract": contract, "cutoff": cutoff.isoformat(),
                                                 "year": lock["target"], "jobs": [], "ad": None})
        row["jobs"].append(job)
        if outcome["ad_date_basis"] != "advertised":
            continue
        ad = date.fromisoformat(outcome["ad_day"])
        if ad <= cutoff:
            raise ValueError(f"{contract}: advertisement was already public at cutoff")
        proof = {"date": ad.isoformat(), "url": outcome["ad_url"], "page": outcome["ad_page"],
                 "days": (ad - cutoff).days}
        if row["ad"] and row["ad"] != proof:
            raise ValueError(f"{contract}: inconsistent source dates for bundled jobs")
        row["ad"] = proof
    if set(by_contract) != set(score["hit_contracts"][arm]):
        raise ValueError(f"{lock['target']}: lead-time sample differs from the frozen score")
    return [by_contract[key] for key in sorted(by_contract)]


def summarize(rows):
    lead = [row["ad"]["days"] for row in rows if row["ad"]]
    return {"matched": len(rows), "measured": len(lead), "minimum": min(lead, default=None),
            "median": median(lead) if lead else None, "maximum": max(lead, default=None)}


def report(runs=RUNS):
    years, arms = [], {arm: [] for arm in ARMS}
    for year in (2023, 2024, 2025):
        lock = read_json(runs / str(year) / "LOCK.json")
        score = read_json(runs / str(year) / "SCORE.json")
        matches = {arm: measure(lock, score, arm) for arm in ARMS}
        for arm, rows in matches.items():
            arms[arm].extend(rows)
        years.append({"year": year, "slots": score["slots"], "unresolved": score["unresolved"],
                      "plan": summarize(matches["plan"]), "dependencies": summarize(matches["dependencies"])})
    dates = {arm: {(row["year"], row["contract"], row["ad"]["date"] if row["ad"] else None)
                   for row in rows} for arm, rows in arms.items()}
    same = dates["plan"] == dates["dependencies"]
    return {"schema": 1, "method": "December 31 simulated cutoff to printed MDOT advertisement date",
            "years": years, "slots": sum(row["slots"] for row in years),
            "plan": summarize(arms["plan"]), "dependencies": summarize(arms["dependencies"]),
            "same_matched_contract_dates": same, "contracts": arms["plan"]}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    atomic_json(args.out, report())


if __name__ == "__main__":
    main()
