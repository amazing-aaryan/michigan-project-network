# Michigan project forecast rebuild: experiment blueprint

Status: design only. No model fit, new score, or historical result was run or overwritten for this blueprint. This plan separates exact legacy reproduction from redesigned point-in-time evaluation.

## Question and estimand

Can public, dated project evidence improve a fixed-capacity operator's ability to identify Michigan road projects before their first MDOT construction advertisement, beyond a same-information plan baseline? Secondary question: do dated meeting signals or verified project relationships add incremental lead or ranking value? These experiments concern documented public-road work and retrieval/ranking within captured project frames. They do not establish discovery of unrecorded need, competitor-specific lead, statewide completeness, or value outside the sampled sources.

Primary unit: distinct scope-reviewed opportunity, deduplicated across letting bundles. Outcome: first qualifying MDOT ad after origin. Outcomes are positive-unlabeled: report verified hit counts and precision lower bounds using unresolved selected outcomes in denominator. Do not report unconditional AP, recall, lift, or false-alarm rates unless ascertainment supports them. Primary capacity top 20% (ceil), sensitivities 5/10/20/50. Cluster uncertainty by family/year; years are not independent.

## Legacy methods inventory and limitations

| Method / artifact | Actual retained result | Limitation / failure mechanism | Existing replay |
|---|---|---|---|
| SEMCOG plan-only vs same-job phase vs route; [six-year report](../../docs/six-year-michigan-road-backtest.md) | 2018, 2020, 2022–25: 59 checked contracts/151 slots for plan and phase; route 58; combined 59. No shared-hit lead gain. | Retrospective; selected 2022 amendment coverage; 355 unresolved job-years; 2020 dominates slots. Post-hoc prior-ad exclusion changed counts and is not confirmatory. | `python road_forecast/six_year_replay.py`; fresh output only. |
| Own-job phase and dependency ranking; [dependency report](../michigan-dependency-backtest/RESULTS.md) | 2023–25: plan and plan+dependency each 13/30, identical annual selected IDs; statewide 9. | Dependencies only reorder existing plan candidates; source links sparse; no measured earlier alert. Shared routes are weak causal proxies. | `python -B michigan-dependency-backtest/dependency_replay.py` (inspect CLI); cross-project replay below. |
| Route-history variants; [cross-project report](../michigan-dependency-backtest/cross-project/RESULTS.md) | Primary prior checked same-route+county: 12 vs plan 13; relaxed route frozen 10, corrected 11; variants alter results. | Route normalization falsely treated I-94 Business Loop and I-75 Connector as mainline. Main route rule unaffected; demonstrates brittle feature and post-hoc variant sensitivity. | `python -B michigan-dependency-backtest/cross-project/replay.py freeze <mdot-cache> --output <new-lock>` then `score`; `route_variant_audit.py` for diagnostics. |
| Ann Arbor plan vs monthly minutes vs plan+minutes+typed graph; [meeting report](../michigan-meeting-backtest/RESULTS.md) | 72 month ends across six years, 360 slots/arm: 8 unique bids plan, 6 minutes, 6 graph. Graph and minutes same projects/dates; 5 shared alerts tied plan, one 92 days later. | Same training/evaluation families and exposed manual links; duplicated scopes and incomplete plan parsing. Useful document signals existed but ranking failed to surface earlier. No competitor clocks. | `python michigan-meeting-backtest/replay.py review`, then `freeze --links ...`, then `score --links ...` (use a new working dir; protocol gives full prep sequence). |
| Monthly hand-coded meeting rules and manual reviewed relationships | State & Hill minutes 471 days before ad; Nixon easement approval 309 days before ad; in-window queue surfaced State & Hill at 158 days, Nixon at 14 days, same as plan. | Evidence examples are manually selected/reviewed, not evidence of automated extraction or general lift. Scope and event dates may be retrospective. | No independent automated baseline replay; treat as case studies, not model score.
| Statewide rolling corridor-history/link model; `michigan-rolling-backtest/replay.py` | Code defines six arms: statewide, frozen_2015, single_year, history, fixed_links, learned_links; temporal folds, candidate corridor slate and tuning. No result report located in this audit. | Do not state performance absent retained score artifacts. Its MDOT archive/corridor candidate unit differs from SEMCOG project-job unit. | `python michigan-rolling-backtest/replay.py freeze <cache> <output> <year>` / `score ...`; inspect parser and freeze dependencies, run only into fresh outputs.
| Ann Arbor issue/procurement GNN vs MLP/linear; phase 29 historical report | 2020 holdout top 20% of 457: procurement GNN 18, MLP 18, linear 20, first-FY request 19. First-seen-family subset: GNN 12/14 vs linear 7/14 positives; wide paired intervals include zero. | Public capital needs, not new/unlisted need; nullable labels and source/clock uncertainty; overlap and tiny positive counts; one heldout year. | Historical runner/results are in `research/issue-procurement-goal/phase-29/historical`; do not mix score denominators with road contract replay.
| Ann Arbor material/procurement graph model; [phase 28 report](../../../../research/issue-procurement-goal/phase-28/gnn-comparison/REPORT.md) | GCN leads tiny 12-project primary holdout, intervals touch zero; trails logistic on 134-project budget frame and 473-project plan frame; shuffled edges beat real graph on larger frames. | Inconsistent transfer; possible graph smoothing, no robust incremental value; capital authorization not delivery or market demand. | From phase28 experiment directory: `python model/experiment.py data/DATASET-750-v1.json runs/reproduction-new`; reproduce only into a new run directory. Not same estimand as MDOT ad ranking.
| Live source reader / relationship extraction pilots | Source-grounded candidates retained, but semantic review rejected most; no eligible exact-key forecast package, event dates absent. | Exact quote/hash proves provenance, not entailment, entity/scope correctness, event availability, or forecast utility. Do not feed pilot claims as verified labels. | Reader/pilot reports under project docs and retained ignored evidence stores; no forecast scoring command.

