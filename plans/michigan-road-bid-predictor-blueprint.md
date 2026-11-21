# Michigan Road Bid Predictor — Build Blueprint

## Objective

Turn the existing Michigan road-plan research into a usable predictor that can make **prospective, refreshable rankings of road projects likely to receive an MDOT construction bid advertisement within the next 365 days**. A user must be able to run it on current public inputs, inspect why each project ranked where it did, and see whether the forecast is current.

Deliver a working ranker first. Do not let an inconclusive lift test silently turn into a viewer-only deliverable or a stop to all implementation. Clearly label the model as an uncalibrated ranking until evidence supports stronger claims.

## Current starting point

- Main repo: this repository, branch `main`, remote `amazing-aaryan/michigan-project-network`; repo was clean when the plan was drafted.
- The Railway site is a static viewer over frozen 2023–2025 snapshots. It does not refresh sources or issue current forecasts.
- Existing deterministic plan ranking found 13 checked bid contracts in 30 review slots versus 9 for a statewide-history queue. Same-job phase adjustments also found 13; same-route prior-bid adjustment found 12. This is a selected regional historical replay, not live coverage or calibrated probability.
- Existing evaluation used 116 job-year rows; 73 remained unresolved. Treat absent bid evidence as unknown unless the relevant archive coverage is demonstrated complete.
- The Ann Arbor civic-needs/GNN stop applies to that separate product question. It does not automatically block this narrower, explicitly desired road-bid predictor. Do not modify `civic-observatory/` as part of this project.

Useful entry points:

- `README.md`
- `docs/architecture.md`
- `michigan-dependency-backtest/PROTOCOL.md`
- `michigan-dependency-backtest/RESULTS.md`
- `michigan-dependency-backtest/dependency_replay.py`
- `michigan-dependency-backtest/network/`

## Product contract

### First user and decision

Construction-sales reviewer deciding which public road projects to investigate for an upcoming MDOT letting. Predictor helps prioritize research; it does not claim a project is an open bid, guarantee a contract, or replace official notices.

### Prediction unit and outcome

- Unit: one exact MDOT/JobNet job ID and its planned construction scope.
- Cadence: one scheduled forecast each week, plus an on-demand run. The immutable refresh completion timestamp is the cutoff; use America/Detroit for date-only source records.
- Horizon: dates strictly after the cutoff's local calendar date through cutoff + 365 days, inclusive. A date-only advertisement on the cutoff date is treated as pre-cutoff for leakage safety and logged as cutoff-ambiguous.
- Candidate eligibility: the latest non-conflicting construction programmed fiscal year must overlap the forecast horizon. MDOT federal fiscal years run October 1 through September 30. Rank with `-4 × (programmed_fiscal_year − fiscal_year_at_cutoff)`; break ties by ascending exact JobNet ID. This is a schedule-proximity ranking proxy, not an estimated event probability or exact bid date.
- Positive outcome: first eligible MDOT advertisement with an official issue date inside the horizon that joins to the exact job ID or a reviewed bid bundle containing it. A later withdrawal remains an advertisement event and is separately labeled withdrawn/cancelled.
- Pre-cutoff exclusion: exclude a job only when the pre-cutoff MDOT notice index shows an advertisement by the cutoff date. Missing or incomplete prior-ad coverage quarantines the job as unknown rather than treating it as a new opportunity.
- Unknown: archive gaps, ambiguous job joins, renamed/split scopes, or incomplete source coverage. Unknown must never be silently converted to a negative.
- Review budget: top 10 unique JobNet IDs per weekly issue. Deduplicate multi-job bid bundles to one contract in outcome-hit metrics. Credit an advertisement only to the earliest pre-ad weekly issue whose published top-10 shortlist contains the matching job and whose 365-day horizon includes that ad. An eligible but unselected job is not a hit. This prevents repeated runs from multiplying one hit and prevents an early issue from claiming a later, out-of-horizon ad.
- Measure lead time from the externally verifiable publication receipt for that qualifying issue to the official advertisement issue date.
- A missed outcome is verified only after its full horizon ends and notice-index coverage for that horizon is independently checked complete. Before then it is pending/censored.

### Output

For each candidate: rank, transparent score, expected window or source-programmed year, exact job ID, scope, county/route where supported, source date and page, source freshness, matched prior phases, reason codes, known ambiguity, and outcome state when later adjudicated. Do not show probability percentages until calibration is separately demonstrated. Display coverage limits and stale-input state prominently.

## Non-goals and safeguards

