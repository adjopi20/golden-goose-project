> **Status 2026-12-02:** Phase 3 has retired the statistical-jump task. References to its implementation or CLI below describe prior revisions.

## Research/evaluation root retirement — 2026-11-01

The user authorized eliminating root research/ and post_modelling_evaluation/.
The maintained observer/batch remain in model_development/phase_1/; duplicate
root observer implementations are retired, not replaced by forwarding shims.
Shared raw validation, measured OHLCV caching/aggregation and exact-print lookup
now live in model_development/observation_cache.py and are reused across phases.
Its source bytes/cache-builder digest are unchanged, preserving current measured
cache identity; raw/cache data are not moved or rebuilt by this relocation.

The statistical-jump calculator and its tests/docs now live in Phase 3 alongside
the other evaluators. evaluate.py remains the public dispatcher and retains native
flags, selected-run requirements and render mode. Its declared existing numerical
solver remains models/statistical_jump_model/model.py; no solver/formula/default
change or duplicate numerical implementation is added. phase identifiers such as
post_modelling_evaluation are schema values and remain stable, not folder paths.

Existing runs/ and chart_exports/ from the retired evaluation folder are moved
under model_development/phase_3/ byte-for-byte, including every run.json, Parquet
and PNG. Historical path/hash/inspection evidence is not rewritten. Select the
new run folder explicitly for later diagnostics/rendering; immutable provenance
can still name its original location. Source/read/render contracts are unchanged.

Local imports, code provenance, compatibility model launchers, tests and current
documentation follow the new homes. Old root CLI/module paths are retired. No old
hash/path resume exemption or auto-substitution is added; an old exact-path resume
may fail rather than pretend the source path is unchanged. Exact removed source
bytes, before/after hashes and artifact moves are in the workspace migration bundle.
Earlier source-path retention promises are superseded only for these approved roots.

No market study/backtest, source-data cleanup, cache rebuild, model-rule change,
checkpoint, automatic phase transition, service/state change or deployment.

## Phase 1 implementation home — 2026-11-01

The maintained observer and batch helper now live in model_development/phase_1/.
observe.py is the public runner; observe_batch.py is its internal helper. Phase 2
imports the maintained schema/instrument helpers. The shared validated cache stays
in research/observation_cache.py because Phase 1/2/3 use the same implementation.

research/observe.py and research/observe_batch.py remain byte-for-byte frozen
compatibility sources for historical callers and exact-hash resume. They are not
parallel maintenance targets. Existing model compatibility helpers and historical
evaluation callers remain unchanged; new Phase 1 commands use the maintained runner.
No model/core path substitution or hash exemption is added to resume. Continue an
old run with its original paths; moving a model is not permission to resume it.

Relocation changes only bootstrap, explicit imports, project-root depth and cache
provenance path. Execution, validation, schema, fees, configuration and resume
checks are unchanged. Verification is static AST/source/hash comparison and
import/CLI-help checks only. No research, replay/backtest, data/state movement,
artifact deletion, deployment or automatic phase transition.

# Global observer — implementation and audit, 2026-10-30

Entrypoint: `C:/Users/adjop/OneDrive/Documents/golden-goose-project/research/observe.py`.
This is fixed-risk observation, not geometric capital simulation.

## Audit of existing code

- `models/mean_reversion_by_volume_profile/observe.py` is a descriptive, model-specific
  observer: NY-session profile/counter-move events, no executable trade P&L or
  fixed-risk sizing, many generated CSV/JSON/MD summaries. Keep it as a legacy
  model consumer; moving it alone cannot create a strategy-independent observer.
- `backtest_engine/replay_aggtrades.py` already streams execution ticks but consumes
  precomputed signals, sizes geometrically and writes per-portfolio derived reports.
  Its required time exits/coverage assumptions do not fit uncapped VWAP holding.
- `trading_core.paper_execution.on_tick` and its closing accounting are reusable.
  The new runner reuses them for exits, instead of duplicating bracket execution.
  Entry geometry is obtained from the model at actual fill; quantity is fixed
  initial money risk / actual stop distance, independently of accumulated P&L.

No existing observer, live consumer, formula or geometric replay was overwritten.
The shared core used by this first integration remains the tested executor checkout
specified by `--shared-core`, including CandleContext and the canonical VWAP API.
The main project's legacy indicators are not silently substituted.

## Supported interface and limits

