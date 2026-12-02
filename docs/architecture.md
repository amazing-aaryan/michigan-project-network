# Michigan Project Network architecture and decision history

## Which path to use

| Path | Inputs and output | Reason for the boundary |
| --- | --- | --- |
| [Frozen road replay](../michigan-dependency-backtest/RESULTS.md) | Dated plan rows, fixed annual slates and reviewed checked-bid records | Hold capacity and candidate intake fixed to isolate the effect of ranking rules. |
| [Reviewed project graph](relationship-evidence-pilot.md) | Plan rows for historic views and separately read, human-confirmed passages for explicit dependencies | Shared roads and counties help navigation. Projects in the same corridor can have unrelated procurement, so a directional prerequisite needs support for the exact scopes. |
| [Weekly forecast](live-forecast.md) | Current source scans, eligible packages, ranked predictions, published windows and status history | Date-stamp the prediction before outcomes, withhold existing or ambiguous advertisements and retain original windows for prospective grading. The forecast ranks and the checked-bid counts use separate endpoints. |

## Decisions and experiments

| Decision | Why it was made and what the tests showed |
| --- | --- |
| Keep native IDs and source page coordinates | SEMCOG and WATS have different layouts, and adjacent table rows can bleed together. Source locators allow corrections to be checked against the original page without silently editing the lock. [Replay protocol](../michigan-dependency-backtest/PROTOCOL.md) |
| Count a checked contract once | Multiple plan job IDs may belong to the same bid. A per-job count would overcredit bundled projects. Each fixed-capacity arm counts distinct checked contracts. [Replay results](../michigan-dependency-backtest/RESULTS.md) |
| Retain a simple plan baseline and compare phase and route signals | Same-job phases were plausible scheduling signals. Prior checked bids on the same route and county were a separate hypothesis. The annual queues found 13 checked bids both with and without the phase adjustment. The shared-route challenger found 12, and route variants exposed matching errors. [Cross-project results](../michigan-dependency-backtest/cross-project/RESULTS.md) · [Six-year comparison](six-year-michigan-road-backtest.md) |
| Keep meeting, reader and model experiments reviewable | Dated minutes and press might reveal exact scopes before plans. The monthly replay found eight plan hits versus six each for minutes and graph. Small text-reading pilots found useful passages and also unsupported edges. Evidence proposals need passage and scope review before admission. [Meeting study](../michigan-meeting-backtest/RESULTS.md) · [Relationship pilot](relationship-evidence-pilot.md) · [Document reader](document-reader.md) · [Gemini shadow comparison](gemini-refresh.md) |
| Serve public snapshots and keep source/replay state separate | A lightweight viewer can show frozen ranks and original sources without exposing private capture stores or requiring model credentials. The live runbook documents matched source scans, issue digests, publication checks and recovery. [Viewer](../michigan-dependency-backtest/network/README.md) · [Live operations](live-forecast.md) |

## Frozen road replay

```mermaid
flowchart LR
    PDF["Dated SEMCOG and WATS plan PDFs"] --> Page["Layout text with page breaks"]
    Page --> Row["Job ID, phase, year, cost, source page"]
    Row --> Freeze["Annual forecast lock<br/>Source hashes and ranked project slate"]
    Freeze --> Export["Static graph snapshot"]
    Export --> Viewer["Browser network and evidence links"]
    Freeze --> Score["Fixed-budget historical scorer"]
    MDOT["MDOT notices and checked bid reports"] --> Score
    Score --> Result["Distinct contracts found per review queue"]
```

## Ingest and identify the job

[phases.py](../michigan-dependency-backtest/phases.py) parses text produced by Poppler's `pdftotext -layout`. SEMCOG and WATS use different table layouts. The parser keeps page and line references, the native job ID, phase, programmed year, scope, and a phase estimate when legible. [sources.json](../michigan-dependency-backtest/sources.json) identifies the nine planning records, their publisher URLs, and the dates used in the study. Some packets were rehosted later. The cutoff uses the dated meeting record or report, and the lock records the version read.

