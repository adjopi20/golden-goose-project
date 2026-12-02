> **Status 2026-12-02:** Phase 3 has retired the statistical-jump task. References to its implementation or CLI below describe prior revisions.

# Trading research agreement — 2026-10-27

## Minimal script convention — user precedence, 2026-11-02

Find and update the existing maintained component before creating any script.
Recurring/protocol work uses the existing global runners/calculators, including
backtest/observe/evaluate/sweeps. Never create a new front door per request, model,
asset or parameter set; use configuration for variants.

Keep strategy decision changes in the same model strategy script even when the
new behavior is substantial. Extend existing analysis scripts first. A separate
model-local helper is permitted only for a distinct concrete responsibility that
does not reasonably fit; keep the model in one or a few scripts. Shared analysis
belongs in existing global components. Keep unrelated indicators separate and
reuse the shared engine for execution/accounting.

No temporary helpers, staging copies, migration evidence or unrequested reports
belong in the main project. Do not maintain a second implementation in the ChatGPT
workspace. Update existing documentation; do not add more rules/protocol files.
This is not authorization to delete existing evidence/history or mutate live rules.

Current home precedence, 2026-11-01: maintained models belong in main-project
model_development/models/. Standard shared indicators use indicator.research,
and main-project trading_core/candles.py supplies the research clock. Older
organization/API paths below are historical compatibility records.

## Scope clarification

These agreements apply to research flow only: strategy development, indicators,
backtest/replay, sizing experiments and post-modelling evaluation. They do not
define a deployment engine or standardized deployment protocol. The user may
recreate the engine for deployment independently. Any future deployment
architecture or integration requires its own explicit scope and decisions.

## Canonical model organization — updated 2026-10-30

New models live in their own folder under
`C:/Users/adjop/OneDrive/Documents/golden-goose-project/models/`.
The VWAP model is `mean_reversion_by_vwap`, not the executor checkout's model
folder. Shared indicator/time-data components still reside at the implementation
locations named below; do not duplicate them into model folders.

Each model has one maintained strategy MD containing current rules and all
numbered iteration history and user-selected checkpoints. Update that same file;
second MD only for a demonstrated system content limit. See PROTOCOL.md for IDs
and OUTPUT_CONTRACT.md for trade/position-block records. Earlier implementation
paths below describe shared components and historical consumers, not authorization
to create new models in the executor checkout.

## Definitions and organization

### One runner per Model Development phase — 2026-10-31

Controlling contract: PROTOCOL.md v6. Observation enters through the global
`research/observe.py`; backtest must enter through the existing global
`backtest_engine/replay_aggtrades.py`, dynamically selecting model, data and
configuration/grid. Its current signal-only CLI and temporary model-side
`strategy.py --backtest` do not yet implement that complete interface.
The intended Phase 3 dispatcher is `post_modelling_evaluation/evaluate.py`, reusing
Monte Carlo, Kelly, dynamic-sizing and jump-regime components; it does not exist yet.

Do not put general data/job/sweep/output orchestration inside each model or create
per-model backtest/evaluation runners. Model-specific features/calibration and
entry/exit decisions stay in the model; shared execution/accounting stays global.
The same model implementation is called in observation and geometric replay.
Different parameter configurations are data, not copied strategy scripts.
Models with unsupported interfaces need explicit adapters and parity; no blanket
migration, live deployment change or performance validation follows from this rule.
Internal reusable modules remain separate. Sizing research belongs to Phase 3;
a frozen sizing policy is executed/retested by Phase 2, not a second simulator.

A model is a trading strategy: the ordered rules deciding whether a setup is
entered or skipped, with its entry/exit behavior. A submodel is a distinct branch
or variation of that trading decision flow. Indicators calculate observations;
the strategy determines how to interact with those observations.

Keep a model or submodel's decision logic together in one script. Related
submodels can coexist as separate functions in that script. Use configuration
for parameter-only variations; do not generate a new research script for each
variation. Reuse shared data loading, indicators, backtest/replay methods,
Monte Carlo analysis, Kelly criterion, and post-modelling evaluation. This is
a reuse policy, not a claim that every shared tool already exists or is correct.

