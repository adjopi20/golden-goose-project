# Distance, ATR and cost study

## Frozen BNBUSDC CHECKPOINT-002 — 2026-12-19

The owner superseded this BNB selection with
[CHECKPOINT-003](../checkpoints/checkpoint_003_bnbusdc.json) on2026-12-20.
The current live package uses RR1.2/retry On/one filled trade per NY session.

Owner selected **distance >=2% AND TP/ATR >=2** for BNBUSDC.
[Frozen configuration, contract, results and source pins](../checkpoints/checkpoint_002_bnbusdc.json)
are the authoritative handoff for later Backtest/live implementation. Contract
SHA-256: `3e257b8ec34ca72fc260badc6a78409831ab3df5db9fa792153096e14b1095f1`.

Previous NY24H, 50 bins, VA70%; aggTrades, both opening locations, wait, first
boundary, first touch, on_setup, long/short, frozen POC target, RR1 symmetric SL.
Use the last completed UTC 1H Wilder ATR14 available at the candidate entry.
Both minimums are inclusive and combine with AND. Fee/R, fee/TP, EMA and order
flow are Off. One candidate per NY session; rejection ends that opportunity.
TP/SL uses the first subsequent crossing print, otherwise the last print before
the next NY09:30. Research risk is fixed1USDC; fees5bps per side.

NY sessions 2024-02-02 through 2026-11-29: 72 trades, WR59.72%, net+11.121373R,
PF1.631648, expectancy+0.154464R, closedDD3.654310R, longest net loss streak3.
Yearly net2024/2025/2026: +2.785556/+4.794276/+3.541540R. Source and result hashes
were reverified at freeze, including the full source snapshot. Existing run
artifacts and the general study config remain unchanged.

This is an owner-selected research checkpoint intended for later live preparation.
ITER-002 adds the >=2 ATR band to the maintained GUI/runner.
The frozen contract retains its original implementation pins and numeric gate. Live sizing
is unspecified and no live package/service is activated. Execution and indicator
parity remain to be implemented. The control's adjusted p=0.11994 is retained;
this checkpoint does not claim significant incremental POC edge or untouched OOS.

## Reference experiment

Study the relationship between entry-to-POC distance, hourly volatility, trading
costs and mean-reversion outcomes before applying distance/cost entry gates.
This folder owns its config, CLI, tests and generated `runs/` outputs.

The fixed reference in `config.json` uses Previous NY24H, 50 bins, VA70%, both
opening locations, wait, first boundary touch, aggTrades, on-setup entry, RR1,
and5bps per side. These are research design choices. The setup and NY session
quality/fill rules come from the maintained Volume Profile implementation.
One candidate per session uses1 quote-unit risk. Edit and freeze the config
before comparing assets or periods. Keep an unchanged reference when comparing.

Run from the project root in PowerShell. The example uses the existing pinned
BNBUSDC source snapshot and writes a new directory. Dates are inclusive NY
session dates. Input must include the profile and24hours of hourly ATR warm-up,
plus the final session through the next09:30NY. An existing output is rejected.
This snapshot starts partway through January31 14:00UTC. The example starts on
February2 to include the required complete hourly warm-up.

```powershell
$study = 'model_development/models/mean_reversion_by_volume_profile/distance_atr_study'
& .venv/Scripts/python.exe -B "$study/study.py" `
  --input 'tmp/cache/observe/monthly_snapshots/dca05d09bf4f8ac9e03b7ba320388d24966f1c8d0767056de3a498eb9bec327a/BNBUSDC-aggTrades-snapshot.parquet' `
  --start 2024-02-02 --end 2026-11-29 `
  --output "$study/runs/bnbusdc_reference_01"
