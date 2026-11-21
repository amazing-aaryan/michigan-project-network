# Michigan project forecast rebuild: execution blueprint

**As of:** 2026-11-21. **Status:** planning only; no model, source refresh, or replay was run for this blueprint.

## 1. Source blueprint

### Build a time-versioned evidence corpus

Keep original bytes immutable. Each document/version record needs `document_id`, publisher, canonical URL, capture timestamp, publisher publication/effective timestamp (nullable), document type, geographic/jurisdiction scope, SHA-256, byte path, retrieval status, and supersedes/superseded-by links. Each extracted passage needs document/version ID, page or HTML section, stable locator, exact quote, extracted text hash, extraction method/version, OCR confidence where applicable, and table/row boundaries. Never use capture time as publication time without labeling that distinction.

Initial source families, each with its own adapter and completeness ledger:

1. **Capital/program plans and amendments:** retained SEMCOG and WATS records plus applicable city/agency capital plans; preserve native project/job IDs, programmed fiscal year, phases, scope, route, county, cost when legible, page/row and effective date. Add other Michigan agencies only after scope and source coverage are explicitly registered.
2. **Meeting and decision records:** Ann Arbor Council/Transportation Commission final minutes and linked staff reports; U-M Regents/project records only for the separate university-project relationship corpus, not as road-bid positives. Preserve the actual final publication timestamp and distinguish agenda, draft, final, amendment, approval, and later completion evidence.
3. **Project/agency notices:** MDOT letting advertisements, project pages, and other official procurement notices. Separate advertisement issuance, bid opening, award, cancellation, construction, and completion events. Keep missing archive intervals explicit.
4. **Relationship evidence:** official decisions, design memoranda, utility/permit records, and other in-scope source documents. Record source date and state whether text is proposed, required, approved, underway, or completed.
5. **Public statements and independent reporting:** acquire dated government newsroom and mayoral material, then local publisher RSS leads and original articles. Keep publisher publication and modification dates, source kind, and original statement lineage. Record failed access and uncovered archives.

PDF extraction must retain layout and page boundaries; HTML extraction must retain heading/section anchors. OCR is a recovery path and requires visual review for evidence citations. Inventory missing and unreadable documents. Re-fetch only in a new dated snapshot; a changed publisher hash creates a new version, never an overwrite.

### Luna-assisted extraction and scope adjudication

Use Luna as a candidate extractor over bounded, source-hashed passages; model output is never accepted directly into the graph or training labels. Emit strict JSON conforming to this schema (additional fields may be added only by versioned schema change):

```json
{
  "schema_version": "relationship-candidate-v1",
  "source": {"document_version_id": "", "sha256": "", "locator": "", "quote": ""},
  "observation_date": null,
  "event_state": "proposed|required|approved|in_progress|completed|superseded|unknown",
  "from_project": {"name": "", "native_ids": [], "jurisdiction": "", "scope": ""},
  "to_project": {"name": "", "native_ids": [], "jurisdiction": "", "scope": ""},
  "relation_type": "prerequisite|enables|capacity_requirement|coordination|shared_location|same_program|same_project_phase|other|unknown",
  "direction_basis": "", "temporal_basis": "", "modality_or_condition": "",
  "confidence": "low|medium|high", "unresolved_questions": []
}
```

Prompt only for literal candidate claims and exact source quote; require abstention on unclear endpoints, direction, negation/conditionality, or source chronology. Derive graph direction from reviewed `from_project`/`to_project`, never from a model-generated arrow. Luna may propose identity aliases, but cannot merge projects. Capture model/provider/version, prompt/schema hash, input hashes, output bytes/hash, and errors. Avoid sending data outside the approved source scope; do not include credentials or private records.

An adjudicator resolves endpoint identity against a versioned project registry with jurisdiction, native IDs, scope geometry/text, alias provenance and validity interval. They decide if nodes are distinct projects; whether the quote entails the typed directed relation; event state/date; and whether later evidence corroborates or supersedes it. Keep proposal, adjudication, reviewer, timestamp, cited quote, decision reason, and supersession history. `unknown`, `insufficient_evidence`, `conflict`, `same_project`, `same_project_phase`, and `out_of_scope` are first-class outcomes, not dropped negatives.