- No GNN, digital twin, simulation, LLM judgment, or opaque learned model in MVP.
- No forecast from shared routes/counties alone. These remain navigation links unless a new, frozen, evidence-backed feature test passes.
- No claims of exhaustive statewide project coverage from selected WATS/SEMCOG records.
- No paid data source or external message/outreach. Use public sources and existing Railway/GitHub only.
- Keep the existing frozen research locks and current demo usable. New forecasts, sources, and UI should be additive; never rewrite old scorecards to make the new run look better.
- A failed predictive-lift gate limits claims and triggers baseline review. It does not cancel delivery of a refreshable plan-only predictor.

## Dependency map

```text
1. Freeze product contract
       ├── 2. Current-source adapters and provenance ──┐
       └── 3. Outcome/evaluation harness ───────────────┤ parallel after schema lock
                                                        ↓
4. Prospective baseline ranker and run artifact
       ↓
5. End-to-end current forecast command and storage
       ↓
6. Reviewer UI for current forecast and provenance
       ↓
7. First live issue, shadow outcome tracking, and independent operational review
       ↓
8. Scheduled service release, freshness/failure handling, and maintenance
```

Steps 2 and 3 may be developed in separate Git worktrees after Step 1 freezes schemas. Steps 4 onward are serial. Only the orchestrator assigns shared-file ownership; record precise writable paths before delegating. Each implementation step is one reviewed PR/commit on a feature branch merged to `main` after verification.

## Step 1 — Freeze prediction contract and source coverage

**Model tier:** strongest available for protocol/design review.

**Depends on:** none.

**Context brief:** Existing replay froze December 31 annual queues for next-calendar-year MDOT bids. The operational product issues weekly rolling 365-day queues. Its issue-date endpoint differs from the old checked-bid endpoint; preserve old scores only as a code/data integrity regression, never as validation of the new endpoint.

**Tasks:**

1. Use the defaults in Product Contract: weekly scheduled issue plus on-demand, Detroit-local date semantics, 365-day rolling horizon, overlapping-FY eligibility, exact rank formula, top-10 budget, and earliest-issue outcome credit. Amend only with a recorded user decision.
2. Freeze prior-ad source completeness and exclusion rules, bundle matching, withdrawal handling, unknown rules, initial geography, and source freshness limits.
3. List current source authorities and their date/version semantics. Mark coverage by agency/year and distinguish captured from missing records.
4. Freeze JSON schemas for normalized listings, run manifest, ranked forecast rows, and adjudicated outcomes. Include schema version and source digests.
5. Record user-facing claim language: “ranked opportunities,” not “calibrated probability.”

**Verification:** Independent reviewer checks label leakage, horizon consistency, coverage claims, unknown handling, and compatibility with the frozen replay.

**Exit criteria:** Approved protocol, example run schema, source inventory, and decision contract committed. Steps 2 and 3 can start without further interpretation.

**Rollback:** Revert only the protocol branch if contract review fails; existing frozen forecasts and demo remain unchanged.

## Step 2 — Build refreshable public-source ingestion

**Model tier:** default implementation; strongest for parser/source adjudication edge cases.

**Depends on:** Step 1. May run parallel to Step 3 with exclusive paths.

**Context brief:** Current browser snapshot is static. Source replay today depends on captured PDFs, layout transcripts, and archive files. Add a repeatable path to acquire the latest dated planning records and MDOT letting/bid index without replacing existing historical caches. Do not trust a snapshot merely because it returns HTTP 200: reconcile the effective adopted base plan with amendments/removals, verify a real current source row, and check notice-index coverage.

**Tasks:**

1. Implement `michigan-dependency-backtest/refresh_sources.py` for approved SEMCOG/WATS planning sources and MDOT advertisement/checked-bid listings.
2. Save immutable response bytes, URL, retrieval time, publisher date, content hash, and parser version in a run-scoped cache.
3. Parse exact job IDs, phase, programmed year, status, cost, county/route, source page, and original row text where available.
4. Add validation/review queue for unreadable rows, conflicts, likely column bleed, changed source versions, and uncertain IDs. Do not auto-admit ambiguous values.
5. Track source completeness separately from successful HTTP retrieval. Record expected versus received archive periods and detected gaps.
6. Keep bid outcomes in an evaluator-only path; forecast code must not be able to read target-horizon notices before run freeze.

**Verification commands** (run from the repository root):

```sh
python -m unittest discover -s michigan-dependency-backtest -p 'test*.py'
python -B verify_replay.py
```