[dependency_replay.py](../michigan-dependency-backtest/dependency_replay.py) finds the latest admissible row for each job and phase, withholds conflicting same-vintage records, and retains construction rows whose programmed fiscal-year number matches the calendar-year bid target or the next year. It excludes jobs with an already documented ad in the historical inputs at freeze time. Each annual [lock](../michigan-dependency-backtest/runs/) stores forecasts, cutoffs, source receipts, review capacity, and method digests. The study preserves those locks even when later review finds extraction errors.

## Build the network and rank the queue

In [build.mjs](../michigan-dependency-backtest/network/build.mjs), the job is a project node. A phase node belongs to a particular job and phase code. Routes, counties and work types are shared nodes which let reviewers follow paths across jobs. Each edge retains a publisher URL, page number and dated record. A directed arrow runs from a linked same-job phase to construction. The programmed years show which phase was scheduled first, or whether both share a year. Completion and blocking status require separate evidence.

[The annual rule](../michigan-dependency-backtest/PROTOCOL.md) assigns plan score `-4 × (programmed fiscal year − target year)`. The phase rule subtracts 1 for a linked non-active predecessor programmed for the construction year or later, or adds 1 if a linked predecessor is active or programmed earlier when the subtraction rule does not apply. Scores break ties by ascending job ID. The viewer shows both ranks and the adjustment. Its route, county, and work-type edges are for evidence navigation. A [separate retrospective challenger](../michigan-dependency-backtest/cross-project/PROTOCOL.md) tests a boost from a different job's prior checked bid on the same route in the same recorded county.

## Join the bid records and check results

[acquire.py](../michigan-dependency-backtest/acquire.py) acquires the target MDOT reports after verifying the annual lock. [archive.py](../michigan-rolling-backtest/archive.py) reconciles ad and checked records and records their source locations and dates. The scorer counts a distinct checked contract once per queue, even when it contains multiple job IDs. A linked contract needs a positive checked bid and an admissible ad date. Every arm sees the same slate and 9, 9, and 12 review slots. Each year has one shared forecast cutoff, so moving up a queue does not create calendar lead.

[verify_replay.py](../verify_replay.py) verifies the committed method and lock digests, rebuilds the annual queues and contract counts from the recorded job adjudications, and reruns the assessment step of the original cross-project scorer. It checks the queues and contract IDs against the archived scorecards. This offline command tests ranking and outcome accounting with the supplied labels. A source-to-score rebuild requires an external planning PDF cache and MDOT letting index, reports and layout transcripts. The existing [source replay commands](../michigan-dependency-backtest/cross-project/RESULTS.md#reproduce) expect those caches. The archive receipts in the annual scores identify the exact versions. The offline verifier makes no network requests.

The annual results refer to freeze commit IDs from the original research repo. This export preserves each lock, score and hashed method file. It can verify their consistency. The chronology was recorded in the original research history, which is outside this export.

## Serve the result

[preview.mjs](../michigan-dependency-backtest/network/preview.mjs) serves four static files and a health endpoint. [view.js](../michigan-dependency-backtest/network/view.js) lays out the network in the browser and renders the selected node and source links. The viewer reads forecast snapshots only. Bid adjudications enter the replay, outside the browser input.

## What was hard

- PDF columns can bleed between neighboring rows. A reviewer can inspect the original page before acting on an extracted field. For example, the frozen extraction for job 127665 contains a sidewalk description from a nearby row. [SEMCOG plan, PDF page 8](https://www.semcog.org/wp-content/uploads/2025/08/2326TIPAmendment24-2_FilesCombined.pdf#page=8)
- A business loop, an intersecting route and a mainline can share similar text. Shared route evidence needs segment-level confirmation before it can establish a physical connection. [Route-variant audit](../michigan-dependency-backtest/cross-project/RESULTS.md#other-connection-rules)
- One letting can bundle several jobs. Joining exact job IDs and counting distinct contracts prevents one bundle from receiving several credits.