### Deduplication and graph contract

Normalize candidate mentions first, then deduplicate in two explicit stages:

- **Document/event duplicate:** exact source hash + locator + normalized quote; near-duplicate minutes or reposts remain separate versions linked by source lineage.
- **Project/event duplicate:** only merge after adjudicated identity. Cluster mentions by native ID first; absent ID requires human-reviewed alias/scope match. Keep source-level claims even when two mentions represent one project/event. Do not deduplicate distinct phases, contracts, jurisdictions, or scopes solely by similar names/roads.

Graph nodes are typed and time-versioned: `Project`, `ProjectPhase`, `Program`, `RouteSegment`, `Jurisdiction`, `Document`, and (when sourced) `ProcurementEvent`. Edges are directed, typed, dated, valid-time bounded, and evidence-bearing. Cross-project edges require distinct adjudicated project IDs and one of the reviewed relation types. Same-project phases and contextual links carry their own types. Preserve contradictory edges and version history. An edge usable at cutoff `t` must have an admissible source publication/effective time `<= t`, an as-of version, and an exact evidence locator. An outcome-independent review today can verify that historical content reconstruction. A live edge requires review by its issue date. Unknown relation or publication date stays out of predictive features.

## 2. Prior work and rerun inventory

Preserve all existing results; place new runs in a fresh dated directory. These results are different cohorts/endpoints and must not be pooled:

| Artifact | Existing evidence | Valid use / limitation |
|---|---|---|
| `michigan-dependency-backtest/RESULTS.md`, `cross-project/RESULTS.md`, `runs/` | Selected SEMCOG/WATS plan replay; 116 job-year rows, 73 unresolved; 2023–25 checked-bid review found 13 contracts/30 slots for plan, 13 for same-job phase, 12 for prior checked bid on shared route+county, versus 9 statewide-history reference. Nov 20 rebuild matched all six frozen lock/score objects from nine cached plans/transcripts and cached MDOT archive. | Integrity/regression only. Checked-bid endpoint, selected regional slate, historic extraction defects; not a first-advertisement forecast or evidence that cross-project text helps. |
| `michigan-meeting-backtest/RESULTS.md` and `live-runs/monthly-meetings/` | 72 month-end origins in 2018, 2020, 2022, 2023, 2024, 2025; 5 slots/month/arm, 180-day resolution. Distinct verified ads: plan 8; plan+minutes 6; plan+minutes+graph 6. Graph and minutes matched; no earlier alert on shared hits. Only 2–8 verified training bids/year; 311/313 of 360 neural slots were minutes-only candidates; 305/307 MDOT reports parsed, with two notable archive gaps. | Exact retained protocol is monthly 180-day Ann Arbor road-bid replay. Not broad 2018–25 annual validation, not 365-day 2026/27 forecast, not proof of useful GNN, and no competitor clocks. |
| `docs/relationship-evidence-pilot.md`, `road_forecast/{document-pilot.json,relationship-corpus.json,relationship-review.json}` | Nov 20 pilot: 11 official documents text-readable, 4 scanned on selected pages; 9 labeled cases (3 supported directions, 6 controls); 3 manually verified cross-project links in the export. Historic rules found 0. Keyword retriever found all 3 positive passages but cue words in 4/6 controls. On exposed cases, best Qwen 14B prerequisite-format run got 3/3 directions and 2/3 full type+stage, while proposing 2 unsupported control edges. | Candidate discovery diagnostic only. Author saw labels; same known names, tiny selected set, not independent extraction/generalization or forecast lift. Preserve review JSON and export. |

Prior monthly reproduction recipe (run only as a separately labeled integrity rerun if needed; its references to `collect_minutes.py` are historical and may require resolving against current files):

