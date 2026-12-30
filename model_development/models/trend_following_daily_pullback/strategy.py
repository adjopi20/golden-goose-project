"""Phase 1 daily breakout and pullback comparison on closed UTC candles."""
from dataclasses import dataclass
from math import isfinite

import pandas as pd

from indicator.research.atr import average_true_range
from indicator.research.moving_average import moving_average
from indicator.volume_profile import build_basic_volume_profile
from model_development.observation_cache import aggregate_candles
from model_development.phase_1.observe import timestamp
from utils.closed_candle_context import CandleContext, timeframe_ms, validate_signal_timing


DAY = timeframe_ms("1d")


@dataclass(frozen=True)
class Config:
    ema_days: int = 20
    slope_days: int = 5
    breakout_days: int = 20
    pullback_days: int = 3
    variants: str = "ABC"
    atr_days: int = 14
    pullback_tolerance_atr: float = 0.0
    profile_bins: int = 50
    value_area_fraction: float = 0.70
    stop_buffer: float = 0.01
    base_timeframe: str = "1d"
    calculation_timeframe: str = "1d"
    evaluation_timeframe: str = "1d"

    def __post_init__(self):
        periods = (self.ema_days, self.slope_days, self.breakout_days,
                   self.pullback_days, self.profile_bins, self.atr_days)
        if any(type(value) is not int or value < 1 for value in periods):
            raise ValueError("Periods and profile bins must be positive integers")
        if self.variants not in ("ABC", "B"):
            raise ValueError("Use ABC for the comparison or B for the pullback study")
        if (type(self.pullback_tolerance_atr) not in (int, float)
                or not 0 <= self.pullback_tolerance_atr < float("inf")):
            raise ValueError("Pullback tolerance must be finite and nonnegative")
        if (type(self.value_area_fraction) not in (int, float)
                or type(self.stop_buffer) not in (int, float)
                or not 0 < self.value_area_fraction <= 1
                or not 0 < self.stop_buffer < float("inf")):
            raise ValueError("Invalid value area fraction or stop buffer")
        if {self.base_timeframe, self.calculation_timeframe, self.evaluation_timeframe} != {"1d"}:
            raise ValueError("Daily Pullback requires 1d UTC candles")


def profile_vah(prints, start, end, config):
    """Aggregate raw quantity per price in [start, end), excluding D0."""
    first, offset = prints.first(start)
    last, limit = prints.first(end)
    levels = []
    for group in range(first, min(last + 1, len(prints.groups))):
        left = offset if group == first else 0
        right = limit if group == last else None
        if right == left:
            continue
        source, index, _, _ = prints.groups[group]
        table = source.read_row_group(index, columns=["price", "qty"]).slice(left)
        if right is not None:
            table = table.slice(0, right - left)
        trades = table.to_pandas()
        levels.append(trades.groupby("price", sort=False).qty.sum())
    if not levels:
        raise ValueError("Missing trades for the pre-breakout profile")
    volume = pd.concat(levels).groupby(level=0, sort=False).sum().reset_index()
    return build_basic_volume_profile(
        volume, n_bins=config.profile_bins, value_area_pct=config.value_area_fraction
    )["vah"]