```

The CLI uses the existing source reader and `raw_pass` with one setup. Hourly ATR
uses the canonical Wilder14 implementation and the last closed1H candle available
at entry. The source is scanned for candidates/hourly bars, then candidate windows
are revisited with a bounded row-group cache for exact print-level path measures.
Output receipts pin input SHA-256, source identity, implementation hashes and config.
Completion is published only after the source/implementation checks and outputs pass.

Outputs include the following files.

- `sessions.parquet` and `sessions.jsonl` retain session outcomes and exclusion reasons.
- `candidates.parquet` retains every geometrically valid candidate with an observed
  TP/SL/time-exit outcome, before distance, fee or ATR admission gates. Candidate
  fields include direction, distance%, TP/ATR, ATR%, estimated fee/R, actual fees,
  gross/net R, exit reason, MFE/MAE and time to POC.
- `summary.csv` groups the same candidates by percentage/ATR cells, fee/R buckets,
  year and direction. Every cell reports counts, gross/net expectancy, TP/SL/time
  fractions, POC-touch rate and median excursions. Empty cells remain empty in
  the heatmap. Candidates with unavailable ATR remain explicitly recorded.
- `heatmap.png` shows net expectancy, TP-first frequency and counts side by side.
- `receipt.json` records complete/failed status, settings and checksums.

Percentage and ATR bins are `[0,0.5)`, `[0.5,1)`, `[1,2)`, `[2,infinity)`.
Fee/R bins are `[0,0.1)`, `[0.1,0.2)`, `[0.2,0.5)`, `[0.5,infinity)`.
All lower bounds are inclusive. Fee/R uses round-trip fees estimated at entry.
Actual net R uses the actual exit price. With fixedRR and fees, estimated fee/R
is largely determined by percentage distance; it is a cost interpretation of
that geometry. ATR supplies volatility context.

MFE, MAE and POC touches use entry through the end of that NY session, including
prices after a strategy stop. `tp_first_rate` instead follows the frozen strategy
TP/SL race. `remaining_minutes` makes the varying intraday opportunity horizon
explicit. These quantities answer different questions. MFE/MAE are stored in
price units, ATR and R. Period summaries use the NY session year.

This first stage produces descriptive conditional evidence on inspected history.
Sample counts and annual consistency support interpretation. The level control
below is the next development test; untouched OOS evidence remains separate.
Market output is generated only when the owner executes the commands.

## POC level control

Reuse a completed reference study without rebuilding setups or hourly features.
Each of 2,000 seeded draws replaces every paired candidate's POC target with an
independent uniform target inside its frozen original value area. The target
must be in the favorable direction and the **same original percentage and ATR
bands**. Entry, direction, RR, fee and session end stay unchanged. The stop moves
with target distance to retain RR. The source path is read once per candidate;
running extrema locate the first target/stop crossing for all draws. Actual
crossing-print prices and fees match `score_touch`, including price overshoots.

At a fixed entry/direction, an exactly equal target distance would simply be POC
again. Matching is therefore by bands, not exact distance. Continuous distance,
ATR and fee/R geometry can still differ, especially in the open-ended >=2 bins.
`candidate_controls.parquet` records the admissible interval and actual mean
control distance%/ATR for each candidate so this difference can be inspected.
Candidates without ATR or with a degenerate feasible interval are explicitly
excluded **from both sides** of each paired comparison. Counts are retained.
The test keeps POC-derived setups/entries and the original VA; it tests the exit
target's incremental value conditional on that setup, not the entire predictive
role of volume profiles or the entry trigger.

Three populations are fixed for this test: all candidates, distance >=2%, and
distance >=2% AND TP/ATR >=2. The latter two were selected on inspected results;
this control does not turn them into untouched validation. It also reports
annual and long/short slices without testing additional thresholds.

```powershell
$study = 'model_development/models/mean_reversion_by_volume_profile/distance_atr_study'
& .venv/Scripts/python.exe -B "$study/controls.py" `
  --study-run "$study/runs/bnbusdc_reference_01" `
  --output "$study/runs/bnbusdc_control_01"
```

Defaults are `--draws 2000 --seed 1729`. Existing output folders are rejected;
use a new output name for a new attempt. No GUI or live package is involved.
The command verifies the reference's candidate checksum, dependency hashes,
source SHA-256 and pinned identity, then checks them again before completion.
An implementation change requires a new reference attempt, not editing a receipt.

- `comparison.csv`: observed POC versus random-control mean/median/2.5th/97.5th
  percentiles for net/gross R, fees, expectancy, PF, maximum drawdown, net WR,
  TP/SL/time-exit rates, eventual target touches and positive-year count. Drawdown
  uses chronological fixed-risk realized trade R, not intratrade equity.
  PF is undefined without negative trades; finite draw counts are reported.
- `null_totals.csv`: all seeded control portfolio net totals for the three
  populations, allowing the reported tail proportions to be checked.
- `candidate_controls.parquet`: paired/excluded status, original geometry,
  control interval, mean control distance and outcomes.
- `receipt.json`: complete/failed state, source/reference/code pins, seed,
  settings, counts and checksums. The reference run is never rewritten.

The one-sided Monte Carlo reference is `(1 + draws with control net >= POC net)
/ (draws + 1)`, followed by Holm adjustment across the three total-net comparisons.
Small values mean POC beats this particular conditional uniform-target null.
The 2.5th/97.5th percentiles describe **random target portfolios on these fixed
market paths**, not a 95% confidence interval for future strategy profit. The
null assumes uniform targets, leaves residual geometry differences, and does
not correct earlier strategy selection. A favorable result supports this narrow
POC exit hypothesis; failure weakens it. Neither result proves or disproves all
market predictability. OOS and uncertainty across market periods remain needed.

```powershell
& .venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider `
  model_development/models/mean_reversion_by_volume_profile/distance_atr_study/test_study.py
```
