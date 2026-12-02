# Live Michigan public bid forecast

## Plans plus text forecasts

The top of the forecast page ranks source-checked packages with the frozen 180-day plans-plus-text model. This is the fitted logistic model from the combined backtest. Live inference loads its verified coefficients and uses dated plan fields and available exact-scope text. Scores rank candidates and are uncalibrated. Buyer schedules or MDOT letting-lag estimates supply the displayed bid windows.

The weekly job pairs completed MDOT notice scans with the matching approved-plan discovery run. It also rechecks selected GLWA packages against the authority's public open and past inventories and checks the Muskegon waterfront park rebid against its city bid index and BidNet listings. Older design, storm-pump, roof and canceled packages have separate source references. Possible same-scope notices withhold an active row. Published editions and notice receipts are retained by digest. Available notice coverage does not establish complete first-ad history.

The model also checks Grand Rapids Public Schools' district index, BidNet and Bonfire listings and reads the district's project schedules and addenda. It checks Michigan DNR's concession register against the agency's active notices. Dates in the DNR register describe planned posting. The active list supplies actual solicitation records and submission deadlines. Chippewa Valley Schools' district advertisements go in the already-advertised section. DTMB bid tabulations and bidder submissions establish prior procurements. They cannot supply a comprehensive current state notice inventory.

Taylor's November minutes confirm board approval of the redesign. Its presentation gives a bid-through-award period, and the available notices do not establish the exact construction package and posting. Royal Oak's waste-collection records give planning intent without a publication window.

Run `python -B -m road_forecast.reviewed_predictions STORE --force` to check a local store. The published models appear at `/forecast/predictions.json`, with previous issues accessible from the history links. The store needs the MDOT tracking and discovery JSON from the same completed scan to include road results.

## Industry coverage

The forecast page combines MDOT bid windows with source-backed dates from other public buyers. Use the industry filter or search by buyer, location, title or reference. County Explorer shows a project under a county when the source identifies the location. Opportunities without a verified county remain in the statewide list.

Michigan DTMB supplies estimated posting months for state purchases across industries. The buyer allows a month on either side. The feed reproduces the public dashboard query and keeps planned new bids and re-bids distinct. It omits unverified current-month additions from the dated forecast and keeps them as leads. SIGMA publication status requires separate confirmation.

Great Lakes Water Authority's monthly procurement pipeline supplies relative time bands and separate work packages. The feed includes the full band to account for the month-only publication date. The public Euna open and past lists are checked on each refresh. A scoped listing removes a forecast from the active list and records the date by which it was observed. Listed closing dates do not establish advertisement dates. The Taylor school presentation gives a bid-through-award period. Muskegon's city update gives the expected bid month for a canceled waterfront park solicitation. SOCRRA's reviewed waste collection record has no supported window and remains a lead.

The Railway process checks these sources on startup and at 9 a.m. Detroit time on Mondays. A partial check retains the relevant previous windows with a stale label and retries. Original and revised windows are saved by digest. The archived version can be opened from each forecast. Industry tags reflect the work described by the buyer. The source set covers selected buyers and stages across industries.

To run the same refresh locally and serve it from the preview:

```powershell
$env:SCHEDULE_TRACKER_DIR = Join-Path $env:TEMP 'mi-forecast-preview'
python -B -m road_forecast.industry_forecast $env:SCHEDULE_TRACKER_DIR --force
npm --prefix michigan-dependency-backtest/network start
```