Statistical jump model regime classification is shared post-modelling evaluation.
The initial daily UTC diagnostic baseline is implemented with synthetic checks;
market/predictive validation and switching probabilities remain unimplemented.
The 2026-10-31 Phase 3 design record in PROTOCOL.md governs the requested new
standard: diagnosis first, 1D UTC per asset, one maintained statistical-jump script
under the main project's post_modelling_evaluation folder. Legacy jump-model
implementations exist and are audited there; the new baseline explicitly reuses
the two-state numerical solver, without migrating the legacy pipelines. See the
baseline implementation record for its exact dependencies and limits.
Monte Carlo and Kelly share the requested evaluation home,
with explicit reuse/compatibility work before moving existing components.

## Global candle behavior — agreed 2026-10-27

Research data-path clarification, 2026-10-31: the new shared cache/aggregation
path uses `research/observation_cache.py` in the main project (raw validation,
measured 1m cache and larger-timeframe aggregation), followed by the research
CandleContext for closed/available data. `indicator/ohlcv.py` remains a legacy
ORB-consumer module and is not used by this new path; do not silently change its
rounding, side parsing, formulas or callers. Batch observe already uses the shared
cache; statistical-jump evaluation now explicitly integrates it. Other pipelines
still require explicit migration/parity work. See PROTOCOL.md's adapter record
for sparse-minute validation, source bounds, cache provenance and CLI modes.

Use one shared time/data boundary for new candle-based models:
`work/binance_futures_executor/trading_core/candles.py` (`CandleContext`).
Base data timeframe, each indicator's calculation timeframe and the model's
evaluation timeframe are separate explicit configuration. VWAP defaults remain
HLC3/month; its calculation timeframe belongs to the shared context's indicator
specification. Raw indicator functions perform mathematical calculations and
cannot verify the availability of arbitrary DataFrames passed outside this API.

Default sequence: candle closes and becomes available, update indicators using
only data through the evaluation boundary, evaluate the model, then permit
execution at/after the actual decision time using the existing execution method.
An incomplete candle, unavailable higher timeframe, missing input coverage or
unfinished indicator warmup blocks evaluation. Candle labels are opening times,
not availability times. A delayed decision must not consume later candle data
or claim earlier entry eligibility.

The shared context accepts both historical frames and recorded completed-bar
events for research. Recorded events preserve actual availability/receipt; historical
close-time availability is an explicit assumption when metadata is absent.
The research replay signal loader validates timing constraints where timing
evidence exists. Research changes to the shared event validator and paper
execution implementation were removed after this scope clarification. Model logic
remains in its own script; this introduces no strategy entry/exit rule.

See `work/binance_futures_executor/trading_core/README.md` for usage and limits.
Legacy model pipelines have not all been migrated: frozen formula/parity tests
remain unchanged. New research must adopt this entrypoint, and future legacy
migrations within research must be explicit. No deployment migration is implied.

## Order-flow price movement — agreed 2026-10-28

For the new research order-flow interpretations, use open-to-close return only
for the candle's price response:

- Signed return: `r = (close - open) / open`, with a valid positive open.
- Movement magnitude: `abs(r)`. Multiply by 100 only for percentage display.
- Retain the signed return/candle direction separately for comparison with
  delta direction. A zero return is neutral.
- Continue retaining candle high and low in the shared OHLCV data. Do not use
  them, high-to-low range, wicks, or intrabar excursions as inputs or conditions
  in these order-flow interpretations yet.
- Measurements follow the selected interpretation candle timeframe. Changing
  that timeframe requires recomputing measurements from the underlying data.

The first research interpretation classifier is now implemented; the updates
below distinguish agreed labels from initial, unvalidated temporal defaults.
The existing VWAP source configuration, including default HLC3, is unaffected.

### Order-flow interpretation updates — 2026-10-28

