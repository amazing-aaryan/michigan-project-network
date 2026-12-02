# Michigan Project Network

Can a contractor use work a city has already started to see what might go to bid next and decide when to follow up? Michigan Project Network is a prototype that links Michigan public records to expected bid windows and documented dependencies. A seller can browse by county or industry, then open the source behind a forecast.

[Open the live demo](https://michigan-project-network-production.up.railway.app/) · [Read the demo walkthrough](docs/demo-walkthrough.md) · [See the experiments](#experiments)

## Run the demo locally

Install Node.js 24, then run from the repository root. The demo uses a frozen copy of the published forecast inputs and needs no API key.

```sh
npm --prefix michigan-dependency-backtest/network run demo
```

Open the [county map](http://127.0.0.1:4174/), choose **Muskegon**, and select **Third Street Wharf waterfront park rebid**. Click the design prerequisite to see the record that connects it to the expected construction bid. **How this was predicted** shows the sources, schedule, and ranking. The graph panel shows the published rank, the paper method inputs, and backtest results. [Open the same project in the live demo](https://michigan-project-network-production.up.railway.app/?county=26121&project=muskegon-third-street-wharf-rebid)

The live forecast publishes conditional bid windows. A rank score orders a review queue. Documented prerequisites are shown where those records exist. The interactive paper example uses fictional outcomes.

## Experiments

- [First-listing replay across 634 packages](research/michigan-plan-first-forecast-2026-11-30/README.md). The relationship walk changed none of the selections at equal review capacity.
- [Neural comparison across 180, 365, and 730 days](research/michigan-gnn-horizons-2026-11-30/RESULTS.md). At 730 days the models with and without graph messages each found twelve distinct ads using independently dated evidence and five review slots per week.
- A next experiment would generate candidate follow-on work before it has its own listing, then test the predicted buyer, scope, bid date, and lead time against later notices.

## Current forecasts

Open the [forecast preview](https://michigan-project-network-production.up.railway.app/forecast/) for the source refresh status and the latest verified weekly shortlist when one is available. The [forecast runbook](docs/live-forecast.md) covers ingestion, source review, evidence and deployment.

[Statewide public project source audit](docs/statewide-public-projects.md) covers planning and procurement routes across industries and the evidence required before a project enters the shortlist. [View source coverage](https://michigan-project-network-production.up.railway.app/public-projects/).

## What the replay found

| Review method | Distinct checked bids in 30 review slots |
| --- | ---: |
| Statewide history reference | 9 |
| Capital plan | 13 |
| Capital plan and same-job phases | 13 |
| Capital plan and prior checked bid on the same route in the same county | 12 |

The same-job phase rule moved the I-94 example from rank 6 to 1 in 2025. At the preset annual review limits, it produced zero additional bids and zero additional calendar lead. The shared-route rule lost one checked bid. The 116 job-year rows come from selected SEMCOG and WATS records. The replay evaluates extracted plan fields, recorded phases, and route matches. The reviewed graph uses the separate [document evidence pilot](docs/relationship-evidence-pilot.md). Unresolved outcomes stay unknown, and checked bids and planned phase costs represent different amounts. See the [text-first plan](plans/text-first-michigan-project-network.md).

## Check the work

Run these from the repo root with Python, Node.js 24, and Git. Install the Python test dependencies with `python -m pip install beautifulsoup4 PyMuPDF tzdata`. The commands use committed snapshots and adjudications. See the architecture for the original PDF replay and its external inputs.

```sh
python -B -m unittest discover -s michigan-dependency-backtest -p 'test*.py'
python -B verify_replay.py
node michigan-dependency-backtest/network/build.mjs
git diff --exit-code -- michigan-dependency-backtest/network/snapshots.js
```

- [Backend architecture and repro boundaries](docs/architecture.md)
- [Forecast protocol, sources and annual results](michigan-dependency-backtest/RESULTS.md)
- [Cross-project rule, sensitivity analysis and result files](michigan-dependency-backtest/cross-project/RESULTS.md)