[State vendor forecast](https://www.michigan.gov/dtmb/procurement/contractconnect/vendor-opportunity-dashboard) · [GLWA procurement pipeline](https://www.glwater.org/vendors/) · [Taylor bond project](https://www.taylorschools.net/bond) · [Muskegon project update](https://engage.zencity.io/muskegon-mi/en-US/projects/new-park/updates/medc-grant-extended-for-waterfront-park)

## Michigan schedule issue

The county explorer and forecast page publish a dated issue for selected Michigan trunkline jobs. A reviewed row needs an exact-scope match between the MDOT projected letting and a construction program record. Any matching dated or undated advertisement from the checked sources withholds that job. The window is the projected letting minus the historical 90th through 10th percentiles of ad-to-letting lag. The November 21, 2026 issue covers potential December ads for January 2027 lettings as well as later 2027 opportunities.

The schedule issue is independent of the regional ranking below. It identifies potential bid dates from a draft schedule and does not assert complete notice history, calibrated probability, or a graph advantage. The public issue includes the cutoff, notice checks, reasoning, dates, source links, and JobNet IDs. The original seven were manually reviewed. The hosted update path below handles new matching rows and revisions while retaining that issue.

Refresh the reviewed crosswalk in `michigan-rebuild/reviewed/schedule-forecast.json` against current MDOT records, run a fresh official notice scan, and supply its `attempt-data/*.json` plus the retained historical letting cache:

~~~powershell
python -B forecast.py --refresh --store path/to/live-store --export path/to/live-store/forecast-status.json
python -B michigan-rebuild/schedule_issue.py path/to/letting-cache path/to/live-store/attempt-data/REFRESH_ID.json michigan-dependency-backtest/network/forecast-schedule.json
~~~

Deploy the public schedule file alongside the preview assets and verified regional status. Check the digest-validated `/forecast/schedule.json`, both year sections on `/forecast/` and the county detail links.

## Weekly outcome tracking

The November 21 issue is frozen separately as `forecast-original.json` and must match the original public digest. The hosted preview runs an initial MDOT notice scan and checks again Mondays at 9 a.m. Detroit time. A partial scan retains earlier matches and retries. The attached volume holds the latest scorecard, dated check snapshots, and the original official notice PDFs for matching jobs.

The tracker credits a printed Date Advertised for the exact JobNet ID. It records dates before, within, and after the saved windows and flags notices that predate the forecast. Advertised, elapsed, or date-ambiguous projects leave the active predictions list and remain visible in the scorecard. Missing or unverified dates stay unresolved. The scorecard is based on advertisements, before the later letting or award.

The hosted weekly run also reads the current MDOT projected letting PDF and approved statewide STIP construction records. A unique match on a route, location and work type supplies the JobNet ID. An existing forecast's date changes only if that identified scope still matches. An ambiguous, older or missing source does not create a window. A scoped notice scan excludes known ads. New windows and revisions get digest-addressed immutable files, and their outcomes are evaluated independently of the original seven.

Ann Arbor final minutes, Michigan news feeds, and the MDOT press index surface early text leads with a source link and passage. These are candidate signals that need procurement scope and timing evidence before entering the forecast. This is configured coverage, with source failures listed publicly. The first issue, weekly archive and all later window versions are on the forecast page.

## Regional ranking

The forecast covers individually identified MDOT trunkline construction jobs in SEMCOG and WATS. Each issue has up to ten jobs and a 365-day first-advertisement window. The published score is fiscal-year rank points. The historical network uses separate checked-bid scorecards.

## Run and verify

Use Python 3.10+, IANA time zone data, pdftotext, and Node 24 for the preview. Install the Python tzdata package if your platform does not supply America/Detroit.

~~~sh
python -B forecast.py --cutoff now --horizon-days 365 --refresh --export michigan-dependency-backtest/network/forecast-status.json
npm --prefix michigan-dependency-backtest/network start
~~~

Open [Current forecast](http://127.0.0.1:4174/forecast/). The CLI returns 0 after a complete issue, 2 after a partial attempt, and 1 for an execution or store integrity error. A partial refresh keeps the last validated issue, if any. The public status includes the last attempt, its source-level gaps and the last-good pointer. Forecasts are marked stale after a partial refresh or eight days.

The [public document reader](document-reader.md) retains source-grounded evidence for review. Road refreshes retain their parsed rows under `attempt-data/` before deciding whether to issue a forecast.

## Source review before the first issue

- Reconcile effective plan versions against approved changes and removals from both official indexes. Record the reviewed index links, plan digest and edition in the source registry. For an accepted amendment, record its official version digest and effective date plus each relevant exact job, phase, year, status, page and quoted excerpt. The runner verifies the cited bytes and passage. An index change or different digest requires renewed review.
- Reconcile the MDOT calendar and advertisement inventory, including special lettings and imminent sessions. Set the reviewed inventory flag only for the covered window. For each admitted job, cite an official document showing when that construction scope could first have been advertised, or a documented job inception date. The source passage must precede the cutoff and the date must be within the reconciled notice window. An absence from a partial archive leaves eligibility unknown.
- The current registry captures the August 2026 planning reports and the MDOT index. Effective-plan reconciliation and candidate-specific pre-ad coverage are still open. The first live refresh can report those gaps without issuing a shortlist.

[SEMCOG plans and amendments](https://www.semcog.org/regional-planning-and-projects/transportation-mobility/regional-plans-programs/transportation-improvement-program-tip/) · [WATS plans](https://www.miwats.org/tip/) · [MDOT advertisement process](https://www.michigan.gov/mdot/business/contractors/bid-letting/bid-mdot-projects)

## Review, publish, and recover

The store under the dependency backtest directory retains content-addressed blobs, attempt logs, frozen issues, pre-cutoff inputs, and publication receipts. The store is ignored by Git. Preserve the entire store across manual or scheduled refreshes.

Publish a verified issue or partial-status update to the existing Railway service using a staging directory with the network's static assets, package manifest, server, and generated forecast-status.json. Test /healthz, /forecast/status.json, the historical page and the forecast page. For a new issued queue, verify every top-10 link and then retain the public digest receipt.

~~~sh
python -B -m road_forecast.publication michigan-dependency-backtest/live-runs --deployment RAILWAY_DEPLOYMENT_ID
~~~

The weekly GitHub Actions workflow targets Mondays at 9 a.m. Detroit time. Enable it with the ROAD_FORECAST_AUTOMATION repository variable set to enabled after confirming included Actions capacity. ROAD_FORECAST_RAILWAY_TOKEN is the existing preview's scoped Railway project token. Without it, deploy manually. Archive each manual store as a private GitHub Release tagged road-refresh-* with the asset forecast-store.tar.gz so the first scheduled run can restore it. Enable scheduling after the manual source gate passes. Confirm two consecutive successful unattended publication receipts before calling the schedule verified.

If a publisher fails, publish the partial status and keep the last-good issue in the reviewer snapshot. If a code release fails, roll back the Railway deployment while preserving all local and private archives. Verify the process is stopped before recovering an interrupted writer lock.

## Evaluate outcomes

Keep future outcome evidence in an evaluator-only JSON file with observed_through, optional complete_interval with start and end, and ads. Rows carry ad_day, contract, exact jobs and source_verified after source review. Use the publisher's first advertisement date. An archived issue must have a public digest receipt before it can earn credit.

~~~sh
python -B -m road_forecast.evaluation michigan-dependency-backtest/live-runs path-to-reviewed-outcomes.json
~~~

A bundle earns one hit in the earliest qualifying published top 10. A resolved miss requires maturity and independently checked notice coverage. Live accuracy remains pending while those conditions are open.

~~~sh
python -B -m unittest discover -s michigan-dependency-backtest -p 'test*.py'
python -B verify_replay.py
~~~