The user's intended percentile baseline is the previous N completed candles of
the selected timeframe, default proposal N=10 and configurable, excluding the
current candle. Lower/upper thresholds are the 15th/85th percentiles; the middle
70% is typical. This is an empirical percentile framework, not an assumption of
a Gaussian distribution or a guarantee of future category frequencies. The
implementation uses linear quantile interpolation, strict low/high comparisons,
and treats equality at either threshold as typical.

User-defined rules:

- Price movement magnitude and direction are the primary descriptive reference.
  Preserve a HIGH-expansion flag even when another dimension is typical; volume
  and delta describe the context of that movement. All low/typical/high classes
  refer to the historical percentile baseline, not absolute economic size.
- Absorption and initiative both require HIGH total executed volume. Initiative
  relates high delta magnitude to high price movement aligned with delta;
  absorption relates high delta magnitude to low price movement, regardless of
  whether the small signed price movement aligns with delta. HIGH volume,
  HIGH delta magnitude and HIGH opposing price movement is named opposing
  expansion, now explicitly accepted by the user. A zero movement/delta retains
  neutral direction rather than fabricated alignment.
- Path of least resistance: LOW total volume and HIGH absolute open-to-close
  return, regardless of delta. Preserve price direction and delta evidence as
  separate observations; do not add a hidden delta gate.
- Lack of participation: LOW total volume and LOW absolute open-to-close return,
  regardless of delta. This describes low executed activity and movement, not
  the number of people participating.
- TYPICAL volume receives a typical label under the requested simple primary
  interpretation. This does not erase extreme delta/price measurements, imply
  neutral direction, or equate to all three measurements being typical.
- Aggression and exhaustion are opposite temporal interpretations by the
  user's research convention. Aggression means sustained initiative with
  directionally aligned price/CVD; exhaustion means weakening/contradictory flow
  support as price continues in that direction. Initial operational temporal
  rules are specified below; they are not empirically calibrated. They are not an
  exhaustive pair covering every possible time series.
- The user accepted separate exhaustion subtypes for weakening flow support
  versus opposing CVD. Both temporal interpretations still consider buy volume,
  sell volume, delta and CVD; neither is to be inferred from CVD alone. Their
  initial thresholds and duration are configurable research defaults, not
  validated optimal settings.
- With HIGH volume and TYPICAL delta magnitude, LOW or TYPICAL movement is
  labelled typical. HIGH movement is typical-delta expansion, accepted below.

Additional names accepted by the user on 2026-10-29:

| Volume | Delta magnitude | Movement magnitude | Accepted label |
|---|---|---|---|
| High | Low | Low | High-volume churn |
| High | Low | High | Low-delta expansion |
| High | Typical | High | Typical-delta expansion |
| Low | Any | Typical | Low-volume typical movement |

Alignment is retained but is not an additional gate for these
labels. Churn is a project interpretation, not proof that sides were balanced
or participants were fighting; a low absolute-delta percentile is not a direct
measurement of delta/volume balance. Expansion does not prove which side or
liquidity mechanism caused the movement or that an auction is resolved.

On 2026-10-29 the user accepted TYPICAL as the HIGH-volume classification for
TYPICAL price movement regardless of delta magnitude. This completes the
previously unspecified middle-price row. LOW volume with TYPICAL movement is low-volume typical movement,
distinct from low-movement lack of participation and high-movement path of least
resistance. The user's brief phrase "lack initiative" refers to the low-volume,
low-movement condition subsequently called lack of participation again; keep
that canonical label unless explicitly renamed. Typical-volume primary labels
remain as previously agreed, with price-expansion status retained separately.

Temporal clarification — 2026-10-29:

- The user rejected requiring every candle to be initiative. Typical candles
  may occur between initiative candles while price and CVD remain aligned;
  choose configurable starting parameters that are not excessively restrictive.
- Initial implementation proposal: at least TWO same-direction initiative
  candles within FIVE completed candles, allowing typical candles between them.
  This replaces the earlier strict three-consecutive proposal. Keep the count,
  window and underlying evidence, not just a binary flag. Net price progress
  and CVD change over the assessed sequence must align with its fixed direction;
  no new price-extrema or future-candle requirement is introduced. This loose
  parameter choice is not empirically validated or institutional guidance.
