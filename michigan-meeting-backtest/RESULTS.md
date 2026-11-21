# Monthly Ann Arbor road bid replay

Plan-only found **8** distinct verified bids. Plan plus minutes found **6**, and adding a neural graph layer also found **6**. Both neural arms hit the same projects on the same dates. They matched the plan's first alert on five shared bids and came 92 days later on one. Neither surfaced a verified bid before its first matched entry in the captured plans.

| Alert year | Verified bids within a monthly window | Plan only | Plan + minutes | Plan + minutes + graph |
| --- | ---: | ---: | ---: | ---: |
| 2018 | 2 | 0 | 0 | 0 |
| 2020 | 6 | 3 | 1 | 1 |
| 2022 | 9 | 3 | 3 | 3 |
| 2023 | 7 | 1 | 1 | 1 |
| 2024 | 6 | 1 | 1 | 1 |
| 2025 | 6 | 2 | 2 | 2 |
| **Unique bids across all years** | **28** | **8** | **6** | **6** |

Each arm received five slots per month across 72 month-end cutoffs, for 360 slots per arm. Each alert had 180 days to resolve to a dated MDOT advertisement. The yearly rows group by alert year, so a bid can appear in two years. Median lead among each arm's verified hits was 100.5 days. The paired comparison follows the same bid across arms. It is preferable to comparing medians computed over different sets of bids.

## What the minutes revealed

- **State and Hill Streets.** Final minutes published December 22, 2021 record the design services resolution, **471 days** before the April 7, 2023 bid notice. The date is for the available final minutes. In the scored 180-day window, all three queues first found the bid on October 31, 2022, **158 days** ahead. The minutes named the combined project, and the design memorandum explicitly traces it to earlier capital-plan segments. [Minutes, PDF page 9](https://a2gov.legistar.com/View.ashx?M=M&ID=829784&GUID=2058E4ED-C615-4260-873A-16F3583869F7#page=9) · [Design memorandum](https://a2gov.legistar.com/LegislationDetail.aspx?GUID=67393CBD-2549-44D0-8642-5572D9E8B369&ID=5256872) · [MDOT notice, page 29](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2023-05-05/ads.pdf#page=29)
- **Nixon Corridor.** Final minutes published May 9, 2024 record authorization to acquire easements, **309 days** before advertisement. The staff report explicitly says the city needed the easements before submitting the project to MDOT for review and bidding. All three queues first selected the matched project on February 28, 2025, **14 days** ahead. The first verified document signal and the first in-window model alert are different measurements. [Minutes, PDF page 12](https://a2gov.legistar1.com/a2gov/meetings/2024/4/12820_M_City_Council_24-04-15_Meeting_Minutes.pdf#page=12) · [Council staff report](https://a2gov.legistar.com/LegislationDetail.aspx?FullText=1&GUID=EF2B81FA-1D9D-4019-824B-3AB17912B3F9&ID=6633762) · [MDOT notice, page 44](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2025-04-04/ads.pdf#page=44)

## What was tested

- The source index identified 546 City Council and Transportation Commission meetings from 2016–2025. The collector retained 482 identified final-minute PDFs. One failed the publication-date chronology check. The text rules accepted 312 candidate passages with a date, PDF page, digest, exact normalized excerpt, and a proposed stage. The stage classifications include proposals, funding, design, right-of-way, and intergovernmental agreements. The numeric approval feature indicates a phrase in the document. It can require separate vote verification. [City meeting archive](https://www.a2gov.org/city-clerk/legislative-information-center/)
- The plan arm uses captured city capital plans, dated regional transportation programs, and eligible amendment rows. City plan time bounds are historical reconstructions. The WATS parser conservatively admits readable rows and misses some wrapped rows. An unmatched plan entry would therefore require a separate archive and scope check before claiming discovery. [WATS program archive](https://www.miwats.org/2023-2026tip-archive)
- The two neural rankers fit three seeds for each alert year. Each fit sees earlier project-months whose 180-day windows closed before that year began. There were only 2–8 independently verified training bids per year. Both rankers see the same features. The graph arm adds trainable typed messages from stage nodes to a construction candidate, with additional parameters. This tests same-project stage relationships. The three previously reviewed city and university links connect different types of projects and cannot establish a road-project cascade in this cohort.
- Plan-to-ad matches use native job IDs or reviewed scope. A street name alone is insufficient. The retained advertisement archive had 305 parsed reports of 307 indexed from 2015 through August 2026. January 2, 2017 was missing and September 16, 2022 yielded no parseable rows. This replay covers captured MDOT bids for Ann Arbor, with two undated contract families excluded from timing. City-only bids, other jurisdictions, project completion, private chats, and competing firms' alert dates are outside the measured outcome.

The minutes models spent 311 and 313 of their 360 slots on candidates generated from minutes without a merged plan row. Many repeated across months. In one October 2024 queue, two slots went to differently phrased Gallup Park bridge items. This supports improving scope reconciliation before interpreting results as a limit of meeting evidence. It also shows why candidate mentions, verified outcomes, and useful alert rankings need independent checks.

## Reproduce

Use the commands below from the Michigan project repository. The first three steps read pinned local artifacts and official public sources. The scope review ledger records accepted non-ID links and exact source locations. Maintain a separate output directory for each experiment.

```powershell
$working = 'michigan-dependency-backtest/live-runs/monthly-meetings'
$earlier = Resolve-Path '../../research/issue-procurement-goal/phase-29'
$archive = Join-Path $env:TEMP ripple-michigan2015
$plans = Join-Path $env:TEMP ripple-dependency
$links = 'michigan-meeting-backtest/REVIEWED-LINKS.json'
python michigan-meeting-backtest/collect_minutes.py "$working/minutes" --prior-index "$earlier/historical/TRAINING-MINUTES-FINAL-INDEX.json" --prior-index "$earlier/historical/heldout/minutes/INDEX.json"
python michigan-meeting-backtest/prepare.py $working 'michigan-dependency-backtest/live-runs/six-year-archive' $plans $earlier
python michigan-meeting-backtest/prepare_outcomes.py $working $archive
python michigan-meeting-backtest/replay.py $working review
python michigan-meeting-backtest/replay.py $working freeze --links $links
python michigan-meeting-backtest/replay.py $working score --links $links
```

The executed run includes the retained input and outcome cuts, publication receipts, source-scope review proposals, and saved monthly queues. The scorer checks source, code, and scope review hashes before computing results.
