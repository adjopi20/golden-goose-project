"""Fade a move from within the rolling value area to one of its edges."""

from collections import deque
from dataclasses import dataclass, field, replace
from math import isfinite

import numpy as np
import pandas as pd

from indicator.volume_profile import build_basic_volume_profile
from model_development.observation_cache import aggregate_candles
from utils.closed_candle_context import CandleContext, timeframe_ms


HOUR = timeframe_ms("1h")
LANE = "rolling_volume_profile"


@dataclass(frozen=True)
class Config:
    lookback_bars: int = 200
    profile_bins: int = 50
    value_area_fraction: float = 0.70
    stop_buffer_fraction: float = 0.001
    base_timeframe: str = field(default="1m", init=False)
    calculation_timeframe: str = field(default="1h", init=False)
    evaluation_timeframe: str = field(default="trade", init=False)
    observation_window: dict | None = None

    def __post_init__(self):
        for count in (self.lookback_bars, self.profile_bins):
            if type(count) is not int or count < 1:
                raise ValueError("Profile window and bin count must be positive integers")
        if (type(self.value_area_fraction) not in (int, float)
                or type(self.stop_buffer_fraction) not in (int, float)
                or not 0 < self.value_area_fraction <= 1 or not 0 < self.stop_buffer_fraction < 1):
            raise ValueError("Invalid value area or stop buffer fraction")


class RollingVolumeProfile:
    needs_observation_prints = True
    submodels = (LANE,)

    def __init__(self, config):
        self.config = config
        self.pending = {}
        self.positions = {}
        self.position_blocks = []
        self.records = {LANE: []}
        self.signals = {}

    def evaluate(self, *args, **kwargs):
        raise ValueError("Rolling Volume Profile requires cached raw-print Observe --batch")

    prepare_observation = evaluate

    def prepare_observation_window(self, start, end, source_start_ms, source_end_ms):
        bounds = [pd.to_datetime(value, utc=True) for value in (start, end)]
        if any(pd.isna(bound) or bound.floor("h") != bound for bound in bounds):
            raise ValueError("Declare start and exclusive end at UTC hour boundaries")
        left, right = (int(bound.timestamp() * 1000) for bound in bounds)
        warmup_start = left - self.config.lookback_bars * HOUR
        if not source_start_ms <= warmup_start < left < right <= source_end_ms:
            raise ValueError("Source must cover the full profile warm-up and observation window")
        window = dict(effective_start_utc=bounds[0].isoformat(),
                      effective_end_exclusive_utc=bounds[1].isoformat(),
                      warmup_start_ms=warmup_start, start_ms=left, end_ms=right,
                      source_start_ms=int(source_start_ms), source_end_ms=int(source_end_ms))
        self.config = replace(self.config, observation_window=window)
        return window

    def prepare_observation_from_cache(self, minutes, *, start_ms, as_of_ms, prints):
        window = self.config.observation_window
        if (start_ms, as_of_ms) != (window["start_ms"], window["end_ms"]):
            raise ValueError("Rolling Volume Profile requires contiguous source coverage")
        warmup = window["warmup_start_ms"]
        timeframe = self.config.calculation_timeframe
        bars = aggregate_candles(minutes, timeframe, warmup, as_of_ms)
        hours = CandleContext(bars, as_of_ms=as_of_ms, base_timeframe=timeframe).candles(timeframe)
        prices_by_hour = deque(maxlen=self.config.lookback_bars)
        previous_price = previous_id = None
        self.signals.clear()
        group, _ = prints.first(warmup)
        group_loaded = None

        for bar in hours.itertuples():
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
                raise ValueError("Missing raw prices in a required hourly bar")
            ticks, prices, qty, ids = (np.concatenate(parts) for parts in
                                       (tick_parts, price_parts, qty_parts, id_parts))
            if ((previous_id is not None and int(ids[0]) != previous_id + 1)
                    or np.any(np.diff(ids) != 1)):
                raise ValueError("Rolling Volume Profile cannot bridge a raw aggTrade ID gap")
            if bar.timestamp_ms >= start_ms:
                profile = build_basic_volume_profile(pd.DataFrame({
                    "price": np.concatenate([hour[0] for hour in prices_by_hour]),
                    "qty": np.concatenate([hour[1] for hour in prices_by_hour]),
                }), n_bins=self.config.profile_bins, value_area_pct=self.config.value_area_fraction)
                self._schedule_crossings(bar.timestamp_ms, profile, previous_price, ticks, prices, ids)
            levels, inverse = np.unique(prices, return_inverse=True)
            prices_by_hour.append((levels, np.bincount(inverse, weights=qty)))
            previous_price = float(prices[-1])
            previous_id = int(ids[-1])
        return [(eligible, eligible) for eligible in self.signals]

    def _schedule_crossings(self, opening, profile, previous_price, ticks, prices, ids):
        val, target, vah = (profile[name] for name in ("val", "poc_price", "vah"))
        if not val < target < vah:
            return
        preceding = np.r_[previous_price, prices[:-1]]
        inside = (val < preceding) & (preceding < vah)
        for index in np.flatnonzero(inside & ((prices <= val) | (prices >= vah))):
            decision = int(ticks[index])
            eligible = decision + 1
            expires = opening + HOUR
            if eligible >= expires or eligible in self.signals:
                continue
            long = prices[index] <= val
            buffer = self.config.stop_buffer_fraction
            stop = profile["session_low"] * (1 - buffer) if long else profile["session_high"] * (1 + buffer)
            lower, upper = (stop, target) if long else (target, stop)
            if not lower < prices[index] < upper:
                continue
            self.signals[eligible] = dict(setup_id=f"rolling-vp:{int(ids[index])}",
                direction="long" if long else "short", feature_as_of_ms=opening,
                feature_available_at_ms=opening, decision_timestamp_ms=decision,
                entry_eligible_timestamp_ms=eligible, expires_at_ms=expires,
                target=target, stop=stop)

    def evaluate_prepared(self, opening_ms, *, decision_timestamp_ms):
        signal = self.signals[opening_ms]
        if decision_timestamp_ms >= signal["expires_at_ms"]:
            return
        if LANE in self.positions:
            position = self.positions[LANE]
            self.position_blocks.append(dict(signal, submodel_key=LANE,
                blocking_setup_id=position["setup_id"], blocking_entry_timestamp_ms=position["entry_timestamp_ms"]))
        else:
            self.pending[LANE] = signal

    def accept_fill(self, key, *, price, timestamp_ms):
        signal = self.pending.pop(key)
        sign = 1 if signal["direction"] == "long" else -1
        if (not isfinite(price) or price <= 0 or sign * (price - signal["stop"]) <= 0
                or sign * (signal["target"] - price) <= 0):
            return None
        position = dict(signal, entry_timestamp_ms=timestamp_ms)
        self.positions[key] = position
        return position

    def record_exit(self, key, *, price, timestamp_ms, reason):
        del self.positions[key]


def create_observer(config):
    if "observation_window" in config:
        raise ValueError("Declare the observation window through --start and --end")
    return RollingVolumeProfile(Config(**config))