- Weakening-support exhaustion can be supported by declining same-direction
  aggressor volume OR declining positive directional delta. Record independent
  reasons (buy-volume decrease for upward episodes, sell-volume decrease for
  downward episodes, and net-delta weakening); preserve opposing-side volume
  as well. Opposing CVD remains the accepted separate subtype.
- On 2026-10-29 the user explicitly chose SAME-CANDLE confirmation: exhaustion's
  weakening evidence and a body that is NOT in the top 15% expansion category
  (i.e. LOW or TYPICAL magnitude) are evaluated on the same completed candle.
  Historical completed candles still provide the comparison for declining flow;
  no additional next-candle confirmation is required. A small body alone does
  not qualify as exhaustion. The confirmed label becomes available only at/after
  that candle's close and actual data availability, never at its opening time.

Remaining directional/technical specification:

- Separate percentile baseline length N from temporal window length and minimum
  initiative count. The initial loose proposal above uses a 5-candle temporal
  window, distinct from the configurable N=10 percentile baseline.
- The accepted exhaustion subtypes distinguish weakening increments (e.g. delta +100,+60,+20 while CVD still
  rises) from actual opposing CVD movement. For close-based divergence, compare
  a new favorable CLOSE against an earlier favorable CLOSE and compare CVD at
  those same timestamps within one uninterrupted accumulation segment. Do not
  introduce price highs/lows or future-confirmed pivots into this agreed
  open/close-only interpretation.
- With d=+1 for upward price episodes and d=-1 for downward price episodes, use
  d*delta and d*(CVD_end-CVD_start) for alignment. Freeze d over each observed
  episode; do not flip the reference sign on every candle. A negative CVD level
  can still be rising; its absolute level's sign is not current flow direction.
- `opposing_expansion` / flow-price disagreement is an accepted descriptive
  label for the HIGH-volume, HIGH-delta-magnitude, HIGH opposing-movement case;
  it does not establish forced execution, passive control or trapping.

The interpretation names are operational research definitions. They do not
establish causal mechanisms: divergence does not prove exhaustion was caused by
absorption, low volume does not by itself prove thin available liquidity, and
executed prints do not reveal individual participant motives or fuel.

### Second-layer implementation — 2026-10-29

One shared file, `work/binance_futures_executor/indicator/order_flow.py`, contains
all first-version interpretation logic. It calls the global `volume_delta` and
`cumulative_volume_delta` measurements, and consumes the selected closed-candle
timeframe from the existing research `CandleContext`. It is an indicator layer,
not a strategy; it emits no entry/exit decisions or orders. Legacy model
classifications are not migrated or overwritten.

Public entrypoints:

- `interpret_order_flow(context, timeframe="5m", config=...)`: clock-gated
  historical interpretation table; requires the latest expected candle and
  complete supplied base-candle coverage. Historical warmup rows are retained.
- `order_flow_features(candles, config=...)`: pure calculation callback for
  `IndicatorSpec` using already closed `CandleContext` frames. Calling it directly
  does not establish wall-clock availability; do not bypass the context in a
  model/replay.
- `OrderFlowConfig(lookback=10, tail_fraction=0.15, temporal_window=5,
  min_initiative=2)`: configurable initial defaults. Quantiles use only preceding
  N candles, and independently classify total volume, absolute delta and absolute
  open-to-close fractional return. No Gaussian fit, outcome fitting, additional
  indicators, or high/low interpretation is introduced.

Both measured side-volume columns are required for this second layer so the
own-side weakening evidence remains explicit. A delta-only recording cannot
silently skip that reason or substitute candle colour for side classification.
High/low and the underlying measurements are retained in the output, but high,
low, ranges and wicks are not read by the classifier.

Initial temporal rules (explicit implementation choices under the user's
authorization to choose loose defaults):

1. Examine the last `temporal_window` completed candles. All must have valid
   percentile classifications and lie in one UTC CVD day. The default earliest
   complete result needs 15 candles: 10 earlier references plus 5 classified
   observations. After a midnight reset, require a full temporal window again;
   percentile baselines can still use earlier candles from the previous day.
