# Michigan public project forecast rebuild

1. [Sources](SOURCES.md) inventories public source families and records what each publisher can establish. The acquisition adds government statements and independent news to plans, public meetings, and bid records.
2. [Experiments](EXPERIMENTS.md) maps prior results and individual failure modes to reruns. Legacy replays retain their original endpoints and outputs.
3. [Execution](EXECUTION.md) defines evidence and identity checks, directed graph controls, evaluation, and forecast outputs.

For annual targets 2018 through 2025, the cutoff is December 31 of the preceding year. Monthly alert replays also test cutoffs within every target year at a 180-day horizon. The live issue date is November 21, 2026. The remaining 2026 window ends December 31, and the separate 2027 outlook covers January 1 through December 31.

Retrospective review may happen now when the input passage was public by the historical cutoff. Live forecasts require adjudication before issue. Keep the reviewer date, original source date, publication metadata and capture date separate. Historical public text reconstructed today may have changed, and media coverage varies by year and publisher.

The dated news collector and the integrated replay live under [michigan-rebuild](../../michigan-rebuild/). The comparable replay records documented ads and unknown outcomes. Projected letting dates are planning evidence. Verify already-advertised work by exact job or independently reviewed scope before crediting a new first-ad forecast.

## Executed outputs

- [Integrated results and forecast windows](../../michigan-rebuild/RESULTS.md)
- [Legacy reproduction and replay commands](LEGACY-REPRODUCTION.md)
- [Live source review](../../michigan-rebuild/LIVE-WATCH.md) and [official job crosswalk](../../michigan-rebuild/reviewed/schedule-crosswalk.json)

The dated run is under `michigan-dependency-backtest/live-runs/rebuild-2026-11-21/`. Its main artifacts are `INTEGRATED-EIGHT-YEAR.json`, `ISSUE-2026-11-21.json`, `LUNA-RELATIONSHIP-SCORE.json`, and the captured source and archive receipts. The 2027 issue uses November 21 information and remains open for later outcome verification.

## Replay the retained run

Run from the Michigan project repository. Use a new issue or result output filename for each rerun. The source review files are outputs from Luna subagents and can be inspected before building a new evidence snapshot.

```powershell
$run = 'michigan-dependency-backtest/live-runs/rebuild-2026-11-21'
$prior = 'michigan-dependency-backtest/live-runs/monthly-meetings'
$mdot = Join-Path $env:TEMP 'ripple-michigan2015'
$review = 'michigan-rebuild/reviewed'
python -B michigan-rebuild/evidence_replay.py $prior "$run/media/PRESS-REVIEW.json" "$run/media/PRESS-ARTICLES.json" 'michigan-dependency-backtest/network/reviewed-relationships.json' "$run/INTEGRATED-REPLAY.json" --epochs 25
python -B michigan-rebuild/forecast_windows.py $mdot "$review/live-watch.json" "$run/ADS-CUTOFF.json" "$run/ISSUE-REPLAY.json" --crosswalk "$review/schedule-crosswalk.json"
python -m pytest -q michigan-meeting-backtest michigan-rebuild
```
