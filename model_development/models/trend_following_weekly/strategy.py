"""Daily range breakout: rolling/causal event-anchored raw-volume profiles.

Phase 1 --batch adapter. Execution, next-print fills and accounting belong to
the global observer. Research defaults are hypotheses, not selected checkpoints.
"""
from dataclasses import dataclass
from math import isfinite

import numpy as np
import pandas as pd

from indicator.research.atr import average_true_range, candle_true_range
from indicator.research.moving_average import moving_average
from indicator.volume_profile import build_basic_volume_profile
from model_development.observation_cache import aggregate_candles, source_identity
from utils.closed_candle_context import CandleContext, validate_signal_timing, timeframe_ms

DAY = timeframe_ms("1d")


@dataclass(frozen=True)
class Config:
    profile_mode: str = "rolling"
    rolling_days: int = 7
    range_days: int = 14
    range_max_efficiency: float = .30
    range_max_width_atr: float = 6.
    atr_days: int = 14
    breakout_buffer_atr: float = .10
    acceptance_days: int = 2
    acceptance_volume_fraction: float = .50
    ema_days: int = 50
    ema_slope_days: int = 5
    exit_days: int = 10
    stop_buffer_atr: float = .10
    profile_bins: int = 50
    value_area_fraction: float = .70
    directions: str = "both"
    variants: str = "BCT"
    context_mode: str = "fixed_range"
    consolidation_min_days: int = 3
    consolidation_max_days: int = 10
    consolidation_mean_tr_atr: float = .75
    consolidation_max_tr_atr: float = 1.
    consolidation_min_overlap: float = .25
    consolidation_release_tr_atr: float = 1.
    base_timeframe: str = "1d"
    calculation_timeframe: str = "1d"
    evaluation_timeframe: str = "1d"

    def __post_init__(self):
        periods = (self.rolling_days, self.range_days, self.atr_days,
                   self.acceptance_days, self.ema_days, self.ema_slope_days,
                   self.exit_days, self.profile_bins,
                   self.consolidation_min_days, self.consolidation_max_days)
        if any(type(v) is not int or v < 1 for v in periods):
            raise ValueError("Periods and bins must be positive integers")
        if self.range_days < 2 or self.acceptance_days < 2:
            raise ValueError("Range and acceptance require at least two daily candles")
        fractions = (self.range_max_efficiency, self.acceptance_volume_fraction,
                     self.value_area_fraction)
        if any(type(v) not in (int, float) or not isfinite(v) or not 0 < v <= 1 for v in fractions):
            raise ValueError("Fractions must be in (0, 1]")
        if any(type(v) not in (int, float) or not isfinite(v) or v <= 0
               for v in (self.range_max_width_atr, self.stop_buffer_atr)):
            raise ValueError("Width and stop buffer must be positive and finite")
        if (type(self.breakout_buffer_atr) not in (int, float)
                or not isfinite(self.breakout_buffer_atr) or self.breakout_buffer_atr < 0):
            raise ValueError("Breakout buffer must be finite and nonnegative")
        if self.profile_mode not in ("rolling", "anchored"):
            raise ValueError("Use rolling or anchored profiles")
        if self.context_mode not in ("fixed_range", "adaptive"):
            raise ValueError("Use fixed_range or adaptive context")
        if not 3 <= self.consolidation_min_days <= self.consolidation_max_days:
            raise ValueError("Consolidation requires 3 or more candles and ordered bounds")
        if any(type(v) not in (int, float) or not isfinite(v) or v <= 0 for v in (
                self.consolidation_mean_tr_atr, self.consolidation_max_tr_atr,
                self.consolidation_release_tr_atr)):
            raise ValueError("Consolidation TR ratios must be positive and finite")
        if (type(self.consolidation_min_overlap) not in (int, float)
                or not 0 < self.consolidation_min_overlap <= 1):
            raise ValueError("Consolidation overlap must be in (0, 1]")
        if not self.consolidation_mean_tr_atr <= self.consolidation_max_tr_atr <= self.consolidation_release_tr_atr:
            raise ValueError("Require mean TR <= max TR <= release TR ratios")
        if self.directions not in ("both", "long", "short"):
            raise ValueError("Use both, long or short directions")
        if (not self.variants or any(k not in "BCT" for k in self.variants)
                or len(set(self.variants)) != len(self.variants)):
            raise ValueError("Choose unique variants from B, C, T")
        if {self.base_timeframe, self.calculation_timeframe, self.evaluation_timeframe} != {"1d"}:
            raise ValueError("Weekly profiles use completed 1d UTC candles")

    @property
    def warmup_days(self):
        context = (self.atr_days + self.consolidation_max_days + 1
                   if self.context_mode == "adaptive" else self.range_days + 1)
        return max(context, self.rolling_days, self.atr_days + 1, self.exit_days + 1,
                   self.ema_days + self.ema_slope_days if "T" in self.variants else 0)