2. Determine reference direction d from the prior candle's close relative to
   the window's first open, and hold that direction fixed for all comparisons
   within this window. A flat reference has d=0 and cannot confirm a temporal
   directional interpretation. This is a rolling comparison direction, not a
   future-confirmed swing/pivot or a new persistent episode engine.
3. Aggression support requires at least `min_initiative` same-direction
   initiative candles; intervening candles can be `typical` or
   `low_volume_typical_movement`. Other labels do not count as a typical
   continuation. Net price movement from the first open to the current close
   and CVD change from immediately before the window through the current candle
   must both align with d. Typical candles can include local pullbacks; net
   alignment, not every candle's sign, is required.
4. Compare current buy and sell volume separately with the immediately prior
   candle. Own-side weakening means buy volume decreases for d=+1 or sell volume
   decreases for d=-1. Net-delta weakening means
   `0 < d*delta_current < d*delta_previous`. Both reasons are stored separately;
   a delta crossing against d is not called weakening *positive* delta.
5. Opposing-CVD evidence compares the current close with the earlier most
   favorable close within the window, and CVD at those exact timestamps. For
   d=+1 require a higher close and lower CVD; for d=-1 require a lower close and
   higher CVD. Ties use the earliest matching reference close. No future pivot
   confirmation or high/low extrema are used.
6. Same-candle exhaustion requires the current close to advance beyond the
   prior close in direction d and the current body to be LOW or TYPICAL. Its
   weakening-support subtype requires own-side weakening OR net-delta weakening;
   its opposing-CVD subtype requires the opposing-CVD evidence above. Both
   subtypes can occur together. A small body alone is insufficient. No extra
   high-volume filter is imposed on temporal exhaustion.
7. Current confirmed exhaustion takes precedence over older aggression support:
   output `temporal_state="exhaustion"` and `aggression=False`, retaining
   `aggression_support` and the other underlying evidence. Otherwise supported
   aggression gives `temporal_state="aggression"`; an evaluated window with no
   confirmed temporal pattern gives `"none"`. Candle label and temporal state
   remain separate, so e.g. an absorption candle can also confirm exhaustion.

Outputs include `candle_label`, independent percentile classes and thresholds,
`high_expansion`, price/delta directions, alignment, side volumes, delta, CVD,
temporal direction/count/reference values, both exhaustion subtype flags, and
separate volume/delta weakening flags. `interpretation_version="order_flow_v1"`
identifies this definition. `base_status`, `temporal_status` and `status` expose
warmup; unavailable numerical temporal values remain NaN during warmup so the
existing `CandleContext.evaluate` blocks model evaluation. Feature availability
is the cumulative maximum of supplied dependency availability, not candle open.

Usage from the executor checkout's Python import path:

```python
from trading_core.candles import CandleContext, IndicatorSpec
from indicator.order_flow import OrderFlowConfig, interpret_order_flow, order_flow_features

config = OrderFlowConfig(lookback=10, temporal_window=5, min_initiative=2)
context = CandleContext(bars, as_of_ms=decision_time_ms, base_timeframe="1m")
history = interpret_order_flow(context, timeframe="5m", config=config)

# In the model's single script, use this alongside other shared indicators:
flow_spec = IndicatorSpec("5m", order_flow_features, {"config": config})
# context.evaluate(model, evaluation_timeframe="5m", indicators={"flow": flow_spec})
```

Validation: 18 interpretation tests cover all 27 primary class combinations,
alignment cases, percentile boundaries, direction mirroring, each independent
weakening reason, opposing CVD, same-candle confirmation, exhaustion precedence,
daily reset/warmup, future-data invariance, high/low independence, freshness and
missing coverage, and integration with the shared context plus global VWAP.
These are behavioral correctness tests, not market-performance validation.

### Shared CVD audit and implementation — 2026-10-28

Search of the current executor checkout found local CVD in
`models/trend_following_preny_profile_15m/runtime/effort_result.py`:
`delta = buy - sell; cvd += delta`, initialized at the Pre-NY model's 09:00
session start. This arithmetic is correct, but the reset and classifications
are model-specific. No standalone CVD helper was found in `indicator/` or
`trading_core/`. The existing legacy model is not migrated or rewritten here.