Direct Michigan sibling audits: `pursuit-policy-ripple/graph-experiments/goal/mi21/REPORT.md` compares ordinary and graph queues on 21 projects/23 operator pairs. At Nov 3 2025, eight pairs eligible; three slots per arm selected same three, zero verified purchases, all unresolved, zero early alerts. Equal graph boost tied slate; project-ID tie-break decided. Exposed shortlist, not unseen-market evidence. `mi21/roads/REPORT.md` has nine named-operator road cases and owner/payer/work-package distinctions, not prevalence sample. `mi21/energy/REPORT.md` verifies utility contracts; observed advantage over DTE disclosure was zero days, broad solicitation preceded Saline signal by 174 days; exclude from MDOT ad endpoint. `mi69/water/REPORT.md`: only four named outside operators among 15 cross-county water cases; 11 geographic reach without responsible buyer. Mount Clemens graph false positive: public contract assigned work to city. `mi69/energy/REPORT.md` found no qualifying Petoskey site-linked award/check, but incomplete private work orders/AP/earliest-mention history means unknown. These are failure controls, not pooled road scores. Upstream pilot A/B are selected-case provenance; do not reseal. Non-Michigan experiments are method provenance only and excluded from Michigan pooling because geography, source systems, authority and procurement mechanisms differ.

## Rebuild design

### A. Legacy reproduction (mechanics only)

First reproduce the frozen artifacts byte-for-byte in isolated output folders: six-year lock/scores/sensitivity; 2023–25 phase and cross-project locks/scores; monthly-meeting lock/scores; rolling-backtest outputs where source cache exists. Check source/code hashes and compare outputs with retained artifacts. Any mismatch stops interpretation until explained. This establishes replay mechanics only, not an independent estimate: outcomes and years were already exposed in prior research. Preserve originals, locks, queues, and historical reports unchanged.

Use all existing locked annual cohorts unchanged for comparability: 2018, 2020, 2022, 2023, 2024, 2025. Add missing 2019 and 2021 as separate newly assembled cohorts, with dated plan snapshot, amendment history and matching MDOT notices. Do not interpolate from adjacent plans. If plan vintage or target archive cannot be pinned, mark year not evaluable and retain explicit coverage gap; do not silently omit it from the all-year summary. Keep original 2018 transfer cohort as its own geography/source stratum.

### B. Redesigned point-in-time annual replay (confirmatory only for unseen cutoffs/cohorts)

For targets 2018–25 use Dec 31 prior-year origins and demonstrably public bytes. Include all eight years: locked cohorts 2018, 2020, 2022–25; add 2019/2021 independently. Preserve annual plan/amendment and MDOT provenance gaps; never interpolate. Keep 2018 transfer geography separate. Issue 2026 remainder forecast as of **Nov 21, 2026**, horizon Nov 22–Dec 31. Issue 2027 forecast now, also as of Nov 21, with horizon **Jan 1–Dec 31, 2027**; optional Dec 31 refresh gets separate lock/horizon. Official MDOT Twelve Month Projected Lettings Detail (Aug/Nov 2026 vintages) gives routes/limits/types and scheduled dates, no native JobNet IDs. Join only by reviewed exact scope. Compare first schedule appearance/publication and scheduled date to actual ad. Archive historical schedule-vintage gaps; current versions cannot stand in for old vintages.

Arms, same candidate slate and same capacity:

