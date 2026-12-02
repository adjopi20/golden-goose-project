## VWAP untuk riset

Gunakan `indicator/research/vwap.py` untuk VWAP pada candle riset.
Rumusnya jumlah harga × volume dibagi jumlah volume. Input default HLC3,
anchor bulanan dan timezone UTC. Anchor session default reset pukul 00:00 UTC.
Fungsi anchor mendukung open, high, low, close, HL2, HLC3 dan OHLC4 serta anchor
session, week, month, quarter, year dan decade. Model memilih setting yang
didukung, timeframe dan cutoff sesuai aturan keputusan.

Mean Reversion memakai statistik anchor dan deviasi populasi berbobot dari
modul ini. Burst memilih batas window rolling atau anchor, lalu meminta nilai
VWAP dari modul yang sama. Candle yang belum tersedia dan cakupan warm-up
ditangani oleh pemanggil sesuai clock dan aturan strategi. Hasil tidak tersedia
ketika volume total window nol. Implementasi `indicator/vwap.py` mencatat
metode historis, termasuk deviasi legacy. Kode dan bukti riset lama tetap
dirujuk menurut versi asalnya.

# Standard research technical indicators — 2026-10-29

Canonical home update, 2026-11-01: standard modules now live in main-project
indicator/research/. Import moving_average from indicator.research.moving_average,
average_true_range from indicator.research.atr, directional_movement_index from
indicator.research.adx, and optional technical_indicators from indicator.research.trend.
The old executor paths below are frozen compatibility history; formulas and
wilder_talib_seed_v1 are unchanged. Legacy short-name helpers remain separate.

Status: implemented and tested, convention `wilder_talib_seed_v1`.
Scope: research, backtesting/replay and observation only. This document does not
define a deployment protocol, certify institutional use, establish profitable
thresholds, or migrate historical strategies.

## Shared implementation and compatibility

Different indicators have separate reusable implementation files, as clarified
by the user on 2026-10-29. All paths below are under
`work/binance_futures_executor/indicator/`:

- `moving_average.py`: the SMA/EMA/RMA/WMA family.
- `atr.py`: true range and Wilder ATR.
- `adx.py`: ADX and its required DMI calculations; reuses true range without
  calculating ATR or any MA.
- `_common.py`: shared input validation, period checks and seeded smoothing.
- `trend.py`: historical compatibility functions/exports and the optional
  composition callback. It contains no duplicate standard-indicator formulas.

An indicator is independently selectable/configurable; its warmup is not tied
to unrelated indicators. The one-script rule applies to a model's decision flow,
not to bundling distinct indicators. New research uses these APIs:

| Indicator | Canonical research API | Default / convention |
|---|---|---|
| MA / SMA | `moving_average(series, window=20, method="sma")` | N equally weighted observations |
| EMA | `moving_average(series, window=20, method="ema")` | alpha=2/(N+1), SMA seed |
| Wilder RMA / SMMA | `moving_average(series, window=20, method="rma")` | alpha=1/N, SMA seed |
| Linear WMA | `moving_average(series, window=20, method="wma")` | weights 1..N, oldest to newest |
| True range | `candle_true_range(high, low, close)` | First row undefined without previous close |
| ATR | `average_true_range(high, low, close, window=14)` | Wilder recurrence, N valid TR seed |
| ADX and DMI | `directional_movement_index(high, low, close, window=14)` | +DI, -DI, DX and ADX; seed convention below |
| Candle callback | `technical_indicators(bars, ma_window=20, ma_method="ema", atr_window=14, adx_window=14)` | Close-based MA plus ATR and DMI |

Import the APIs from `indicator.moving_average`, `indicator.atr` and
`indicator.adx` respectively. The previous standard imports from `indicator.trend`
are compatibility exports of the exact same functions, not parallel formulas.

The unqualified term MA means SMA in the standalone MA API; the optional bundle's MA is
explicitly configurable and defaults to EMA. Periods are counts of selected
calculation candles, not assumed days. Moving averages and volatility/trend
indicators continue across days without the CVD daily reset. For another MA
source, pass that measured Series to `moving_average`; the bundle uses close.