The runner loads a model file exposing `create_observer(config_dict)`. Its instance
exposes `config` with explicit timeframes, iterable `submodels` keys, `evaluate`,
`pending`, `positions`, `position_blocks`, `records`, `accept_fill`, and `record_exit`.
The VWAP script implements this interface. Strategy entry, frozen target and stop
geometry remain in that one script. Other legacy models need explicit adapters
and parity checks; they are not automatically compliant.

Raw candles use explicit base, calculation and evaluation timeframes; the latter
two must be fixed multiples of base. VWAP uses 1d/1d/1d. Only OHLCV inputs
are exposed by this first raw adapter; measured-side/order-flow adapters are not
automatically provided for other models.
Run bounds are UTC calendar-month starts, start inclusive and end exclusive.
The legacy single-run path remains available. Cached multi-asset grids use --batch
(see below). Files within each instrument must be chronological, non-overlapping, and represent one
declared instrument, venue and linear product; source venue provenance is supplied by
the caller, not inferred from price/ID columns. Instrument defaults to the SYMBOL
prefix in `SYMBOL-aggTrades-....parquet`. Multiple source files must agree on
instrument; an explicit override may not contradict the filenames.

Required Parquet columns: integer-millisecond `timestamp`, integer `agg_trade_id`,
positive finite `price` and base quantity `qty`. Nulls, duplicate/out-of-order IDs,
missing aggregate IDs, missing daily buckets or insufficient requested boundary
coverage fail the run. Empty days are not manufactured. The source must contain
a tick at/before start and at/after end; end-boundary ticks prove coverage and
are not traded. Timestamp row-group statistics are required; unrelated earlier row groups are
skipped using the existing observer/replay selection pattern. Continuity is checked
within and across the selected groups/files, not claimed for unscanned history. Source fingerprint is size/mtime/schema/row count,
explicitly not a full content hash. Code files have SHA-256 fingerprints.

At the first print after a daily boundary: finalize the preceding candle without
that print, evaluate using CandleContext with decision time at this print, record
qualifying position blocks against pre-print positions, process existing exits,
then fill newly eligible entries. Later prints with the same timestamp follow
aggregate-ID order. No historical-close fill is inferred. A new entry is not
exited using a print already consumed by its entry. An exit caused by a stop/target
cross fills at the following print, as in the existing shared engine; gaps can
produce realized R other than +/-1. There is no spread/slippage/funding overlay.

Risk uses fractional base quantity without exchange lot rounding, leverage caps
or account insolvency rules. Those are geometric backtest questions. Entry and exit fees default to 4 bps (0.04%) per side and apply to executed
notionals; command-line overrides remain available and effective rates are recorded. Open positions/partial
candles at end are not force-closed. Master rows have gross/net outcomes or typed
position-block evidence; no consolidated metrics/files are generated.

Fold metadata schedules rolling 8-calendar-month train / 2-month test / 2-month
step. All supplied variants are predeclared fixed configurations, not winners
selected by looking at test. No automatic calibration/grid selection is implemented.
Configuration remains constant and positions carry across fold boundaries.
Training membership excludes outcomes not closed strictly before test start.
Test attribution follows entry; only complete scheduled folds receive test IDs.
Incomplete final folds remain explicitly incomplete, not shortened silently.
Closed trades finishing later in the requested range retain original test attribution;
still-open trades remain censored. A run shorter than ten months has no complete
held-out test fold and cannot support an OOS claim. Train folds overlap and must
not be summed as independent trades. Fold counts and membership rules are metadata;
AI performs the actual gross/net consolidation later.

## Command template (PowerShell)

The example below uses the supplied ETHUSDC archive and default 4 bps per-side
fees (flags omitted). Venue provenance remains unverified; the filename identifies
the instrument, not the exchange. Dates select full UTC calendar months inside
the archive, 2024-02-01 inclusive to 2026-08-01 exclusive. This is an example
fixed risk of 10 USDC per trade, not a capital-sizing recommendation. Output folder must not exist.

```powershell
$projectRoot = 'C:/Users/adjop/OneDrive/Documents/golden-goose-project'
$sharedCore = 'C:/Users/adjop/OneDrive/Documents/ChatGPT/GOLDEN GOOSE PROJECT/work/binance_futures_executor'
python "$projectRoot/research/observe.py" `
  --model "$projectRoot/models/mean_reversion_by_vwap/monthly_sd_reversion.py" `
  --shared-core "$sharedCore" `
  --input "$projectRoot/storage/ethusdc/ETHUSDC-aggTrades-2024-01-05_to_2026-08-31.parquet" `
  --start 2024-02-01 --end 2026-08-01 `
  --venue unverified `
  --risk 10 `
  --iteration ITER-003 --inspection-status unknown `
  --output "$projectRoot/models/mean_reversion_by_vwap/runs/ethusdc_observe_001"
```

