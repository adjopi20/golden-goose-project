"""Fade a move from within the rolling value area to one of its edges."""

from collections import deque
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from inspect import getfile
import json
from math import isclose, isfinite
from pathlib import Path
from statistics import median

import numpy as np
import pandas as pd

from indicator.volume_profile import build_basic_volume_profile
from indicator.research import _common
from indicator.research.atr import average_true_range
from indicator.research.moving_average import moving_average
from model_development.observation_cache import aggregate_candles, source_identity
from model_development.research_storage import RunBusy, digest, exclusive_lock, physical_path, read_json_file, write_json_atomic
from utils.closed_candle_context import CandleContext, timeframe_ms


HOUR = timeframe_ms("1h")
DAY = 24 * HOUR
DISTANCE_ATR_BARS = 14
EMA_SLOPE_BARS = 200
SUPPORTS_RAW_BACKTEST = True
TP_ATR_BANDS = {
    "0.5-1": (0.5, 1.0), "0.5-1.5": (0.5, 1.5), "0.5-2": (0.5, 2.0),
    "0.5-3": (0.5, 3.0), "1-2": (1.0, 2.0),
}
SL_ATR_BANDS = {"1-2": (1.0, 2.0), "1+": (1.0, float("inf"))}
LANE = "rolling_volume_profile"
DAILY_ENTRY_LIMITS = {"1x": 1, "2x": 2, "4x": 4, "unlimited": None}


