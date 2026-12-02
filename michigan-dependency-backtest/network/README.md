# Michigan Project Network

The homepage is a county explorer built from the U.S. Census Bureau's 2024 cartographic county boundaries. Click the map or use the county selector to zoom. The dated records combine advertised work and the separate November 21, 2026 research outlook. The Predicted projects section also reads the current verified forecast issue when available. County and project selections can be shared by URL.

[Math & Logic in the local preview](http://127.0.0.1:4174/logic/) explains the input sources and timing estimates, displays the reviewed project arrows with original source passages, and summarizes the backtests. [Repository architecture](../../docs/architecture.md)

Regenerate the map and dated project snapshot from the repository root using the Census Bureau's `cb_2024_us_county_20m.zip` archive and Python with `pyshp` installed.

```text
python michigan-dependency-backtest/network/build_counties.py path/to/cb_2024_us_county_20m.zip
python michigan-dependency-backtest/network/smoke_ui.py
```

## Historical viewer

Open [index.html](index.html) in a browser for offline use, or run `npm start` in this directory and visit [the historical viewer](http://127.0.0.1:4174/history/). The overview has an I-94 example and the first five projects by phase-adjusted rank. Search by job ID, route, county, or keyword. The connection-distance selector controls how far the viewer traces paths. The checkboxes show or hide phases, routes, counties, and work types. In the hosted viewer, copy the address bar URL to share a specific year and node.

For the 2025 snapshot, search for `208609`. The records for this job and job `217121` both reference I-94. The viewer displays their two-link path through the I-94 node. Selecting an edge's source link opens the relevant plan page. Switch to 2024 to see the earlier construction programming year for job 208609.

Project, phase, route, county, and work-type nodes are projections of the existing annual forecast locks. Directed arrows connect linked phases within a job. Shared context paths support browsing and comparison. They supply no additional ranking points. A route link means the scope references that route, which may be the main road, an intersecting road, or adjacent work. The county label follows the extracted plan row and can represent the first visible county of a multicounty package. The detail panel reports the original plan rank and phase-adjusted rank.

Regenerate the static snapshot after a newly verified lock or exporter change using `node michigan-dependency-backtest/network/build.mjs` from the repository root. The current exporter covers 2023–2025. It reads forecast locks and their source manifests. The archived bid scores are outside the viewer's input.

## Standalone Railway service

Run `npm start` in this directory and open `http://127.0.0.1:4174/`. For a separate Railway preview, use this directory as the upload root with `railway up <directory> --path-as-root` and target the approved preview service. If deploying from GitHub, set the root directory to `/michigan-dependency-backtest/network`. In Railway service settings, select Railpack, set the start command to `npm start`, and set the health check path to `/healthz`. Railway supplies `PORT`. The service binds to `0.0.0.0` and reports healthy after the graph and viewer assets load. The preview uses the committed historical road snapshot and requires no bucket credentials or API keys. The server exposes the whitelisted graph, historical viewer, forecast and coverage routes. [Railway health checks](https://docs.railway.com/deployments/healthchecks)