Input can list several files after `--input`. `--model-config` accepts an inline
JSON object; omitted means the model's declared defaults, stored in run.json.
Optional `--baseline-run` and `--checkpoint` preserve an actual iteration comparison
or user-selected checkpoint; do not invent a checkpoint. Use a new run folder.

Validation from a neutral directory with a writable `tmp` subfolder:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python -W error -m unittest discover -s "$projectRoot/research/tests" -p test_global_observe.py -v
```

Synthetic checks cover next-print exit order, constant risk despite prior results,
fee reconciliation, missing/duplicate raw coverage, missing candles, independent base/evaluation timeframes, calendar folds,
VWAP integration, position blocks, exactly two output files, zero-trade schema,
no-overwrite runs and failed-run status. No full real-market observation or speed
benchmark has been run. Python tick-by-tick processing can be slow on large archives;
cache support remains a separately justified later optimization.

CLI update: model selection is exclusively the `--model` script path and `--input` supplies Parquet sources. Dependency fingerprints discover modules imported by the chosen model; no VWAP indicator is required by global observe. Fee defaults and instrument inference are covered by regression tests. The supplied ETHUSDC source schema and row-group metadata were inspected; no full market run was performed.


## End-boundary regression repair — 2026-10-30

The ETHUSDC ITER-003 run `ethusdc_observe_001` failed at terminal coverage
validation: row group 5926 ends 2026-07-31 23:59:59.863 UTC and group 5927
starts 2026-08-01 00:00:00.041 UTC. Selecting groups only when min <= end
skipped that first post-end print, incorrectly claiming insufficient coverage.
The reader now also selects the first following group, uses its first eligible
post-end print as coverage evidence and never yields it for model execution.
Preflight footer checks reject genuinely missing source boundaries before the
expensive observation loop. ID ordering/continuity and missing-candle guards remain.

Regression tests cover boundaries between row groups and between files. A focused
read around the actual ETHUSDC boundary also passed, without replaying the archive.
The failed run is preserved and must not be consolidated as complete: its final
open-position counts were not returned. No checkpoint/restart-state cache existed
for that run. Rerun with a new output directory, e.g. `ethusdc_observe_002`.
This is an engine repair; strategy rules and research iteration ID are unchanged.


## Multi-asset parameter grid and reusable cache — 2026-10-31

Global entrypoint: `model_development/phase_1/observe.py --batch --model <script> --input <files...>
--grid-file <json> --output model_development/models/<model>/runs/<run_id> ...`.
The cache defaults to the model's `runs/cache`. Batch selects the model dynamically,
groups source paths by inferred instrument and expands the parameter grid. It does
not mix instruments into one price/volume series or combine their capital. Each
asset/configuration/submodel is independent. The full grid is preregistered output,
not automatic test-driven winner selection. Jobs run sequentially in one invocation.

--start/--end may be omitted for batch: each model's prepare_observation_window
hook sets valid anchor-aligned coverage from that asset's actual source bounds.
Thus weekly VWAP uses complete UTC Monday-to-Monday weeks, not a global monthly
restriction. Exact requested/effective dates, exclusions and fold timestamps are
recorded per job. Different assets can have different coverage. Optional dates
restrict coverage; they are not rounded by strategy-specific logic in observe.
Rolling train/test remains 8/2 calendar months, stepping 2, with no overlapping
test boundaries even for day-31 calendar clipping. Incomplete test tails are marked;
training outcomes crossing the test start are purged by the recorded policy.

Required cached model interface adds prepare_observation_window, prepare_observation,
evaluate_prepared. The selected model owns feature definitions and decisions. For
VWAP, shared anchored formulas compute prefix-causal tables once. Every subsequent
snapshot is still checked by CandleContext at actual decision time with only the
requested completed row; no later feature row enters a decision. Other models
must establish their own causal preparation/parity; no blanket migration occurs.
This cached adapter supports fixed stop/target and optional fixed time exits, not
unimplemented partial/trailing/conditional exit protocols.

Cache implementation: research/observation_cache.py. It reuses existing OHLCV,
Parquet row-group selection/checksum conventions and the shared next-print engine.
Existing per-trade path caches are unsuitable as the primary reusable feature source
when filters/parameters change. A shared cache lives OUTSIDE run folders, keyed by
source paths/sizes/mtime and builder SHA-256. Each asset/key holds only
candles_1m.parquet and cache.json; the manifest checks the candle-file SHA-256.
This is a metadata source fingerprint, not a full raw-content hash. Do not edit raw
files while preserving size/mtime and expect that change to be detectable.

First construction validates all source aggregate IDs/order, timestamps and positive
finite prices/quantities, then stores measured nonempty 1m OHLCV. If raw aggressor-side
flags exist, preserve measured buy/sell volume and delta, without candle-colour
inference. Batch resamples these measurements to the selected timeframe. Missing
minute activity is not missing volume when the validated contiguous trade stream
confirms no prints; a larger candle uses its actual observed prints. A wholly empty
model candle has no observed price and blocks evaluation; no OHLC or volume is invented.

Raw prints are not copied into another huge cache. An indexed bounded-LRU reader
looks up the original compressed Parquet row groups when required for exact fill
order. Block min/max may skip impossible trigger groups; potential crossings are
searched in actual ID order. Trigger fill uses the NEXT actual print, including
same-timestamp prints and row-group boundaries, through the existing on_tick
execution/accounting. Source changes during a job fail; unchanged sources reuse
candles across new filters, anchors, SDs and timeframes that are multiples of 1m.
Changing a filter does not reuse old trade outcomes or decisions.

Batch output schema v3 is still just trades.parquet plus run.json. Rows additionally
carry instrument, venue, timeframe and anchor_period, configuration/iteration IDs
and distinct trade IDs. run.json stores the exact grid, model code identity,
source/cache fingerprints/reuse status, per-job config/window/folds/completion,
closed/block counts and omitted open-position counts. No per-asset/fold/config
report folders or derived WR/expectancy tables. AI consolidates afterward, always
gross versus net, by matching comparable source periods and full configuration IDs.

Synthetic regression coverage: legacy observe and model tests, two-asset/two-timeframe
batch, SD 1.5 and weekly reset, unchanged pre-cutoff features after future mutation,
raw-versus-cached trade/block/fill/P&L parity, cache reuse and corruption rejection,
row-group successor indexing, stable repeated output and non-overlapping calendar
folds. Full seven-asset cache construction/replay and throughput remain unrun.


## Methodology precedence — protocol v4, 2026-10-31

Default fixed-config/grid runs are OBSERVE / EXPLORATION. Their full master is the
primary reporting population. The current runner's automatic fold fields are
chronological diagnostics, not evidence that calibration/selection occurred, and
do not automatically reserve a final OOS. In selection studies the eight-month /
two-month default describes internal development train/validation only. A final
OOS window must be separately reserved before inspection, or consist of new data
after freezing. Current CLI has no stage-isolation/automatic-selection facility;
use explicit date restrictions and documented study plans until implemented.
A cache can store causal raw-derived candles across source history, but outcomes,
calibration, rankings and reports must respect the declared development/OOS access
boundary. No full-history normalization/feature fit may leak later data into earlier
choices. This section supersedes any earlier reading of automatically generated
fold labels as mandatory test-only headlines or certified held-out evidence.


## Recorded source-ID discontinuities and batch resume — 2026-10-31

Observed failure: weekly_multiasset_001 finished all seven LTCUSDC jobs, then
BTCUSDC cache validation rejected a source ID change across 2024-12-31/2025-01-01.
The last prior agg ID is 79,579,626 (23:59:58.412 UTC), next 116,597,704
(00:00:00.095 UTC); underlying last/first trade IDs change 133,493,820 ->
126,288,768. The 1.683-second timestamp interval does NOT prove source continuity.
No source repair, exchange cause or missing-volume amount is asserted.

The user explicitly authorized exploratory use of recorded rows with the source
continuity caveat. Batch --id-policy record records forward aggregate-ID gaps and strictly-time-advancing backward ID transitions
with file/row, before/after timestamps/IDs and first/last trade IDs when present;
it preserves every raw row/ID and marks cache/source/job continuity as
unverified_discontinuities. It does NOT certify full volume, complete trade paths,
exchange provenance or independent validation. Report results from affected sources
with this caveat. Default --id-policy error still rejects discontinuities. Adjacent duplicate IDs, backwards timestamps, decreasing IDs at an identical timestamp,
nulls and invalid price/quantity remain fatal even with record policy. Numeric IDs
may recur across explicitly unverified source segments; chronological physical row
order and the source-segment evidence identify the recorded events. This option does not repair missing candles.
Caches with recorded discontinuities cannot be reused as strictly validated caches.
Known legacy strictly validated caches are reused only on matching source identity
and candle checksum; policy-only changes do not unnecessarily rebuild valid LTC.

--resume-from <finalized parent folder> requires a NEW --output folder. Preserve
all original inputs, model, grid, fees, risk, dates and iteration. It verifies
completed-job source identities, strategy/shared-execution dependencies, schema and
closed/block counts. Only explicitly compatible orchestration/diagnostic revisions
may cross code hashes. The parent run stays immutable; its checksum/provenance is
recorded. Only complete matching jobs and their rows are carried, with run_id set
to the new run; incomplete-job rows are discarded and that job is rerun. This is
asset/configuration-boundary resume, not intra-position or intra-cache checkpoints.
Existing completed LTC jobs skip both cache rebuild and trade replay. BTC's unfinished
cache must restart from the beginning of its source; no persisted prefix existed.
The child still contains only trades.parquet and run.json, consolidating carried LTC
and subsequently completed assets. Altered grid/risk/model/source for completed work
requires a fresh study, not a misleading resume.


### Backward source-ID transition repair — 2026-10-31

Run weekly_multiasset_002 exposed a second BTC discontinuity, physical row
127,479,927: agg ID 164,498,004 at 2025-06-30 23:59:59.697 UTC to 123,778,992
at 2025-07-01 00:00:04.484 UTC. Time advances 4.787 seconds, while IDs decrease;
this is not by itself proof of a backwards event clock or of repaired/complete data.
The earlier record implementation incorrectly treated all decreasing IDs as fatal,
although the user had accepted exploratory use of uncertain source continuity.

Record mode now labels that case backward_id_transition; positive jumps are
forward_id_gap. Each recorded discontinuity increments source_segment, retained
across validation batches. Preserve original prices, quantities, timestamps and
IDs. Decreasing IDs at the same timestamp remain ambiguous and fatal, as do
adjacent duplicate IDs, backwards time, nulls and invalid values. Strict error mode
continues to reject both kinds. No global sort, drop, renumber or fabricated tick.
The bounded reader uses chronological physical references, not numeric-ID lookup,
and synthetic raw/cache fill/P&L parity includes an ID reset.

A full preflight on all 296,685,261 BTC rows passed under record semantics and
found exactly the two January/July ID transitions. This verifies those value/order
checks on the supplied file, not source completeness, market provenance or the
meaning of the numbering change. The condition remains unverified_discontinuities.
Known compatible legacy cache/checksum and resume-orchestration hashes preserve
completed LTC data and permit finalized run 002 to resume into a new run 003.
No partial BTC prefix existed in failed runs 001/002; a new full cache build is
required once. If a completed cache has been built by this repair, it is reused.

That full BTC cache was subsequently completed and checksum-backed reuse verified:
296,685,261 raw rows, 1,396,248 measured minute candles, two recorded ID transitions.
Cache folder under the project is
tmp/cache/observe/BTCUSDC/34db83c751c10820de59295e1c93214d984ac53a93c329363c54dc05979b93ab;
candle SHA-256 db0b9f1164caf68cff6354017394f57ac0ba12f876cd44540202f510d03babdd.
The same-source record-mode resume can now reuse it without rebuilding BTC candles.
Nineteen observer/batch/resume tests passed, including raw/cache execution parity
through an ID reset. Finalized run 002 to new run 003 passed a real-data resume-plan
check (seven complete LTC jobs, 146,439 closed/block master rows carried). No full
resumed real-data strategy batch was run by the agent.


## VWAP research migration precedence — 2026-11-01

Maintained VWAP home: model_development/models/mean_reversion_by_vwap/ (one script,
one full-history strategy MD). Main-project shared research APIs are
indicator.research.vwap, indicator.research.cvd and trading_core.candles. Global
Phase 1/2 default shared-core to the main project; explicit old cores still work.
Legacy indicator.vwap is unchanged. Old VWAP model/grid/tests and executor sources
stay frozen for exact-hash historical resume, not active parallel maintenance.
Do not replace them with a shim or silently permit cross-path/source resume.
See canonical PROTOCOL.md's newest migration record. Other indicators/models are
not automatically relocated. No deployment, artifact deletion or new checkpoint.
