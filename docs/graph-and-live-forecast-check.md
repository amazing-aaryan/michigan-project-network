# Graph rebuild and Michigan forecast check

The local homepage serves three reviewed directed links across six project nodes. It shows the exact passage, original source, and documented stage. The historical road graph is served at /history/. Shared year and node links redirect there. Live forecast status loads independently.

## Simulated lead time

The frozen 2023–2025 plan-only queues matched **13 distinct checked bid contracts in 30 review slots**. The simulated December 31 cutoff preceded the printed advertisement dates by **209 days median** across the 13 matches, with a range of **27 to 318 days**. Bundles count once. Same-job phase rankings found the same contracts at the same cutoffs, adding zero calendar lead. The reviewed university and city dependencies were outside this road replay. The sample describes matched cases.

The longest interval was for JobNet 200183. The simulated cutoff was December 31, 2024 and the printed advertisement date was November 14, 2025. [MDOT advertisement, p. 34](https://mdotjboss.state.mi.us/BidLetting/getFileByName.htm?fileName=2025-12-05/ads.pdf#page=34)

## Live verification

The November 20 fresh run read **1,171 plan rows** and **28 letting reports**. It withheld **148 job IDs** and issued no shortlist. Effective SEMCOG and WATS plan changes and removals need reconciliation. The MDOT notice inventory and candidate-specific prior-advertisement coverage also need verification.

The GitHub Actions schedule is enabled. The two completed workflow runs checked were manual dispatches. The scoped Railway deployment secret was absent. The public preview reported no issued shortlist and unverified scheduled publication. Prospective lead requires a verifiable public issue and subsequent matched ads. The current forecast is scoped to eligible MDOT trunkline jobs in the two planning regions.

## Tests

Python unit tests, the frozen replay, and Node data-validation tests passed. The Chromium smoke tested every reviewed arrow and original link at desktop and 320px mobile widths. It also checked keyboard access, filtering, reload and Back behavior, and the historical I‑94 deep link. The forecast checks exercised no issue, a stale last-good issue, and a rejected digest. The stale and invalid states used synthetic fixtures.

From the repo root, the relevant commands are:

```text
python -B -m road_forecast.relationships export --out michigan-dependency-backtest/network/reviewed-relationships.json
python -B -m road_forecast.historical_lead --out michigan-dependency-backtest/network/historical-lead.json
python -B -m unittest discover -s michigan-dependency-backtest -p 'test*.py'
node --test michigan-dependency-backtest/network/graph-data.test.mjs
python -B michigan-dependency-backtest/network/smoke_ui.py
python -B verify_replay.py
```
