# Legacy reproduction record

Date: 2026-11-21. Outputs live only under `michigan-dependency-backtest/live-runs/rebuild-2026-11-21/legacy/extra/` (within the ignored live-run store). No retained lock, score, source cache, or other worker's output was changed.

## Six-year road replay: input blocker

Exact runner is `road_forecast/six_year_replay.py`. It requires the original `michigan-2015-backtest/LOCK.json` and `SCORES.json` for its 2018 legacy input, in addition to the captured six-year archive. The checkout contains no `michigan-2015-backtest/` directory (only `road_replay.py`), and recursive source-file search found no original `gvmc-mdot.pdf` `LOCK.json`/`SCORES.json` pair. `live-runs/six-year-archive/SIX-YEAR-LOCK.json` does retain the 2018 plan/phase lock and records `legacy_2018_input_sha256`, but it is not the original legacy lock/result schema, so substituting it would not be an exact reproduction. Per instruction, did not fabricate that input or run a modified six-year scorer.

An independent 2018 rescore was still possible from the frozen `SIX-YEAR-LOCK.json` 2018 `plan_lock`/`routes` section and cached MDOT target archive. `dependency_replay.road.load(...,[2018])` parsed 32 ad reports and 30 checked-bid reports; `dependency_replay.evaluate` and the retained `six_year_replay.queue_stats` reproduced the archived queues and hit details for all four arms exactly. Results: 16 candidates, four slots, five known prior ads, seven unresolved candidates; each arm selected one shared checked-hit contract (`41051-113387`, notice header 2018-01-29, 29 days after cutoff). This corroborates the 2018 section mechanics, not the missing original lock bytes or a byte-for-byte full six-year run. Output: `extra/six-year-2018-rescore.json`.

The independent check used the equivalent of:

```python
sys.path.insert(0, str(repo))
sys.path.insert(0, str(repo / "michigan-dependency-backtest"))
import dependency_replay as road
sys.path.insert(0, str(repo / "road_forecast"))
import six_year_replay as six
locked = read("live-runs/six-year-archive/SIX-YEAR-LOCK.json")["years"]["2018"]
outcome = road.load(Path(os.environ["TEMP"]) / "ripple-michigan2015", [2018])
baseline = road.evaluate(locked["plan_lock"], outcome)
entry = {"plan_lock": locked["plan_lock"], "routes": locked["routes"]}
arms = {arm: six.queue_stats(entry, baseline["job_audit"], arm) for arm in six.ARMS}
```

## Rolling corridor replay, target 2018–2025

Replayed the retained `michigan-rolling-backtest/replay.py` against the original read-only cache at `%TEMP%/ripple-michigan2015`, writing eight fresh year folders. The old 2016 baseline (`LOCK.json`, `FORECASTS.json`) was copied from `rolling-verification-20261118-233530/2016` because each later year freezes the 2015 comparator against it. The source pins include a missing `PROTOCOL.md`; as directed, the invocation imported unchanged replay code and omitted only `PROTOCOL.md` from `METHOD_FILES`. All other method pins and source behavior remained active. This is a faithful code replay with the documented missing-document pin exception, not byte-identical lock reproduction.

```python
import json, os, sys
from pathlib import Path
sys.path.insert(0, "michigan-rolling-backtest")
import replay
replay.METHOD_FILES = tuple(x for x in replay.METHOD_FILES if x != "PROTOCOL.md")
cache = Path(os.environ["TEMP"]) / "ripple-michigan2015"
out = Path("michigan-dependency-backtest/live-runs/rebuild-2026-11-21/legacy/extra/rolling/replay")
baseline = json.loads((out / "2016/FORECASTS.json").read_text(encoding="utf-8"))
static = {row["corridor"]: row["forecast"]["history"] for row in baseline["forecasts"]}
for year in range(2018, 2026):
    replay.freeze(cache, out / str(year), year, static)
    replay.score(cache, out / str(year))
```

Each target roster had 777 corridors. `unresolved` is number of rows without a matched target corridor outcome; the all-pairs `matches` count is not a verified-positive count. The 50-slot queue `hit` is the retained matched-ad count under this code's outcome construction; it does not establish full-market precision because unresolved opportunities remain.