Add `michigan-dependency-backtest/test_source_refresh.py` for duplicate versions, changed PDFs, missing archive months, ambiguous bundles, stale-but-HTTP-200 official snapshots, effective base-plan/amendment/removal reconciliation, and missing/unknown rows. The adapter must verify at least one expected current source row and a complete pre-cutoff notice index before enabling a forecast issue. Use local fixtures; no tests may issue paid calls.

**Exit criteria:** A clean clone can refresh or replay the documented sources, produce deterministic normalized records and provenance, and quarantine unresolved rows. Existing freeze reproduction remains byte-consistent.

**Rollback:** Disable the new acquisition command and use the prior captured inputs. Retain all downloaded bytes and change no old manifests.

## Step 3 — Build leakage-safe evaluation harness

**Model tier:** strongest for evaluation protocol; default for implementation.

**Depends on:** Step 1. May run parallel to Step 2 in an isolated evaluation path.

**Context brief:** Historical replay showed plan ranking may help retrieval, but the sample is selected, small, and uncalibrated. It evaluated checked bids, while the new target is first advertisement. New validation must score the predictor at genuine forecast cutoffs and preserve unknown outcomes; legacy result is regression only.

**Tasks:**

1. Implement chronological freeze → predict → outcome-acquisition → adjudicate stages with separate directories and explicit locks.
   - Evaluation-only ownership: `evaluation/rolling_eval.py`, `evaluation/protocol.md`, and `evaluation/test_rolling_eval.py`.
2. Compare plan-only ranking to the exact legacy statewide reference (all candidates tied, ascending ID), a declared uniform-random/tie sensitivity, and any independently justified simple baseline. Programmed-year proximity is the plan model itself, not a separate baseline.
3. Score ranking utility at fixed review budgets, precision/recall where labels are resolved, false-alert burden, lead time, coverage, unresolved fraction, and review effort.
4. Count bundled contracts once; report exact-job and reviewed-bundle joins; keep uncertain joins unknown. Use top-10 unique job IDs per issue. Across overlapping weekly issues, credit a contract only to the earliest pre-ad issue whose actual top-10 shortlist contained the matched job and whose horizon covered that advertisement. Report candidate rankings and outcomes by issue to expose cohort dependence.
5. Add leakage checks proving no target-period source, outcome, future revision, or hidden label was available before freeze.
6. Make sample/holdout limitations visible. Do not claim calibration from ranking metrics.

**Verification:** Adversarial review of target definition and source cutoffs; synthetic leak tests; reproduce the 2023–2025 checked-bid result as an integrity check only, not as evidence for the new first-ad outcome. Verify issue-date/timezone edge cases, same-day ads, withdrawals, prior-ad index gaps, overlapping runs, and pending versus verified-miss states.

**Exit criteria:** Harness returns a reproducible report for every registered cutoff, exposes unknowns, and fails closed on missing freeze hashes or future-dated inputs.

**Rollback:** Keep the previous verifier as-is. Disable only the new evaluator if a leak or scoring defect is found; preserve candidate locks and raw records for audit.

## Step 4 — Implement prospective plan-only ranker

**Model tier:** default implementation; strongest review for score semantics and edge cases.

**Depends on:** Steps 1–3.

**Context brief:** Existing annual plan score is `-4 × (programmed fiscal year − target year)` with deterministic job-ID tie breaking. It produced 13 checked contracts in 30 slots in the selected replay versus 9 for the legacy statewide queue. Same-job phase adjustment also found 13; same-route prior-bid adjustment found 12. For rolling runs, score the programmed fiscal year against the fiscal year containing the cutoff, including only programmed fiscal years overlapping the 365-day horizon. Ship plan-only; phase data may be shown as context but cannot alter MVP score without a registered comparison.

**Tasks:**

1. Implement `michigan-dependency-backtest/ranker.py` as a pure function over normalized records, Detroit-local cutoff, 365-day horizon, and explicit configuration.
2. Exclude already advertised jobs using only pre-cutoff evidence.
3. Return rank and score plus reason codes (for example, programmed-year proximity, phase context, stale/conflicting record, missing ID).
4. Ensure deterministic results for identical inputs; include a method version and source-lock digest.
5. Support dry-run historical cutoffs and current prospective cutoff through the same code path.
6. Leave probability field absent/null unless a later calibrated model earns it.

**Verification:** Unit tests for fiscal/calendar boundary, phase conflicts, tie order, prior advertisement exclusion, duplicate sources, and unknown status; compare 2023–2025 plan queues to committed result artifacts.

**Exit criteria:** Identical input bundle produces byte-stable candidate scores/ranks; historical replay reproduces the documented plan baseline; no future/outcome fields enter the score function.

**Rollback:** Preserve existing scoring code; use new `plan-only-v1` method behind an explicit CLI option until parity is verified.

