# Michigan Project Network

Road projects appear in public plans long before contractors see a bid notice. This tool lets a researcher find a planned job, see what the agency had published about its scope and phases, and open the exact PDF page. It also tests whether those relationships would have helped a reviewer find more bids than the plan alone.

[Open the Railway demo](https://michigan-project-network-production.up.railway.app/) · [Jump to the I-94 example](https://michigan-project-network-production.up.railway.app/?year=2025&node=job%3A208609)

## Try it

Start the Node.js 24 preview from a local clone.

```sh
npm --prefix michigan-dependency-backtest/network start
```

Open [the reviewed graph](http://127.0.0.1:4174/) and select an arrow to see the exact passage. The [historical I-94 example](http://127.0.0.1:4174/history/?year=2025&node=job%3A208609) shows same-job phases and shared routes. The [graph and forecast check](docs/graph-and-live-forecast-check.md) documents the browser tests, lead-time findings and live source status.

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

Run these from the repo root with Python 3.10+, Node.js 24 and Git. The commands use committed snapshots and adjudications. See the architecture for the original PDF replay and its external inputs.

```sh
python -B -m unittest discover -s michigan-dependency-backtest -p 'test*.py'
python -B verify_replay.py
node michigan-dependency-backtest/network/build.mjs
git diff --exit-code -- michigan-dependency-backtest/network/snapshots.js
```

- [Backend architecture and repro boundaries](docs/architecture.md)
- [Forecast protocol, sources and annual results](michigan-dependency-backtest/RESULTS.md)
- [Cross-project rule, sensitivity analysis and result files](michigan-dependency-backtest/cross-project/RESULTS.md)