```powershell
$repo = 'C:\Users\aarya\Desktop\Speedrun\pursuit-prototypes\michigan-project-network'
Set-Location $repo
$working = 'michigan-dependency-backtest/live-runs/monthly-meetings'
$earlier = Resolve-Path '../../research/issue-procurement-goal/phase-29'
$archive = Join-Path $env:TEMP ripple-michigan2015
$plans = Join-Path $env:TEMP ripple-dependency
$links = 'michigan-meeting-backtest/REVIEWED-LINKS.json'
# Historical documented commands; first verify script existence and cache availability.
python michigan-meeting-backtest/collect_minutes.py "$working/minutes" --prior-index "$earlier/historical/TRAINING-MINUTES-FINAL-INDEX.json" --prior-index "$earlier/historical/heldout/minutes/INDEX.json"
python michigan-meeting-backtest/prepare.py $working 'michigan-dependency-backtest/live-runs/six-year-archive' $plans $earlier
python michigan-meeting-backtest/prepare_outcomes.py $working $archive
python michigan-meeting-backtest/replay.py $working review
python michigan-meeting-backtest/replay.py $working freeze --links $links
python michigan-meeting-backtest/replay.py $working score --links $links
```

Relationship pilot commands (LLM inference is opt-in and can incur provider cost; do not run it as part of a deterministic rebuild without explicit task authorization):

```powershell
Set-Location 'C:\Users\aarya\Desktop\Speedrun\pursuit-prototypes\michigan-project-network'
python -B -m road_forecast.relationships scan
python -B -m road_forecast.relationships evaluate
python -B -m road_forecast.relationships export --out michigan-dependency-backtest/live-runs/relationship-evidence/relationship-export.json
python -B -m unittest discover -s michigan-dependency-backtest -p 'test*.py'
python -B verify_replay.py
```

Before using either inventory as a gate, verify current script paths, input availability, and exact hashes; missing dependencies become a documented rerun blocker, not permission to recreate or revise frozen data in place.

## 3. Staged execution plan

### Stage A — Freeze question, scope, and source cutoffs

Create a new run root `michigan-dependency-backtest/live-runs/2026-11-21-rebuild/` with `protocol/`, `sources/`, `extract/`, `registry/`, `graph/`, `features/`, `models/`, `predictions/`, `outcomes/`, `reports/`, and `logs/`. Snapshot this blueprint, source registry, code commit/tree hash, environment lock, schema versions, and all input/output manifests. Maintain separate manifests for (a) annual historical forecasts, (b) the already-existing monthly 180-day experiment, (c) retrospective 2026 evaluation, (d) live as-of-Nov-21 2026 forecast and (e) 2027 forecast. Never overwrite old run roots.

Primary target for prospective forecast: first official MDOT construction advertisement after cutoff and within the declared horizon, joined by exact JobNet/job ID or independently reviewed bid bundle. Show scheduled/capital-plan ranking as the baseline; learned output remains a ranking unless calibrated on an untouched temporal set. Record issue publication receipt, unique-job review budget, source completeness, unresolved/censored outcomes, withdrawals and late corrections. Same-day/date-only ambiguity is excluded or quarantined consistently. For 2026, report retrospective Jan 1–Nov 20 cutoff forecasts only where point-in-time source snapshots exist; separately score an as-of Nov 21 forecast only over its future window. 2027 forecast is an actual Nov 21 2026 issue with 2027 target window, not a retrospective label or claim of 2027 truth.

### Stage B — Rebuild point-in-time data and labeled outcomes

Construct one cutoff snapshot per calendar year 2018–2025 (Dec 31 or a predeclared annual planning cutoff; do not mix cutoffs after seeing results) and a strictly chronological rolling-cutoff panel inside each year if available. Include every year 2018, 2019, …, 2025 in the report, even when a source family is absent: mark `not_observable` with coverage reason, never silently omit a year. Historical documents and project identities must be frozen to information genuinely published by each cutoff. Current plan documents cannot stand in for historical vintages.

Build outcome labels from official MDOT issue dates plus checked/award records only as separate secondary outcomes. Reconcile native IDs and reviewed bundles. Each candidate/outcome pair is `positive`, `verified_negative` only after full horizon plus complete notice coverage, `unknown`, `pending`, `ambiguous_join`, or `censored`. A missing ad is not a negative unless the interval/source completeness review supports absence. For overlapping cutoffs, primary utility credits each contract once to the earliest eligible published shortlist; also report per-origin ranking diagnostics with clustered uncertainty. Freeze the 2026 outcome cutoff at 2026-11-20 for retrospective analysis; do not reveal any 2026 post-origin data to historical feature builders. For an as-of 2026-11-21 issue, only the subsequently accrued window is prospective, currently unresolved.

