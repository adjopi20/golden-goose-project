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
    episode_policy: str = "legacy"
    recent_bars: int = 24
    entry_mode: str = "touch"
    confirmation_hours: int = 1
    horizon_hours: int = 24
    base_timeframe: str = field(default="1m", init=False)
    calculation_timeframe: str = field(default="1h", init=False)
    evaluation_timeframe: str = field(default="trade", init=False)
    observation_window: dict | None = None

    def __post_init__(self):
        for count in (self.lookback_bars, self.profile_bins):
            if type(count) is not int or count < 1:
                raise ValueError("Profile window and bin count must be positive integers")
        if self.episode_policy not in ("legacy", "episodes") or self.entry_mode not in ("touch", "reentry"):
            raise ValueError("Invalid episode policy or entry mode")
        if any(type(n) is not int or n < 1 for n in (self.recent_bars, self.confirmation_hours, self.horizon_hours)):
            raise ValueError("Observation windows must be positive integer hours")
        if self.episode_policy == "episodes" and (self.recent_bars >= self.lookback_bars
                                                  or self.confirmation_hours > self.horizon_hours):
            raise ValueError("Recent profile must be shorter and confirmation cannot exceed horizon")
        if self.episode_policy == "legacy" and self.entry_mode != "touch":
            raise ValueError("Reentry requires episode observation")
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
        self.episode = None
        self.observation_diagnostics = {"episodes": []}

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
        self.episode = None
        self.observation_diagnostics = {"episodes": []}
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
                if self.config.episode_policy == "episodes":
                    recent = list(prices_by_hour)[-self.config.recent_bars:]
                    recent_prices = np.concatenate([hour[0] for hour in recent])
                    recent_qty = np.concatenate([hour[1] for hour in recent])
                    short_profile = build_basic_volume_profile(pd.DataFrame({"price": recent_prices, "qty": recent_qty}),
                        n_bins=self.config.profile_bins, value_area_pct=self.config.value_area_fraction)
                    self._observe_hour(bar.timestamp_ms, profile, short_profile, recent_prices, recent_qty,
                                       previous_price, ticks, prices, ids)
                else:
                    self._schedule_crossings(bar.timestamp_ms, profile, previous_price, ticks, prices, ids)
            levels, inverse = np.unique(prices, return_inverse=True)
            prices_by_hour.append((levels, np.bincount(inverse, weights=qty)))
            previous_price = float(prices[-1])
            previous_id = int(ids[-1])
        if self.episode is not None:
            self._finish_episode(as_of_ms)
        return [(eligible, eligible) for eligible in self.signals]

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
                if not (stop < prices[cursor] < poc if long else poc < prices[cursor] < stop):
                    cursor += 1
                    continue
                decision = int(ticks[cursor])
                outside = recent_prices < val if long else recent_prices > vah
                overlap = max(0., min(vah, recent["vah"]) - max(val, recent["val"]))
                self.episode = dict(setup_id=f"rolling-vp:{int(ids[cursor])}", direction="long" if long else "short",
                    touch_ms=decision, feature_as_of_ms=opening, val=val, vah=vah, target=poc, stop=stop,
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
            # Entry reference becomes available only after the candidate fill was scheduled.
            self._measure_after_stop(episode, segment_ticks, segment_prices)
            cursor = end
            if cursor < len(ticks):
                self._finish_episode(int(ticks[cursor]))

    def _measure_episode(self, episode, ticks, prices):
        episode["observed_low"] = min(episode["observed_low"], float(prices.min()))
        episode["observed_high"] = max(episode["observed_high"], float(prices.max()))
        sign = 1 if episode["direction"] == "long" else -1
        for field, mask in (("stop_touch_ms", sign * (prices - episode["stop"]) <= 0),
                            ("poc_touch_ms", sign * (prices - episode["target"]) >= 0),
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
        if sign * (fill_price - episode["stop"]) <= 0 or sign * (episode["target"] - fill_price) <= 0:
            episode["entry_status"] = "invalid_fill"
            return
        eligible = fill_time
        if eligible in self.signals:
            episode["entry_status"] = "timestamp_collision"
            return
        self.signals[eligible] = dict(setup_id=episode["setup_id"], direction=episode["direction"],
            feature_as_of_ms=episode["feature_as_of_ms"], feature_available_at_ms=episode["feature_as_of_ms"],
            decision_timestamp_ms=decision, entry_eligible_timestamp_ms=eligible,
            expires_at_ms=episode["horizon_end_ms"] if self.config.entry_mode == "touch" else episode["confirmation_deadline_ms"],
            target=episode["target"], stop=episode["stop"])
        episode.update(signal_scheduled=True, entry_status="candidate", entry_price=fill_price, entry_timestamp_ms=fill_time)

    @staticmethod
    def _measure_after_stop(episode, ticks, prices):
        stop = episode["stop_touch_ms"]
        if stop is None:
            return
        sign = 1 if episode["direction"] == "long" else -1
        references = [("poc_after_stop_ms", episode["target"])]
        if episode["entry_price"] is not None:
            references.append(("return_to_entry_after_stop_ms", episode["entry_price"]))
        for field, reference in references:
            matches = np.flatnonzero((ticks > stop) & (sign * (prices - reference) >= 0))
            if episode[field] is None and len(matches):
                episode[field] = int(ticks[matches[0]])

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
            self._entry_status(signal, "position_blocked")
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
        self._entry_status(signal, "filled")
        return position

    def _entry_status(self, signal, status):
        for episode in self.observation_diagnostics["episodes"]:
            if episode["setup_id"] == signal["setup_id"]:
                episode["entry_status"] = status
                break

    def record_exit(self, key, *, price, timestamp_ms, reason):
        del self.positions[key]


def create_observer(config):
    if "observation_window" in config:
        raise ValueError("Declare the observation window through --start and --end")
    return RollingVolumeProfile(Config(**config))
