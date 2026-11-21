# Michigan dependency replay results

**The GNN surfaced one additional reviewed bid and moved one reviewed bid 31 days earlier than the same model with graph messages disabled.** It retrieved 23 distinct verified solicitations across 420 review slots, compared with 22 for the no-graph model and 15 for plan-only. Median paired lead gain was zero days against both comparators.

| Month-end forecast year | Plan-only | Same inputs, no edges | GNN |
| --- | ---: | ---: | ---: |
| 2018 | — | — | — |
| 2019 | 2 | 0 | 0 |
| 2020 | 3 | 6 | 6 |
| 2021 | 4 | 5 | 5 |
| 2022 | 2 | 3 | 3 |
| 2023 | 1 | 2 | 3 |
| 2024 | 2 | 5 | 5 |
| 2025 | 1 | 5 | 5 |
| **Distinct across all scored origins** | **15** | **22** | **23** |

Year rows count distinct ads by forecast year, so overlapping windows can repeat an ad across years. The 2018 month ends supplied training examples. They had insufficient earlier labeled history for a matched three-arm score. The 84 scored month ends span 2019–2025.

## What the graph changed

| Reviewed case | Retained bid date | Plan-only alert | No-graph alert | GNN alert |
| --- | --- | --- | --- | --- |
| Haggerty Road, Wayne County | Apr 20, 2023 | — | Oct 31, 2022 (171 days) | Oct 31, 2022 (171 days) |
| Brown/Giddings/Silverbell, Oakland County | Dec 15, 2023 | — | Aug 31, 2023 (106 days) | Jul 31, 2023 (137 days) |
| Salmon Run Way/Ord Street, Sault Ste. Marie | Dec 11, 2023 | — | — | Aug 31, 2023 (102 days) |
| Marshall Modernization design-build | Oct 27, 2023 | — | — | — |
| Industrial Drive, Crawford County | Feb 4, 2025 | — | — | — |

The three ranked cases already had public planning records. Haggerty’s first alert preceded the admitted relationship evidence and was identical in both learned arms. For Sault Ste. Marie and GM Orion, the affected candidate was receiving a graph message from the reviewed dependency when the earlier GNN alert fired. That relation had one distinct supervised historical example, Haggerty Road, in the relevant training fold. [Case sources and exact passages](EVIDENCE.md)

Of the seven outcomes caught by both plan-only and the GNN, five tied and two arrived 153 days earlier under both learned rankers. Those two candidates had no graph edges. Plan-only caught eight distinct ads missed by the GNN, and the GNN caught 16 missed by plan-only. On the 22 ads shared with the no-graph arm, 21 tied and GM Orion moved 31 days earlier. The GNN’s sole additional hit was the Sault Ste. Marie road bid.

## Method and coverage

- 565 candidate identities across six frozen Michigan annual plan snapshots and the reviewed case supplement. A scope could enter from a plan available at the relevant planning cutoff or from a dated relationship source. Reviewed case plans include concrete local board actions, an industry procurement presentation and a named grant-funded project. None of the five dated dependency sources beat its retained plan comparator.
- At each month end, rank active projects before the first retained dated public solicitation. An alert counts if that solicitation falls in the following 180 days. Each arm has five slots. Plan-only orders eligible scope by scheduled letting proximity when supplied, frozen plan priority, then cost. The learned models see the same source-dated scope, planning and signal features. The GNN adds directed messages from the linked project nodes.
- Train at quarter boundaries, using only 180-day windows that had matured and verified ad dates known by the training cutoff. Mask unresolved ad matches. Hold out the entire upcoming quarter. The GNN uses the no-graph model's scores until it has a supervised positive for a relation type, and uses only trained types thereafter. Three seeds (41–43), 25 epochs, CPU.
- Five reviewed cases had citation-backed bid dates. Of those five, Orion, Sault Ste. Marie and Grayling had a live typed edge with positive historical supervision during a scored forecast window. There was no month end between the admitted Marshall relationship date and the RFP. The I‑94 bridge relationship had no retained downstream bid date. Grand Rapids and Corning are documented in the evidence book with unresolved first solicitations.
- The ad corpus contains 6,775 retained rows, with 13 archived 2026 letting dates included to follow late-2025 forecasts. Local solicitations were available for the reviewed cases. The plan roster and outcome capture are incomplete for Michigan as a whole. The dependency cases were found retrospectively. The graph mostly consists of pairs, and the relevant learned edges share one type. These results measure ranking on this cohort. They leave statewide lift, earlier-than-plan discovery and forecast calibration unresolved.

## Reproduce

From the Michigan project network repo with the existing cached MDOT archive and frozen input runs:

~~~powershell
python michigan-rebuild/dependency_replay.py "$env:TEMP/ripple-michigan2015" michigan-dependency-backtest/live-runs/dependencies-2026-11-21/REPLAY.final.json
python -m pytest -q michigan-rebuild
~~~

The [run artifact](../../michigan-dependency-backtest/live-runs/dependencies-2026-11-21/REPLAY.final.json) has the exact queues, first alert dates, comparisons, edge supervision, archive receipts and input digests. The focused suite passed 14 tests.