class DailyPullback:
    needs_observation_prints = True

    def __init__(self, config):
        self.config = config
        self.submodels = tuple(config.variants)
        self.pending = {}
        self.positions = {}
        self.position_blocks = []
        self.records = {key: [] for key in self.submodels}
        self.opportunities = []
        self.waiting = []
        self.observation_diagnostics = {"opportunities": self.opportunities}

    def evaluate(self, *args, **kwargs):
        raise ValueError("Daily Pullback requires --batch with the cached raw trade reader")

    prepare_observation = evaluate

    def prepare_observation_window(self, start, end, source_start_ms, source_end_ms):
        left, right = timestamp(start), timestamp(end)
        if not source_start_ms <= left < right <= source_end_ms:
            raise ValueError("Source must bracket the requested UTC observation window")
        first_full_day = (source_start_ms + DAY - 1) // DAY * DAY
        required = max(self.config.breakout_days, self.config.ema_days + self.config.slope_days - 1)
        if self.config.pullback_tolerance_atr:
            required = max(required, self.config.atr_days)
        warmup = max(first_full_day, left - required * DAY)
        self.window = dict(
            effective_start_utc=pd.Timestamp(left, unit="ms", tz="UTC").isoformat(),
            effective_end_exclusive_utc=pd.Timestamp(right, unit="ms", tz="UTC").isoformat(),
            start_ms=left, end_ms=right, warmup_start_ms=warmup,
            source_start_ms=int(source_start_ms), source_end_ms=int(source_end_ms),
        )
        return self.window

    def prepare_observation_from_cache(self, minutes, *, start_ms, as_of_ms, prints):
        if (start_ms, as_of_ms) != (self.window["start_ms"], self.window["end_ms"]):
            raise ValueError("Daily Pullback requires one continuous source interval")
        config = self.config
        self.prints = prints
        warmup = self.window["warmup_start_ms"]
        daily = aggregate_candles(minutes, "1d", warmup, as_of_ms)
        bars = CandleContext(daily, as_of_ms=as_of_ms, base_timeframe="1d").candles("1d")
        ema = moving_average(bars.close, config.ema_days, method="ema")
        bars["ema"] = ema
        bars["prior_ema"] = ema.shift(config.slope_days)
        bars["level"] = bars.high.shift(1).rolling(config.breakout_days).max()
        bars["atr"] = average_true_range(bars.high, bars.low, bars.close, window=config.atr_days)
        self.days = {bar.timestamp_ms: bar for bar in bars.itertuples() if bar.timestamp_ms >= start_ms}
        return [(opening, bar.end_ms) for opening, bar in self.days.items()]

    def evaluate_prepared(self, opening_ms, *, decision_timestamp_ms):
        bar = self.days[opening_ms]
        if decision_timestamp_ms < bar.available_at_ms or self.pending:
            raise ValueError("Invalid decision time or unresolved entry")
        self.exit_due = bar.close < bar.ema
        for opportunity in self.waiting:
            age = (opening_ms - opportunity["d0_ms"]) // DAY
            level = opportunity["level"]
            low = min(opportunity.get("pullback_low", bar.low), bar.low)
            opportunity["pullback_low"] = low
            for key, status in opportunity["status"].items():
                if status != "waiting":
                    continue
                if bar.close < level:
                    opportunity["status"][key] = "invalidated"
                elif bar.close > level and bar.low <= opportunity["entry_limits"][key]:
                    self._signal(key, opportunity, bar, low, decision_timestamp_ms)
                elif age == self.config.pullback_days:
                    opportunity["status"][key] = "expired"
        self.waiting = [item for item in self.waiting if "waiting" in item["status"].values()]

        if bar.close > bar.level and bar.close > bar.ema > bar.prior_ema:
            tolerance = self.config.pullback_tolerance_atr
            if tolerance and not isfinite(bar.atr):
                return
            # Fix the upper edge at D0. Later candles cannot widen the zone.
            limit = bar.level + tolerance * bar.atr if tolerance else bar.level
            opportunity = dict(
                d0_ms=opening_ms, level=bar.level, d0_low=bar.low,
                atr_d0=bar.atr if isfinite(bar.atr) else None,
                entry_limits={"B": limit},
                status={key: "waiting" for key in self.submodels},
            )
            if "C" in self.submodels:
                start = opening_ms - self.config.breakout_days * DAY
                opportunity["vah"] = profile_vah(self.prints, start, opening_ms, self.config)
                opportunity["entry_limits"]["C"] = min(bar.level, opportunity["vah"])
            self.opportunities.append(opportunity)
            self.waiting.append(opportunity)
            if "A" in self.submodels:
                self._signal("A", opportunity, bar, bar.low, decision_timestamp_ms)

    def _signal(self, key, opportunity, bar, low, decision_ms):
        signal = dict(
            setup_id=f"{opportunity['d0_ms']}:{key}", submodel_key=key, direction="long",
            feature_as_of_ms=bar.end_ms, feature_available_at_ms=bar.available_at_ms,
            decision_timestamp_ms=decision_ms, entry_eligible_timestamp_ms=decision_ms,
            stop=low - self.config.stop_buffer, target=float("inf"),
        )
        validate_signal_timing(signal)
        blocking = self.positions.get(key) or self.pending.get(key)
        if blocking:
            opportunity["status"][key] = "blocked"
            self.position_blocks.append(dict(
                signal, blocking_setup_id=blocking["setup_id"],
                blocking_entry_timestamp_ms=blocking["entry_eligible_timestamp_ms"],
            ))
            return
        opportunity["status"][key] = "pending"
        self.pending[key] = dict(signal, opportunity=opportunity)

    def accept_fill(self, key, *, price, timestamp_ms):
        signal = self.pending.pop(key)
        if timestamp_ms < signal["entry_eligible_timestamp_ms"] or not isfinite(price):
            raise ValueError("Invalid entry print")
        status = signal["opportunity"]["status"]
        if not 0 < signal["stop"] < price:
            status[key] = "invalid_stop"
            return None
        status[key] = "open"
        self.positions[key] = signal
        return signal

    def decision_exit_reason(self, key):
        return "ema_close_next_print" if self.exit_due else None

    def record_observation_exit(self, row):
        key = row["submodel_id"]
        opportunity = self.positions[key]["opportunity"]
        opportunity.setdefault("results", {})[key] = dict(
            gross_R=row["gross_R"], net_R=row["net_R"], exit_reason=row["exit_reason"]
        )

    def record_exit(self, key, *, price, timestamp_ms, reason):
        signal = self.positions.pop(key)
        signal["opportunity"]["status"][key] = "closed"

    def finish_observation(self):
        for signal in self.positions.values():
            signal["opportunity"]["status"][signal["submodel_key"]] = "censored"
        for opportunity in self.opportunities:
            for key, status in opportunity["status"].items():
                if status == "waiting":
                    opportunity["status"][key] = "incomplete_window"
        self.observation_diagnostics["breakouts"] = len(self.opportunities)
        # Use one common denominator. A censored trade or unfinished wait
        # prevents a complete comparison for that breakout in the selected arms.
        comparable = [item for item in self.opportunities
                      if not {"censored", "incomplete_window"}.intersection(item["status"].values())]
        self.observation_diagnostics["comparable_breakouts"] = len(comparable)
        self.observation_diagnostics["per_breakout"] = {
            key: {metric: sum(item.get("results", {}).get(key, {}).get(metric, 0.)
                              for item in comparable) / len(comparable)
                  for metric in ("gross_R", "net_R")}
            for key in self.submodels
        } if comparable else {}


def create_observer(config):
    return DailyPullback(Config(**config))