class WeeklyTrend:
    needs_observation_prints = True

    def __init__(self, config):
        self.config = config
        self.submodels = tuple(config.variants)
        self.pending, self.positions, self.position_blocks = {}, {}, []
        self.records = {key: [] for key in self.submodels}
        self.contexts, self.attempts = [], []
        self.context = self.attempt = None
        self.seed_floor = 0
        self.last_opening = None
        self.daily_volumes = {}
        self.anchor_levels = pd.Series(dtype=float)
        self.exit_due = {}
        self.observation_diagnostics = dict(
            version="ITER-003" if config.context_mode == "adaptive" else "ITER-002",
            contexts=self.contexts, opportunities=self.attempts,
            profile_weight="raw base quantity per price; no OHLC volume allocation",
            startup="cold context at report start; causal prior-range back-anchor",
            anchor_reset="consecutive closes outside frozen boundary, independent of trades/filters",
        )

    def evaluate(self, *args, **kwargs):
        raise ValueError("Weekly Trend requires Phase 1 --batch with cached raw prints")

    prepare_observation = evaluate

    def prepare_observation_window(self, start, end, source_start_ms, source_end_ms):
        # Daily cutoffs need not be month starts. Keep the same UTC-midnight
        # semantics, coverage checks and strategy state initialization.
        bounds = []
        for value in (start, end):
            if value is None:
                raise ValueError("Run boundaries must be UTC midnight dates")
            bound = pd.Timestamp(value)
            bound = bound.tz_localize("UTC") if bound.tz is None else bound.tz_convert("UTC")
            if pd.isna(bound) or bound != bound.normalize():
                raise ValueError("Run boundaries must be UTC midnight dates")
            bounds.append(int(bound.timestamp() * 1000))
        left, right = bounds
        if not (0 <= source_start_ms <= source_end_ms
                and source_start_ms // DAY * DAY <= left < right <= source_end_ms):
            raise ValueError("Source coverage does not bracket the requested window")
        # Keep the requested report date, skip the source's partial first day,
        # and let each feature complete its own causal seed during replay.
        first_full_day = (source_start_ms + DAY - 1) // DAY * DAY
        required_start = max(0, left - self.config.warmup_days * DAY)
        warmup = max(first_full_day, required_start)
        available = max(0, (left - first_full_day) // DAY)
        self.window = dict(
            effective_start_utc=pd.Timestamp(left, unit="ms", tz="UTC").isoformat(),
            effective_end_exclusive_utc=pd.Timestamp(right, unit="ms", tz="UTC").isoformat(),
            start_ms=left, end_ms=right, warmup_start_ms=warmup,
            source_start_ms=int(source_start_ms), source_end_ms=int(source_end_ms),
            first_complete_day_ms=first_full_day,
            warmup_required_days=self.config.warmup_days,
            warmup_available_days=min(available, self.config.warmup_days),
            warmup_missing_days=max(0, self.config.warmup_days - available),
            readiness_policy="wait for required closed features; no fabricated prehistory",
        )
        return self.window

    def prepare_observation_from_cache(self, minutes, *, start_ms, as_of_ms, prints):
        if (start_ms, as_of_ms) != (self.window["start_ms"], self.window["end_ms"]):
            raise ValueError("Weekly Trend requires a single continuous observation interval")
        self.prints = prints
        if self.window["warmup_start_ms"] >= as_of_ms:
            self.days, self.candidates = {}, {}
            self.observation_diagnostics["readiness"] = dict(
                status="no_complete_daily_candle", first_context_at_ms=None)
            return []
        daily = aggregate_candles(minutes, "1d", self.window["warmup_start_ms"], as_of_ms)
        bars = CandleContext(daily, as_of_ms=as_of_ms, base_timeframe="1d").candles("1d")
        c = self.config
        bars["atr"] = average_true_range(bars.high, bars.low, bars.close, c.atr_days)
        bars["prior_atr"] = bars.atr.shift(1)
        bars["ema"] = moving_average(bars.close, c.ema_days, method="ema")
        bars["prior_ema"] = bars.ema.shift(c.ema_slope_days)
        # Qualification uses N completed candles strictly before the attempt.
        prior_close = bars.close.shift(1)
        travel = prior_close.diff().abs().rolling(c.range_days - 1).sum()
        displacement = (prior_close - prior_close.shift(c.range_days - 1)).abs()
        bars["range_efficiency"] = (displacement / travel.where(travel != 0)).where(travel != 0, 0.)
        bars["range_high"] = bars.high.shift(1).rolling(c.range_days).max()
        bars["range_low"] = bars.low.shift(1).rolling(c.range_days).min()
        bars["exit_low"] = bars.low.shift(1).rolling(c.exit_days).min()
        bars["exit_high"] = bars.high.shift(1).rolling(c.exit_days).max()
        bars["true_range"] = candle_true_range(bars.high, bars.low, bars.close)
        bars["maintenance_tr"] = bars.true_range.rolling(c.consolidation_min_days).mean()
        self.candidates = {}
        if c.context_mode == "adaptive":
            for length in range(c.consolidation_min_days, c.consolidation_max_days + 1):
                high = bars.high.rolling(length).max()
                low = bars.low.rolling(length).min()
                width = high - low
                overlap = (bars.high.rolling(length).min() - bars.low.rolling(length).max()).clip(lower=0) / width.where(width > 0)
                reference = bars.atr.shift(length)
                mean_tr = bars.true_range.rolling(length).mean() / reference
                max_tr = bars.true_range.rolling(length).max() / reference
                valid = ((reference > 0) & (width > 0)
                         & (mean_tr <= c.consolidation_mean_tr_atr)
                         & (max_tr <= c.consolidation_max_tr_atr)
                         & (overlap >= c.consolidation_min_overlap))
                for opening in bars.loc[valid].timestamp_ms:
                    index = pd.Timestamp(int(opening), unit="ms", tz="UTC")
                    # Keep all valid suffixes: a prior anchor's release may
                    # exclude the longest while a newer shorter base is valid.
                    self.candidates.setdefault(int(opening), []).append(dict(
                        anchor_start_ms=int(opening) - (length - 1) * DAY,
                        seed_high=float(high.loc[index]), seed_low=float(low.loc[index]),
                        reference_atr=float(reference.loc[index]), seed_days=length,
                        seed_mean_tr_atr=float(mean_tr.loc[index]),
                        seed_max_tr_atr=float(max_tr.loc[index]),
                        seed_overlap=float(overlap.loc[index])))
        self.days = {int(b.timestamp_ms): b for b in bars.itertuples() if b.timestamp_ms >= start_ms}
        readiness = dict(status="waiting_features", first_context_at_ms=None)
        for name, ready in (("atr", bars.atr.notna()),
                            ("trend", bars.ema.notna() & bars.prior_ema.notna())):
            readiness[name + "_first_available_ms"] = int(bars.loc[ready].available_at_ms.iloc[0]) if ready.any() else None
        self.observation_diagnostics["readiness"] = readiness
        return [(opening, int(b.end_ms)) for opening, b in self.days.items()]

    def _daily_volume(self, opening):
        """Read each completed day's exact price/quantity distribution once.

        RawPrints owns source ordering/identity checks. Quantity reads are also
        bracketed by its pinned source fingerprint, including warmup data.
        """
        if opening in self.daily_volumes:
            return self.daily_volumes[opening]
        first, offset = self.prints.first(opening)
        last, limit = self.prints.first(opening + DAY)
        parts = []
        for group in range(first, min(last + 1, len(self.prints.groups))):
            left = offset if group == first else 0
            right = limit if group == last else None
            if right == left:
                continue
            self.prints.arrays(group)
            source, index, _, _ = self.prints.groups[group]
            file_index = self.prints.source_index[id(source)]
            path = self.prints.paths[file_index]
            expected = self.prints.identities[file_index]
            if source_identity([path])[0] != expected:
                raise ValueError("Raw source changed before profile quantity read")
            table = source.read_row_group(index, columns=["price", "qty"]).slice(left)
            if right is not None:
                table = table.slice(0, right - left)
            if source_identity([path])[0] != expected:
                raise ValueError("Raw source changed during profile quantity read")
            trades = table.to_pandas()
            if (not np.isfinite(trades.to_numpy()).all() or (trades <= 0).any().any()):
                raise ValueError("Invalid raw price/quantity for profile")
            parts.append(trades.groupby("price", sort=False).qty.sum())
        if not parts:
            raise ValueError("Missing complete-day raw volume")
        levels = pd.concat(parts).groupby(level=0, sort=True).sum()
        self.daily_volumes[opening] = levels
        return levels

    def _profile(self, opening):
        c = self.config
        if c.profile_mode == "rolling":
            start = opening - c.rolling_days * DAY
            if c.context_mode == "adaptive":
                start = max(start, self.context["anchor_start_ms"])
            levels = pd.concat([self._daily_volume(day) for day in range(start, opening, DAY)])
            levels = levels.groupby(level=0, sort=True).sum()
        else:
            start = self.context["anchor_start_ms"]
            for day in range(self.context["profile_end_ms"], opening, DAY):
                self.anchor_levels = self.anchor_levels.add(self._daily_volume(day), fill_value=0.)
            self.context["profile_end_ms"] = opening
            levels = self.anchor_levels
        profile = build_basic_volume_profile(
            levels.rename("qty").rename_axis("price").reset_index(),
            n_bins=c.profile_bins, value_area_pct=c.value_area_fraction,
        )
        return dict(start_ms=start, end_exclusive_ms=opening,
                    high=profile["session_high"], low=profile["session_low"],
                    poc=profile["poc_price"], vah=profile["vah"], val=profile["val"],
                    total_volume=profile["total_volume"])

    def _seed(self, opening, bar):
        c = self.config
        if not (isfinite(bar.exit_low) and isfinite(bar.exit_high)):
            return  # The declared channel exit must be available before entry.
        if c.context_mode == "adaptive":
            candidate = next((item for item in reversed(self.candidates.get(opening, []))
                              if item["anchor_start_ms"] >= self.seed_floor), None)
            if candidate is None:
                return
            start = candidate["anchor_start_ms"]
            self.context = dict(candidate, context_id=str(opening),
                known_at_ms=int(bar.end_ms), profile_end_ms=start, status="active")
            self.contexts.append(self.context)
            self.anchor_levels = pd.Series(dtype=float)
            readiness = self.observation_diagnostics["readiness"]
            readiness["status"] = "ready"
            if readiness["first_context_at_ms"] is None:
                readiness["first_context_at_ms"] = int(bar.end_ms)
            return
        start = opening - c.range_days * DAY
        if (start < self.seed_floor or not isfinite(bar.prior_atr) or bar.prior_atr <= 0
                or not isfinite(bar.range_efficiency)
                or bar.range_efficiency > c.range_max_efficiency
                or not 0 < bar.range_high - bar.range_low <= c.range_max_width_atr * bar.prior_atr):
            return
        self.context = dict(
            context_id=str(opening), anchor_start_ms=start,
            known_at_ms=int(bar.end_ms), profile_end_ms=start, status="active",
            seed_efficiency=float(bar.range_efficiency),
            seed_high=float(bar.range_high), seed_low=float(bar.range_low),
        )
        self.contexts.append(self.context)
        self.anchor_levels = pd.Series(dtype=float)
        readiness = self.observation_diagnostics["readiness"]
        readiness["status"] = "ready"
        if readiness["first_context_at_ms"] is None:
            readiness["first_context_at_ms"] = int(bar.end_ms)

    def _maintenance_ok(self, bar):
        return (isfinite(bar.maintenance_tr)
                and bar.maintenance_tr <= self.config.consolidation_release_tr_atr * self.context["reference_atr"])

    def _release_context(self, bar, reason):
        self.context.update(status=reason, invalidated_at_ms=int(bar.end_ms))
        self.seed_floor = self.context["anchor_start_ms"] + DAY
        self.context = self.attempt = None
        self.anchor_levels = pd.Series(dtype=float)

    @staticmethod
    def _sign(direction):
        return 1 if direction == "long" else -1

    def _add_acceptance_volume(self, attempt, bar):
        volume = self._daily_volume(int(bar.timestamp_ms))
        sign = self._sign(attempt["direction"])
        outside = volume[sign * (volume.index - attempt["value_edge"]) > 0].sum()
        attempt["outside_volume"] += float(outside)
        attempt["observed_volume"] += float(volume.sum())
        attempt["acceptance_fraction"] = attempt["outside_volume"] / attempt["observed_volume"]
        attempt["low"] = min(attempt["low"], float(bar.low))
        attempt["high"] = max(attempt["high"], float(bar.high))

    def evaluate_prepared(self, opening_ms, *, decision_timestamp_ms):
        bar = self.days[opening_ms]
        if (decision_timestamp_ms < bar.available_at_ms or self.pending
                or (self.last_opening is not None and opening_ms != self.last_opening + DAY)):
            raise ValueError("Decision must be causal, consecutive and have no unresolved entry")
        self.last_opening = opening_ms
        self.exit_due = {}
        for key, signal in self.positions.items():
            sign = self._sign(signal["direction"])
            if sign * (bar.close - signal["edge"]) <= 0:
                self.exit_due[key] = "failed_breakout_close_next_print"
            elif ((sign == 1 and bar.close < bar.exit_low)
                  or (sign == -1 and bar.close > bar.exit_high)):
                self.exit_due[key] = "channel_close_next_print"

        was_searching = self.context is None
        if was_searching:
            self._seed(opening_ms, bar)
        if self.context is not None:
            if was_searching and self.config.context_mode == "adaptive":
                pass  # The recognition candle belongs to the base, never its breakout.
            elif self.attempt is not None:
                self._confirm(bar, decision_timestamp_ms)
            else:
                profile = self._profile(opening_ms)
                adaptive = self.config.context_mode == "adaptive"
                high = self.context["seed_high"] if adaptive else profile["high"]
                low = self.context["seed_low"] if adaptive else profile["low"]
                for direction, edge in (("long", high), ("short", low)):
                    sign = self._sign(direction)
                    threshold = edge + sign * self.config.breakout_buffer_atr * bar.prior_atr
                    if sign * (bar.close - threshold) > 0:
                        self._start_attempt(bar, profile, direction, edge, threshold, decision_timestamp_ms)
                        break
                if adaptive and self.attempt is None and not self._maintenance_ok(bar):
                    self._release_context(bar, "invalidated_by_expansion")
        # Retain only the daily pieces needed for the next range/rolling window.
        cutoff = opening_ms - max(self.config.range_days, self.config.rolling_days) * DAY
        self.daily_volumes = {d: v for d, v in self.daily_volumes.items() if d >= cutoff}

    def _start_attempt(self, bar, profile, direction, edge, threshold, decision_ms):
        attempt = dict(
            setup_id=f"{bar.timestamp_ms}:{direction}", context_id=self.context["context_id"],
            d0_ms=int(bar.timestamp_ms), direction=direction, edge=float(edge),
            threshold=float(threshold), atr_d0=float(bar.prior_atr), profile=profile,
            value_edge=profile["vah"] if direction == "long" else profile["val"],
            low=float(bar.low), high=float(bar.high), consecutive_closes=1,
            outside_volume=0., observed_volume=0., state="awaiting_acceptance",
            status={k: "waiting_confirmation" for k in self.submodels},
        )
        self.attempt = attempt
        self.attempts.append(attempt)
        self._add_acceptance_volume(attempt, bar)
        if "B" in self.submodels:
            self._signal("B", attempt, bar, decision_ms)

    def _confirm(self, bar, decision_ms):
        attempt = self.attempt
        self._add_acceptance_volume(attempt, bar)
        sign = self._sign(attempt["direction"])
        if sign * (bar.close - attempt["threshold"]) <= 0:
            attempt["state"] = "failed_acceptance"
            for key, status in attempt["status"].items():
                if status == "waiting_confirmation":
                    attempt["status"][key] = "failed_acceptance"
            # Preserve the anchor; its profile includes the failed excursion.
            self.attempt = None
            if self.config.context_mode == "adaptive" and not self._maintenance_ok(bar):
                self._release_context(bar, "invalidated_by_expansion")
            return
        attempt["consecutive_closes"] += 1
        if attempt["consecutive_closes"] < self.config.acceptance_days:
            return
        attempt["state"] = "price_accepted"
        attempt["confirmed_at_ms"] = int(bar.end_ms)
        volume_ok = attempt["acceptance_fraction"] >= self.config.acceptance_volume_fraction
        recent = pd.concat([self._daily_volume(day)
                            for day in range(attempt["d0_ms"], int(bar.end_ms), DAY)])
        recent = recent.groupby(level=0, sort=True).sum().rename("qty").rename_axis("price").reset_index()
        recent_profile = build_basic_volume_profile(
            recent, n_bins=self.config.profile_bins,
            value_area_pct=self.config.value_area_fraction)
        recent_poc = recent_profile["poc_price"]
        # Require the WHOLE POC bin outside value. Changing the profile's range
        # can move a bin midpoint without moving its underlying price cluster.
        poc_near_edge = recent_poc - sign * recent_profile["bin_width"] / 2
        value_ok = sign * (poc_near_edge - attempt["value_edge"]) > 0
        trend_ok = (isfinite(bar.ema) and isfinite(bar.prior_ema)
                    and sign * (bar.close - bar.ema) > 0
                    and sign * (bar.ema - bar.prior_ema) > 0)
        attempt["volume_accepted"] = bool(volume_ok)
        attempt["acceptance_poc"] = float(recent_poc)
        attempt["acceptance_poc_near_edge"] = float(poc_near_edge)
        attempt["value_migrated"] = bool(value_ok)
        attempt["trend_accepted"] = bool(trend_ok)
        for key in (k for k in self.submodels if k != "B"):
            if not volume_ok:
                attempt["status"][key] = "volume_rejected"
            elif not value_ok:
                attempt["status"][key] = "value_not_migrated"
            elif key == "T" and not (isfinite(bar.ema) and isfinite(bar.prior_ema)):
                attempt["status"][key] = "trend_not_ready"
            elif key == "T" and not trend_ok:
                attempt["status"][key] = "trend_rejected"
            else:
                self._signal(key, attempt, bar, decision_ms)
        # Structural reset is shared by B/C/T, independent of their outcomes.
        if self.config.context_mode == "adaptive":
            self._release_context(bar, "invalidated_by_escape")
        else:
            self.context.update(status="invalidated_by_escape", invalidated_at_ms=int(bar.end_ms))
            self.seed_floor = int(bar.end_ms)
            self.context = self.attempt = None
            self.anchor_levels = pd.Series(dtype=float)

    def _signal(self, key, attempt, bar, decision_ms):
        direction = attempt["direction"]
        if self.config.directions not in ("both", direction):
            attempt["status"][key] = "direction_disabled"
            return
        sign = self._sign(direction)
        extreme = min(attempt["low"], attempt["edge"]) if sign == 1 else max(attempt["high"], attempt["edge"])
        stop = extreme - sign * self.config.stop_buffer_atr * attempt["atr_d0"]
        signal = dict(
            setup_id=f"{attempt['setup_id']}:{key}", submodel_key=key, direction=direction,
            feature_as_of_ms=int(bar.end_ms), feature_available_at_ms=int(bar.available_at_ms),
            decision_timestamp_ms=int(decision_ms), entry_eligible_timestamp_ms=int(decision_ms),
            stop=float(stop), target=sign * float("inf"), edge=attempt["edge"],
            entry_threshold=attempt["threshold"], attempt=attempt,
        )
        validate_signal_timing(signal)
        blocking = self.positions.get(key)
        if blocking is not None:
            attempt["status"][key] = "position_block"
            self.position_blocks.append(dict(signal, blocking_setup_id=blocking["setup_id"],
                blocking_entry_timestamp_ms=blocking["entry_eligible_timestamp_ms"]))
            return
        attempt["status"][key] = "pending"
        self.pending[key] = signal

    def accept_fill(self, key, *, price, timestamp_ms):
        signal = self.pending[key]
        if timestamp_ms < signal["entry_eligible_timestamp_ms"] or not isfinite(price) or price <= 0:
            raise ValueError("Invalid or premature entry print")
        self.pending.pop(key)
        sign = self._sign(signal["direction"])
        if signal["stop"] <= 0 or sign * (price - signal["stop"]) <= 0:
            signal["attempt"]["status"][key] = "invalid_fill_geometry"
            return None
        if sign * (price - signal["entry_threshold"]) <= 0:
            signal["attempt"]["status"][key] = "entry_no_longer_valid"
            return None
        signal["attempt"]["status"][key] = "open"
        self.positions[key] = signal
        return signal

    def decision_exit_reason(self, key):
        return self.exit_due.get(key)

    def record_observation_exit(self, row):
        attempt = self.positions[row["submodel_id"]]["attempt"]
        attempt.setdefault("results", {})[row["submodel_id"]] = {
            k: row[k] for k in ("gross_R", "net_R", "exit_reason")}

    def record_exit(self, key, *, price, timestamp_ms, reason):
        signal = self.positions.pop(key)
        signal["attempt"]["status"][key] = "closed"
        # Trading lifecycle never resets the profile anchor.

    def finish_observation(self):
        for key, signal in self.positions.items():
            signal["attempt"]["status"][key] = "censored"
        for attempt in self.attempts:
            for key, status in attempt["status"].items():
                if status == "waiting_confirmation":
                    attempt["status"][key] = "incomplete_acceptance"
        self.observation_diagnostics["opportunity_count"] = len(self.attempts)
        unfinished = {"censored", "incomplete_acceptance", "pending", "open"}
        comparable = [a for a in self.attempts if not unfinished.intersection(a["status"].values())]
        self.observation_diagnostics["comparable_opportunities"] = len(comparable)
        self.observation_diagnostics["per_opportunity"] = {
            key: {metric: sum(a.get("results", {}).get(key, {}).get(metric, 0.)
                              for a in comparable) / len(comparable)
                  for metric in ("gross_R", "net_R")}
            for key in self.submodels
        } if comparable else {}


def create_observer(config):
    return WeeklyTrend(Config(**config))