## Step 5 — Add current forecast runner and immutable run store

**Model tier:** default implementation.

**Depends on:** Steps 2–4.

**Context brief:** This is the first operational predictor milestone. A user can run a fresh forecast now and receive ranked prospects, even if future lead/performance remains uncertain. Do not substitute the static viewer or another research memo for this executable workflow.

**Tasks:**

1. Add root-level `forecast.py` and a documented command `python -B forecast.py --cutoff now --horizon-days 365 --refresh`. The repo has no root `package.json`; keep the forecast runner in Python. The static UI may continue using the existing `network/package.json` only for serving assets.
2. Pipeline: acquire sources → validate completeness → normalize/review exceptions → lock inputs → rank candidates → write output and manifest.
3. Store each run immutably under `michigan-dependency-backtest/live-runs/<run-id>/` with cutoff, horizon, source dates/digests, parser/method/schema versions, coverage gaps, execution time, and output hash. Derive `run-id` from schema, method, cutoff, and input digests; identical retries must resolve idempotently.
4. Fail with actionable errors when critical sources are stale/missing; allow an explicit offline mode that labels output “replay only.”
5. Atomically advance a `latest.json` pointer only after full validation and persist an externally verifiable issue receipt. Add a comparison between successive runs: new candidates, rank movement, removed candidates, and reason/source changes.
6. Never automatically interpret missing records as “no bid” or delete earlier forecast snapshots.

**Verification:** One fixture-based run end-to-end; one current public-source run with source receipts; repeat same frozen inputs and confirm identical forecast output; intentionally stale/missing-source run must be visibly non-current.

**Exit criteria:** A clean clone can issue a new dated 365-day forecast from refreshed public inputs and save an auditable, deterministic run artifact with known coverage limits. An expired run, failed retry, or concurrent invocation cannot corrupt prior runs or the latest pointer.

**Rollback:** Disable `--refresh` and restore last known good source snapshot; preserve forecast run directories and manifests.

## Step 6 — Show active forecasts in reviewer UI

**Model tier:** default implementation; accessibility review before merge.

**Depends on:** Step 5.

**Context brief:** Existing viewer reads generated `snapshots.js` and presents historical rankings. Extend it to distinguish a current forecast from a frozen backtest and make every ranked row reviewable to its source evidence.

**Tasks:**

1. Add “Current forecast” view backed only by the latest successful run artifact; retain separate historical replay views.
2. Display forecast cutoff, horizon end, last source refresh, geography/source coverage, stale/error status, and run ID.
3. Add ranked queue filters/search; display score explanation, job/scope, planned year, phase context, source page links, uncertainty and review status.
4. Keep reviewer annotations local-only or defer them; the existing public server is read-only (GET/HEAD), and annotations are not labels.
5. Provide empty, stale, partial-coverage, source-conflict, and no-candidate states.

**Verification:** Existing preview checks; keyboard/mobile checks; fixture tests for each run state; source-link and disclosure review. Verify the historical viewer remains available and unchanged for old snapshots.

**Exit criteria:** A reviewer can open the current queue, understand why a project ranked, trace evidence, and see when the forecast is stale or incomplete.

**Rollback:** Feature-flag the current-forecast page and serve the existing static historical view until a fixed build passes.

## Step 7 — Issue first live forecast and start shadow evaluation

**Model tier:** strongest for independent evaluation; default for fixes.

**Depends on:** Steps 1–6.

**Context brief:** Historical comparisons are not independent of all earlier research and use a different checked-bid endpoint. The first valid current forecast is a product milestone even while its 365-day outcome is pending. Do not delay initial user access until a full outcome cycle matures.

**Tasks:**

1. Run one nonempty, current-source forecast; verify an actual current source row, complete pre-cutoff notice index, exclusion state, lock digests, rank output, source links, and externally verifiable issue receipt.
2. Freeze the issued queue before reading any post-cutoff notice or as-checked outcome. Mark all rows pending.
3. Smoke the outcome evaluator with fixtures and one independently reviewed historical contract; keep this separate from the live run's hidden future outcomes.
4. Start weekly shadow capture. Retain each forecast immutably and track one issue receipt per run.
5. Publish coverage, freshness, source gaps, queue size, unresolved outcomes, and current comparison with the legacy queue. Do not publish accuracy until a horizon and complete notice coverage have matured.
6. Keep operational failure separate from predictive failure: stale/missing input is a pipeline incident, not a negative forecast.

