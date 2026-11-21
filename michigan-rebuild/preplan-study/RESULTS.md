# Michigan pre-plan bid replay

November 21, 2026

The graph produced no earlier top-five alert in this replay. Both models flagged the one case with a dated advertisement. The no-edge model flagged it 31 days earlier. Both models tied on the number of projects flagged under the bid-opening checks.

| Endpoint | Window | Eligible projects | Without edges | With edges |
|---|---:|---:|---:|---:|
| Dated advertisement | 180 days | 1 | 1 | 1 |
| Bid opening | 180 days | 2 | 1 | 1 |
| Bid opening, sensitivity check | 365 days | 2 | 2 | 2 |

## The two testable outcomes

- **Grayling Industrial Drive.** July 16, 2024 Planning Commission minutes record “the possibility to expand Industrial Drive to 4 Mile Rd.” An October 24 county commissioner report says the Road Commission applied for a grant for “Industrial Drive for the SAAB plant.” The replay admits that edge on November 21, the date of the packet containing the minutes. It stops scoring before the county's January 23, 2025 public funding report. The formal state grant approval followed January 28. The county bid index labels the advertisement February 4 and the bid tabulation is dated March 27. The original ad DOC returned HTTP 406, so February 4 is the county's document date and the precise initial online posting time is unverified. [July city minutes](https://www.cityofgrayling.org/downloads/071624_planning_minutes.pdf), [November county packet, October minutes](https://www.crawfordco.org/wp-content/uploads/2024/11/BOC-meeting-packet-11212024.pdf), [January minutes in the February packet](https://www.crawfordco.org/wp-content/uploads/2025/02/BOC-meeting-packet-02132025.pdf), [state grant decision](https://www.michiganbusiness.org/press-releases/2025/01/700-new-jobs-in-health-care-mobility/), [county bid index](https://crawford-crc.com/2025/02/12/seasonal-bid/), [March bid tabulation](https://crawford-crc.com/wp-content/uploads/2025/02/Industrial-Drive_Bid-Tabulation.pdf).
- On November 30 the no-edge model ranked Grayling **3rd** and the GNN ranked it **11th**. Both ranked it **3rd** on December 31. Those first top-five dates give **66 days** and **35 days** of lead respectively to the county-dated advertisement.
- **Auburn Hills Lapeer Road (M-24).** August 21, 2023 council minutes tie reconstructed crossovers to “heavy truck traffic at the new facility” on the former Palace site. The March 1, 2024 public grant report ends scoring. City Council then accepted the exact construction project, JN 220938CON, on June 17. The award packet records six sealed bids on August 8. The original advertisement date remains unknown. Both models put it in the top five on August 31, 2023, 343 days before the bid opening. The no-edge model ranked it 1st and the GNN ranked it 4th. In the eligible 180-day window, both ranked it 43rd. [August 2023 council minutes, item 7b](https://www.auburnhills.org/wp-content/uploads/2025/02/cou-regmin-08212023.pdf), [March funding report](https://oaklandcounty115.com/2024/03/01/grant-to-help-roads-near-former-palace-of-auburn-hills-site-development-in-progress/), [June construction approval](https://www.auburnhills.org/wp-content/uploads/2025/02/cou-regmin-06172024.pdf), [August bid tabulation, item 9C](https://www.auburnhills.org/wp-content/uploads/2025/02/cou-packet-08262024.pdf).

## Other leads reviewed

| Scope | Earlier public record | Later documented milestone | Endpoint available in the replay |
|---|---|---|---|
| Ann Arbor Research Park Drive resurfacing | September 28, 2021 news tied planned resurfacing to Sartorius. November 15 council action names the road. | December 7, 2021 CIP adoption. A later budget confirms CIP ID TR-SC-22-35. | March 21, 2023 proposal receipt is outside both windows. Advertisement date unknown. [News](https://annarborusa.org/news/sartorius-bioanalytical-instruments-to-construct-a-center-of-excellence-facility-in-ann-arbor/), [council record](https://webapi.legistar.com/v1/a2gov/matters/28776), [CIP record](https://a2gov.legistar.com/LegislationDetail.aspx?G=505481FE-B2ED-4B34-9A92-FDB26536D1E1&GUID=D9EC38D0-9CAC-4D8F-B8E8-A5554F29A571&ID=5345350&Options=&Search=), [award memo](https://a2gov.legistar.com/LegislationDetail.aspx?GUID=4D4CB075-A07A-49E1-B63B-33A86C19C71B&ID=6175864&Options=&Search=) |
| Oakland 12 Mile, Beck to Dixon | September 14, 2020 committee minutes approve a request to add the right-of-way phase. | September 23, 2021 adopted road commission budget lists the right-of-way phase. | No matching right-of-way construction advertisement established. [Committee minutes](https://www.rcocweb.org/DocumentCenter/View/8495/FAC-Meeting-Minutes-9-14-2020), [adopted budget](https://www.rcocweb.org/Archive/ViewFile/Item/107) |
| St. Clair Marine City Highway at Marsh Road | November 11, 2022 local coverage names a proposed roundabout. | February 28, 2025 amendment adds its construction phase, JN 222066. | Unknown in the supported windows. [Local coverage](https://www.yahoo.com/news/st-clair-county-unveils-early-182211616.html), [regional amendment](https://www.semcog.org/wp-content/uploads/2025/08/Amendment25-1Combined.pdf) |
| Detroit east-side I-94 drainage tunnel | December 11, 2024 news describes the proposal. MDOT's December newsletter already describes it as part of the modernization project. | February 28, 2025 amendment adds the separate construction phase, JN 222848. | October 2025 qualifications notice is a different procurement milestone. [News](https://www.wxyz.com/news/mdot-looking-to-reduce-flooding-on-i-94-with-new-technology), [amendment](https://www.semcog.org/wp-content/uploads/2025/08/Amendment25-1Combined.pdf), [MDOT project page](https://www.michigan.gov/mdot/business/contractors/innovativecontracting/i-94-drainage-tunnel) |
| Redford Truck Stop of the Future | June 28, 2023 federal grant announcement names the project. It already had a funding decision. | February 28, 2025 regional amendment adds JN 220157. | Unknown. [Grant fact sheet](https://www.transportation.gov/sites/dot.gov/files/2023-06/RAISE%202023%20Fact%20Sheets_0.pdf), [regional amendment](https://www.semcog.org/wp-content/uploads/2025/08/Amendment25-1Combined.pdf) |

Three additional leads lack a verified exact plan date and supply no scored positives. They are the Bridgman Willard/Mathieu road reconstruction, the Sawyer Airport entrance relocation, and road improvements around Holland's LG site. Saginaw's Orr Road had already entered a TIP committee list before the candidate news item. The Cogswell Road bid has a dated advertisement, but the earliest scope source located is the official draft amendment itself.

## Reproduction and limits

The 10 reviewed projects were excluded from supervision. The runner also checks documented job and tender aliases and removes the previous Grayling case from the training pool. Both arms use the same 564-project background, month-end candidate snapshots, dated dependency flag and age, 25 epochs, and seeds 41–43. Each fold trains on outcomes visible by the prior quarter-end with a full 180-day training window. The replay scored 40 month ends that had an eligible pre-plan case. The 365-day view uses the same scores.

The graph uses one-hop messages from source-evidence nodes. Those nodes carry dated evidence features, and their names and broader upstream project neighborhoods are absent from the model features. The comparison measures the effect of this message-passing implementation after both models have received the earlier text-derived signals. The cohort was assembled retrospectively, historical plan coverage is bounded, and exact online posting times for some minutes are unavailable. Unresolved outcomes stay unknown. Two active-edge projects with bid openings and one with a dated advertisement are insufficient to establish a general graph effect or estimate statewide precision.

From the Michigan project directory:

```powershell
python michigan-rebuild/preplan_replay.py "$env:TEMP/ripple-michigan2015" michigan-dependency-backtest/live-runs/preplan-2026-11-21/REPLAY.json --cases michigan-rebuild/preplan-study/cohort.json
python -m pytest michigan-rebuild -q
```

The run receipt records the input and code hashes, quarterly training coverage, case-level ranks, and alert dates. The source manifest records bytes captured locally and retrieval failures. The dated plan waves and letting cache are required for reproduction.
