# Michigan project-dependency backtest, 2023–2025

The capital plan plus dependencies recovered **13 checked bid contracts in 30 review slots**, versus **9** for the statewide reference. The construction plan alone also recovered **13**, with identical selected job IDs in each annual queue. The dependencies changed the ordering inside the 2024 and 2025 queues. They added zero bids and zero days of alert lead at the registered review budget.

| Holdout | Freeze commit | Candidate jobs | Phase-linked jobs | Slots | Statewide | Plan | Plan + dependencies |
|---|---|---:|---:|---:|---:|---:|---:|
| 2023 | `50309c0` | 36 | 4 | 9 | 3 | 5 | 5 |
| 2024 | `a39a686` | 33 | 2 | 9 | 2 | 3 | 3 |
| 2025 | `f30e2de` | 47 | 6 | 12 | 4 | 5 | 5 |
| Total | | 116 job-years | 12 job-years | 30 | **9** | **13** | **13** |

Each December 31 freeze was committed before retrieving the following calendar year's bid notices and as-checked reports. The first two scores were committed before the next freeze. Original plan table dates governed admissibility. The annual [locks and scores](runs/) retain source hashes, exact JobNet IDs, reported phase states, queues, positive amounts and source pages. Prior Ann Arbor research had seen individual bids, so the holdouts establish the order of this replay's forecast and statewide archive reads.

## What the phase records added

The graph linked documented project phases on the same ID. It gave one point to a project with a prior programmed phase, unless an unresolved phase was programmed for the same year as construction or later. That condition cost one point. It also allowed a point for a dated active phase. The linked cases had no eligible active status. For a standard federal-aid bid, approval of plans, specifications, and estimates normally precedes advertising. Right-of-way or utility work may instead have approved coordination arrangements. The records identify project phases and planned dates. Completion and authorization dates remain unknown. [MDOT phase definitions](https://michiganrtf.com/wp-content/uploads/2020/10/gpa-guidance-2018.pdf) · [23 CFR 635.309](https://www.govinfo.gov/content/pkg/CFR-2020-title23-vol1/pdf/CFR-2020-title23-vol1-part635.pdf)

- **Wayne County I-94, Job 208609.** SEMCOG programmed right-of-way for FY2023 and construction for FY2024. A 2024 update put construction in FY2025. The graph moved the resulting checked contract from sixth to first in the 2025 queue. MDOT opened a bundled contract containing the job on November 21, 2025. The bundle's checked low bid was $342.5 million. [December 2022 phases, pp. 4 and 6](https://www.semcog.org/wp-content/uploads/2025/08/Fall22_AmendmentPackage.pdf#page=4) · [May 2024 amendment, p. 8](https://www.semcog.org/wp-content/uploads/2025/08/2326TIPAmendment24-2_FilesCombined.pdf#page=8) · [MDOT checked bid, p. 2](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2025-11-21/resultac.pdf#page=2)
- **Job 217039, bridge replacement.** SEMCOG documented FY2024 design and FY2025 construction. The graph moved its bundled checked contract from twelfth to second. MDOT opened it August 1, 2025, with a $9.80 million checked low bid for three jobs. [May 2024 amendment, p. 9](https://www.semcog.org/wp-content/uploads/2025/08/2326TIPAmendment24-2_FilesCombined.pdf#page=9) · [MDOT checked bid, p. 24](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2025-08-01/resultac.pdf#page=24)
- **Monroe County US-23, Job 213488.** The December 2022 table showed FY2023 design and FY2024 construction. December 2024 programming moved construction to FY2026. A checked bid opened December 19, 2025, in federal FY2026. This shows why the fiscal programming year can differ from the bid's calendar year. The graph raised the contract from 32nd to 29th in 2025, outside the 12-slot queue. [December 2022 phases, pp. 3 and 5](https://www.semcog.org/wp-content/uploads/2025/08/Fall22_AmendmentPackage.pdf#page=3) · [December 2024 amendment, p. 7](https://www.semcog.org/wp-content/uploads/2025/08/Amendment24-5PACKAGE.pdf#page=7) · [MDOT checked bid, p. 3](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2025-12-19/resultac.pdf#page=3)

A post-hoc comparison at every possible queue size held the frozen orderings fixed. The graph improved observed retrieval at five budgets in 2023, lost at four in 2024, and improved at twelve in 2025. At a five-job budget in 2025, the graph recovered four checked contracts and the plan recovered two. The annual top-quarter budget in the table controls the primary conclusion.

## Work type and bid size

On the 22 newly matched standalone contracts, the plan and graph called the work class correctly on **14/22 (64%)**, versus **6/22 (27%)** for the rolling statewide modal class, road preservation. On the 19 standalone matches with a readable construction phase cost, pooled median absolute percentage error was **21%** for the plan and graph and **78%** for the statewide median. Per bid, the error is `abs(estimate / checked low bid - 1)`. The plan supplied both improvements. A phase budget and a checked low bid measure different amounts. The signed award and final construction cost are outside this test.

The statewide ranking has tied scores, resolved in the freeze by native job ID. As a post-hoc check, random ties would average about **10.0** unique checked contracts over the 30 slots. This uses `1 - C(N-m,K)/C(N,K)` for each contract with `m` candidate job IDs in a slate of `N` and review budget `K`.

## Coverage and verification

The forecast slate comprises 90 distinct IDs across the dated WATS snapshot and legible rows of selected SEMCOG amendments. Twelve linked job-years represent eight distinct IDs. Three linked jobs matched checked bids, all bundled in 2025. Of the 116 forecast rows, 40 matched one of 36 distinct new contracts, three already had pre-cutoff notices, and 73 remained unresolved. The archive supplied 72/72 notices and 70/72 checked reports. Missing checked sessions were October 20, 2023 and January 19, 2024. Unresolved candidates can include unlet work, off-archive bids, missing reports and jobs later renamed or reprogrammed.

Some SEMCOG PDFs were recompiled after their meeting dates. The study relies on the dated tables in those packets. Rows distorted by layout extraction were withheld, and the county field can hold the first visible county of a multi-county package. This coverage tests an exposed regional construction-plan cohort against a statewide historical prior. Michigan's municipal project inventory extends beyond it. The quarter-budget comparison measures observed bid retrieval and the benchmark generates no event probabilities, so it cannot establish probability calibration.

Reconstructed all three freezes and scores from captured PDFs and archive transcripts. Verified source receipts, forecasts, statewide medians, and outcomes against the committed artifacts. Four focused regression tests pass. [Protocol](PROTOCOL.md) · [Phase source manifest](sources.json)
