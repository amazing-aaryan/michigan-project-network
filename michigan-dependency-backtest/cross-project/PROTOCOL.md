# Cross-project road forecast replay

Compare cross-project evidence against the original plan-only ranking over the existing 2023, 2024, and 2025 forecast slates. Preserve their cutoff dates, eligible job IDs, planned construction scores, and annual review budgets of 9, 9, and 12 jobs. This is a retrospective challenge on already exposed years. The additional rules and predictions are committed before their scores are computed. No parameter is fitted to target-year results.

## Forecast rules

Read the same named route references as the project-network viewer. A project can reference a numbered route in its construction or linked phase text. It may be the main route, a crossing route, or adjacent work. Some project records have no named route. Use the recorded county, which can be the first visible county of a larger package. Use uppercase normalized numbered route IDs. For prior checked bids use the archive parser's isolated main route and unambiguous single-county field. Compare exact route IDs and leave variants such as a separately coded business loop distinct.

For each candidate, examine the prior calendar year's positive checked contracts. The original ad, retained ad revision, bid opening, and dated checked report must all be on or before the freeze cutoff. Disallow every contract whose documented jobs include the candidate ID. A source row retains its original ad and checked report URLs, page or line, and publication dates.

- **Plan.** Use the original score, with job ID breaking ties.
- **Prior bid on same route and county (primary).** Add one point to the plan score when a separate checked contract used one of the candidate's referenced routes in its recorded county in the prior year.
- **Prior bid on same route anywhere.** Relax the county restriction. This probes links across county lines.
- **Earlier planned project.** Add one point for a different frozen job in the same county that references the same route and has an earlier programmed construction fiscal year. This uses planned sequencing, with completion unknown.
- **County alone.** On the same route-visible candidate subset, add one point for a separate prior checked contract in the same county with a known numbered main route. This helps distinguish route evidence from availability of geographic context.
- **Same-job phases and both.** Carry the registered own-phase arm as a control. Add the primary route signal to that same own-phase score for a combined arm.

Each cross-project signal is binary and capped at one point within its arm. Plan-year priority stays ahead of the bonuses. A tie goes to the lower job ID.

## Scoring

Count distinct new positive checked MDOT contracts captured at the original review budgets. Use the exact outcome adjudications and verify that rebuilding them from the cached archive reproduces the original result. A bundled contract counts once in a queue. Some candidate files have no resolved later result. A missed match contributes no observed hit and supplies no proof of a negative outside the register. For each arm retain queue membership changes, gained and lost contracts, any known pre-cutoff notices, and candidate coverage of the signal. The same alert date applies across arms. Cross-project links are historical and contextual ranking evidence. Causal dependence and higher accuracy on a separate time period require different tests.

Secondary diagnostics include the direction of hit-count changes across every possible review budget and retrieval of the first observed new bid, using the earliest checked bid-opening day with same-day ties. These compare fixed orderings. They do not select a new budget or adjust the rules.
