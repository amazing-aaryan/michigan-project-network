# Michigan pre-plan bid replay expansion

November 21, 2026

The reviewed holdout grew from 10 to 11 Michigan road projects. The number with a dated advertisement inside a pre-plan forecast window remained one. In the expanded replay, both models flagged Grayling Industrial Drive, and the no-graph model gave 31 more days of lead. The test gives no evidence that message passing improves alert timing or that the system reliably forecasts statewide demand.

## Newly verified case

**Northville Downs redevelopment → Seven Mile Road and Sheldon Road roundabout.** The November 21, 2022 City Council packet discusses the roundabout as one of two traffic mitigations for The Downs. The development conditions say the “Developer is responsible for making a contribution as determined by City Council for the roundabout.” The replay uses the packet date for that evidence. On July 17, 2023, City Council approved the preliminary engineering and design contract. November Planning Commission minutes confirm the July decision and report that funding had since been secured. The existing road-plan archive did not show an earlier construction entry for either advertised JobNet ID. [2022 Council packet](https://cdnsm5-hosted.civiclive.com/UserFiles/Servers/Server_11895878/File/Services/Building%26Planning/Planning/Proposed%20Redevelopment%20Projects/The%20Downs%20%282021%29/CC%20meeting/Packet%20November%2021%2C%202022%20compressed%20%281%29.pdf), [July Council recap](https://northvillemi.hosted.civiclive.com/government/mayor_and_council/city_council_recap), [November 2023 Planning Commission minutes](https://ci.northville.mi.us/UserFiles/Servers/Server_11895878/File/Government/AgendasandMinutes/PlanningCommission/11-21%20PC%20APPROVED%20MINUTES_.pdf).

The MDOT notice prints **June 20, 2025** as the advertisement date for construction contract **82000-219392**, covering **219392** and **220127**. The public dependency was documented 238 days before design authorization and 942 days before the ad. The ad was still 721 days away at the last pre-plan forecast origin, June 30, 2023. Both models ranked the project outside their top five throughout the eight scored pre-plan months. There were no trainable relation types in those folds, so the runner used the no-graph scores for both arms during that period. [MDOT notice, PDF page 52](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2025-07-11%2Fads.pdf).

## Expanded held-out results

| Endpoint | Forecast window | Eligible held-out projects | Top-five alerts without graph | Top-five alerts with GNN |
|---|---:|---:|---:|---:|
| Dated advertisement | 180 days | 1 | 1 | 1 |
| Dated advertisement | 365 days | 1 | 1 | 1 |
| Bid opening | 180 days | 2 | 1 | 1 |
| Bid opening | 365 days | 2 | 2 | 2 |

- **Grayling Industrial Drive.** The no-graph model ranked it fourth on November 30, 2024. The GNN ranked it twelfth that month and fourth on December 31. The dates give **66 vs. 35 days** before February 4, 2025, the date on the county's advertisement listing. The linked original DOC was inaccessible, so the precise online publication date remains unverified. **One** model flagged it at least 60 days ahead. **Both** flagged it at least 30 days ahead. [County bid index](https://crawford-crc.com/2025/02/12/seasonal-bid/).
- **Auburn Hills M-24.** Both models first placed it in their top five on August 31, 2023, **343 days** before the confirmed August 8, 2024 bid opening. The original ad date remains unknown. The only eligible 180-day origin placed it 43rd in both arms. [City bid tabulation, item 9C](https://www.auburnhills.org/wp-content/uploads/2025/02/cou-packet-08262024.pdf).

## Luna source screening

| Lead | Evidence recovered | Reason it stayed out of the replay |
|---|---|---|
| Big Rapids Rust Avenue | The September 2020 housing discussion raised extending Rust Avenue to enable residential lots. The city later recorded five bids and awarded construction in March 2022. [2020 Planning Commission minutes](https://cms6.revize.com/revize/bigrapids/Document%20Center/Goverment/Boards%20And%20Commission/Agendas%20And%20Minutes/Planning%20Commission/Archives/Minutes/2020%20Minutes%20Archive.pdf), [2022 City Commission minutes, resolution 22-24](https://cms6.revize.com/revize/bigrapidsmi/document_center/City%20Commission/Agendas%20%26%20Minutes/Archive/2022%20Minutes%20Archives.pdf). | The original ad publication date is unknown. The road enables housing, so preserve that direction in any later adjudication. |
| Vantage Plastics / Wilder Road | Early township minutes require access approval at the factory site. The October 2023 state grant links Vantage to the precise Patterson–Marquette segment. A later MDOT re-advertisement is dated October 4, 2024. [Township minutes](https://bangortownship.org/wp-content/uploads/2023/11/PLANNING-MINUTES-06-JUNE-29-2023.pdf), [state grant](https://www.michigan.gov/whitmer/news/press-releases/2023/10/05/whitmer-awards-funding-to-make-infrastructure-upgrades-in-bay-county-supporting-93-jobs-in-the-area), [MDOT ad](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2024-11-01%2Fads.pdf). | The first verified link to that road segment was the grant decision itself. The earlier driveway approval concerns a different scope. |
| M-30 Tobacco River bridge | A 2022 release links permanent crossing design to the dam investigation. The construction notice prints May 26, 2023. [State release](https://www.michigan.gov/whitmer/news/press-releases/2022/08/31/whitmer-secures-millions-for-road-and-bridge-repairs-following-historic-flooding-and-dam-failure), [MDOT ad](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2023-08-04%2Fads.pdf). | The state had already approved replacement design for that bridge in July 2021. The record does not establish a new project after the investigation. [State Administrative Board minutes](https://www.michigan.gov/dtmb/-/media/Project/Websites/dtmb/Law-and-Policies/SAB/2021/minutes/20210713-SAB-minutes.pdf). |
| Muskegon Olthoff Drive extension | The design RFP explicitly says the road serves the industrial park expansion. The construction bid book prints November 7, 2022 for the ad. [Design RFP](https://www.muskegon-mi.gov/cresources/RFP%20-%20Industrial%20Park%20Roadway%20Expansion%20%282021-03-22%29.pdf), [construction bid book](https://muskegon-mi.gov/cresources/Olthoff_Proposal-1.pdf). | The same RFP reports money already appropriated for the road. An earlier exact-scope public dependency record remains unverified. |

Additional leads and source gaps are recorded in the [local](expansion-local.md), [development](expansion-development.md), and [transport](expansion-transport.md) ledgers.

## Reproduction and interpretation

This uses the existing road-construction replay, a 180-day training target, the same three seeds and 25 epochs, equal dated evidence features in both arms, and five alert slots per month. The 365-day sensitivity uses the same rankings. The 11 reviewed cases were held out from training, including Northville aliases identified by shared tender. The background pool fell from 564 to 563 and the run retained 40 scored month ends. Some individual ranks shifted with the changed candidate pool and training set. The alert dates and headline hit counts matched the prior run.

Early public documents can identify demand before a formal commitment. Northville shows that the interval to an actual bid can exceed two years. Here the GNN passes messages from one-hop evidence nodes and the no-graph model already sees the same dated dependency flag and age. The experiment isolates that message-passing implementation. It uses a retrospectively selected road cohort with uneven archive coverage and cannot estimate precision or the number of false alerts in a live Michigan feed. The result concerns bid timing for named, source-reviewed opportunities. It does not validate a forecast of total demand.

Run from the Michigan project directory with the existing letting cache:

```powershell
python michigan-rebuild/preplan_replay.py "$env:TEMP/ripple-michigan2015" michigan-dependency-backtest/live-runs/preplan-expansion-2026-11-21/REPLAY.json --cases michigan-rebuild/preplan-study/cohort.json michigan-rebuild/preplan-study/expansion-reviewed.json
python -m pytest michigan-rebuild -q
```

All 20 existing tests passed. The [run receipt](../../michigan-dependency-backtest/live-runs/preplan-expansion-2026-11-21/REPLAY.json) records file hashes, training coverage by cutoff, candidate rankings, and first alert dates.