### Stage C — Extract, adjudicate, and freeze graph

Run deterministic PDF/HTML/OCR extraction first and Luna candidates second, writing only into this experiment's directories. Build the project registry and identity decisions before graph formation. Have an independent reviewer adjudicate a stratified sample and all proposed positive edges using original bytes. Create development, validation, and locked test partitions by project family **and** document edition/time: same project, alias, source revision, or duplicate passage cannot cross partitions. Freeze test case IDs/labels and hashes before tuning; model authors see only training/development inputs. Report counts, precision/recall with denominators, direction/type/stage accuracy, abstention, invalid JSON, identity errors, and extraction misses. If independent positive edges are too few, graph extraction is feasibility-only; use only reviewed edges and state recall is unmeasurable.

Build as-of graph snapshots per origin. Feature generator asserts every node/edge evidence timestamp and registry adjudication timestamp is at or before the cutoff. Exclude eventual outcome/event nodes, post-cutoff revisions, future funding/award/completion, evaluator labels, and forward-filled information. Store a machine-readable feature lineage for every candidate-score pair. Add leak probes that inject a future edge/notice and prove scores cannot change for earlier origins.

### Stage D — Compare simple baseline, true GNN, and null controls

Start with a deterministic plan-only baseline using eligible programmed fiscal-year proximity and exact ID tie-break, then a matched flat learned model using the same pre-cutoff node/candidate features as the graph arm. Use identical candidate eligibility, feature columns, training examples, objective, loss, hyperparameter budget, cutoffs, seeds, review slots, and outcome join. Graph arm may add only predeclared typed message passing over independently adjudicated, cutoff-eligible edges. Define architecture and parameter budget before held-out evaluation; no post-hoc graph tuning on test years. If candidate sample is too small, sparse, or edges fail independent review, do not force a GNN: retain matched flat model and transparent baseline as the valid comparison and mark GNN infeasible.

Required null/sensitivity arms: (1) shuffle edge endpoints within type and cutoff-preserving degree bins, preserving node/edge counts; (2) shuffle relation labels within time/type strata; (3) remove cross-project edges; (4) label permutation within temporal blocks; (5) feature-only matched flat model. Run multiple predeclared seeds and report the full distribution. A real graph benefit requires held-out improvement over both the matched flat arm and null distributions, stable direction across years/families, no leakage, and practically useful top-k/lead metrics. Otherwise report no demonstrated incremental graph value. GNN is an experimental challenger, not a product requirement.

### Stage E — Annual rolling evaluation, 2026 split, 2027 issue

For each forecast origin, fit only on labels whose declared outcome horizon fully closed before that origin. Tune only on earlier training/validation years. Run expanding-window annual evaluation for each 2018–2025 origin; for the earliest years with no prior eligible labels, issue baseline-only output and note model warm-up. No random row split. Group uncertainty by project family and year; report every year, pooled results, and per-family results. Primary metric: unique verified contracts found in a fixed review budget and eligible first-ad lead time; also precision@k, recall of fully resolved cohort, rank utility, false-alert/review burden, distinct-project coverage, and unknown fraction. Compare baseline, matched flat, true GNN, shuffled controls on identical resolved cases and slate; show candidate coverage separately so model-generated candidates cannot inflate denominator.

Split 2026 into two visibly separate evaluations:

- **Retrospective (completed origins):** origins no later than 2026-01-01 through the predeclared last complete monthly cutoff whose 180/365-day outcomes are mature by 2026-11-20. A 365-day 2026 issue generally cannot yet have a fully resolved horizon at the as-of date; mark pending, do not score as failure. Use only point-in-time source versions available at each origin. State explicitly which origins have complete resolution and which remain censored.
- **Current/live (as-of 2026-11-21):** freeze sources actually available by that date, issue the ranking, log a publication receipt and predictions, then wait for prospective outcomes. No performance claim can be attached now. Never use this current issue as historical training data.