Existing short-name `sma`, `ema`, `atr`, `adx`, `true_range`, GMMA, Keltner and
z-score entrypoints retain their historical behavior for existing consumers.
In particular, `apps/orb_live_agent/.../regime/slow_cycle.py` imports some of them.
Frozen `trading_core/indicators.py` hourly/15m calculations also retain their
existing formulas and parity fixtures. These are legacy compatibility paths,
not interchangeable standard APIs. New research must opt into the canonical
APIs above; do not silently compare old/new runs as one unchanged experiment.

## Audit findings

- Legacy EMA starts from the first supplied value, whereas the frozen 15m
  implementation uses an SMA seed. Their early outputs differ by design.
- Legacy ATR also starts recursion immediately from the first bar's H-L value;
  the standard API excludes the no-previous-close row and explicitly seeds N TRs.
- Legacy ADX starts both smoothing stages early and leaves flat-market divisions
  undefined. The standard API specifies directional-movement competition,
  initialization, warmup and zero denominators.
- Legacy hourly and 15m functions have different smoothing/partial-coverage
  conventions. They were inventoried but not rewritten in this research task.
- SMA's existing equal-weight formula is appropriate, but the new standard API
  additionally validates input and period/index consistency.

## Formula and initialization contract

SMA is the mean of the most recent N observations. For EMA and RMA, seed at the
mean of the first N observations, then use `M_t=(1-alpha)*M_(t-1)+alpha*x_t`.
WMA divides the sum of increasing 1..N weighted observations by N(N+1)/2.
Period 1 is the identity for all supported MA methods. These definitions follow
the documented [SMA](https://www.fidelity.com/learning-center/trading-investing/technical-analysis/technical-indicator-guide/sma)
and [EMA](https://www.fidelity.com/learning-center/trading-investing/technical-analysis/technical-indicator-guide/ema)
formulas, with seed behavior made explicit for this project.

TR is `max(H-L, abs(H-previous C), abs(L-previous C))`. The first supplied candle
has undefined TR. ATR first averages the next N valid TRs, then uses
`ATR_t=((N-1)*ATR_(t-1)+TR_t)/N`. See [Fidelity ATR](https://www.fidelity.com/learning-center/trading-investing/technical-analysis/technical-indicator-guide/atr)
and [TA-Lib 0.6.4 ATR source](https://raw.githubusercontent.com/TA-Lib/ta-lib/v0.6.4/src/ta_func/ta_ATR.c).
This is an explicit convention; platforms that include first-bar H-L or use
another smoother need not match early values.

DMI compares `up=H_t-H_(t-1)` with `down=L_(t-1)-L_t`. +DM is up only when up is
positive and strictly greater than down; -DM is down only when down is positive
and strictly greater than up. Equal competing moves give both zero. The
smoothed DM/TR ratios yield +DI/-DI; DX is 100 times their absolute difference
divided by their sum. ADX is Wilder-smoothed DX, seeded from its first N values.
The precise implementation seeds smoothed TR and DM sums with observations
1..N-1, performs the first Wilder update at N, and seeds ADX from DX at
N..2N-1. This fixes the otherwise ambiguous first output convention against
[TA-Lib 0.6.4 ADX source](https://raw.githubusercontent.com/TA-Lib/ta-lib/v0.6.4/src/ta_func/ta_ADX.c).
No historical integer rounding is applied.

Zero TR produces zero DI, and zero combined DI produces zero DX. We use exact
zero checks, preserving price-scale invariance for small quoted instruments.
TA-Lib 0.6.4 has fixed epsilon checks in this path, so its tiny-price degeneracy
is not copied; do not claim bit-identical outputs for arbitrary scales. The
[newer TA-Lib source](https://raw.githubusercontent.com/TA-Lib/ta-lib/main/src/ta_func/ta_ADX.c)
also documents a fix for small-price true-range comparisons. ADX expresses
strength and has no price-direction sign; use the separate DI values as needed.

Minimum history, with unstable-period extension set to zero:

| Output | First valid zero-based index | Required candles |
|---|---|---|
| SMA/EMA/RMA/WMA(N) | N-1 | N |
| TR | 1 | 2 |
| ATR(N) | N | N+1 |
| +DI/-DI/DX(N) | N | N+1 |
| ADX(N) | 2N-1 | 2N |

These are the first mathematically defined values, not a promise of convergence
from arbitrary truncated histories. Recursive indicators retain initialization
memory; fix the data origin and provide sufficient prior history for comparable
runs. There is no universally correct extra burn-in length. TA-Lib documents
this distinction in its [unstable-period discussion](https://ta-lib.github.io/d_api/ta_setunstableperiod.html).

## Data and candle behavior

Series must be finite, uniquely indexed and ascending. H/L/C must share exactly
the same ordered index and valid geometry. Invalid periods, missing/nonfinite
observations and mismatches fail rather than silently aligning or filling them.
Short input returns NaN during warmup; empty input returns empty output. MA/ATR
periods support integers 1..100000; DMI/ADX requires at least 2. The raw math APIs
do not know the decision clock. Use the shared context for models/replay:

```python
from trading_core.candles import CandleContext, IndicatorSpec
from indicator.moving_average import moving_average
from indicator.atr import average_true_range
from indicator.adx import directional_movement_index

context = CandleContext(bars, as_of_ms=decision_time_ms, base_timeframe="1m")
specs = {
    "ema": IndicatorSpec("15m", lambda b: moving_average(b.close, 200, method="ema")),
    "atr": IndicatorSpec("1h", lambda b: average_true_range(b.high, b.low, b.close, 14)),
    "adx": IndicatorSpec("15m", lambda b: directional_movement_index(b.high, b.low, b.close, 14).adx),
}
result = context.evaluate(model, evaluation_timeframe="15m",
                          indicators=specs)  # Include only indicators this model needs.
```

Each selected callback has its own period, timeframe and warmup. NaN warmup
blocks evaluation for requested indicators only. An ATR-only model does not
wait for an unrequested EMA200 or ADX. If a model explicitly wants all of them,
`indicator.trend.technical_indicators` remains an optional composition callback
returning `ma`, `atr`, `plus_di`, `minus_di`, `dx`, `adx` and the convention ID.
No resampling occurs inside the formulas; the context supplies the selected
completed timeframe and rejects missing candle coverage. ATR/ADX use H/L/C
by definition; this does not add high/low to the order-flow interpretation rules.

## Independent reference and tests

For validation only, pinned TA-Lib Python 0.6.8 was installed into ignored
`work/binance_futures_executor/tmp/indicator_reference_dependencies/`. Its linked
C library reports 0.6.4. No project runtime dependency or requirements file was
changed. Default compatibility=0 and unstable periods=0 were checked.

`tests/fixtures/technical_talib_0_6_8.json` stores native reference outputs for a
deterministic 96-candle series containing price gaps, at periods 3, 14 and 20.
It includes inputs, versions and expected SMA/EMA/WMA/TR/ATR/+DI/-DI/DX/ADX values
including missing-value masks. `tests/test_standard_technical_indicators.py`
contains the explicit regeneration function; regular tests do not import TA-Lib.
Reference comparisons use rtol=1e-12 and atol=1e-10, not bit equality.

Fourteen tests cover native-library parity across periods, independent hand
calculations, exact warmup lengths, period-one identities, flat/equal-DM markets,
up/down symmetry, scale invariance, causality, invalid/short/empty inputs,
context timeframe/warmup integration, independent selection/warmup, compatibility
exports and legacy frozen-formula preservation. The module split retains the
same formulas and native-reference outputs; the reference fixture is unchanged.
Run from the executor checkout:

`python -W error -m unittest discover -s tests -p test_standard_technical_indicators.py -v`

Not verified: real-symbol data quality, chart-platform/feed parity, performance
of strategies using these values, every legacy helper, or a deployment engine.
Native-reference parity at selected periods/data is evidence for those cases,
not certification by an institution or equivalence to every platform default.
