# Michigan Project Network

Michigan Project Network helps a contractor decide which public projects to watch before bids open. A seller can browse Michigan by county or industry, open an expected bid window, and see the public records behind it. Where a record documents a prerequisite, the app shows the work that has to happen before the next bid.

I built this for the Pursuit take-home to test whether work already underway can give a seller a reason to act earlier. The prototype supports the research workflow. The historical replays test whether project relationships improve a fixed-size shortlist.

[Live demo](https://michigan-project-network-production.up.railway.app/) · [Five-minute walkthrough](docs/demo-walkthrough.md) · [Run locally](#run-locally) · [Experiments and results](#experiments-and-results)

## What a seller does with it

Imagine a business development rep for a parks contractor in West Michigan. They have a few minutes to decide what their crew could bid on, what belongs on their watchlist, and what is ready to send to estimating. The demo follows that decision.

1. **Start in a territory.** Open County Explorer and choose **Muskegon**. Check **Current projects** for advertised work and **Predicted projects** for opportunities with a forecast window.
2. **Find out what comes first.** Open **Third Street Wharf waterfront park rebid**, then select the design node under **Project dependencies**. The arrow points from design and bid documents to the construction rebid. The city’s project update explains why. A rep can share the source and make a note to follow up when the revised bid package is ready.
3. **Inspect the forecast.** Open **How this was predicted** to see the source records, the matched project, the notice checks, and the expected advertisement window. **Show the score calculation** explains the review rank for model-scored projects.
4. **Widen the scan.** Open **Live forecast** and filter by industry. **All upcoming projects** shows the published windows. **All model ranks and scores** shows the scored review queue.

[Open the Wharf project](https://michigan-project-network-production.up.railway.app/?county=26121&project=muskegon-third-street-wharf-rebid) · [Open the forecast list](https://michigan-project-network-production.up.railway.app/forecast/) · [Read the city’s project update](https://engage.zencity.io/muskegon-mi/en-US/projects/new-park/updates/medc-grant-extended-for-waterfront-park)

## Run locally

Install Node.js 24, then run these commands. The demo reads the committed reviewer snapshot and needs no API key.

```sh
git clone https://github.com/amazing-aaryan/michigan-project-network.git
cd michigan-project-network
npm --prefix michigan-dependency-backtest/network run demo
```

Open the [local county map](http://127.0.0.1:4174/) and follow the same walkthrough. The [reviewer snapshot](michigan-dependency-backtest/network/reviewer-snapshot/) freezes the data used for the take-home. The hosted forecast has its own refresh schedule and source status. [Forecast operations and refresh instructions](docs/live-forecast.md)

## How it works

### Match public records to a project

The inputs include MDOT letting and construction program records, state and utility procurement schedules, and local government documents. A project record keeps the buyer, location, scope, and source identifiers where available. For MDOT, a JobNet ID identifies a job, and a match on route, location, and work type ties a projected letting to its construction scope. For a municipal project, design and construction can share a name while referring to separate pieces of work. The linked record explains that relationship.

I used AI during the build to identify possible links between earlier work and a downstream bid. I asked it to identify what depends on what and find a passage that supports the connection. The app displays the stored relationship and its source. The deployed Wharf refresh uses code to look for the supporting wording and check the bid portal for a replacement notice. [Statewide source coverage](docs/statewide-public-projects.md) · [Forecast refresh code](road_forecast/reviewed_predictions.py)

### Estimate timing and prioritize review

The forecast window follows the evidence available for each buyer. The Wharf uses the month named by the city. When MDOT supplies a projected letting, the road forecast estimates the advertisement window using the historical interval between advertisement and letting. Schedule-based rows can have an expected window without a model score.

The 180-day ranker uses a logistic model with dated inputs such as time to the expected bid, age of the record, programmed fiscal year, and project text. A documented prerequisite for the exact scope adds one fitted term before the final score is calculated. The score is uncalibrated and serves to order the review queue. The published date window and the rank answer different questions for the rep. [Plans-and-text scoring](road_forecast/plan_text_model.py) · [Prerequisite adjustment](road_forecast/dependency_rank.py)

### Inspect the graph and the evidence

In the forecast’s graph panel, **Current ranking** shows the published score and any prerequisite used in it. **Paper method** shows the selected project’s buyer, source records, documented relationships where available, and projects with overlapping scope text. Shared wording is a comparison signal. A prerequisite needs evidence for the direction of the link.

The paper tab also contains a **fictional worked example** of the random walk. Its scores describe the example’s walk mass. A real-project outcome score would require dated buyer relationships and verified historical outcomes for comparable projects. **Backtest results** shows the historical Michigan experiments. [IBM Research paper](https://www.ee.columbia.edu/~jwang/papers/SDM12_hgraph.pdf) · [Graph panel implementation](michigan-dependency-backtest/network/prediction-network.mjs)

## Experiments and results

The experiments ask whether relationship information helps find more **distinct bid notices** within a fixed review budget. Where one notice covers multiple project IDs, the scoring counts it once. Unresolved outcomes stay unknown.

### First-listing replay

This study started with 634 packages at their first retained listing, including 74 Great Lakes Water Authority packages and 560 MDOT packages. It evaluated documented, scope-matched ads within 180 days. The relationship walk used shared facilities for the utility and shared routes within a county for MDOT.

| Review method | GLWA, 27 reviews | MDOT, 30 reviews |
| --- | ---: | ---: |
| Published timing | 8 | 8 |
| Timing and title similarity | 8 | 9 |
| Timing, title similarity, and relationship walk | 8 | 9 |

The walk changed none of the projects selected for review. [First-listing report, protocol, and replay files](research/michigan-plan-first-forecast-2026-11-30/README.md)

### Graph neural network across three horizons

The neural comparison gave each model five slots on the same 78 historical weeks. The neural models received the same inputs, and the GNN could also pass messages along supported links. These counts use the independently dated evidence.

| Horizon | Plans and text | Neural model with messages off | GNN |
| --- | ---: | ---: | ---: |
| 180 days | 8 | 5 | 5 |
| 365 days | 6 | 7 | 5 |
| 730 days | 8 | 12 | 12 |

At 730 days, the GNN surfaced two ads the matched model missed and missed two that the matched model found. Only two projects in the independently dated test had active links the GNN could use. The report includes the dated notices, the wider reconstructed-evidence sensitivity check, and the saved queues. [Three-horizon report and reproduction steps](research/michigan-gnn-horizons-2026-11-30/RESULTS.md)

### Earlier road replay

The original 2023–2025 road replay gave each rule a total of 30 review slots. The statewide history reference found 9 checked bids, the capital plan found 13, the plan with same-job phases found 13, and the plan with prior bids on the same route and county found 12. The phase rule moved the I-94 example up the queue without improving total coverage in that test. [Original replay protocol and results](michigan-dependency-backtest/RESULTS.md) · [Explore the historical I-94 job](https://michigan-project-network-production.up.railway.app/history/?year=2025&node=job%3A208609)

## What I would test next

The replays ranked candidates that were already in the historical inputs. I’d use more time to test whether the graph can propose follow-on work before that work has a listing of its own.

1. **Collect dated project sequences.** Link approvals, funding, design, and procurement with the public record for each step. Use historical sequences to learn when a type of upstream work has led to a downstream contract.
2. **Issue candidate forecasts in advance.** Use those patterns and current project links to propose a buyer, likely scope, and bid window. Save the source records and the date the candidate was issued.
3. **Check what actually happened.** Compare frozen predictions against later notices. Count exact buyer and scope matches, measure the gap between the forecast and actual advertisement dates, and record how much lead time the rep received. Retain unresolved cases where notice coverage is incomplete.
4. **Compare at the same review budget.** Use a plans-only shortlist as the baseline. A worthwhile result would give sellers earlier opportunities with enough evidence to act on.

## Check the work

Install the Python test dependencies with `python -m pip install beautifulsoup4 PyMuPDF tzdata`. Run these commands from the repository root with Python, Node.js 24, and Git.

```sh
python -B -m unittest discover -s michigan-dependency-backtest -p 'test*.py'
python -B verify_replay.py
node --test michigan-dependency-backtest/network/graph-data.test.mjs michigan-dependency-backtest/network/bid-random-walk.test.mjs
node michigan-dependency-backtest/network/build.mjs
git diff --exit-code -- michigan-dependency-backtest/network/snapshots.js
```

The commands use committed inputs to verify the original replay, test the forecast and graph code, and regenerate the historical viewer snapshot. Each experiment report links its saved inputs, results, and reproduction steps. [Architecture and reproducibility boundaries](docs/architecture.md)

## Repository guide

| Path | What to find there |
| --- | --- |
| [michigan-dependency-backtest/network](michigan-dependency-backtest/network/) | County map, forecast list, graph views, local server, and reviewer snapshot |
| [road_forecast](road_forecast/) | Source collection, notice checks, timing, ranking, and publication |
| [michigan-rebuild](michigan-rebuild/) | Historical source reconciliation and graph model code |
| [research](research/) | Take-home experiment protocols, runners, and results |
| [docs](docs/) | Walkthrough, source coverage, architecture, and live forecast runbook |
