# Michigan rebuild results — November 21, 2026

## Historical replay

These are retrospective Ann Arbor comparisons over 96 month-end origins in 2018–2025, with a 180-day outcome window, five review slots per origin (480 slot exposures per arm), and three model seeds (41–43, 25 epochs). Historical project labels and several cohorts were already seen in earlier work; this is not a fresh holdout or a test of statewide discovery.

The fixed monthly replay found **8 distinct MDOT ads with plan ranking and 6 each with meeting notes and graph ranking**. Annual windows overlap, so their per-year hits repeat some of the same ads; distinct totals are deduplicated across all 96 origins.

| Alert year | Captured ad opportunities | Slots per arm | Plan hits | Notes hits | Graph hits | Integrated learned-arm hits |
|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 2 | 60 | 0 | 0 | 0 | 0 |
| 2019 | 5 | 60 | 2 | 0 | 0 | 0 |
| 2020 | 6 | 60 | 3 | 1 | 1 | 1 |
| 2021 | 5 | 60 | 1 | 1 | 1 | 0 |
| 2022 | 9 | 60 | 3 | 3 | 3 | 1 |
| 2023 | 7 | 60 | 1 | 1 | 1 | 1 |
| 2024 | 6 | 60 | 1 | 1 | 1 | 0 |
| 2025 | 6 | 60 | 2 | 2 | 2 | 1 |

On the six ads shared by notes/graph and plan, five first alerts tied and one was **92 days later** under notes/graph; neither was earlier. The newer integrated ablation also produced 8 distinct plan hits versus 3 each for minutes, admitted press, all press, graph, zero-graph, and shuffled-graph arms. Those three graph/control matches were identical in project and alert date, and all three had prior plan evidence. No arm found an evaluated opportunity outside the captured plan.

The three shared ads were Fuller Court/Nixon-Traver sidewalk gaps (alert Feb 29, 2020; ad Aug 7, 2020; 160 days), State and Hill Streets (Oct 31, 2022; Apr 7, 2023; 158 days), and Nixon Road (Feb 28, 2025; Mar 14, 2025; 14 days). These are observed historical alert-to-ad intervals, not competitive lead over another supplier.

The results use different arm definitions across fixed monthly and integrated replays; compare within each replay. The integrated learned column is common to minutes, official press, all press/news, graph, zero-graph and shuffled-graph arms: these controls tie annually and recover the same three distinct hits overall. This shows no incremental graph advantage. It does **not** test cross-project causal gain: typed edges into road candidates were zero for every origin, and there were zero training edges into labeled positive contracts. The graph had no road-candidate positive supervision. The separate nine-case Luna relationship audit supported three quoted relationships and correctly abstained on six; it is a small reviewed case check, not a trained forecasting result.

Separate Michigan rolling-corridor replay: history ranking selected 98 matched-ad hits and learned links 97 across eight annual 50-slot queues (400 slots/arm). Each 777-corridor slate had 679–719 unresolved rows; these are corridor-scale outputs from a different archive/estimand, not additions to the Ann Arbor monthly totals. Full replay and limits are in the [legacy record](../plans/2026-11-21-michigan-rebuild/LEGACY-REPRODUCTION.md).

## Media evidence

