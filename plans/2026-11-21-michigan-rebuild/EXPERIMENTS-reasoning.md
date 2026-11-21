## [2026-11-21 00:20] Separate legacy replay from point-in-time Michigan forecast evaluation
**Decision:** Inventory road, meeting, dependency, rolling, GNN and direct MI21/MI69 experiments; specify eight annual cohorts plus separate Nov 21 2026-remainder and 2027 forecasts, scheduled-letting baseline, media ablation, and PU-safe reporting.
**Why:** Existing studies have exposed outcomes, inconsistent units, incomplete archives and unresolved labels; reproducing their mechanics cannot create an independent test. MDOT projected letting PDFs lack native JobNet IDs, requiring exact reviewed scope joins.
**Impact:** EXPERIMENTS.md is a blueprint only. No fits/scores were run. Preserve historical locks; explicitly mark 2019/2021 and historical schedule vintages' provenance gaps; avoid unconditional AP/recall/false-alarm claims on incomplete outcomes.

## [2026-11-21 00:27] Set prospective horizons from current origin
**Decision:** Set 2026 remainder window to Nov 22–Dec 31, 2026 and 2027 forecast window to Jan 1–Dec 31, 2027, both forecasted from Nov 21 origin.
**Why:** These are distinct requested horizons; optional Dec 31 refresh must not delay issuing current forecasts.
**Impact:** Updated EXPERIMENTS.md; later refresh requires its own lock and horizon.
