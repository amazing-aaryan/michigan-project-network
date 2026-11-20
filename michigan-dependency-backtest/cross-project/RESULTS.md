# Can a different project predict the next road bid?

**The cross-project signal lost one checked bid at the original review budget.** Across the frozen 2023–2025 forecasts, the plan found **13 contracts in 30 slots**. Giving a project an extra point when a different project on the same route and in the same recorded county had a positive checked bid in the prior year found **12**.

| Year | Review slots | Plan | Prior bid on same route and county | Plan + own phases + prior bid on same route and county |
|---|---:|---:|---:|---:|
| 2023 | 9 | 5 | 4 | 5 |
| 2024 | 9 | 3 | 3 | 3 |
| 2025 | 12 | 5 | 5 | 5 |
| **Total** | **30** | **13** | **12** | **13** |

The test reuses the original three slates, cutoffs, job ID tie-breaks, and checked MDOT outcomes. The original outcome years were already exposed in previous experiments. The new rules and predictions were committed at `c561451` before computing this comparison. The primary signal could affect **11 of 116 project-year forecasts**, because only **25** had a named route in the frozen graph and only 11 had a qualifying prior checked bid on that route in the same recorded county. A route reference can describe an intersection or adjacency. The method has no proof of common road segment or a physical dependency.

## What changed

**2023.** The qualifying history was an August 2022 M-10 pavement project in Wayne County. It gave one point to a different M-10 project, the Spruce Street pedestrian bridge removal, moving job `217636` into the review queue. The held-out archive did not verify a new checked bid for that job. It displaced job `210417`, part of the checked South State Street and Hill Street package in Ann Arbor. The most recent verified M-10 project provides context for the removal forecast. Its work scope does not establish a link between the two purchases. [M-10 checked bid, p. 47](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2022-08-05/resultac.pdf#page=47) · [Spruce Street plan, p. 5](https://www.semcog.org/wp-content/uploads/2025/08/Fall22_AmendmentPackage.pdf#page=5) · [Ann Arbor checked bid, p. 28](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2023-05-05/resultac.pdf#page=28)

The route rule brought one of the earliest observed 2023 bids from fifth to first in the queue. It left the earliest observed bid at rank 11 in 2024 and rank 22 in 2025, outside both review budgets. Across all possible annual budgets, it gained a checked bid at one budget and lost at 18. These budgets overlap and do not represent independent trials. Each annual forecast had one shared alert date, so a better position in a list supplies no calendar lead gain.

## Other connection rules

| Rule | Total checked bids in 30 slots |
|---|---:|
| Plan alone | **13** |
| Prior checked project on the same route and in the same recorded county | 12 |
| Prior checked project on the same route anywhere | 10 as frozen, 11 after correcting route variants |
| Prior checked project in the same county, among candidates with a named route | 10 |
| Earlier programmed project on the same route and in the same county | 13, identical queues |
| Own-job phases alone | 13 |
| Own-job phases plus prior checked project on the same route and in the same county | 13 |

The two route-variant errors came from the viewer's normalization of I-94 Business Loop and the I-75 Connector as mainline routes in 2023. Reapplying the archive's variant definitions to the original plan text changed the relaxed-route queue and added one confirmed contract there. The primary route rule and its 12-versus-13 result were unaffected. The audit preserves the original exposure and reports the correction separately.

The earlier-programmed rule found one path, `208609 — I-94 — 217121`, from a project programmed for FY2025 to one programmed for FY2026. Within the frozen candidate slate, this rule can only boost next-year work. The plan's four-point year preference and the volume of current-year jobs kept the boost outside the annual review queue. A post-hoc check using all admissible construction entries in the original plan captures as potential predecessors found no additional eligible paths. The matching method and source coverage leave distinct documented project prerequisites effectively untested.

The test ranks already disclosed jobs. It supports continuing to use the plan as the road forecast baseline and to use cross-project paths for evidence review. Coverage is limited to the named plans and archived checked bids, and the results do not establish behavior for new jobs that were absent from the plan.

[Forecast rules](PROTOCOL.md) · [New forecast lock](LOCK.json) · [Scores and gained/lost IDs](SCORES.json) · [Route and coverage audit](ROUTE-AUDIT.json)

## Reproduce

Use the captured MDOT archive and original dated plan PDFs. Pass new output paths to compare against the tracked artifacts. Both the main lock and main scores reproduced byte-for-byte.

```powershell
$mdot = Join-Path $env:TEMP ripple-michigan2015
$plans = Join-Path $env:TEMP ripple-dependency
python -B michigan-dependency-backtest/cross-project/replay.py freeze $mdot --output rebuilt-lock.json
python -B michigan-dependency-backtest/cross-project/replay.py score $mdot --output rebuilt-scores.json
python -B michigan-dependency-backtest/cross-project/route_variant_audit.py $mdot $plans --output rebuilt-route-audit.json
```