Review examined 26 candidate media records, retained publisher-version captures for 10, and strictly admitted three Ann Arbor signals: one City engineering poll result and two WEMU articles ([Hill/State redesign](https://www.wemu.org/wemu-news/2022-09-29/latest-plans-to-improve-ann-arbor-roadways-relea), [trunkline control study](https://www.wemu.org/wemu-news/2024-06-10/ann-arbor-city-council-to-address-possibility-of-taking-full-control-of-four-major-roadways)). The September 29, 2022 WEMU article was captured in its November 18 revision; that retained version does not establish that its contents were available at the October 31 forecast cutoff. The integrated official-press arm and combined press/news arm produced the same three distinct matches, so adding the admitted independent-news items did not add another hit. The separate refreshed feed covered 8 sources, yielded 17 candidate leads and 15 bodies, and had 4 fetch failures. These candidates were not treated as 17 verified forecasts.

The integrated 2022 press/news evidence did not add an earlier alert than the plan. Keep emerging public-interest items separate from the MDOT letting forecast below.

## Conditional letting-time watch

The November 5 MDOT projected-lettings schedule lists route/limits, work type, and planned letting date, but no native JobNet IDs. Timing ranges below apply the 2018–2025 empirical ad-to-letting lag across **4,483 dated cases** (p10 21 days, median 28, p90 35) to the listed letting date. They are conditional on the draft date holding; they do not predict the exact first ad date, prove that an ad has not already appeared, or establish a match when the archived ad is absent. The five 2027 rows are the initial schedule snapshot, with an exact-scope 5YTP crosswalk added where supported.

| Horizon | Scheduled scope | Letting | Conditional ad window | JobNet crosswalk/status |
|---|---|---:|---:|---|
| Dec 2026 | US-23 pathway, Outer Drive to Island Drive, North Region | Jan 8, 2027 | Dec 4–18, 2026 | No exact ID found; schedule page 1 and [MDOT release](https://www.michigan.gov/mdot/news-outreach/pressreleases/2026/07/23/aug-6-meeting-in-alpena-township-to-discuss-us-23-pathway-extension) describe scope, no JobNet number |
| Dec 2026 | US-31, Mercer Boulevard to Camp Daggett Road, North Region | Jan 8, 2027 | Dec 4–18, 2026 | No exact 5YTP route-limits match; retain as schedule-only watch, page 1 |
| 2027 | US-131 N, Grand Elk Railroad to 100th Street | Jul 9 | Jun 4–18 | Kent Job 224553, exact scope ([5YTP p. 47](https://www.michigan.gov/mdot/-/media/Project/Websites/MDOT/Programs/Planning/Five-Year-Transportation-Program/2027-2031-5YTP.pdf?hash=F3F7967F4CF3CAC6322C0C7308589453&rev=3352c5c6ce4046f199aa4840fb3213ca#page=47)) |
| 2027 | M-21 bridge over Swartz Creek | Aug 6 | Jul 2–16 | Genesee Job 214893, exact scope; timing review because 5YTP construction phases are FY2028–29 while draft letting is Aug 2027 ([5YTP p. 37](https://www.michigan.gov/mdot/-/media/Project/Websites/MDOT/Programs/Planning/Five-Year-Transportation-Program/2027-2031-5YTP.pdf?hash=F3F7967F4CF3CAC6322C0C7308589453&rev=3352c5c6ce4046f199aa4840fb3213ca#page=37)) |
| 2027 | US-2 reconstruction, Eddy Street to Pierce Street, Wakefield | Aug 6 | Jul 2–16 | Gogebic Job 201228, exact scope ([5YTP p. 66](https://www.michigan.gov/mdot/-/media/Project/Websites/MDOT/Programs/Planning/Five-Year-Transportation-Program/2027-2031-5YTP.pdf?hash=F3F7967F4CF3CAC6322C0C7308589453&rev=3352c5c6ce4046f199aa4840fb3213ca#page=66)) |
| 2027 | M-153 deck replacement over Rouge River | Sep 3 | Jul 30–Aug 13 | Wayne Job 127665, eastbound scope ([5YTP p. 50](https://www.michigan.gov/mdot/-/media/Project/Websites/MDOT/Programs/Planning/Five-Year-Transportation-Program/2027-2031-5YTP.pdf?hash=F3F7967F4CF3CAC6322C0C7308589453&rev=3352c5c6ce4046f199aa4840fb3213ca#page=50)) |
| 2027 | US-2 reconstruction, 9th Avenue to Danforth Road, Escanaba | Oct 1 | Aug 27–Sep 10 | Delta Job 219531; separate from adjacent already-programmed US-2/US-41/M-35 scope ([5YTP p. 66](https://www.michigan.gov/mdot/-/media/Project/Websites/MDOT/Programs/Planning/Five-Year-Transportation-Program/2027-2031-5YTP.pdf?hash=F3F7967F4CF3CAC6322C0C7308589453&rev=3352c5c6ce4046f199aa4840fb3213ca#page=66)) |

Four 2027 windows have exact crosswalks without a phase-timing flag; M-21 remains a separate timing sensitivity, not a proven conflict, because letting and construction phases can differ. None of these seven rows matched an ad in the captured snapshot. Current official schedule source: [MDOT Twelve Month Projected Lettings Detail, pp. 1, 4–5](https://www.michigan.gov/mdot/-/media/Project/Websites/MDOT/Business/Contractors/Bid-Letting/Twelve-Month-Projected-Lettings.pdf?hash=B71A2A920C950C1158D8C4779EC544FF&rev=0f60dd6b809a4eacb0e0643aaccb4ac5).

Two news-based watches stay separate: [WEMU reported the Washtenaw Avenue redesign from Stadium to South University](https://www.wemu.org/wemu-news/2026-04-17/mdot-seeks-public-input-on-washtenaw-ave-improvements) on April 17, 2026, with construction described for 2027; this is not the distinct MDOT M-17 Rosedale-to-Oakwood row. [WEMU's Pontiac Trail/Dhu Varren story](https://www.wemu.org/wemu-news/2026-06-11/roundabout-and-infrastructure-improvements-planned-for-pontiac-trail-in-ann-arbor) from June 11, 2026 has no stated 2027 date and is a local-agency project, not an MDOT trunkline letting.

## Reproduction record

The full original six-year regeneration remains blocked because the original 2018 legacy `LOCK.json` and `SCORES.json` package is absent. Its frozen 2018 section was independently rescored from retained plan lock and MDOT archive; all four queues and hit details matched. The rolling corridor replay was regenerated for 2018–2025 using the retained code and cache, omitting only the missing `PROTOCOL.md` pin. Phase 28's finite result checker passed. Phase 29's current scorer, using the exact source-pinned `ANNOTATIONS-check02.json`, reproduced the saved strict score byte-for-byte. Commands, counts, caveats, and artifact hashes are in [the legacy reproduction record](../plans/2026-11-21-michigan-rebuild/LEGACY-REPRODUCTION.md).

## Artifacts

- [Integrated eight-year replay and controls](../michigan-dependency-backtest/live-runs/rebuild-2026-11-21/INTEGRATED-EIGHT-YEAR.json)
- [Fixed monthly eight-year results](../michigan-dependency-backtest/live-runs/rebuild-2026-11-21/legacy/monthly-eight-years/RESULTS.json)
- [November 21 issue and conditional schedule windows](../michigan-dependency-backtest/live-runs/rebuild-2026-11-21/ISSUE-2026-11-21.json)
- [Reviewed schedule-to-JobNet crosswalk](reviewed/schedule-crosswalk.json)
- [Nine-case Luna relationship score](../michigan-dependency-backtest/live-runs/rebuild-2026-11-21/LUNA-RELATIONSHIP-SCORE.json)