@dataclass(frozen=True)
class Config:
    lookback_bars: int = 200
    profile_bins: int = 50
    value_area_fraction: float = 0.70
    stop_buffer_fraction: float = 0.001
    episode_policy: str = "legacy"
    recent_bars: int = 24
    entry_mode: str = "touch"
    confirmation_hours: int = 1
    horizon_hours: int = 24
    daily_entry_profile: str | None = None
    target_mode: str = "poc"
    stop_mode: str = "profile"
    reward_risk: float = 1.0
    max_poc_distance: float | None = None
    max_fee_r: float | None = None
    max_fee_tp: float | None = None
    tp_atr_band: str = "off"
    sl_atr_band: str = "off"
    ema_slope_filter: bool = False
    minimum_stop_to_target: float = 1.0
    min_extreme_stop_to_target: float | None = None
    max_holding_hours: int | None = None
    # The GUI's maximum SL/TP is stored as its reciprocal, minimum reward/risk.
    min_reward_risk: float | None = None
    # Legacy CLI grids retain the daily ATR filter.
    atr_filter: str = "off"
    base_timeframe: str = field(default="1m", init=False)
    calculation_timeframe: str = "1h"
    evaluation_timeframe: str = field(default="trade", init=False)
    observation_window: dict | None = None

    def __post_init__(self):
        if type(self.ema_slope_filter) is not bool:
            raise ValueError("EMA 200 slope filter must be a boolean")
        if self.tp_atr_band not in ("off", *TP_ATR_BANDS) or self.sl_atr_band not in ("off", *SL_ATR_BANDS):
            raise ValueError("Invalid TP/SL distance band for ATR(14) 1H")
        if self.max_holding_hours is not None and (type(self.max_holding_hours) is not int
                                                   or self.max_holding_hours not in (24, 48)):
            raise ValueError("Maximum holding must be Off, 24 or 48 hours")
        minimum = self.minimum_stop_to_target
        if type(minimum) not in (int, float) or minimum not in (.8, 1., 1.2, 1.5):
            raise ValueError("Minimum stop-to-target multiplier must be 0.8, 1, 1.2 or 1.5")
        structural_minimum = self.min_extreme_stop_to_target
        if structural_minimum is not None and (type(structural_minimum) not in (int, float)
                                               or structural_minimum not in (1., 1.2, 1.5)):
            raise ValueError("Structural stop-to-target filter must be Off, 1, 1.2 or 1.5")
        if self.min_extreme_stop_to_target is not None and self.stop_mode != "attempt_extreme":
            raise ValueError("Structural stop ratio filter requires the attempt extreme stop")
        if self.max_fee_tp is not None and (type(self.max_fee_tp) not in (int, float)
                or not 0 <= self.max_fee_tp <= 1):
            raise ValueError("Maximum fee/TP must be a fraction from zero to one, or None for Off")
        if self.min_reward_risk is not None and (type(self.min_reward_risk) not in (int, float)
                or not isfinite(self.min_reward_risk) or self.min_reward_risk <= 0):
            raise ValueError("Minimum reward/risk must be positive and finite, or None for Off")
        if self.atr_filter not in ("off", "p15_p85"):
            raise ValueError("ATR filter must be off or p15_p85")
        if self.max_fee_r is not None and (type(self.max_fee_r) not in (int, float)
                or not isfinite(self.max_fee_r) or self.max_fee_r < 0):
            raise ValueError("Maximum fee/R must be nonnegative and finite, or None for Off")
        if self.calculation_timeframe not in ("1h", "15m"):
            raise ValueError("Interval bar must be 1h or 15m")
        if self.stop_mode in ("attempt_extreme", "attempt_extreme_minimum") and self.entry_mode != "extreme":
            raise ValueError("Attempt extreme stop requires the extreme mechanism")
        if self.entry_mode == "extreme" and (self.stop_mode == "profile" or self.target_mode == "1r"):
            raise ValueError("Extreme requires an attempt extreme or ratio stop and a profile target")
        for count in (self.lookback_bars, self.profile_bins):
            if type(count) is not int or count < 1:
                raise ValueError("Profile window and bin count must be positive integers")
        if self.episode_policy not in ("legacy", "episodes") or self.entry_mode not in ("touch", "reentry", "extreme"):
            raise ValueError("Invalid episode policy or entry mode")
        if any(type(n) is not int or n < 1 for n in (self.recent_bars, self.confirmation_hours, self.horizon_hours)):
            raise ValueError("Observation windows must be positive integer hours")
        if self.daily_entry_profile is not None and self.daily_entry_profile not in DAILY_ENTRY_LIMITS:
            raise ValueError("Daily trade limit must be 1x, 2x, 4x or unlimited")
        if self.target_mode not in ("poc", "opposite_va", "1r"):
            raise ValueError("Target mode must be poc, opposite_va or historical 1r")
        if self.stop_mode not in ("profile", "reward_risk", "attempt_extreme", "attempt_extreme_minimum"):
            raise ValueError("Invalid stop mode")
        if type(self.reward_risk) not in (int, float) or not isfinite(self.reward_risk) or self.reward_risk <= 0:
            raise ValueError("Reward/risk must be positive and finite")
        if self.stop_mode == "reward_risk" and self.target_mode == "1r":
            raise ValueError("Reward/risk stop requires a profile target")
        if self.max_poc_distance is not None and (type(self.max_poc_distance) not in (int, float)
                                                  or not 0 <= self.max_poc_distance < 1):
            raise ValueError("Maximum POC distance must be zero (off) or a fraction below one")
        if self.entry_mode != "extreme" and (self.episode_policy == "episodes" or self.daily_entry_profile is not None) and (self.recent_bars >= self.lookback_bars
                                                  or self.confirmation_hours > self.horizon_hours):
            raise ValueError("Recent profile must be shorter and confirmation cannot exceed horizon")
        if self.daily_entry_profile is None and self.episode_policy == "legacy" and self.entry_mode == "reentry":
            raise ValueError("Reentry requires episode observation")
        if (type(self.value_area_fraction) not in (int, float)
                or type(self.stop_buffer_fraction) not in (int, float)
                or not 0 < self.value_area_fraction <= 1 or not 0 <= self.stop_buffer_fraction < 1):
            raise ValueError("Invalid value area or stop buffer fraction")

    @property
    def uses_hourly_atr_gate(self):
        return self.tp_atr_band != "off" or self.sl_atr_band != "off"

    def warmup_start_ms(self, start_ms):
        interval = timeframe_ms(self.calculation_timeframe)
        warmup_bars = max(self.lookback_bars, EMA_SLOPE_BARS + 1) if self.ema_slope_filter else self.lookback_bars
        profile_start = start_ms - warmup_bars * interval
        if self.uses_hourly_atr_gate:
            profile_start = min(profile_start, start_ms//HOUR*HOUR-DAY)
        if self.atr_filter == "off":
            return profile_start
        # 15 daily candles seed ATR(14), then 14 more provide the reference and current ATR.
        return min(profile_start, start_ms//DAY*DAY-29*DAY)


class RollingVolumeProfile:
    needs_observation_prints = True
    supports_raw_backtest = True
    submodels = (LANE,)

    def __init__(self, config):
        self.config = config
        self.pending = {}
        self.positions = {}
        self.position_blocks = []
        self.records = {LANE: []}
        self.signals = {}
        self.episode = None
        self.observation_diagnostics = {"episodes": []}
        self.episodes_by_id = {}
        self.daily_windows = {}
        self.daily_start = None
        self.open_trade_window = None
        self.extreme_candidate = None
        self.execution_fees = None
        self.atr_by_day = {}
        self.distance_atr = {}
        self.ema_slope_by_end = {}
        self.entry_geometry = {}

    def configure_execution(self, *, entry_fee_bps, exit_fee_bps):
        rates = (entry_fee_bps, exit_fee_bps)
        if any(type(v) not in (int, float) or not isfinite(v) or not 0 <= v < 10000 for v in rates):
            raise ValueError("Invalid execution fee rates")
        self.execution_fees = rates
        if self.config.max_fee_r is not None:
            self.observation_diagnostics["fee_filter"] = dict(
                max_fee_r=self.config.max_fee_r, entry_fee_bps=entry_fee_bps, exit_fee_bps=exit_fee_bps,
                formula="(entry_fee_bps + exit_fee_bps) / 10000 * entry_price / abs(entry_price - stop)",
                exit_price_assumption="candidate entry price", evaluated=0, rejected=0, rejected_entries=[])
        if self.config.max_fee_tp is not None:
            self.observation_diagnostics["fee_tp_filter"] = dict(
                max_fee_tp=self.config.max_fee_tp, entry_fee_bps=entry_fee_bps, exit_fee_bps=exit_fee_bps,
                formula="(entry_fee_bps * entry_price + exit_fee_bps * target) / 10000 / abs(target - entry_price)",
                exit_price_assumption="target price", evaluated=0, rejected=0, rejected_entries=[])

    def evaluate(self, *args, **kwargs):
        raise ValueError("Rolling Volume Profile requires cached raw-print preparation")

    prepare_observation = evaluate

    def prepare_observation_window(self, start, end, source_start_ms, source_end_ms):
        bounds = [pd.to_datetime(value, utc=True) for value in (start, end)]
        if any(pd.isna(bound) or int(bound.timestamp()*1000) % timeframe_ms(self.config.calculation_timeframe) != 0 for bound in bounds):
            raise ValueError("Declare start and exclusive end at UTC interval boundaries")
        left, right = (int(bound.timestamp() * 1000) for bound in bounds)
        warmup_start = self.config.warmup_start_ms(left)
        if (left >= right or not source_start_ms//DAY <= left//DAY
                <= (right-1)//DAY <= source_end_ms//DAY):
            raise ValueError("UTC observation dates must be within source coverage")
        required_start = warmup_start
        interval = timeframe_ms(self.config.calculation_timeframe)
        first_complete = (source_start_ms + interval - 1)//interval*interval
        warmup_start = max(warmup_start, first_complete)
        window = dict(effective_start_utc=bounds[0].isoformat(),
                      effective_end_exclusive_utc=bounds[1].isoformat(),
                      warmup_start_ms=warmup_start, start_ms=left, end_ms=right,
                      required_warmup_start_ms=required_start,
                      history_shortfall_ms=max(0, source_start_ms-required_start),
                      first_complete_bar_open_ms=first_complete,
                      source_start_ms=int(source_start_ms), source_end_ms=int(source_end_ms))
        self.config = replace(self.config, observation_window=window)
        return window

    def prepare_observation_cached(self, minutes, *, start_ms, as_of_ms, prints, directory, identity):
        # These settings act only at fill. All non-None quotas prepare identical setup windows.
        settings = asdict(self.config)
        for key in ("max_fee_r", "max_fee_tp", "min_reward_risk", "max_poc_distance", "max_holding_hours",
                    "minimum_stop_to_target", "min_extreme_stop_to_target", "tp_atr_band", "sl_atr_band"):
            del settings[key]
        settings["uses_hourly_atr_gate"] = self.config.uses_hourly_atr_gate
        settings["daily_entry_profile"] = self.config.daily_entry_profile is not None
        dependencies = [__file__, _common.__file__, getfile(CandleContext),
                        getfile(build_basic_volume_profile), getfile(average_true_range)]
        if self.config.ema_slope_filter:
            dependencies.append(getfile(moving_average))
        fingerprint = json.dumps(dict(version=1, inputs=identity, settings=settings,
                                      start_ms=start_ms, as_of_ms=as_of_ms,
                                      code=[digest(path) for path in dependencies],
                                      numpy=np.__version__, pandas=pd.__version__), sort_keys=True)
        key = sha256(fingerprint.encode()).hexdigest()
        path = physical_path(directory / f"{key}.json")
        try:
            with exclusive_lock(path.with_suffix(".lock")):
                if path.is_file():
                    try:
                        saved = read_json_file(path)
                        payload = saved["payload"]
                        if (saved["fingerprint"] != fingerprint
                                or sha256(payload.encode()).hexdigest() != saved["sha256"]):
                            raise ValueError("identity/checksum mismatch")
                        state = json.loads(payload)
                    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                        print(f"Prepared setup cache invalid; rebuilding {key}: {error}", flush=True)
                    else:
                        self.signals = {tuple(k) if isinstance(k, list) else k: v for k, v in state["signals"]}
                        self.observation_diagnostics = state["diagnostics"]
                        self.episodes_by_id = {e["setup_id"]: e for e in self.observation_diagnostics["episodes"]}
                        self.daily_windows = {w["start_ms"]: w for w in self.observation_diagnostics.get("trade_windows", [])}
                        self.atr_by_day = {s["available_at_ms"]: s for s in
                                           self.observation_diagnostics.get("atr_filter", {}).get("snapshots", [])}
                        self.distance_atr = dict(state["distance_atr"])
                        self.ema_slope_by_end = dict(state["ema_slope_by_end"])
                        self.entry_geometry.clear()
                        print(f"Prepared setup cache reused: {key}", flush=True)
                        self.observation_diagnostics["prepared_setup_cache"] = dict(key=key, reused=True)
                        return self._prepared_schedule()
                schedule = self.prepare_observation_from_cache(minutes, start_ms=start_ms, as_of_ms=as_of_ms, prints=prints)
                sources = identity["source"]["sources"]
                if source_identity([Path(source["path"]) for source in sources]) != sources:
                    raise ValueError("Raw source changed during setup cache build")
                payload = json.dumps(dict(signals=list(self.signals.items()), diagnostics=self.observation_diagnostics,
                                          distance_atr=list(self.distance_atr.items()),
                                          ema_slope_by_end=list(self.ema_slope_by_end.items())), separators=(",", ":"))
                write_json_atomic(path, dict(fingerprint=fingerprint, payload=payload,
                                             sha256=sha256(payload.encode()).hexdigest()), allow_nan=False)
                print(f"Prepared setup cache built: {key}", flush=True)
                self.observation_diagnostics["prepared_setup_cache"] = dict(key=key, reused=False)
                return schedule
        except RunBusy:
            print(f"Prepared setup cache busy: {key}; preparing independently", flush=True)
            return self.prepare_observation_from_cache(minutes, start_ms=start_ms, as_of_ms=as_of_ms, prints=prints)

    def prepare_observation_from_cache(self, minutes, *, start_ms, as_of_ms, prints):
        window = self.config.observation_window
        if (start_ms, as_of_ms) != (window["start_ms"], window["end_ms"]):
            raise ValueError("Rolling Volume Profile requires contiguous source coverage")
        warmup = window["warmup_start_ms"]
        timeframe = self.config.calculation_timeframe
        bars = aggregate_candles(minutes, timeframe, warmup, as_of_ms, allow_empty=True)
        hours = bars.copy()
        hours["timestamp_ms"] = hours.index.as_unit("ms").asi8
        hours["end_ms"] = hours.timestamp_ms + timeframe_ms(timeframe)
        prices_by_hour = deque(maxlen=self.config.lookback_bars)
        previous_price = previous_id = None
        self.signals.clear()
        self.episode = None
        self.extreme_candidate = None
        self.observation_diagnostics = {"episodes": []}
        quality = dict(timeframe=timeframe, empty_candles=[], entry_blocked_intervals=[],
                       policy="Entry requires a complete rolling window; raw-print exits continue")
        self.observation_diagnostics["data_quality"] = quality
        self.entry_geometry.clear()
        profile_start = start_ms - self.config.lookback_bars * timeframe_ms(timeframe)
        distance_bars = hours[hours.timestamp_ms >= profile_start]
        if self.config.uses_hourly_atr_gate:
            # Seed the same 1H series for every profile, independent of sweep warm-up.
            first_hour = (window["source_start_ms"] + HOUR - 1)//HOUR*HOUR
            distance_bars = aggregate_candles(minutes, "1h", max(start_ms//HOUR*HOUR-DAY, first_hour),
                                              as_of_ms//HOUR*HOUR, allow_empty=True)
            distance_bars["end_ms"] = distance_bars.index.as_unit("ms").asi8 + HOUR
        self.distance_atr = {}
        for observed in self._observed_runs(distance_bars):
            atr = average_true_range(observed.high, observed.low, observed.close, window=DISTANCE_ATR_BARS)
            self.distance_atr.update({int(end): float(value) for end, value in zip(observed.end_ms, atr)
                                     if isfinite(value) and value > 0})
        self.episodes_by_id.clear()
        self.daily_windows.clear()
        self.daily_start = self.open_trade_window = None
        self._prepare_atr_filter(minutes, start_ms=start_ms, as_of_ms=as_of_ms)
        self._prepare_ema_slope(hours, start_ms)
        daily = self.config.daily_entry_profile is not None
        if daily:
            self.observation_diagnostics["trade_windows"] = []
        group, _ = prints.first(warmup)
        group_loaded = None

        for bar in hours.itertuples():
            observed = isfinite(bar.open)
            complete_profile = (len(prices_by_hour) == self.config.lookback_bars
                                and all(hour is not None for hour in prices_by_hour))
            if bar.timestamp_ms >= start_ms and (not observed or not complete_profile):
                blocked = quality["entry_blocked_intervals"]
                if blocked and blocked[-1]["end_exclusive_ms"] == bar.timestamp_ms:
                    blocked[-1]["end_exclusive_ms"] = int(bar.end_ms)
                else:
                    blocked.append(dict(start_ms=int(bar.timestamp_ms), end_exclusive_ms=int(bar.end_ms),
                                        reason="empty candle or incomplete rolling profile"))
            if not observed:
                quality["empty_candles"].append(dict(start_ms=int(bar.timestamp_ms),
                    end_exclusive_ms=int(bar.end_ms), reason="no aggTrades observed in this candle"))
                prices_by_hour.append(None)
                previous_price = None
                self.extreme_candidate = None
                if self.episode is not None:
                    self._finish_episode(int(bar.timestamp_ms))
                continue
            tick_parts, price_parts, qty_parts, id_parts = [], [], [], []
            while group < len(prints.groups) and prints.groups[group][2] < bar.end_ms:
                if group != group_loaded:
                    group_stamps, group_prices, group_ids = prints.arrays(group)
                    source, index, _, _ = prints.groups[group]
                    group_qty = source.read_row_group(index, columns=["qty"])["qty"].combine_chunks().to_numpy()
                    group_loaded = group
                first, last = np.searchsorted(group_stamps, [bar.timestamp_ms, bar.end_ms])
                if first < last:
                    tick_parts.append(group_stamps[first:last])
                    price_parts.append(group_prices[first:last])
                    qty_parts.append(group_qty[first:last])
                    id_parts.append(group_ids[first:last])
                if prints.ends[group] >= bar.end_ms:
                    break
                group += 1

            if not tick_parts:
                raise ValueError("Missing raw prices in a required profile bar")
            ticks, prices, qty, ids = (np.concatenate(parts) for parts in
                                       (tick_parts, price_parts, qty_parts, id_parts))
            if ((previous_id is not None and int(ids[0]) != previous_id + 1)
                    or np.any(np.diff(ids) != 1)):
                raise ValueError("Rolling Volume Profile cannot bridge a raw aggTrade ID gap")
            if bar.timestamp_ms >= start_ms and complete_profile:
                profile = build_basic_volume_profile(pd.DataFrame({
                    "price": np.concatenate([hour[0] for hour in prices_by_hour]),
                    "qty": np.concatenate([hour[1] for hour in prices_by_hour]),
                }), n_bins=self.config.profile_bins, value_area_pct=self.config.value_area_fraction)
                if self.config.entry_mode == "extreme":
                    self._schedule_extreme(bar.timestamp_ms, profile, previous_price, ticks, prices, ids)
                elif self.config.episode_policy == "episodes" or daily:
                    recent = list(prices_by_hour)[-self.config.recent_bars:]
                    recent_prices = np.concatenate([hour[0] for hour in recent])
                    recent_qty = np.concatenate([hour[1] for hour in recent])
                    short_profile = build_basic_volume_profile(pd.DataFrame({"price": recent_prices, "qty": recent_qty}),
                        n_bins=self.config.profile_bins, value_area_pct=self.config.value_area_fraction)
                    self._observe_hour(bar.timestamp_ms, profile, short_profile, recent_prices, recent_qty,
                                       previous_price, ticks, prices, ids)
                else:
                    self._schedule_crossings(bar.timestamp_ms, profile, previous_price, ticks, prices, ids)
                if daily and self.config.entry_mode != "extreme":
                    self._schedule_daily_crossings(bar.timestamp_ms, profile, previous_price,
                                                   ticks, prices, ids, prints, as_of_ms)
            levels, inverse = np.unique(prices, return_inverse=True)
            prices_by_hour.append((levels, np.bincount(inverse, weights=qty)))
            previous_price = float(prices[-1])
            previous_id = int(ids[-1])
        if self.episode is not None:
            self._finish_episode(as_of_ms)
        self.signals = {key: signal for key, signal in self.signals.items()
                        if not any(block["start_ms"] <= signal["entry_eligible_timestamp_ms"] < block["end_exclusive_ms"]
                                   for block in quality["entry_blocked_intervals"])}
        for block in quality["entry_blocked_intervals"]:
            first = pd.to_datetime(block["start_ms"], unit="ms", utc=True).isoformat()
            last = pd.to_datetime(block["end_exclusive_ms"], unit="ms", utc=True).isoformat()
            print(f"Data quality: no new entries [{first}, {last}); {block['reason']}", flush=True)
        return self._prepared_schedule()

    @staticmethod
    def _observed_runs(bars):
        valid = bars.open.notna()
        groups = (~valid).cumsum()
        for _, run in bars[valid].groupby(groups[valid]):
            yield run

    def _prepared_schedule(self):
        return [(eligible, eligible[0] if isinstance(eligible, tuple) else eligible)
                for eligible in sorted(self.signals)]

    def _prepare_ema_slope(self, bars, start_ms):
        self.ema_slope_by_end.clear()
        if not self.config.ema_slope_filter:
            return
        timeframe = self.config.calculation_timeframe
        first = start_ms - (EMA_SLOPE_BARS + 1) * timeframe_ms(timeframe)
        for observed in self._observed_runs(bars[bars.timestamp_ms >= first]):
            ema = moving_average(observed.close, EMA_SLOPE_BARS, method="ema")
            for end, value, previous in zip(observed.end_ms, ema, ema.shift()):
                if isfinite(value) and isfinite(previous):
                    self.ema_slope_by_end[int(end)] = (
                        0.0 if isclose(value, previous, rel_tol=1e-12) else float(value - previous))
        self.observation_diagnostics["ema_slope_filter"] = dict(
            period=EMA_SLOPE_BARS, timeframe=timeframe, source="close", seed="SMA",
            slope="latest closed EMA minus previous closed EMA at decision; reseed after an empty bar",
            evaluated=0, rejected=0, rejected_entries=[])

    def _prepare_atr_filter(self, minutes, *, start_ms, as_of_ms):
        self.atr_by_day = {}
        if self.config.atr_filter == "off":
            return
        source_start = (self.config.observation_window or {}).get(
            "source_start_ms", int(minutes.timestamp_ms.min()) if len(minutes) else as_of_ms)
        first = max(start_ms//DAY*DAY-29*DAY, (source_start+DAY-1)//DAY*DAY)
        end = as_of_ms//DAY*DAY
        bars = aggregate_candles(minutes, "1d", first, end, allow_empty=True)
        for observed in self._observed_runs(bars):
            daily = CandleContext(observed, as_of_ms=as_of_ms, base_timeframe="1d").candles("1d")
            self._measure_daily_atr(daily, start_ms)
        self.observation_diagnostics["atr_filter"] = dict(mode=self.config.atr_filter,
            timeframe="1d", timezone="UTC", period_days=14, reference_days=14,
            quantiles=[.15, .85], interpolation="linear", evaluated=0, rejected=0,
            rejected_entries=[], snapshots=list(self.atr_by_day.values()))

    def _measure_daily_atr(self, daily, start_ms):
        atr = average_true_range(daily.high, daily.low, daily.close, window=14)
        history = atr.shift(1).rolling(14, min_periods=14)
        low = history.quantile(.15, interpolation="linear")
        high = history.quantile(.85, interpolation="linear")
        for i in range(28, len(daily)):
            available = int(daily.end_ms.iloc[i])
            if available < start_ms//DAY*DAY:
                continue
            self.atr_by_day[available] = dict(available_at_ms=available, atr=float(atr.iloc[i]),
                lower=float(low.iloc[i]), upper=float(high.iloc[i]),
                reference_start_ms=int(daily.timestamp_ms.iloc[i-14]),
                reference_end_exclusive_ms=int(daily.end_ms.iloc[i-1]))

    def _finish_episode(self, observed_end):
        episode = self.episode
        episode["observed_end_exclusive_ms"] = min(observed_end, episode["horizon_end_ms"])
        episode["complete_horizon"] = observed_end >= episode["horizon_end_ms"]
        if episode["entry_status"] == "awaiting":
            episode["entry_status"] = "no_entry" if episode["complete_horizon"] else "censored"
        stop, poc = episode["stop_touch_ms"], episode["poc_touch_ms"]
        if poc is not None and (stop is None or poc < stop):
            episode["first_outcome"] = "poc_first"
        elif stop is not None:
            episode["first_outcome"] = "stop_first"
        else:
            episode["first_outcome"] = "neither" if episode["complete_horizon"] else "censored"
        self.observation_diagnostics["episodes"].append(episode)
        self.episodes_by_id[episode["setup_id"]] = episode
        self.episode = None

    def _observe_hour(self, opening, profile, recent, recent_prices, recent_qty,
                      previous_price, ticks, prices, ids):
        val, poc, vah = (profile[name] for name in ("val", "poc_price", "vah"))
        preceding = np.r_[previous_price, prices[:-1]]
        candidates = np.flatnonzero((val < preceding) & (preceding < vah)
                                    & ((prices <= val) | (prices >= vah))) if val < poc < vah else np.array([], dtype=int)
        cursor = 0
        while cursor < len(ticks):
            if self.episode is not None and ticks[cursor] >= self.episode["horizon_end_ms"]:
                self._finish_episode(int(ticks[cursor]))
            if self.episode is None:
                choices = candidates[candidates >= cursor]
                if not len(choices):
                    return
                cursor = int(choices[0])
                long = prices[cursor] <= val
                stop = profile["session_low"] * (1 - self.config.stop_buffer_fraction) if long else profile["session_high"] * (1 + self.config.stop_buffer_fraction)
                target = (vah if long else val) if self.config.target_mode == "opposite_va" else poc
                if not self._valid_entry(prices[cursor], stop, target, 1 if long else -1):
                    cursor += 1
                    continue
                decision = int(ticks[cursor])
                outside = recent_prices < val if long else recent_prices > vah
                overlap = max(0., min(vah, recent["vah"]) - max(val, recent["val"]))
                self.episode = dict(setup_id=f"rolling-vp:{int(ids[cursor])}", direction="long" if long else "short",
                    touch_ms=decision, feature_as_of_ms=opening, val=val, vah=vah, target=target, poc=poc, stop=stop,
                    touch_price=float(prices[cursor]), observed_low=float(prices[cursor]), observed_high=float(prices[cursor]),
                    recent_val=recent["val"], recent_vah=recent["vah"], recent_poc=recent["poc_price"],
                    recent_volume_outside_fraction=float(recent_qty[outside].sum() / recent_qty.sum()),
                    recent_va_overlap_fraction=overlap / (recent["vah"] - recent["val"]) if recent["vah"] > recent["val"] else None,
                    recent_poc_offset_in_long_va=(recent["poc_price"] - poc) / (vah - val),
                    horizon_end_ms=decision + self.config.horizon_hours * HOUR,
                    confirmation_deadline_ms=decision + self.config.confirmation_hours * HOUR,
                    stop_touch_ms=None, poc_touch_ms=None, reentry_ms=None,
                    return_to_entry_after_stop_ms=None, poc_after_stop_ms=None,
                    entry_timestamp_ms=None, entry_price=None, entry_status="awaiting", signal_scheduled=False)
            episode = self.episode
            end = int(np.searchsorted(ticks, episode["horizon_end_ms"]))
            end = max(cursor, end)
            segment_ticks, segment_prices = ticks[cursor:end], prices[cursor:end]
            self._measure_episode(episode, segment_ticks, segment_prices)
            self._schedule_episode_entry(episode, ticks, prices, cursor, end)
            if self.config.stop_mode == "reward_risk" and episode["entry_price"] is not None:
                self._measure_episode(episode, segment_ticks, segment_prices)
            # Entry reference becomes available only after the candidate fill was scheduled.
            self._measure_after_stop(episode, segment_ticks, segment_prices)
            cursor = end
            if cursor < len(ticks):
                self._finish_episode(int(ticks[cursor]))

    def _measure_episode(self, episode, ticks, prices):
        episode["observed_low"] = min(episode["observed_low"], float(prices.min()))
        episode["observed_high"] = max(episode["observed_high"], float(prices.max()))
        sign = 1 if episode["direction"] == "long" else -1
        stop_mask = sign * (prices - episode["stop"]) <= 0
        if self.config.stop_mode == "reward_risk":
            stop_mask &= ticks >= episode["entry_timestamp_ms"] if episode["entry_timestamp_ms"] is not None else False
        for field, mask in (("stop_touch_ms", stop_mask),
                            ("poc_touch_ms", sign * (prices - episode["poc"]) >= 0),
                            ("reentry_ms", (ticks > episode["touch_ms"]) & (prices > episode["val"]) & (prices < episode["vah"]))):
            matches = np.flatnonzero(mask)
            if episode[field] is None and len(matches):
                episode[field] = int(ticks[matches[0]])

    def _schedule_episode_entry(self, episode, ticks, prices, first, end):
        if episode["signal_scheduled"] or episode["entry_status"] != "awaiting":
            return
        decision = episode["touch_ms"] if self.config.entry_mode == "touch" else episode["reentry_ms"]
        if decision is None:
            if int(ticks[end - 1]) >= episode["confirmation_deadline_ms"]:
                episode["entry_status"] = "confirmation_expired"
            return
        if self.config.entry_mode == "reentry":
            invalidated = any(t is not None and t <= decision for t in (episode["stop_touch_ms"], episode["poc_touch_ms"]))
            if decision >= episode["confirmation_deadline_ms"] or invalidated:
                episode["entry_status"] = "confirmation_invalidated"
                return
        fill_index = int(np.searchsorted(ticks, decision + 1))
        if fill_index >= end:
            return
        fill_time, fill_price = int(ticks[fill_index]), float(prices[fill_index])
        if fill_time >= episode["horizon_end_ms"] or (self.config.entry_mode == "reentry" and fill_time >= episode["confirmation_deadline_ms"]):
            episode["entry_status"] = "entry_expired"
            return
        if any(t is not None and t < fill_time for t in (episode["stop_touch_ms"], episode["poc_touch_ms"])):
            episode["entry_status"] = "level_reached_before_entry"
            return
        sign = 1 if episode["direction"] == "long" else -1
        if not self._valid_entry(fill_price, episode["stop"], episode["target"], sign):
            episode["entry_status"] = "invalid_fill"
            return
        if self.config.stop_mode == "reward_risk":
            episode["stop"] = self._stop_from_poc(fill_price, episode["target"], sign)
        eligible = fill_time
        if self.config.daily_entry_profile is not None:
            # Diagnostic events retain their hypothetical fill; the daily scheduler owns actual entries.
            episode.update(signal_scheduled=True, entry_status="candidate", entry_price=fill_price,
                           entry_timestamp_ms=fill_time)
            return
        if eligible in self.signals:
            episode["entry_status"] = "timestamp_collision"
            return
        self.signals[eligible] = dict(setup_id=episode["setup_id"], direction=episode["direction"],
            feature_as_of_ms=episode["feature_as_of_ms"], feature_available_at_ms=episode["feature_as_of_ms"],
            decision_timestamp_ms=decision, entry_eligible_timestamp_ms=eligible,
            expires_at_ms=episode["horizon_end_ms"] if self.config.entry_mode == "touch" else episode["confirmation_deadline_ms"],
            target=episode["target"], poc=episode["poc"], stop=episode["stop"])
        episode.update(signal_scheduled=True, entry_status="candidate", entry_price=fill_price, entry_timestamp_ms=fill_time)

    @staticmethod
    def _measure_after_stop(episode, ticks, prices):
        stop = episode["stop_touch_ms"]
        if stop is None:
            return
        sign = 1 if episode["direction"] == "long" else -1
        references = [("poc_after_stop_ms", episode["poc"])]
        if episode["entry_price"] is not None:
            references.append(("return_to_entry_after_stop_ms", episode["entry_price"]))
        for field, reference in references:
            matches = np.flatnonzero((ticks > stop) & (sign * (prices - reference) >= 0))
            if episode[field] is None and len(matches):
                episode[field] = int(ticks[matches[0]])

    def _schedule_crossings(self, opening, profile, previous_price, ticks, prices, ids):
        for _, signal in self._crossing_signals(opening, profile, previous_price, ticks, prices, ids):
            eligible = signal["entry_eligible_timestamp_ms"]
            if eligible < signal["expires_at_ms"]:
                self.signals.setdefault(eligible, signal)

    def _crossing_signals(self, opening, profile, previous_price, ticks, prices, ids):
        val, poc, vah = (profile[name] for name in ("val", "poc_price", "vah"))
        target = poc
        if not val < target < vah:
            return
        preceding = np.r_[previous_price, prices[:-1]]
        inside = (val < preceding) & (preceding < vah)
        for index in np.flatnonzero(inside & ((prices <= val) | (prices >= vah))):
            decision = int(ticks[index])
            eligible = decision + 1
            expires = opening + timeframe_ms(self.config.calculation_timeframe)
            long = prices[index] <= val
            target = (vah if long else val) if self.config.target_mode == "opposite_va" else poc
            buffer = self.config.stop_buffer_fraction
            stop = profile["session_low"] * (1 - buffer) if long else profile["session_high"] * (1 + buffer)
            if not self._valid_entry(prices[index], stop, target, 1 if long else -1):
                continue
            yield index, dict(setup_id=f"rolling-vp:{int(ids[index])}",
                direction="long" if long else "short", feature_as_of_ms=opening,
                feature_available_at_ms=opening, decision_timestamp_ms=decision,
                entry_eligible_timestamp_ms=eligible, expires_at_ms=expires,
                target=target, poc=poc, stop=stop)

    def _schedule_daily_crossings(self, opening, profile, previous_price, ticks, prices, ids, reader, end):
        for index, signal in self._crossing_signals(opening, profile, previous_price, ticks, prices, ids):
            touch = signal["decision_timestamp_ms"]
            if self.daily_start is None or touch >= self.daily_start + DAY:
                self.daily_start = touch
                window = dict(start_ms=touch, end_exclusive_ms=touch + DAY, filled=0, net_loss_streak=0,
                              loss_streak_halt=False, blocked_by_limit=0, blocked_by_poc_distance=0)
                self.daily_windows[touch] = window
                self.observation_diagnostics["trade_windows"].append(window)
            deadline = min(end, self.daily_start + DAY)
            if self.config.entry_mode == "reentry":
                deadline = min(deadline, touch + self.config.confirmation_hours * HOUR)
                boundary = profile["val"] if signal["direction"] == "long" else profile["vah"]
                confirmed = self._reentry_time(reader, signal, int(ids[index]), boundary, deadline)
                if confirmed is None:
                    continue
                signal.update(decision_timestamp_ms=confirmed, entry_eligible_timestamp_ms=confirmed + 1)
            eligible = signal["entry_eligible_timestamp_ms"]
            if eligible >= deadline:
                continue
            fill = reader.first(eligible)
            if fill[0] < len(reader.groups) and (fill_ms := reader.tick(fill)["timestamp_ms"]) < deadline:
                signal.update(expires_at_ms=deadline, daily_start_ms=self.daily_start)
                self.signals.setdefault(fill_ms, signal)

    def prepared_print_id(self, opening):
        return self.signals[opening].get("entry_agg_trade_id")

    def _schedule_extreme(self, opening, profile, previous_price, ticks, prices, ids):
        duration = timeframe_ms(self.config.calculation_timeframe)
        candidate = self.extreme_candidate
        if candidate is not None and opening >= candidate["expires_at_ms"]:
            candidate = None
        val, vah = profile["val"], profile["vah"]
        if not val < vah:
            self.extreme_candidate = None
            return
        preceding = np.r_[previous_price, prices[:-1]]
        crossings = ((preceding < val) & (prices >= val) & (prices < vah)
                     | (preceding > vah) & (prices <= vah) & (prices > val))
        events = np.flatnonzero(crossings | (prices <= profile["session_low"])
                                | (prices >= profile["session_high"]))
        # Only a completed confirmation candle can schedule the next bar's first print.
        events = np.unique(np.r_[0, events, len(prices)-1])
        cursor = 0
        crossed_into_va = False
        for index in events:
            if candidate is not None:
                segment = prices[cursor:index]
                if len(segment):
                    candidate["low"] = min(candidate["low"], float(segment.min()))
                    candidate["high"] = max(candidate["high"], float(segment.max()))
                if candidate.pop("close_confirmed", False):
                    self._extreme_signal(candidate, profile, opening, ticks, prices, ids, int(index))
                    candidate = None
            price = float(prices[index])
            direction = "long" if price <= profile["session_low"] else "short" if price >= profile["session_high"] else None
            if direction is not None and (candidate is None or direction != candidate["direction"]):
                touch = int(ticks[index])
                if self.config.daily_entry_profile is not None:
                    if self.daily_start is None or touch >= self.daily_start + DAY:
                        self.daily_start = touch
                        window = dict(start_ms=touch, end_exclusive_ms=touch+DAY, filled=0,
                                      net_loss_streak=0, loss_streak_halt=False,
                                      blocked_by_limit=0, blocked_by_poc_distance=0)
                        self.daily_windows[touch] = window
                        self.observation_diagnostics["trade_windows"].append(window)
                candidate = dict(setup_id=f"rolling-vp-extreme:{int(ids[index])}", direction=direction,
                                 trigger_bar_ms=opening, touch_ms=touch, low=price, high=price,
                                 expires_at_ms=opening+(self.config.lookback_bars+1)*duration,
                                 daily_start_ms=self.daily_start)
                crossed_into_va = False
            if candidate is not None:
                candidate["low"] = min(candidate["low"], price)
                candidate["high"] = max(candidate["high"], price)
                long = candidate["direction"] == "long"
                inside = val <= price < vah if long else val < price <= vah
                crossed = preceding[index] < val if long else preceding[index] > vah
                crossed_into_va |= inside and crossed
                mean_revert_body = price > prices[0] if long else price < prices[0]
                if index == len(prices)-1 and inside and crossed_into_va and mean_revert_body:
                    candidate["decision_timestamp_ms"] = opening+duration
                    candidate["close_confirmed"] = True
            cursor = int(index)
        self.extreme_candidate = candidate

    def _extreme_signal(self, candidate, profile, opening, ticks, prices, ids, index):
        fill_time = int(ticks[index])
        deadline = candidate["expires_at_ms"]
        if candidate["daily_start_ms"] is not None:
            deadline = min(deadline, candidate["daily_start_ms"]+DAY)
        if fill_time >= deadline:
            return
        long = candidate["direction"] == "long"
        target = profile["poc_price"] if self.config.target_mode == "poc" else profile["vah"] if long else profile["val"]
        stop = candidate["low"] if long else candidate["high"]
        sign = 1 if long else -1
        if sign*(float(prices[index])-stop) <= 0:
            return
        key = (fill_time, int(ids[index]))
        self.signals[key] = dict(candidate, target=target, poc=profile["poc_price"], stop=stop,
                                 feature_as_of_ms=opening, feature_available_at_ms=opening,
                                 decision_timestamp_ms=candidate["decision_timestamp_ms"],
                                 entry_eligible_timestamp_ms=fill_time, entry_agg_trade_id=int(ids[index]))

    def _reentry_time(self, reader, signal, touch_id, boundary, deadline):
        touch = signal["decision_timestamp_ms"]
        if touch + 1 >= deadline:
            return None
        valid_start = reader.first(touch + 1)
        ref = reader.first(touch)
        while reader.tick(ref)["agg_trade_id"] < touch_id:
            ref = reader.next(ref)
        sign = 1 if signal["direction"] == "long" else -1
        stop, poc = signal["stop"], signal["target"]
        if self.config.stop_mode == "reward_risk":
            stop = 0. if sign == 1 else np.inf
        if reader.crossing(reader.next(ref), valid_start, stop, poc, sign) is not None:
            return None
        inside = np.nextafter(boundary, np.inf if sign == 1 else -np.inf)
        hit = reader.crossing(valid_start, reader.first(deadline), stop, inside, sign)
        if hit is None:
            return None
        tick = reader.tick(hit)
        price, confirmed = tick["price"], tick["timestamp_ms"]
        if sign * (price - stop) <= 0 or sign * (poc - price) <= 0:
            return None
        if reader.crossing(reader.next(hit), reader.first(confirmed + 1), stop, poc, sign) is not None:
            return None
        return confirmed

    def evaluate_prepared(self, opening_ms, *, decision_timestamp_ms):
        signal = self.signals[opening_ms]
        if decision_timestamp_ms >= signal["expires_at_ms"]:
            return
        if LANE in self.positions:
            position = self.positions[LANE]
            self.position_blocks.append(dict(signal, submodel_key=LANE,
                blocking_setup_id=position["setup_id"], blocking_entry_timestamp_ms=position["entry_timestamp_ms"]))
            self._entry_status(signal, "position_blocked")
        else:
            self.pending[LANE] = signal

    def accept_fill(self, key, *, price, timestamp_ms):
        signal = self.pending.pop(key)
        sign = 1 if signal["direction"] == "long" else -1
        stop = self._stop_from_poc(price, signal["target"], sign) if self.config.stop_mode == "reward_risk" else signal["stop"]
        if (not isfinite(price) or price <= 0 or not isfinite(stop) or stop <= 0
                or sign * (price - stop) <= 0 or sign * (signal["target"] - price) <= 0):
            return None
        window = self.daily_windows.get(signal.get("daily_start_ms"))
        if window is not None:
            limit = DAILY_ENTRY_LIMITS[self.config.daily_entry_profile]
            if window["loss_streak_halt"] or (limit is not None and window["filled"] >= limit):
                window["blocked_by_limit"] += 1
                self._entry_status(signal, "daily_limit_blocked")
                return None
        cap = 0.0 if self.config.entry_mode == "extreme" else self.config.max_poc_distance
        distance = abs(signal.get("poc", signal["target"]) - price) / price
        if cap and distance > cap and not isclose(distance, cap, rel_tol=1e-12):
            if window is not None:
                window["blocked_by_poc_distance"] += 1
            self._entry_status(signal, "poc_distance_blocked")
            return None
        target = price + sign * abs(price - signal["stop"]) if self.config.target_mode == "1r" else signal["target"]
        if not isfinite(target) or target <= 0:
            return None
        reward = abs(target-price)
        if self.config.stop_mode == "attempt_extreme_minimum":
            stop = price - sign * max(abs(price-stop), self.config.minimum_stop_to_target * reward)
            if not isfinite(stop) or stop <= 0:
                return None
        if self.config.atr_filter != "off":
            day = timestamp_ms//DAY*DAY
            snapshot = self.atr_by_day.get(day)
            diagnostics = self.observation_diagnostics.get("atr_filter")
            if diagnostics is None:
                raise ValueError("ATR filter requires prepared daily history")
            diagnostics["evaluated"] += 1
            if snapshot is None or not snapshot["lower"] <= snapshot["atr"] <= snapshot["upper"]:
                diagnostics["rejected"] += 1
                reason = "not_ready" if snapshot is None else "low" if snapshot["atr"] < snapshot["lower"] else "high"
                diagnostics["rejected_entries"].append(dict(setup_id=signal["setup_id"],
                    timestamp_ms=timestamp_ms, reason=reason, snapshot=snapshot))
                if window is not None:
                    window["blocked_by_atr"] = window.get("blocked_by_atr", 0)+1
                self._entry_status(signal, "atr_blocked")
                return None
        if self.config.min_reward_risk is not None:
            reward_risk = abs(target-price) / abs(price-stop)
            diagnostics = self.observation_diagnostics.setdefault("reward_risk_filter", dict(
                min_reward_risk=self.config.min_reward_risk,
                formula="abs(target - entry_price) / abs(entry_price - stop)",
                basis="before fees and exit slippage", evaluated=0, rejected=0, rejected_entries=[]))
            diagnostics["evaluated"] += 1
            if reward_risk < self.config.min_reward_risk and not isclose(
                    reward_risk, self.config.min_reward_risk, rel_tol=1e-12):
                diagnostics["rejected"] += 1
                diagnostics["rejected_entries"].append(dict(setup_id=signal["setup_id"],
                    timestamp_ms=timestamp_ms, entry_price=price, target=target, stop=stop,
                    actual_reward_risk=reward_risk))
                if window is not None:
                    window["blocked_by_reward_risk"] = window.get("blocked_by_reward_risk", 0)+1
                self._entry_status(signal, "reward_risk_blocked")
                return None
        if self.config.max_fee_r is not None:
            if self.execution_fees is None:
                raise ValueError("Maximum fee/R requires execution fee rates from the runner")
            fee_r = price / abs(price-stop) * (sum(self.execution_fees) / 10000)
            diagnostics = self.observation_diagnostics["fee_filter"]
            diagnostics["evaluated"] += 1
            if fee_r > self.config.max_fee_r and not isclose(fee_r, self.config.max_fee_r, rel_tol=1e-12):
                diagnostics["rejected"] += 1
                diagnostics["rejected_entries"].append(dict(setup_id=signal["setup_id"],
                    timestamp_ms=timestamp_ms, entry_price=price, stop=stop, estimated_fee_r=fee_r))
                if window is not None:
                    window["blocked_by_fee"] = window.get("blocked_by_fee", 0)+1
                self._entry_status(signal, "fee_blocked")
                return None
        if self.config.max_fee_tp is not None:
            if self.execution_fees is None:
                raise ValueError("Maximum fee/TP requires execution fee rates from the runner")
            if target == price:
                return None
            fee_tp = self._estimated_fee_at_target(price, target) / abs(target-price)
            diagnostics = self.observation_diagnostics["fee_tp_filter"]
            diagnostics["evaluated"] += 1
            if fee_tp > self.config.max_fee_tp and not isclose(fee_tp, self.config.max_fee_tp, rel_tol=1e-12):
                diagnostics["rejected"] += 1
                diagnostics["rejected_entries"].append(dict(setup_id=signal["setup_id"],
                    timestamp_ms=timestamp_ms, entry_price=price, target=target, stop=stop,
                    estimated_fee_tp=fee_tp))
                if window is not None:
                    window["blocked_by_fee_tp"] = window.get("blocked_by_fee_tp", 0)+1
                self._entry_status(signal, "fee_tp_blocked")
                return None
        floor = self.config.min_extreme_stop_to_target
        if floor is not None:
            ratio = abs(price-stop) / reward
            reason = "too_close" if ratio < floor and not isclose(ratio, floor, rel_tol=1e-12) else None
            if not self._entry_gate("extreme_stop_ratio", signal, window, timestamp_ms, ratio, reason):
                return None
        if self.config.uses_hourly_atr_gate:
            atr = self.distance_atr.get(timestamp_ms//HOUR*HOUR)
            for name, distance, band, bands in (
                ("tp_atr", reward, self.config.tp_atr_band, TP_ATR_BANDS),
                ("sl_atr", abs(price-stop), self.config.sl_atr_band, SL_ATR_BANDS),
            ):
                if band == "off":
                    continue
                lower, upper = bands[band]
                ratio = distance / atr if atr is not None else None
                reason = "not_ready" if ratio is None else (
                    "outside_band" if not lower <= ratio < upper else None)
                if not self._entry_gate(name, signal, window, timestamp_ms, ratio, reason):
                    return None
        ema_evidence = {}
        if self.config.ema_slope_filter:
            interval = timeframe_ms(self.config.calculation_timeframe)
            decision = signal["decision_timestamp_ms"]
            closed_at = decision // interval * interval
            slope = self.ema_slope_by_end.get(closed_at)
            reason = ("not_ready" if slope is None else "flat" if slope == 0
                      else "opposite" if sign * slope < 0 else None)
            ema_evidence = dict(ema_feature_as_of_ms=closed_at, decision_timestamp_ms=decision,
                                direction=signal["direction"])
            if not self._entry_gate("ema_slope", signal, window, timestamp_ms, slope, reason,
                                    metric="ema200_slope", **ema_evidence):
                return None
            ema_evidence = dict(ema200_slope=slope, ema_feature_as_of_ms=closed_at)
        if window is not None:
            window["filled"] += 1
            self.open_trade_window = window
        position = dict(signal, entry_timestamp_ms=timestamp_ms, target=target, stop=stop)
        if self.config.max_holding_hours is not None:
            position["force_exit_timestamp_ms"] = timestamp_ms + self.config.max_holding_hours * HOUR
        self.positions[key] = position
        self._record_entry_geometry(position, price)
        self.entry_geometry[position["setup_id"]].update(ema_evidence)
        self._entry_status(signal, "filled")
        return position

    def _entry_gate(self, name, signal, window, timestamp_ms, value, rejection, *, metric="ratio", **evidence):
        audit = self.observation_diagnostics.setdefault(f"{name}_filter", dict(evaluated=0, rejected=0,
                                                                               rejected_entries=[]))
        audit["evaluated"] += 1
        if rejection is None:
            return True
        audit["rejected"] += 1
        audit["rejected_entries"].append(dict(setup_id=signal["setup_id"], timestamp_ms=timestamp_ms,
                                              reason=rejection, **{metric: value}, **evidence))
        status = f"blocked_by_{name}"
        if window is not None:
            window[status] = window.get(status, 0) + 1
        self._entry_status(signal, status)
        return False

    def _estimated_fee_at_target(self, entry, target):
        entry_bps, exit_bps = self.execution_fees
        return entry * (entry_bps / 10000) + target * (exit_bps / 10000)

    def _record_entry_geometry(self, position, price):
        target, stop = position["target"], position["stop"]
        reward, risk = abs(target-price), abs(price-stop)
        timestamp = position["entry_timestamp_ms"]
        interval = HOUR if self.config.uses_hourly_atr_gate else timeframe_ms(self.config.calculation_timeframe)
        available_at = timestamp // interval * interval
        atr = self.distance_atr.get(available_at)
        estimated_fee = self._estimated_fee_at_target(price, target) if self.execution_fees is not None else None
        geometry = dict(
            setup_id=position["setup_id"], direction=position["direction"], entry_timestamp_ms=timestamp,
            entry_price=price, target=target, stop=stop, status="open",
            tp_distance_pct=100*reward/price, sl_distance_pct=100*risk/price,
            atr=atr, atr_available_at_ms=available_at if atr is not None else None,
            tp_distance_atr=reward/atr if atr is not None else None,
            sl_distance_atr=risk/atr if atr is not None else None,
            reward_risk=reward/risk,
            estimated_fee_at_tp_r=estimated_fee/risk if estimated_fee is not None else None,
            estimated_fee_tp=estimated_fee/reward if estimated_fee is not None and reward else None,
            target_reward_to_estimated_fee=reward/estimated_fee if estimated_fee else None)
        if "force_exit_timestamp_ms" in position:
            geometry["force_exit_timestamp_ms"] = position["force_exit_timestamp_ms"]
        self.entry_geometry[position["setup_id"]] = geometry

    def record_observation_exit(self, row):
        entry = self.entry_geometry[row["setup_id"]]
        entry.update(status="closed", gross_R=row["gross_R"], net_R=row["net_R"],
                     fee_R=row["fees"]/row["initial_risk"], exit_reason=row["exit_reason"],
                     holding_hours=(row["exit_timestamp_ms"]-row["entry_timestamp_ms"])/HOUR)

    def finish_observation(self):
        # Fixed descriptive bands keep cohorts comparable between configurations.
        bounds = (.5, 1., 2.)
        entries = list(self.entry_geometry.values())
        self.observation_diagnostics["exit_counts"] = dict(
            tp=sum(e.get("exit_reason") == "fixed_target_next_print" for e in entries),
            sl=sum(e.get("exit_reason") == "initial_stop_next_print" for e in entries),
            time=sum(e.get("exit_reason") == "time_exit_next_print" for e in entries),
            open=sum(e["status"] == "open" for e in entries))
        groups = {}
        for entry in entries:
            band = tuple(None if entry[field] is None else sum(entry[field] >= b for b in bounds)
                         for field in ("tp_distance_atr", "sl_distance_atr"))
            groups.setdefault(band, []).append(entry)
        summary = []
        for (tp_band, sl_band), members in groups.items():
            closed = [r for r in members if r["status"] == "closed"]
            count = len(closed)
            summary.append(dict(tp_band=tp_band, sl_band=sl_band, closed=count, open=len(members)-count,
                gross_win_rate=sum(r["gross_R"] > 0 for r in closed)/count if count else None,
                net_win_rate=sum(r["net_R"] > 0 for r in closed)/count if count else None,
                target_exit_rate=sum(r["exit_reason"] == "fixed_target_next_print" for r in closed)/count if count else None,
                gross_expectancy_r=sum(r["gross_R"] for r in closed)/count if count else None,
                net_expectancy_r=sum(r["net_R"] for r in closed)/count if count else None,
                mean_fee_r=sum(r["fee_R"] for r in closed)/count if count else None,
                median_holding_hours=median(r["holding_hours"] for r in closed) if count else None))
        self.observation_diagnostics["entry_geometry"] = dict(
            atr_method="Wilder", atr_bars=DISTANCE_ATR_BARS,
            atr_timeframe="1h" if self.config.uses_hourly_atr_gate else self.config.calculation_timeframe,
            atr_band_upper_bounds=list(bounds), entries=entries, atr_groups=summary)

    def _stop_from_poc(self, price, poc, sign):
        return price - sign * abs(poc - price) / self.config.reward_risk

    def _valid_entry(self, price, stop, poc, sign):
        return sign * (poc - price) > 0 and (self.config.stop_mode == "reward_risk" or sign * (price - stop) > 0)

    def _entry_status(self, signal, status):
        episode = self.episodes_by_id.get(signal["setup_id"])
        if episode is not None:
            episode["entry_status"] = status

    def record_trade_outcome(self, key, *, timestamp_ms, net_pnl):
        window = self.open_trade_window
        self.open_trade_window = None
        if (self.config.daily_entry_profile == "4x" and window is not None
                and timestamp_ms < window["end_exclusive_ms"]):
            window["net_loss_streak"] = window["net_loss_streak"] + 1 if net_pnl < 0 else 0
            window["loss_streak_halt"] = window["net_loss_streak"] >= 2

    def on_execution(self, event):
        if event["type"] == "exit_fill":
            trade = event["trade"]
            self.record_trade_outcome(event["submodel_key"], timestamp_ms=trade["exit_timestamp_ms"],
                                      net_pnl=trade["pnl"])
            self.record_observation_exit(dict(trade, setup_id=trade["sample_id"],
                gross_R=trade["gross_pnl_before_costs"] / trade["actual_initial_risk"],
                net_R=trade["r"], initial_risk=trade["actual_initial_risk"]))

    def record_exit(self, key, *, price, timestamp_ms, reason):
        del self.positions[key]


def create_observer(config):
    if "observation_window" in config:
        raise ValueError("Declare the observation window through --start and --end")
    return RollingVolumeProfile(Config(**config))
