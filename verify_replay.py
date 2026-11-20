"""Recompute the published rankings and contract counts from archived adjudications."""

from pathlib import Path
from runpy import run_path
from subprocess import check_output


ROOT = Path(__file__).resolve().parent / "michigan-dependency-backtest"


def require_equal(actual, expected, name):
    if actual != expected:
        raise ValueError(f"Archived {name} does not match the recomputed value")


def main():
    challenger = run_path(str(ROOT / "cross-project" / "replay.py"))
    read = challenger["read"]
    digest = challenger["digest"]
    cross = ROOT / "cross-project"
    lock_path = cross / "LOCK.json"
    committed = check_output(["git", "show", f"HEAD:{lock_path.relative_to(ROOT.parent).as_posix()}"],
                             cwd=ROOT.parent)
    require_equal(lock_path.read_bytes().replace(b"\r\n", b"\n"),
                  committed.replace(b"\r\n", b"\n"), "cross-project lock")
    lock = read(lock_path)
    require_equal(lock["methods"], {name: digest(cross / name) for name in challenger["METHOD"]},
                  "cross-project method digests")

    annual_arms = ("statewide", "plan", "dependencies")
    totals = dict.fromkeys((*annual_arms, "route_local"), 0)
    rebuilt_cross = {}
    slots = 0
    for year in challenger["YEARS"]:
        annual_dir = ROOT / "runs" / str(year)
        annual_lock = challenger["verify_committed_lock"](year)
        annual_score = read(annual_dir / "SCORE.json")
        registered = lock["years"][str(year)]
        require_equal(registered["slate_sha256"], digest(annual_dir / "LOCK.json"), f"{year} slate digest")

        jobs = annual_lock["forecasts"]
        audit = annual_score["job_audit"]
        capacity = annual_lock["review_slots"]
        require_equal(set(jobs), set(audit), f"{year} job IDs")
        require_equal(capacity, annual_score["slots"], f"{year} review capacity")
        slots += capacity
        counts = {}
        for arm in annual_arms:
            queue = sorted(jobs, key=lambda job: (-jobs[job]["score"][arm], job))[:capacity]
            contracts = sorted({audit[job]["outcome"]["contract"] for job in queue
                                if audit[job]["status"] == "new_checked_bid"})
            require_equal(queue, annual_score["queues"][arm], f"{year} {arm} queue")
            require_equal(contracts, annual_score["hit_contracts"][arm], f"{year} {arm} contracts")
            counts[arm] = len(contracts)

        comparison = challenger["assess"](registered, annual_score)
        rebuilt_cross[str(year)] = comparison
        counts["route_local"] = len(comparison["arms"]["route_local"]["hit_contracts"])
        for arm, count in counts.items():
            totals[arm] += count
        print(f"{year}: {capacity} review slots, " + ", ".join(f"{arm}={count}" for arm, count in counts.items()))

    require_equal(rebuilt_cross, read(cross / "SCORES.json"), "cross-project scorecards")
    print(f"Total: {slots} review slots, " + ", ".join(f"{arm}={count}" for arm, count in totals.items()))


if __name__ == "__main__":
    main()