**Verification:** Independent evaluator inspects one complete fixture or archived freeze/outcome cycle, plus the first live freeze with outcomes marked pending. Check leakage logs, source completeness, metric calculations, shortlist membership, horizon coverage, lead-time start receipt, and unknown handling. Do not wait for live prospective outcomes to mature before release.

**Exit criteria:** The first prospective issue is reproducible and independently source-checked; outcomes are explicitly pending; the user can inspect the queue and source evidence. Performance evaluation continues after release and is not a prerequisite for the first forecast.

**Rollback:** Pause refresh or hide current forecasts during a source/parser incident; retain the latest valid run as historical and show its stale status.

## Step 8 — Release scheduled prediction service and maintain it

**Model tier:** strongest for release/claims review; default for operations.

**Depends on:** Step 7.

**Context brief:** The existing Railway server is a static read-only viewer, not an ingestion backend. Serve immutable generated forecast files and an atomic latest pointer without adding write APIs or risking the historical view. The first issue is Step 7; this step makes refresh and publication unattended and observable.

**Tasks:**

1. Choose a no-cost scheduler compatible with the private repo and public-source workflow; use GitHub Actions or existing Railway scheduling only after confirming current account limits. Do not add paid services.
2. Publish an immutable run JSON and issue receipt, then atomically publish the latest-run pointer. Preserve every prior run; handle overlapping schedules/retries idempotently.
3. Require two consecutive unattended refreshes with valid receipts before labeling the deployment an active prediction service. Until then, label it “first live forecast; scheduled service not yet verified.”
4. Surface last successful acquisition, parse, score, publication, source dates, and stale/error state. A stale pointer must not look current.
5. Update README with one-command manual forecast, automated cadence, sources, limitations, review workflow, reproducible historical results, and recovery steps.
6. Record release commit, artifact hash, source cutoff, schedule receipt, and rollback procedure.

**Verification:** From the repository root, run `python -B -m unittest discover -s michigan-dependency-backtest -p 'test*.py'`, `python -B verify_replay.py`, `python -B forecast.py --help`, and the two scheduler runs. Smoke current and historical pages; confirm source evidence links and stale-state behavior; confirm no secrets in repository/logs.

**Exit criteria:** Step 7's first valid prospective queue is available; two consecutive unattended issues are archived and externally verifiable; UI exposes current queue and stale/failure state; every score is traceable; no unsupported probability/accuracy claim appears. Accuracy remains pending until outcomes mature and source completeness is reviewed.

**Rollback:** Revert deployment to prior viewer commit; keep forecast artifacts and repository history. Never delete old freezes or outcome evidence.

## Anti-patterns to avoid

1. Treating “no validated predictive lift” as permission to ship only a visualization. Build the transparent baseline and report its limits.
2. Training a GNN/complex model before checking whether current plan-only ranks help a real review decision.
3. Calling rank a probability or calling a planned programmed year a promised letting date.
4. Treating missing checked reports, absent IDs, or no archive match as verified no-bid outcomes.
5. Allowing target-period bids, later plan revisions, frozen labels, or adjudications into forecast features.
6. Claiming statewide coverage from selected SEMCOG/WATS tables.
7. Letting route/county similarity imply dependency or causation.
8. Overwriting historical forecast snapshots or silently updating a previously issued forecast.
9. Blocking MVP on automation. First provide an executable on-demand current forecast; automate only after refresh reliability is shown.
10. Ending after another research report. The MVP exit requires a command that creates a current forecast artifact and a UI that displays it.

## Plan mutation protocol

- **Change prediction outcome/horizon/geography:** stop implementation work, issue a versioned contract amendment, re-evaluate labels and baselines, then update downstream steps. Preserve old run IDs.
- **Add or replace a source:** record owner, source date semantics, availability window, and historical backfill boundary; update schema/source manifest before parser changes.
- **Split a step:** keep its acceptance evidence and rollback behavior intact; record new dependency edges before assigning work.
- **Skip a step:** document the reason and the evidence that makes its exit criteria unnecessary. Do not skip Step 5's executable predictor, Step 7's first prospective freeze, or Step 8's unattended receipts before claiming an active service.
- **Performance gate fails:** keep plan-only predictor available with narrower claims; do not hide findings or replace it with a non-predictive viewer.
- **Source gate fails:** deliver a clearly labeled replay-only build plus the runnable acquisition/review queue and precise missing-source blocker; do not call replay a current forecast.

## Completion definition

Blueprint is complete when the user can run a fresh, auditable 365-day road-bid ranking from refreshed public sources, inspect explanations and source pages, distinguish current forecasts from historical replays, and see uncertainty/freshness. Predictive lift and calibration remain separate empirical claims earned by prospective evidence.