For candle t, `delta_t = B_t - S_t`, where B and S are executed buy-/sell-aggressor
quantities in the same unit. From an explicit origin a,
`CVD_t = sum(delta_i for i=a..t)`. This matches documented professional-platform
calculations: [Sierra Chart](https://www.sierrachart.com/index.php?page=doc/StudiesReference.php&ID=292)
accumulates ask-minus-bid volume; [Bookmap](https://bookmap.com/knowledgebase/docs/KB-Indicators-CVD)
supports accumulated aggressor flow with configurable origins/resets. These
sources do not certify our six classifications or establish a universal
institutional persistence horizon.

[Binance's official aggTrade schema](https://raw.githubusercontent.com/binance/binance-spot-api-docs/master/rest-api.md)
identifies whether the buyer was maker. For those records, true means the
aggressor sold; false means the aggressor bought. The project's existing bool
side mapping is consistent. Aggregation of same-side executions preserves
quantity-based candle delta when the complete correct records are included.
AggTrade counts do not identify unique participants. These official source
semantics were reviewed for Binance Spot; other feeds/products require their
own documented adapters and compatible volume units.

[TradingView's documented CVD](https://www.tradingview.com/support/solutions/43000725058-cumulative-volume-delta/)
estimates signed flow from lower-timeframe price/volume. We do not reproduce
that estimation; our input must already contain actual aggressor-side volume
or explicitly supplied measured delta. Ordinary OHLCV cannot recover true CVD.

New shared implementation: `work/binance_futures_executor/indicator/cvd.py`,
providing `volume_delta(bars)` and `cumulative_volume_delta(bars, reset="session")`.
The latter returns candle-close CVD with the input timezone-aware chronological
index. The user selected daily 00:00 UTC reset as the default; display timezone
does not change this boundary. Optional `reset="continuous"` accumulates from
the first supplied candle. Neither mode certifies that the initial supplied
history is complete. Reset boundaries must not be crossed by divergence comparisons.
This indicator has no future outcomes, classification thresholds, trade signals,
exchange connection or deployment integration.

The research `CandleContext` now validates/preserves delta and any supplied
buy/sell volume, summing them into the selected candle timeframe. It previously
discarded those optional fields during resampling. Never average delta or sum
CVD levels when forming larger candles: sum delta and then accumulate it. Given
identical complete inputs and an identical origin/reset, the final 1m/5m CVD
values agree at common candle boundaries (up to floating-point precision).

Checks cover signed quantities, total/side identities, missing data, reset/index
alignment, opposing candle colour, direction mirroring, overflow, timeframe
reaggregation and the existing true-bool aggTrade-to-candle path. Ten CVD tests
pass. A deterministic 100-observation result is compared with an independent
60-digit Decimal sum at rtol=1e-12, atol=1e-10; these are test-specific tolerances.

Limits: no real-symbol feed/platform parity or historical file integrity audit
was performed. Data deduplication, gaps, resets and units remain explicit source
responsibilities; the research context blocks observed missing candle coverage.
Some legacy loaders coerce maker flags with `astype(bool)`/`bool(value)`, which
is unsafe for unparsed text such as `"false"`; this audit's source test uses
genuine booleans and does not certify arbitrary legacy loader inputs. Existing
candle export rounds some fields to 8 decimals, so pre-rounded input can limit
accuracy or fail strict side-total checks; the CVD helper adds no rounding.
The helper computes CVD closes only; it cannot reconstruct intrabar CVD extrema
from final per-candle side totals.

## Current task: global VWAP

Related global technical-indicator standard: see `TECHNICAL_INDICATOR_STANDARD.md`
(2026-10-29) for SMA/EMA/RMA/WMA, Wilder ATR, DMI/ADX, precise seeds/warmup and
independent native-library reference tests. Canonical research APIs live in
separate executor `indicator/moving_average.py`, `indicator/atr.py` and
`indicator/adx.py` modules; legacy paths retain their old formulas.

The proposed strategy is mean reversion by VWAP. Entry/exit rules have not yet
been specified. Implement the shared indicator first, without inventing a model.

Existing implementation found in `work/binance_futures_executor/indicator/vwap.py`:
`vwap(price, volume, group)`, `vwap_std`, and `vwap_bands`. An existing consumer is
`models/orb/scripts/observe_vwap_mr_distribution.py`. Other checkout copies also
contain this module; this change extends only the executor checkout, without
replicating it into other copies. The audit below records a correction to the
shared standard-deviation helper that changes historical band/z-score results.

New API in that same module: `anchored_vwap(bars, source="hlc3",
anchor_period="month", timezone="UTC")`. Callers import it from
`indicator.vwap`; strategies must not duplicate its calculations.

- Sources: `open`, `high`, `low`, `close`, `hl2`, `hlc3`, `ohlc4`.
  Default: `hlc3`. Composite sources are arithmetic means of their named columns.
- Anchors: `session`, `week`, `month`, `quarter`, `year`, `decade`.
  Default: `month` (monthly), as requested on 2026-10-27. Reset at the first
  candle on/after the first of each calendar month, 00:00 UTC by default.
- User-confirmed session boundary: daily 00:00 UTC. Optional timezone changes
  the local calendar boundaries. Session is a calendar day, with no exchange
  calendar or trading-hours filter. Week starts Monday, quarter starts
  Jan/Apr/Jul/Oct, year starts January 1, decade starts in years divisible by 10.
- Input: one instrument, chronological unique timezone-aware DatetimeIndex
  representing candle opens, required source columns, and nonnegative base
  `volume`. Missing/nonfinite input is rejected. Never mix instruments or
  substitute quote turnover for base volume.
- Output: a Series named `vwap`, preserving the input index. Within each anchor,
  VWAP = cumulative(source * volume) / cumulative(volume). Before any positive
  volume, output is NaN; later zero-volume candles retain the prior VWAP.
- Computation is causal through the current supplied candle. A finalized candle's
  high/low/close and volume are only known at its close; a strategy cannot trade
  earlier using them. An incomplete first anchor starts from the first available
  candle, not the true anchor opening; load sufficient history when required.
- `vwap_std` now calculates volume-weighted population standard deviation of
  source prices around the current anchor VWAP. Bands use VWAP +/- multiplier
  times that standard deviation. This defines a statistic, not an entry rule or
  a claim of TradingView/Sierra band equivalence or Gaussian coverage.

Example (from the executor checkout's Python import path):

```python
from indicator.vwap import anchored_vwap

bars["vwap"] = anchored_vwap(bars)  # hlc3, monthly, UTC
weekly = anchored_vwap(bars, source="ohlc4", anchor_period="week")
```

## VWAP logic audit — 2026-10-27

### Definition and conclusion

For executed trades, VWAP through time t is `sum(p_i * q_i) / sum(q_i)`
within the selected window. [IBKR's definition](https://www.interactivebrokers.com/campus/glossary-terms/volume-weighted-average-price-vwap/)
uses traded dollar value divided by share volume. This is an execution benchmark
definition; it does not require monthly or HLC3 configuration.

For the requested candle indicator we use `sum(source_i * volume_i) /
sum(volume_i)`. Default source is `(high + low + close) / 3`. This agrees with
the published [TradingView candle VWAP formula](https://www.tradingview.com/support/solutions/43000502018-volume-weighted-average-price-vwap/).
The arithmetic and reset logic are appropriate for this defined indicator;
calling it an institutionally certified or exact transaction benchmark would
overstate what was verified.

HLC3 cannot recover how quantity was distributed inside a candle. For example,
trades 9 units at 100 and 1 at 200 give trade VWAP 110, whereas candle HLC3 is
166.6667 when the last trade is 200. More decimal places do not fix that data
loss. Lower-timeframe candles may reduce aggregation error but do not guarantee
an error bound. [Sierra Chart's documentation](https://www.sierrachart.com/index.php?page=doc/StudiesReference.php&ID=108)
also explains why bar-based VWAP varies by chart timeframe and recommends
underlying tick data for maximum accuracy.

The existing low-level `vwap(price, volume, group)` can calculate actual trade
VWAP from actual trade prices and quantities with caller-supplied anchor labels.
For linear spot/quote-margined instruments, complete accurate quote turnover
and base volume also permit `cumulative(quote turnover) / cumulative(base volume)`
at interval boundaries, provided no interval crosses an anchor boundary.
Never use quote volume as the weight in `source * volume`. Binance's
[official kline schema](https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md#klinecandlestick-streams-for-utc)
distinguishes base volume, quote volume, and whether a candle has closed.
These units must be explicitly adapted for inverse or other contract types.
There is no automatic substitution of trade VWAP for a selected candle source.

### Findings and repairs

- Monthly default implemented, with tests spanning a daily boundary without a
  reset and the following monthly boundary with a reset.
- Low-level inputs previously relied on pandas' implicit index alignment.
  Mismatched index order, missing group labels, negative/nonfinite quantity or
  price, and float64 accumulation overflow now fail explicitly. If a symbol
  column is provided, mixed/missing instruments are rejected.
- The old `vwap_std` accumulated `q_i * (p_i - VWAP_i)^2`. This is a changing-mean
  residual statistic, not the volume-weighted population variance
  `sum(q_i * (p_i - VWAP_t)^2) / sum(q_i)` at time t. It is replaced with weighted
  Welford increments, which avoid subtracting large raw second moments.
- Example: prices 10, 20 with weights 1, 3 give VWAP 17.5 and population
  standard deviation sqrt(18.75) = 4.330127. The previous helper returned
  2.165064. Existing ORB research calling this helper will therefore have
  different bands, z-scores, and potentially observations/signals when rerun.
  No old output files were rewritten. Do not compare old/new results as though
  they used the same band definition. No universal cross-platform band
  equivalence is asserted: platforms offer different band definitions.
- Band inputs now reject mismatched indexes, negative/infinite std, and
  negative/nonfinite multipliers. Zero-volume warmup remains undefined (NaN).

### Validation and limits

Run from `work/binance_futures_executor`:
`python -m unittest discover -s tests -p test_vwap_indicator.py -v`.
Fifteen tests pass, including all sources/anchors, UTC and timezone boundaries,
zero-volume behavior, causality, invalid input, the standard-deviation repair,
and narrow dispersion at a large price level. An independent 60-digit Decimal
reference checks every cumulative VWAP and population std in a deterministic
64-observation, two-group case with zero-volume observations. Comparison
tolerances: VWAP rtol 1e-14 / atol 1e-10, std rtol 1e-11 / atol 1e-9. These are
test-specific tolerances, not guaranteed errors for arbitrary market data.

Not verified: live feed completeness, real-symbol exchange/TradingView parity,
trade corrections, duplicate trade IDs, or downstream research performance.
No market dataset was fetched for this audit. Float64 is used without output
rounding; it is not exact decimal arithmetic. The caller must provide complete
history from the anchor, correct instrument/venue and volume units, completed
candles for close-based decisions, and bars that do not straddle reset
boundaries. Missing intervals and an incomplete initial period cannot be
detected from this API alone; no missing volume is invented. Calendar grouping
does not implement an exchange holiday/session calendar. No data loader,
execution engine, strategy entry rule, or historical result was changed.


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


## Pre-NY/indicator migration precedence — 2026-11-01

Maintained Pre-NY research family: model_development/models/
trend_following_preny_profile_15m/strategy.py, one decision/calibration script and
one full-history RULES.md. The global Phase 2 runner calls prepare_backtest; HYPE
C1 remains the supported frozen configuration. No new Phase 1 or ETH/BNB adapter.
Shared standard APIs now use indicator.research.moving_average / atr / adx /
order_flow; trend is optional composition. Keep Pre-NY's legacy ATR unchanged.
Old models/runtime/indicators/tests remain frozen compatibility evidence; all live
sources and artifacts stay intact. See newest canonical PROTOCOL.md record.