1. Plan-only transparent baseline (dated plan presence, year, cost/phase fields only).
2. Plan + same-job phase features, with pre-origin effective dates and a frozen rule.
3. Plan + prior checked same-route/same-county evidence; separately test route variants with a predeclared normalization map.
4. Plan + minutes evidence with publication clock and review; ablate official press vs independent news, report source-specific first mention.
5. Plan + typed verified prerequisites/dependencies; only independently reviewed relationships whose source predates origin. Unknown links remain unknown; no similarity-only edges.
6. Optional learned ranker (linear, MLP, GNN) only if comparable point-in-time feature rows and labels exist. Same candidate/features for all; train within past years only, tune by nested rolling-origin validation, reserve target years. Include shuffled-edge and same-input linear/MLP controls. No fitting until dataset eligibility and provenance audit clears.
7. Statewide/rolling corridor comparator only on a separately reported corridor estimand, never pooled with job-level results.

Control leakage: freeze each origin's source manifest, timestamps, hashes, candidate roster, feature rows and queue before accessing target outcomes. Enforce `published_at <= origin`, event date <= origin, and revision availability <= origin. Exclude post-solicitation minutes, awards, checked results and later corrections from features. Mask family/target labels across temporal splits; keep related scopes together for family holdouts. Record target archive acquisition chronology. Reviewer labels can be adjudicated against outcomes after prediction lock, but cannot alter frozen features/queues. Do not reseal exposed years; clearly tag 2018–25 as reproduction/retrospective, and use genuinely new future outcomes for confirmation.

Outcome policy: positive requires dated eligible MDOT ad plus scoped match. Separately report first ad and checked bid. Bundles count once. Prior ad excludes exact scope; new phase requires evidence. Missing source/ambiguous scope/no retained report = unknown. Report archive coverage and unresolved counts. Audit opportunities absent from captured plans in a separate discovery stratum; never treat as plan-ranker negatives or claim national discovery from local/state sample.

Lead policy: distinguish first source signal, first schedule appearance, scheduled letting date, first ranked alert, and actual ad; report schedule-ad drift. Pair only identical hits. No competitor timestamps means no competitive-lead claim. With PU outcomes, no false-alarm rates.

## Integrated 2018–2025 report

Report eight annual rows, schedule-vintage coverage, candidates/slots, verified top-k hits, precision lower bounds, unresolved counts and lead chronology. No unconditional AP/recall from incomplete PU outcomes. Compare paired arms on same roster/outcome/budget; legacy and redesigned cohorts separate. Include press/news ablation and absent-from-plan audited stratum.

Decision gates:

- **Gate 0, source feasibility:** each year has recoverable, dated plan snapshot/amendments and target-ad coverage; 2019/2021 gaps resolved or explicitly marked not evaluable.
- **Gate 1, reproduction:** existing frozen locks/scores reproduce and hashes validate; discrepancies block comparisons.
- **Gate 2, semantic eligibility:** blinded sample of candidate-to-ad joins and source clocks independently reviewed; unresolveds preserved; no test rows used to tune matching.
- **Gate 3, model comparison:** identical point-in-time rows, capacity, origins, code/environment freeze and baselines; fit budgets predeclared; no target-year tuning.
- **Gate 4, evidence of added value:** incremental method improves primary metric over plan baseline across multiple eligible unseen origins, not one exceptional year; paired intervals and coverage support claim; no critical leakage/source failures. Otherwise report inconclusive/no demonstrated lift.
- **Gate 5, 2026/27:** issue both Nov 21 forecasts with separate locks/horizons; optional Dec 31 refresh is new forecast. Score after horizon closes.

## Commands and artifacts

Work from `pursuit-prototypes/michigan-project-network`, create unique fresh outputs and never target tracked locks. Six-year runner CLI is `python road_forecast/six_year_replay.py freeze --archive <cache> --plans <plans> --legacy <legacy-locks> --lock <new-lock>` then `score` with same inputs plus `--out <new-scores>`; confirm parser help and paths first. Monthly replay protocol has complete collector/preparer/review/freeze/score sequence. Dependency and rolling runners use different units; inspect argparse and use fresh outputs. No command in this blueprint has been executed.

## Related materials reviewed

- `docs/six-year-michigan-road-backtest.md`
- `michigan-meeting-backtest/{RESULTS.md,PROTOCOL.md}`
- `michigan-dependency-backtest/{RESULTS.md,PROTOCOL.md}` and `cross-project/{RESULTS.md,PROTOCOL.md}`
- `michigan-rolling-backtest/replay.py`
- `research/issue-procurement-goal/phase-28/gnn-comparison/REPORT.md`
- `research/issue-procurement-goal/phase-29/historical/REPORT.md`, `phase-29/EXECUTION-STATE.md`