Generate an as-of 2026-11-21 ranking for advertisements in calendar 2027 (date convention explicit, and any 365-day window reported alongside it). Output ranked candidates, evidence and source age, data coverage, unknowns, and reasons. Store prediction hashes before any 2027 outcomes become visible. Later evaluation is a new append-only outcome adjudication, not a rebuild of the forecast.

### Stage F — Reporting and decision gate

Publish `reports/summary.md`, machine-readable metrics, per-year scorecards, exact candidate slates, label coverage, graph edge review ledger, source-gap table, null-seed results, and hashes. Separate (1) extraction capability, (2) graph relationship quality, (3) retrospective ranking, (4) live current issue and (5) prospective performance. Report negative or inconclusive results without promoting anecdotal edges as lift. A forecast can ship as a source-backed baseline ranking if it is reproducible and coverage-qualified; no probabilities without calibration. Any UI/demo integration is outside this execution plan until the evidence and interface are reviewed.

## Commands, handoffs, and gates

The commands below are proposed handoffs, not existing implemented CLIs. `<...>` values are explicit placeholders to be bound in a separate implementation ticket. Each command must write to the fresh run root and record its exact arguments/hash; no network refresh, paid model call, or overwrite is implied here.

```powershell
$repo = 'C:\Users\aarya\Desktop\Speedrun\pursuit-prototypes\michigan-project-network'
Set-Location $repo
$run = 'michigan-dependency-backtest/live-runs/2026-11-21-rebuild'

# Proposed interface: freeze source inventory, code/schema and cutoff policy.
python -B -m rebuild.sources freeze --manifest <source-manifest.json> --out "$run/sources"
python -B -m rebuild.extract run --sources "$run/sources/manifest.json" --out "$run/extract"
# Luna adapter/protocol to be supplied; never interpret model JSON as approved fact.
python -B -m rebuild.luna extract --input "$run/extract/passages.jsonl" --schema <schema.json> --out "$run/extract/luna-candidates.jsonl"
python -B -m rebuild.adjudicate validate --candidates "$run/extract/luna-candidates.jsonl" --decisions <review-decisions.jsonl> --out "$run/registry"
python -B -m rebuild.graph build --registry "$run/registry" --as-of <YYYY-MM-DD> --out "$run/graph"
python -B -m rebuild.evaluate rolling --years 2018:2025 --cutoff-policy <policy.json> --graph "$run/graph" --out "$run/models"
python -B -m rebuild.evaluate retrospective-2026 --as-of 2026-11-20 --out "$run/reports/2026-retro"
python -B -m rebuild.forecast issue --as-of 2026-11-21 --target-year 2027 --out "$run/predictions/2027-asof-2026-11-21"
python -B -m rebuild.report --run "$run" --out "$run/reports"
```

**Exit criteria:** (1) every reported year 2018–2025 present with cutoff and data-coverage state; (2) all scoreable rows have point-in-time source lineage; (3) unresolved labels remain unknown/censored; (4) future-feature injection tests do not alter past scores; (5) flat/GNN/null arms share candidates, labels, budget, and evaluation code; (6) held-out families/editions remain untouched through model choice; (7) current 2026 and 2027 forecasts are frozen and clearly labeled prospective, with no premature score; (8) report regenerates from immutable manifests and never mutates frozen historic artifacts.

**Feasible fallbacks:** if historical vintages are absent, mark those year/source cells unobservable and run only the monthly replay on its original labeled years; do not fabricate annual snapshots. If ad archive completeness or joins fail, report bounds/unknowns and restrict scoring. If Luna is unavailable, use deterministic passage retrieval and manual adjudication; if no independent relationship set exists, do not score automated extraction recall. If few temporal training labels or reviewed graph edges exist, baseline/flat ranking is primary and GNN is reported as underpowered/infeasible. If 2026 horizons are immature, leave them pending; the 2027 issue is still a useful frozen prospective artifact, not proof of forecast skill.