| Target | Unresolved | Frozen 2015 | Single year | History | Fixed links | Learned links |
|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 712 | 8 | 11 | 10 | 9 | 10 |
| 2019 | 679 | 15 | 15 | 16 | 12 | 16 |
| 2020 | 699 | 12 | 10 | 13 | 11 | 12 |
| 2021 | 703 | 16 | 12 | 13 | 13 | 14 |
| 2022 | 719 | 10 | 4 | 7 | 9 | 7 |
| 2023 | 713 | 10 | 10 | 10 | 8 | 10 |
| 2024 | 701 | 11 | 13 | 16 | 16 | 16 |
| 2025 | 713 | 14 | 13 | 13 | 13 | 12 |

Columns are `queue[arm].hit` (top 50) from each `SCORES.json`; statewide arm is a comparator without a top-50 queue. No neural fits, paid calls, or source acquisition occurred. These are historical, already exposed rolling replay results; not an independent forecast test.

## Phase 28/29 score checks

- Phase 28 read-only finite result checker: original `review/results-27/check_results.py` copied to `extra/phase28-check/` with only `ROOT` redirected to the existing experiment and `OUT` redirected to the assigned output folder. It returned `PASS_FINITE_RESULTS_CHECKS`: 12 fit records, 607 predictions, 15 approved model hashes, 80 model/head/stratum comparisons, 240 queue comparisons, 96 metric-table rows, 12 report CI rows. Bootstrap limitation remains: independently repeated only two primary GCN-minus-MLP AP intervals, not all intervals. Checker outputs and source pin ledger are in `extra/phase28-check/{CHECKS.json,PINS.json}`.
- Phase 29 first attempt used later `ANNOTATIONS-RECONCILED.json`; current verifier stopped before writing with `KeyError: 'minutes_published_utc'` because that revision omits a clock field. Read-only inspection found the exact locked scorer input, `historical/heldout/ANNOTATIONS-check02.json`, whose SHA-256 is the one in saved `pu-02/STRICT-SCORER-REPLAY.json`; it contains native minute publication timestamps. Re-ran current `model/score_historical_rank.py` against `pu-02`, `heldout/LOCK-AND-JOBS.json`, and this pinned annotation, directing output to `extra/phase29-check02-recomputed.json`. The current scorer source SHA-256 exactly matches the pu-02 manifest pin (`5d701c3da30e1b44bb91003d0e8b2f0daa15c7d8f3b8c795ace934162a3a5744`); output is byte-identical to saved `pu-02/STRICT-SCORER-REPLAY.json` (both SHA-256 `088ce853927ec8493d21249202fd9ce0a52a88ecbcc3b619c07597d081542884`). Thus saved result is stable under its exact intended, source-pinned input. No annotation changes or clock reconstruction needed.

Command:

```powershell
python research/issue-procurement-goal/phase-29/model/score_historical_rank.py `
  research/issue-procurement-goal/phase-29/historical/runs/pu-02 `
  research/issue-procurement-goal/phase-29/historical/heldout `
  research/issue-procurement-goal/phase-29/historical/heldout/ANNOTATIONS-check02.json `
  pursuit-prototypes/michigan-project-network/michigan-dependency-backtest/live-runs/rebuild-2026-11-21/legacy/extra/phase29-check02-recomputed.json
```

## SHA-256 evidence

Hashes below identify fresh outputs; they do not establish semantic correctness or forecast quality.

| Artifact | SHA-256 |
|---|---|
| `rolling/replay/2018/LOCK.json` | `64b5f73937b8057e12dd41acd88c8cf76fd847c8c7fbd4f75347f1171cbed2ee` |
| `rolling/replay/2025/LOCK.json` | `fa3e02d8eaad055981ce1e573c323f5f8cb2e1eef724f265f37459bba997b908` |
| `rolling/replay/2018/SCORES.json` | `4fd02c91b8b6cf40d87c4db60e0e905279b79302e6c4c78c2d112b838172aa3e` |
| `rolling/replay/2025/SCORES.json` | `f635ab66c4c59b9a8fd593b502bf08c70e3628fb76e02cbf0d359db88704be33` |
| `phase28-check/CHECKS.json` | `1dfb8bda42ac960816a8e24a83fc3b38396da59ff9e453568caa5c784ae02d4d` |
| `six-year-2018-rescore.json` | `9cf62f8cc202b85c7312d8eaf0ec5c350cb85d3a3086c150419bcc264ef9ce8a` |
| `phase29-check02-recomputed.json` | `088ce853927ec8493d21249202fd9ce0a52a88ecbcc3b619c07597d081542884` |

