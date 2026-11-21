# Michigan road graph backtest, six years

**Plan only, same-job phases, and phases plus prior routes each found 59 checked contracts in 151 review slots. Prior routes alone found 58.** A route link helped in 2022 and hurt in 2020 and 2023. Phase links changed which bids surfaced in 2022 without changing the count.

## Results

Counts are distinct positive checked MDOT bid contracts with a dated notice after the simulated cutoff. Each year has a common December 31 cutoff in the preceding year and the same candidates and review slots across arms.

| Bid year | Candidate jobs | Review slots | Plan only | + Same-job phases | + Prior bid on shared route and county | + Both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2018 | 16 | 4 | 1 | 1 | 1 | 1 |
| 2020 | 318 | 80 | 35 | 35 | 34 | 34 |
| 2022 | 147 | 37 | 10 | 10 | 11 | 11 |
| 2023 | 36 | 9 | 5 | 5 | 4 | 5 |
| 2024 | 33 | 9 | 3 | 3 | 3 | 3 |
| 2025 | 47 | 12 | 5 | 5 | 5 | 5 |
| **Total** | **597** | **151** | **59** | **59** | **58** | **59** |

Phase links were present for 79 job-years. The route rule applied to 119 job-years. The phase rule added two contracts in 2022 and displaced two others. Across all years, the combined rule added nine contracts and displaced nine. In 2020 alone, the combined rule added six and displaced seven.

## What the 2022 gain means

The same-route rule moved job **206526** into the review queue. The plan described Hayes Road with M‑59 as a limit. The prior bid was for median and signal work on M‑59 elsewhere in Macomb County. Job 206526 was advertised on May 27, 2022, **147 days** after the simulated cutoff. The route reference helped select a real later bid in this year. The documents establish a shared route reference and county. [Original TIP, PDF page 53](https://www.semcog.org/desktopmodules/SEMCOG.Publications/GetFile.ashx?filename=TransportationImprovementProgramForSoutheastMichiganFY2020-2023July2019.pdf#page=53) · [Prior M‑59 advertisement, page 6](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2021-09-03/ads.pdf#page=6) · [Hayes Road advertisement, page 7](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2022-07-01/ads.pdf#page=7)

## Check for projects already advertised

A post-hoc sensitivity removed 21 jobs with an explicitly printed advertisement date by the cutoff and no evidence of a later retained revision. The check used the target letting archive to find those pre-cutoff ads and kept the original review budgets. The sensitivity found **67 plan matches, 69 with phases, 65 with prior routes, and 68 with both**. The phase gain came in 2022. This is a small, single-year positive under stricter eligibility. It comes from already disclosed work and needs a fresh, predeclared test.

| Bid year | Excluded jobs | Plan only | + Same-job phases | + Prior route | + Both |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | 0 | 1 | 1 | 1 | 1 |
| 2020 | 15 | 42 | 42 | 40 | 40 |
| 2022 | 4 | 10 | 12 | 11 | 13 |
| 2023 | 0 | 5 | 5 | 4 | 5 |
| 2024 | 1 | 4 | 4 | 4 | 4 |
| 2025 | 1 | 5 | 5 | 5 | 5 |
| **Total** | **21** | **67** | **69** | **65** | **68** |

## Lead time

The 58 plan-only matches with a printed advertisement date had a **99-day median** interval from cutoff to advertisement, ranging from **10 to 338 days**. The single 2018 match has a notice-header date and is excluded from this printed-date statistic. The phase rule also had a 99-day median. The route-only and combined queues had medians of 119 and 110 days on their respective timed matches. Each method had the same cutoff for a given year. Differences in medians reflect which contracts were selected. The methods gave no earlier alert date for any shared hit.

## Source vintages and coverage

- **2018:** Reused the frozen GVMC cohort of 16 Kent and Ottawa jobs. Verified the retained plan PDF hash against the older lock and reproduced the archived plan and phase scores from MDOT records. [GVMC archived plan](https://lowergrandriver-organizationof-3rrw.squarespace.com/archived-tip-documents) · [Original MDOT table](https://lowergrandriver-organizationof-3rrw.squarespace.com/s/DRAFT-MDOT.pdf)
- **2020:** Used the July 2019 SEMCOG FY2020–23 planning snapshot, PDF pages 41–147. Used the end of the printed publication month as a conservative date bound. Kept exact legible job IDs and phase rows. [Approved plan and project list](https://www.semcog.org/desktopmodules/SEMCOG.Publications/GetFile.ashx?filename=TransportationImprovementProgramForSoutheastMichiganFY2020-2023July2019.pdf)
- **2022:** Used the same 2019 base with the selected December 2020 and July 2021 amendment tables. The December 2021 approval was located, but the Executive Committee packet lacks its row-level amendment list. This is a selected historical portfolio with incomplete amendment coverage. The September 2022 WATS snapshot postdates this cutoff and enters only the original later replay. [Fall 2020 table](https://www.semcog.org/desktopmodules/SEMCOG.Publications/GetFile.ashx?filename=TCCCompleteAgenda11192020.pdf#page=14) · [July 2021 table](https://www.semcog.org/desktopmodules/SEMCOG.Publications/GetFile.ashx?filename=Agenda.TransportationCoordinatingCouncil.20210715.pdf#page=12) · [December 2021 approval](https://www.semcog.org/desktopmodules/SEMCOG.Publications/GetFile.ashx?filename=Executive_Committee_Meeting_Minutes_December_2021.pdf#page=3)
- **2023–2025:** Reused the original SEMCOG/WATS plans and precomputed phase and route locks. Reproduced their queues and checked contract IDs. [Original phase replay](../michigan-dependency-backtest/RESULTS.md) · [Original route replay](../michigan-dependency-backtest/cross-project/RESULTS.md)

This is a retrospective replay on previously studied years. The runner froze queues for each target using dated plan and prior bid inputs before reading that target archive for scoring. MDOT supplied 156 of 157 indexed notice reports and 148 of 157 checked reports across the six years. There are 355 unresolved project-years. The review budget is each cohort’s top quarter, rounded up. The 2020 cohort accounts for 80 of 151 slots. These yields describe named lists and observed archive matches.

**Graph scope.** The phase rule reads earlier and later phases within the same native job number. The route rule adds a point for a distinct prior-year checked bid on a named route in the recorded county, with evidence dated by the cutoff. All three source-reviewed city and university dependency arrows lack an exact counterpart among the MDOT candidates. The six-year result measures the older phase and route signals. Forecast lift from the reviewed dependency arrows remains unmeasured.

## Reproduce

Use the new runner with the retained planning PDF receipts, cached MDOT reports, and the existing 2018 transfer lock and scores. Keep the freeze file before running the score step. The runner checks older archived queues and contract hits and verifies the digests on the new plan inputs. The workspace evidence directory contains `SIX-YEAR-LOCK.json`, `SIX-YEAR-SCORES.json`, and `SIX-YEAR-PRIOR-AD-SENSITIVITY.json`.

- Freeze SHA-256 `69cf0c736b0ec15d001e4b2c88f7805d786ceb3d773a4e70ab804ade7e7adfbb`.
- Score SHA-256 `e804c05236ae3cca5d0e20bc837db3baac3fdc1b5ced76b851e4fb1eec1cb154`.
- Forty-two Python tests and the frozen 2023–2025 replay passed.
