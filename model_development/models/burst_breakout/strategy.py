"""Burst breakout research on hourly or daily closed candles."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

# Historical cache namespaces and checkpoint IDs survive model renaming.
FLOW_INTERPRETATIONS = ("static", "dynamic", "price_persistence", "static_or_persistence")

def detect_breakout_entries(candles: pd.DataFrame, *, lookback_hours=12) -> pd.DataFrame:
    """Signal at candle close, with entry at the next observed hourly open."""
    if type(lookback_hours) is not int or lookback_hours < 2:
        raise ValueError("lookback_hours must be an integer of at least 2")
    index = candles.index
    if not isinstance(index, pd.DatetimeIndex) or index.hasnans:
        raise ValueError("Expected a DatetimeIndex")
    if not index.to_series().diff().iloc[1:].eq(pd.Timedelta(hours=1)).all():
        raise ValueError("Expected an hourly grid with explicit empty hours")

    prices = candles[["open", "high", "low", "close"]].astype(float)
    observed = prices.notna().any(axis=1)
    opens, high, low, close = (prices[name] for name in prices)
    if not np.isfinite(prices.loc[observed].to_numpy()).all():
        raise ValueError("Expected finite OHLC for measured candles")
    if ((low <= 0) | (opens < low) | (opens > high) | (close < low) | (close > high)).any():
        raise ValueError("Expected positive OHLC with open and close within high/low")

    volume = candles["volume"].astype(float).where(observed)
    if not np.isfinite(volume[observed]).all() or (volume < 0).any():
        raise ValueError("Expected finite, nonnegative volume")
    signed_body = close - opens
    body = signed_body.abs()
    body_limit = body.shift().rolling(lookback_hours).quantile(0.85)
    volume_limit = volume.shift().rolling(lookback_hours).quantile(0.85)
    confirmed = (body > body_limit) & (volume > volume_limit)
    side = np.sign(signed_body.where(confirmed, 0)).astype(int)

    # Prior highs and lows set the protective stop only.
    prior_low = low.shift().rolling(lookback_hours).min()
    prior_high = high.shift().rolling(lookback_hours).max()
    entry_side = side.shift(fill_value=0).where(observed, 0)
    return pd.DataFrame({
        "breakout_side": side,
        "breakout_stop": prior_low.where(side.eq(1), prior_high.where(side.eq(-1))),
        "entry_side": entry_side,
        "entry_price": opens.where(entry_side.ne(0)),
    })


def simulate_trades(candles: pd.DataFrame) -> pd.DataFrame:
    """Replay one position at a time using hourly OHLC and fixed range stops."""
    signals = detect_breakout_entries(candles)
    bars = candles[["open", "high", "low"]].astype(float)
    entries = signals.assign(
        entry_stop=signals["breakout_stop"].shift(),
    )
    trades = []
    position = None
    for bar, entry in zip(bars.itertuples(), entries.itertuples()):
        if pd.isna(bar.open):
            continue
        if position is None and entry.entry_side:
            stop = entry.entry_stop
            position = dict(
                entry_time=bar.Index, side=entry.entry_side,
                entry_price=entry.entry_price, stop_price=stop,
                exit_time=pd.NaT, exit_price=np.nan, exit_reason=None,
            )
            trades.append(position)

        if position is None:
            continue
        stop = position["stop_price"]
        if bar.Index - position["entry_time"] >= pd.Timedelta(hours=24):
            price, reason = bar.open, "time"
        elif position["side"] == 1 and bar.low <= stop:
            price, reason = min(bar.open, stop), "stop"
        elif position["side"] == -1 and bar.high >= stop:
            price, reason = max(bar.open, stop), "stop"
        else:
            continue
        position.update(exit_time=bar.Index, exit_price=price, exit_reason=reason)
        position = None

    return pd.DataFrame(trades, columns=[
        "entry_time", "side", "entry_price", "stop_price",
        "exit_time", "exit_price", "exit_reason",
    ])


def _profile_signals(path, minutes, start, end, *, burst=False, cache_dir=None, cache_info=None, lookback_hours=None):
    """Freeze the profile and aggression thresholds at each hour boundary."""
    from collections import deque
    from functools import lru_cache

    from indicator.volume_profile import build_basic_volume_profile
    from model_development.observation_cache import RawPrints

    lookback = (24 if burst else 12) if lookback_hours is None else lookback_hours
    if type(lookback) is not int or (lookback not in (12, 16, 24) if burst else lookback != 12):
        raise ValueError("Profile burst requires 12/16/24 hours; profile aggression requires 12 hours")
    feature_cache = None
    if burst and cache_dir is not None:
        import inspect
        import json
        import hashlib
        import sys
        from model_development.observation_cache import digest, source_identity
        from indicator import volume_profile

        identity = dict(
            source=source_identity([path]), start=start, end=end,
            builder=hashlib.sha256(inspect.getsource(_profile_signals).encode()).hexdigest(),
            profile_source=digest(volume_profile.__file__),
            raw_reader_source=digest(sys.modules[RawPrints.__module__].__file__),
            numpy=np.__version__, pandas=pd.__version__,
            lookback_hours=lookback, bins=50, value_fraction=0.70,
        )
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        feature_cache = cache_dir / "breakout_kontol" / key
        metadata_path = feature_cache / "cache.json"
        if metadata_path.exists():
            saved = json.loads(metadata_path.read_text(encoding="utf-8"))
            data_path = feature_cache / "profile_features.parquet"
            if saved["identity"] != identity or digest(data_path) != saved["sha256"]:
                raise ValueError("Profile feature cache identity/checksum mismatch")
            if cache_info is not None:
                cache_info.update(path=str(feature_cache), reused=True, rows=saved["rows"])
            return _burst_signals_from_features(pd.read_parquet(data_path), end)

    hour = 3_600_000
    minute = 60_000
    baseline_minutes = 30 * 24 * 60
    columns = ["buy_volume", "sell_volume"]
    if not burst:
        if not set(columns).issubset(minutes.columns):
            raise ValueError("Profile breakout requires Binance aggressor-side data")
        grid = np.arange(start - baseline_minutes * minute, end, minute)
        flow = minutes.set_index("timestamp_ms")[columns].reindex(grid)
        thresholds = flow.shift().rolling(
            baseline_minutes, min_periods=27 * 24 * 60
        ).quantile(0.85)

    import time
    last_progress = time.monotonic()
    reader = RawPrints([path])
    signals = []
    features = []
    first_signal_hour = start - hour if burst else start
    first_profile_hour = first_signal_hour - lookback * hour
    first_full_source_hour = (reader.groups[0][2] + hour - 1) // hour * hour
    history = deque(maxlen=lookback)
    last_eligibility = None

    @lru_cache(maxsize=2)
    def arrays(group):
        source, index, _, _ = reader.groups[group]
        names = ["timestamp", "price", "qty"]
        if not burst:
            names.append("is_buyer_maker")
        table = source.read_row_group(index, columns=names)
        return tuple(table[name].combine_chunks().to_numpy(zero_copy_only=False) for name in names)

    try:
        group = int(np.searchsorted(reader.ends, first_profile_hour))
        for opening in range(first_profile_hour, end, hour):
            if feature_cache is not None and time.monotonic() - last_progress >= 20:
                print(f"Profile cache: {len(features):,} hourly profiles through "
                      f"{pd.Timestamp(opening, unit='ms', tz='UTC')}", flush=True)
                last_progress = time.monotonic()
            closing = opening + hour
            parts = []
            while group < len(reader.groups) and reader.groups[group][2] < closing:
                data = arrays(group)
                lo, hi = np.searchsorted(data[0], [opening, closing])
                if lo < hi:
                    parts.append(tuple(values[lo:hi] for values in data))
                if reader.ends[group] >= closing:
                    break
                group += 1
            current = (tuple(np.concatenate(values) for values in zip(*parts))
                       if parts and opening >= first_full_source_hour else None)
            if first_signal_hour <= opening and current is not None and len(history) == lookback and all(
                previous is not None for previous in history
            ):
                profile = build_basic_volume_profile(pd.DataFrame({
                    "price": np.concatenate([previous[1] for previous in history]),
                    "qty": np.concatenate([previous[2] for previous in history]),
                }), n_bins=50, value_area_pct=0.70)
                if burst:
                    features.append(dict(
                        closing=closing, open=float(current[1][0]), close=float(current[1][-1]),
                        body=float(abs(current[1][-1] - current[1][0])),
                        volume=float(current[2].sum()),
                        body_p85=float(np.quantile([abs(bar[1][-1] - bar[1][0]) for bar in history], 0.85)),
                        volume_p85=float(np.quantile([bar[2].sum() for bar in history], 0.85)),
                        val=profile["val"], vah=profile["vah"], poc=profile["poc_price"],
                    ))
                    history.append(current)
                    continue
                limits = thresholds.loc[opening]
                for stamp, price, side, flow_qty, limit in _profile_crossings(
                    current, history[-1], profile["val"], profile["vah"], limits
                ):
                    eligible = stamp + 1
                    if eligible >= end or eligible == last_eligibility:
                        continue
                    last_eligibility = eligible
                    signals.append(dict(
                        sample_id=f"profile-{eligible}",
                        session_day=pd.Timestamp(eligible, unit="ms", tz="UTC").date().isoformat(),
                        direction="long" if side > 0 else "short",
                        stop=profile["poc_price"],
                        entry_reference=price,
                        feature_as_of_ms=stamp, feature_available_at_ms=stamp,
                        decision_timestamp_ms=stamp, entry_eligible_timestamp_ms=eligible,
                        entry_deadline_timestamp_ms=eligible + minute - 1,
                        force_exit_timestamp_ms=eligible + 48 * hour,
                        profile_val=profile["val"], profile_vah=profile["vah"], profile_poc=profile["poc_price"],
                        aggressive_qty_60s=flow_qty, aggressive_qty_p85=limit,
                    ))
            history.append(current)
    finally:
        arrays.cache_clear()
        reader.close()
    if not burst:
        return signals
    table = pd.DataFrame(features, columns=[
        "closing", "open", "close", "body", "volume", "body_p85", "volume_p85",
        "val", "vah", "poc",
    ])
    if feature_cache is not None:
        import json
        import os
        import uuid
        from model_development.observation_cache import digest, source_identity

        if source_identity([path]) != identity["source"]:
            raise ValueError("Source changed during profile cache build")
        feature_cache.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        temporary_data = feature_cache / (token + ".parquet")
        temporary_meta = feature_cache / (token + ".json")
        try:
            table.to_parquet(temporary_data, index=False)
            saved = dict(identity=identity, rows=len(table), sha256=digest(temporary_data))
            temporary_meta.write_text(json.dumps(saved, indent=2), encoding="utf-8")
            os.replace(temporary_data, feature_cache / "profile_features.parquet")
            os.replace(temporary_meta, feature_cache / "cache.json")
        finally:
            temporary_data.unlink(missing_ok=True)
            temporary_meta.unlink(missing_ok=True)
        if cache_info is not None:
            cache_info.update(path=str(feature_cache), reused=False, rows=len(table))
    return _burst_signals_from_features(table, end)


def _daily_price_volume(path, start, end):
    """Aggregate native quantities at exact traded prices within each UTC day."""
    from model_development.observation_cache import RawPrints

    reader = RawPrints([path])
    columns = ["timestamp", "price", "qty"]
    chunks = []
    try:
        for source, index, first, last in reader.groups:
            if last < start or first >= end:
                continue
            frame = source.read_row_group(index, columns=columns).to_pandas()
            frame = frame.loc[frame.timestamp.between(start, end - 1), columns].copy()
            frame["opening"] = frame.pop("timestamp") // 86_400_000 * 86_400_000
            chunks.append(frame.groupby(["opening", "price"], sort=False, as_index=False).qty.sum())
    finally:
        reader.close()
    if not chunks:
        raise ValueError("No observed trades for daily volume profile")
    return pd.concat(chunks, ignore_index=True).groupby(["opening", "price"], as_index=False).qty.sum()


def _daily_profile_features(request, minutes, source_start, start, end, lookback, cache_info, *, select=None):
    """Freeze price levels and P85 baselines from prior completed UTC days."""
    from hashlib import sha256
    from inspect import getsource
    from tempfile import NamedTemporaryFile

    from indicator.volume_profile import build_basic_volume_profile
    from model_development.observation_cache import digest, source_identity

    day = 86_400_000
    first = max(start - 25 * day, (source_start + day - 1) // day * day)
    last = end // day * day
    identity = source_identity([request.input])
    key = sha256(repr((identity, first, last, getsource(_daily_price_volume),
                       pd.__version__, np.__version__)).encode()).hexdigest()
    cache_path = request.cache_dir / "burst_daily_prices" / f"{key}.parquet"
    reused = cache_path.is_file()
    if reused:
        prices = pd.read_parquet(cache_path)
    else:
        prices = _daily_price_volume(request.input, first, last)
        if source_identity([request.input]) != identity:
            raise ValueError("Source changed during daily profile cache build")
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=cache_path.parent, suffix=".partial", delete=False) as handle:
            temporary = Path(handle.name)
        try:
            prices.to_parquet(temporary, index=False, compression="zstd")
            temporary.replace(cache_path)
        finally:
            temporary.unlink(missing_ok=True)
    cache_info.update(path=str(cache_path), reused=reused, sha256=digest(cache_path),
                      rows=len(prices), aggregation="UTC day and exact trade price")

    frame = minutes.loc[minutes.timestamp_ms.between(first, last - 1)]
    bars = frame.groupby(frame.timestamp_ms // day * day).agg(
        open=("open", "first"), close=("close", "last"), volume=("volume", "sum"),
        high=("high", "max"), low=("low", "min"),
    ).reindex(range(first, last, day))
    bars["body"] = (bars.close - bars.open).abs()
    bars["body_p85"] = bars.body.shift().rolling(lookback).quantile(.85)
    bars["volume_p85"] = bars.volume.shift().rolling(lookback).quantile(.85)
    candidates = (bars.body.gt(bars.body_p85) & bars.volume.gt(bars.volume_p85)
                  if select is None else select(bars))
    eligible = bars.loc[
        (bars.index + day >= start) & (bars.index + day < end)
        & candidates
    ]
    daily_prices = {opening: group[["price", "qty"]] for opening, group in prices.groupby("opening", sort=False)}
    features = []
    for opening, row in eligible.iterrows():
        history = [daily_prices[previous] for previous in range(opening - lookback * day, opening, day)]
        profile = build_basic_volume_profile(pd.concat(history, ignore_index=True), n_bins=50, value_area_pct=.70)
        features.append(dict(closing=opening + day, **row.to_dict(),
                             val=profile["val"], vah=profile["vah"], poc=profile["poc_price"]))
    return pd.DataFrame(features, columns=[
        "closing", "open", "close", "body", "volume", "body_p85", "volume_p85", "val", "vah", "poc",
    ])


def _burst_signals_from_features(features, end, *, entry_window_ms=3_600_000):
    """Apply current setup rules to reusable, source-backed profile features."""
    signals = []
    hour = 3_600_000
    for row in features.itertuples():
        side = int(row.close > row.vah) - int(row.close < row.val)
        if (row.val >= row.vah or not side or row.closing >= end
                or row.body <= row.body_p85 or row.volume <= row.volume_p85):
            continue
        closing = int(row.closing)
        signals.append(dict(
            sample_id=f"profile-burst-{closing}",
            session_day=pd.Timestamp(closing, unit="ms", tz="UTC").date().isoformat(),
            direction="long" if side > 0 else "short",
            stop=float(row.poc), entry_reference=float(row.close),
            feature_as_of_ms=closing, feature_available_at_ms=closing,
            decision_timestamp_ms=closing, entry_eligible_timestamp_ms=closing,
            entry_deadline_timestamp_ms=closing + entry_window_ms - 1,
            force_exit_timestamp_ms=closing + 24 * hour, exit_after_fill_ms=24 * hour,
        ))
    return signals


def _profile_crossings(current, previous, val, vah, limits):
    """Yield the first supported print in each observed excursion."""
    ts, prices, qty, maker = current
    if val >= vah:
        return
    sides = (prices > vah).astype(int) - (prices < val).astype(int)
    last_price = previous[1][-1]
    previous_side = int(last_price > vah) - int(last_price < val)
    changes = np.flatnonzero(sides != np.r_[previous_side, sides[:-1]])
    if not len(changes):
        return

    tail = np.searchsorted(previous[0], ts[0] - 60_000, side="right")
    stamps = np.r_[previous[0][tail:], ts]
    quantities = np.r_[previous[2][tail:], qty]
    sellers = np.r_[previous[3][tail:], maker]
    left = np.searchsorted(stamps, ts - 60_000, side="right")
    right = len(stamps) - len(ts) + np.arange(1, len(ts) + 1)
    flow = {}
    for side, mask in ((1, ~sellers), (-1, sellers)):
        cumulative = np.r_[0., np.cumsum(np.where(mask, quantities, 0.))]
        flow[side] = cumulative[right] - cumulative[left]

    for begin, end in zip(changes, np.r_[changes[1:], len(ts)]):
        side = sides[begin]
        if not side:
            continue
        limit = limits["buy_volume" if side > 0 else "sell_volume"]
        hits = np.flatnonzero(flow[side][begin:end] > limit)
        if len(hits):
            i = begin + hits[0]
            yield int(ts[i]), float(prices[i]), int(side), float(flow[side][i]), float(limit)


def assess_breakout_flow(minutes, signals, *, horizon_minutes=60, step_minutes=1, window_minutes=5):
    """Assess completed bars and rolling price/flow windows causally."""
    if type(horizon_minutes) is not int or not 5 <= horizon_minutes <= 60:
        raise ValueError("horizon_minutes must be an integer from 5 through 60")
    if (step_minutes, window_minutes) not in ((1, 5), (5, 10), (3, 12)):
        raise ValueError("Expected 1m/5m, 5m/10m or 3m/12m flow timeframes")
    if horizon_minutes < window_minutes or horizon_minutes % step_minutes:
        raise ValueError("Observation horizon must contain complete evaluation bars and a full window")
    required = ["timestamp_ms", "open", "high", "low", "close", "buy_volume", "sell_volume"]
    frame = minutes[required].copy()
    stamps = frame.pop("timestamp_ms")
    if (not pd.api.types.is_integer_dtype(stamps) or stamps.isna().any()
            or not stamps.is_monotonic_increasing or stamps.duplicated().any()
            or (stamps % 60_000).ne(0).any()):
        raise ValueError("Expected sorted, unique minute-open timestamps")
    if frame.empty:
        raise ValueError("Empty minute source")
    if (not np.isfinite(frame.to_numpy(dtype=float)).all()
            or frame[["buy_volume", "sell_volume"]].lt(0).any().any()
            or frame["low"].le(0).any()
            or frame["low"].gt(frame[["open", "close"]].min(axis=1)).any()
            or frame["high"].lt(frame[["open", "close"]].max(axis=1)).any()):
        raise ValueError("Invalid minute OHLC or aggressor quantities")
    frame.index = stamps.to_numpy()
    frame = frame.reindex(range(int(stamps.iloc[0]), int(stamps.iloc[-1]) + 60_000, 60_000))
    step_ms = step_minutes * 60_000
    if step_minutes != 1:
        grouped = frame.groupby(frame.index // step_ms * step_ms)
        counts = grouped.close.count()
        frame = grouped.agg(dict(
            open="first", high="max", low="min", close="last",
            buy_volume="sum", sell_volume="sum",
        ))
        frame.loc[counts.ne(step_minutes), :] = np.nan
    bars_per_window = window_minutes // step_minutes
    windows = pd.DataFrame({
        "open": frame.open.shift(bars_per_window - 1),
        "close": frame.close,
        "high": frame.high.rolling(bars_per_window).max(),
        "low": frame.low.rolling(bars_per_window).min(),
        "buy": frame.buy_volume.rolling(bars_per_window).sum(),
        "sell": frame.sell_volume.rolling(bars_per_window).sum(),
    })
    windows["complete"] = frame.close.rolling(bars_per_window).count().eq(bars_per_window)
    windows["return"] = windows.close / windows.open - 1
    windows["volume"] = windows.buy + windows.sell
    expected_samples = 24 * 60 // step_minutes
    rows = []
    for signal in signals:
        start = signal["feature_available_at_ms"]
        direction = signal["direction"]
        anchor_price = float(signal["entry_reference"])
        if start % step_ms or direction not in ("long", "short") or not np.isfinite(anchor_price) or anchor_price <= 0:
            raise ValueError("Expected bar-aligned setup time, direction and positive anchor")
        sign = 1 if direction == "long" else -1
        baseline = windows.loc[start - 24 * 3_600_000:start - step_ms]
        baseline = baseline[baseline.complete]
        historical_return = sign * baseline["return"].to_numpy()
        historical_volume = baseline.volume.to_numpy()
        post = frame.reindex(range(start, start + horizon_minutes * 60_000, step_ms))
        favorable_extreme = post.high.cummax() if sign == 1 else post.low.cummin()
        stop = float(signal["stop"])
        poc_touched = post.low.le(stop).cummax() if sign == 1 else post.high.ge(stop).cummax()
        for elapsed in range(window_minutes, horizon_minutes + 1, step_minutes):
            opening = start + (elapsed - step_minutes) * 60_000
            window = windows.reindex([opening]).iloc[0]
            previous = windows.reindex([opening - window_minutes * 60_000]).iloc[0]
            complete = bool(window.complete) if pd.notna(window.complete) else False
            bars_elapsed = elapsed // step_minutes
            before = post.iloc[:bars_elapsed]
            path_complete = bool(before.close.notna().all())
            row = dict(
                sample_id=signal["sample_id"], direction=direction,
                setup_timestamp_ms=int(start), assessment_timestamp_ms=int(opening + step_ms),
                elapsed_minutes=elapsed, anchor_price=anchor_price,
                window_complete=complete, path_complete=path_complete,
                poc_touched=bool(poc_touched.iloc[bars_elapsed - 1]),
                baseline_samples=len(baseline), baseline_expected_samples=expected_samples,
                interpretation="unavailable",
            )
            if not complete:
                rows.append(row)
                continue
            favorable = window.buy if sign == 1 else window.sell
            opposing = window.sell if sign == 1 else window.buy
            previous_favorable = previous.buy if sign == 1 else previous.sell
            previous_opposing = previous.sell if sign == 1 else previous.buy
            progress = sign * (window.close / window.open - 1)
            anchor_progress = sign * (window.close / anchor_price - 1)
            delta = (favorable - opposing) / window.volume if window.volume > 0 else np.nan
            previous_complete = pd.notna(previous.complete) and bool(previous.complete)
            favorable_change = favorable - previous_favorable if previous_complete else np.nan
            opposing_change = opposing - previous_opposing if previous_complete else np.nan
            enough_history = len(baseline) >= (expected_samples * 9 + 9) // 10
            return_rank = float(100 * ((historical_return < progress).sum()
                                + 0.5 * (historical_return == progress).sum()) / len(baseline)) if enough_history else np.nan
            volume_rank = float(100 * ((historical_volume < window.volume).sum()
                                + 0.5 * (historical_volume == window.volume).sum()) / len(baseline)) if enough_history else np.nan
            previous_extreme = favorable_extreme.iloc[bars_elapsed - 2] if path_complete else np.nan
            extreme = window.high if sign == 1 else window.low
            interpretation = "advancing" if progress > 0 else "retreating" if progress < 0 else "stalled"
            row.update(
                interpretation=interpretation, close=float(window.close),
                progress_from_anchor_pct=100 * anchor_progress,
                progress_window_pct=100 * progress,
                progress_bar_pct=100 * sign * (frame.at[opening, "close"] / frame.at[opening, "open"] - 1),
                **{
                    f"progress_{window_minutes}m_pct": 100 * progress,
                    f"progress_{step_minutes}m_pct": 100 * sign * (
                        frame.at[opening, "close"] / frame.at[opening, "open"] - 1
                    ),
                },
                urgency_percentile=return_rank, volume_percentile=volume_rank,
                favorable_aggressive_qty=float(favorable), opposing_aggressive_qty=float(opposing),
                delta_aligned_fraction=float(delta),
                favorable_qty_change=float(favorable_change), opposing_qty_change=float(opposing_change),
                new_favorable_extreme=bool(sign * (extreme - previous_extreme) > 0) if path_complete else None,
                pullback_from_extreme_pct=100 * sign * (favorable_extreme.iloc[bars_elapsed - 1] - window.close) / anchor_price if path_complete else np.nan,
                initiative_candidate=bool(progress > 0 and delta > 0 and favorable_change > 0),
                absorption_candidate=bool(progress > 0 and delta < 0 and opposing_change >= 0),
                exhaustion_candidate=bool(progress > 0 and opposing_change < 0),
                opposite_takeover_candidate=bool(progress < 0 and delta < 0 and opposing_change > 0),
                low_volume_expansion=bool(progress > 0 and volume_rank < 50),
            )
            if step_minutes != 1:
                bar = frame.loc[opening]
                bar_favorable = bar.buy_volume if sign == 1 else bar.sell_volume
                bar_opposing = bar.sell_volume if sign == 1 else bar.buy_volume
                bar_volume = bar_favorable + bar_opposing
                row.update(
                    bar_favorable_aggressive_qty=float(bar_favorable),
                    bar_opposing_aggressive_qty=float(bar_opposing),
                    bar_delta_aligned_fraction=float(
                        (bar_favorable - bar_opposing) / bar_volume
                    ) if bar_volume > 0 else np.nan,
                )
            rows.append(row)
    result = pd.DataFrame(rows) if rows else pd.DataFrame(columns=["sample_id"])
    flags = [
        "window_complete", "path_complete", "poc_touched", "new_favorable_extreme",
        "initiative_candidate", "absorption_candidate", "exhaustion_candidate",
        "opposite_takeover_candidate", "low_volume_expansion",
    ]
    for name in flags:
        if name in result:
            result[name] = result[name].astype("boolean")
    return result


def _flow_cache_location(cache_dir, source_digest, signals, horizon_minutes, step_minutes=1, window_minutes=5):
    import hashlib
    import inspect
    import json

    identity = dict(
        minute_source_sha256=source_digest,
        assessor_sha256=hashlib.sha256(inspect.getsource(assess_breakout_flow).encode()).hexdigest(),
        setups_sha256=hashlib.sha256(json.dumps(signals, sort_keys=True, allow_nan=False).encode()).hexdigest(),
        horizon_minutes=horizon_minutes, step_minutes=step_minutes, window_minutes=window_minutes,
        numpy=np.__version__, pandas=pd.__version__,
    )
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    return cache_dir / "breakout_kontol_flow" / key, identity


def _cached_flow_assessment(minutes, signals, horizon_minutes, cache_dir, source_digest,
                            *, step_minutes=1, window_minutes=5):
    import json
    import os
    import uuid
    from model_development.observation_cache import digest

    folder, identity = _flow_cache_location(
        cache_dir, source_digest, signals, horizon_minutes, step_minutes, window_minutes
    )
    metadata_path = folder / "cache.json"
    if metadata_path.exists():
        saved = json.loads(metadata_path.read_text(encoding="utf-8"))
        data_path = folder / "assessment.parquet"
        if saved["identity"] != identity or digest(data_path) != saved["sha256"]:
            raise ValueError("Flow cache identity/checksum mismatch")
        return pd.read_parquet(data_path), dict(path=str(folder), reused=True, rows=saved["rows"])
    trace = assess_breakout_flow(
        minutes, signals, horizon_minutes=horizon_minutes,
        step_minutes=step_minutes, window_minutes=window_minutes,
    )
    folder.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    data = folder / (token + ".parquet")
    metadata = folder / (token + ".json")
    try:
        trace.to_parquet(data, index=False)
        saved = dict(identity=identity, rows=len(trace), sha256=digest(data))
        metadata.write_text(json.dumps(saved, indent=2), encoding="utf-8")
        os.replace(data, folder / "assessment.parquet")
        os.replace(metadata, metadata_path)
    finally:
        data.unlink(missing_ok=True)
        metadata.unlink(missing_ok=True)
    return trace, dict(path=str(folder), reused=False, rows=len(trace))


def interpret_dynamic_flow(trace, *, window_minutes=5):
    """Compare relative aggressor composition while keeping price response primary."""
    if window_minutes not in (5, 10, 12):
        raise ValueError("Dynamic flow requires a 5, 10 or 12-minute window")
    result = trace.copy()
    names = (
        "dynamic_initiative_candidate", "dynamic_absorption_candidate",
        "dynamic_exhaustion_candidate", "dynamic_low_volume_expansion",
        "dynamic_support_withdrawing", "dynamic_opposite_takeover_candidate",
    )
    if result.empty:
        for name in names:
            result[name] = pd.Series(index=result.index, dtype="boolean")
        return result
    window_column = "progress_window_pct" if "progress_window_pct" in result else f"progress_{window_minutes}m_pct"
    if result.duplicated(["sample_id", "assessment_timestamp_ms"]).any():
        raise ValueError("Dynamic flow requires one assessment per setup and timestamp")
    favorable = result.favorable_aggressive_qty
    opposing = result.opposing_aggressive_qty
    previous_favorable = favorable - result.favorable_qty_change
    previous_opposing = opposing - result.opposing_qty_change
    total, previous_total = favorable + opposing, previous_favorable + previous_opposing
    valid = (previous_favorable.ge(0) & previous_opposing.ge(0)
             & total.gt(0) & previous_total.gt(0)
             & result.window_complete.fillna(False) & result.path_complete.fillna(False))
    share = favorable.div(total.where(total.gt(0)))
    previous_share = previous_favorable.div(previous_total.where(previous_total.gt(0)))
    composition_change = share - previous_share
    progress = result[window_column]
    lookup = result.set_index(["sample_id", "assessment_timestamp_ms"])[window_column]
    previous_keys = pd.MultiIndex.from_arrays([
        result.sample_id, result.assessment_timestamp_ms - window_minutes * 60_000,
    ], names=lookup.index.names)
    previous_progress = pd.Series(lookup.reindex(previous_keys).to_numpy(), index=result.index)
    extreme = result.new_favorable_extreme.fillna(False)
    delta = result.delta_aligned_fraction
    result["previous_favorable_aggressive_qty"] = previous_favorable
    result["previous_opposing_aggressive_qty"] = previous_opposing
    result["favorable_qty_change_pct"] = 100 * result.favorable_qty_change.div(previous_favorable.where(previous_favorable.gt(0)))
    result["opposing_qty_change_pct"] = 100 * result.opposing_qty_change.div(previous_opposing.where(previous_opposing.gt(0)))
    result["favorable_share_pct"] = (100 * share).where(valid)
    result["previous_favorable_share_pct"] = (100 * previous_share).where(valid)
    result["favorable_share_change_pp"] = (100 * composition_change).where(valid)
    result["delta_aligned_change_pp"] = (200 * composition_change).where(valid)
    result["previous_window_progress_pct"] = previous_progress
    result["dynamic_composition_available"] = valid.astype("boolean")
    result["dynamic_initiative_candidate"] = (
        valid & progress.gt(0) & delta.gt(0)
        & result.favorable_qty_change.ge(0) & composition_change.ge(0)
    )
    result["dynamic_exhaustion_candidate"] = (
        valid & progress.gt(0) & result.opposing_qty_change.lt(0) & composition_change.gt(0)
    )
    result["dynamic_absorption_candidate"] = (
        valid & progress.gt(0) & delta.lt(0) & result.opposing_qty_change.ge(0) & extreme
    )
    # Candidate price efficiency, not a measurement of resting book liquidity.
    result["dynamic_low_volume_expansion"] = (
        valid & progress.gt(previous_progress) & previous_progress.gt(0)
        & total.lt(previous_total) & result.volume_percentile.lt(50) & extreme
    )
    result["dynamic_support_withdrawing"] = (
        valid & composition_change.lt(0) & result.favorable_qty_change.lt(0)
    )
    result["dynamic_opposite_takeover_candidate"] = (
        valid & progress.lt(0) & delta.lt(0) & composition_change.lt(0)
    )
    for name in names:
        result[name] = result[name].fillna(False).astype("boolean")
    return result


def confirm_flow_entries(trace, signals, end_ms, *, entry_gate_minutes=0,
                         flow_interpretation="static", window_minutes=5):
    """Confirm immediately, or revalidate at the strictly next window boundary."""
    if type(entry_gate_minutes) is not int or entry_gate_minutes not in (0, 5, 10, 12):
        raise ValueError("Entry gate must be disabled or use a 5, 10 or 12-minute boundary")
    if flow_interpretation not in FLOW_INTERPRETATIONS:
        raise ValueError("flow_interpretation must be one of " + ", ".join(FLOW_INTERPRETATIONS))
    union = flow_interpretation == "static_or_persistence"
    persistence = flow_interpretation in ("price_persistence", "static_or_persistence")
    if persistence and window_minutes not in (5, 10, 12):
        raise ValueError("Price persistence requires a supported 5, 10 or 12-minute window")
    assessment_step_ms = {5: 1, 10: 5, 12: 3}.get(window_minutes, 1) * 60_000
    confirmed = []
    trace = (interpret_dynamic_flow(trace, window_minutes=window_minutes)
             if flow_interpretation == "dynamic" else trace.copy())
    mechanism_names = (
        ("dynamic_initiative_candidate", "dynamic_absorption_candidate",
         "dynamic_exhaustion_candidate", "dynamic_low_volume_expansion")
        if flow_interpretation == "dynamic" else
        ("initiative_candidate", "absorption_candidate", "exhaustion_candidate", "low_volume_expansion")
    )
    trace["decision"] = "waiting"
    trace["decision_reason"] = ""
    if union:
        trace["static_ready"] = False
        trace["confirmation_route"] = pd.Series(None, index=trace.index, dtype="object")
    if persistence:
        if not trace.index.is_unique:
            raise ValueError("Price persistence requires unique assessment row identities")
        trace["persistence_progress_pct"] = np.nan
        trace["persistence_previous_progress_pct"] = np.nan
        trace["persistence_pair_ready"] = False
    if entry_gate_minutes:
        trace["provisional_confirmation_timestamp_ms"] = pd.Series(pd.NA, index=trace.index, dtype="Int64")
        trace["entry_gate_timestamp_ms"] = pd.Series(pd.NA, index=trace.index, dtype="Int64")
    for signal in signals:
        state, reason = "waiting", ""
        gate_due = provisional = None
        previous_progress = previous_assessment = None
        indices = trace.index[trace.sample_id.eq(signal["sample_id"])]
        if persistence:
            stamps = trace.loc[indices, "assessment_timestamp_ms"]
            if not stamps.diff().iloc[1:].gt(0).all():
                raise ValueError("Price persistence requires chronological unique assessments")
            if signal["direction"] not in ("long", "short") or signal["entry_reference"] <= 0:
                raise ValueError("Price persistence requires a positive anchor and long/short bias")
        states, reasons = ["waiting"] * len(indices), [""] * len(indices)
        provisional_times, gate_times = [None] * len(indices), [None] * len(indices)
        for offset, row in enumerate(trace.loc[indices].itertuples()):
            state, reason = "waiting", ""
            if row.assessment_timestamp_ms >= end_ms:
                state, reason = "unavailable", "outside_replay_window"
            elif persistence and row.elapsed_minutes > 60:
                state, reason = "expired", "no_confirmation_within_60_minutes"
            elif not row.path_complete:
                state, reason = "cancelled", "missing_minute_in_setup_path"
            elif row.poc_touched:
                state, reason = "cancelled", "poc_touched_before_confirmation"
            elif row.window_complete:
                if hasattr(row, "progress_window_pct"):
                    window_progress, bar_progress = row.progress_window_pct, row.progress_bar_pct
                else:
                    window_progress = getattr(row, "progress_10m_pct", row.progress_5m_pct)
                    bar_progress = getattr(row, "progress_1m_pct", row.progress_5m_pct)
                price_ready = (
                    row.progress_from_anchor_pct > 0 and window_progress > 0
                    and row.urgency_percentile > 75 and bar_progress > 0
                )
                mechanisms = [
                    name for name in mechanism_names
                    if pd.notna(getattr(row, name)) and bool(getattr(row, name))
                ]
                ready = bool(price_ready and mechanisms)
                static_ready = ready
                route = None
                if union:
                    trace.at[row.Index, "static_ready"] = static_ready
                if persistence:
                    side = 1 if signal["direction"] == "long" else -1
                    progress = side * (float(row.close) / signal["entry_reference"] - 1) * 100
                    consecutive = previous_assessment is not None and (
                        row.assessment_timestamp_ms - previous_assessment == assessment_step_ms)
                    ready = bool(np.isfinite(progress) and progress > 0 and consecutive
                                 and previous_progress is not None and progress > previous_progress)
                    trace.at[row.Index, "persistence_progress_pct"] = progress
                    trace.at[row.Index, "persistence_previous_progress_pct"] = (
                        previous_progress if consecutive else np.nan)
                    trace.at[row.Index, "persistence_pair_ready"] = ready
                    if not np.isfinite(progress) or progress <= 0:
                        previous_progress = previous_assessment = None
                        reason = "persistence_anchor_reset"
                    else:
                        reason = ("persistence_confirmed" if ready else
                                  "persistence_no_further_progress" if consecutive else
                                  "persistence_first_assessment")
                        previous_progress, previous_assessment = progress, row.assessment_timestamp_ms
                    if ready:
                        mechanisms = ["price_persistence", *mechanisms]
                if union:
                    route = ("both" if static_ready and ready else
                             "static" if static_ready else "price_persistence" if ready else None)
                    ready = static_ready or ready
                enter = ready
                if entry_gate_minutes:
                    if gate_due is None and ready:
                        provisional = int(row.assessment_timestamp_ms)
                        next_gate = (int(row.elapsed_minutes) // entry_gate_minutes + 1) * entry_gate_minutes
                        gate_due = int(signal["feature_available_at_ms"]) + next_gate * 60_000
                    enter = ready and gate_due == row.assessment_timestamp_ms
                    if gate_due is not None:
                        state, reason = "buffering", "awaiting_gate_revalidation"
                    if gate_due is not None and row.assessment_timestamp_ms >= gate_due and not enter:
                        state, reason = "waiting", "gate_revalidation_failed"
                        gate_due = provisional = None
                if enter:
                    eligible = int(row.assessment_timestamp_ms)
                    entry = dict(
                        signal,
                        session_day=pd.Timestamp(eligible, unit="ms", tz="UTC").date().isoformat(),
                        breakout_timestamp_ms=signal["feature_available_at_ms"],
                        breakout_anchor=signal["entry_reference"],
                        entry_reference=float(row.close),
                        feature_as_of_ms=eligible, feature_available_at_ms=eligible,
                        decision_timestamp_ms=eligible, entry_eligible_timestamp_ms=eligible,
                        entry_deadline_timestamp_ms=eligible + 60_000 - 1,
                        force_exit_timestamp_ms=eligible + 24 * 3_600_000,
                        confirmation_mechanisms=mechanisms,
                    )
                    if union:
                        entry["confirmation_route"] = route
                        trace.at[row.Index, "confirmation_route"] = route
                    if entry_gate_minutes:
                        entry.update(
                            provisional_confirmation_timestamp_ms=provisional,
                            entry_gate_minutes=entry_gate_minutes,
                        )
                    confirmed.append(entry)
                    state, reason = "confirmed", "|".join(([route] if union else []) + mechanisms)
            if persistence and not row.window_complete:
                previous_progress = previous_assessment = None
            if state in ("waiting", "buffering") and row.elapsed_minutes == 60:
                state, reason = "expired", "no_confirmation_within_60_minutes"
            states[offset], reasons[offset] = state, reason
            provisional_times[offset], gate_times[offset] = provisional, gate_due
            if state in ("confirmed", "expired", "cancelled", "unavailable"):
                remaining = len(indices) - offset
                states[offset:] = [state] * remaining
                reasons[offset:] = [reason] * remaining
                provisional_times[offset:] = [provisional] * remaining
                gate_times[offset:] = [gate_due] * remaining
                break
        trace.loc[indices, "decision"] = states
        trace.loc[indices, "decision_reason"] = reasons
        if entry_gate_minutes:
            trace.loc[indices, "provisional_confirmation_timestamp_ms"] = pd.array(provisional_times, dtype="Int64")
            trace.loc[indices, "entry_gate_timestamp_ms"] = pd.array(gate_times, dtype="Int64")
    return confirmed, trace


def rm_a_stop(position, tick):
    """Lock entry at 1R, then half of each doubled reward milestone."""
    side = 1 if position["direction"] == "long" else -1
    entry = position["entry_price"]
    distance = abs(entry - position["initial_stop"])
    trigger = position.get("risk_trigger_r", 1.0)
    if "risk_trigger_price" in position and side * (tick["price"] - position["risk_trigger_price"]) < 0:
        return None
    locked = position.get("risk_lock_r", -1.0)
    while side * (tick["price"] - (entry + side * trigger * distance)) >= 0:
        locked = 0.0 if trigger == 1 else trigger / 2
        trigger *= 2
    return dict(
        stop=position["initial_stop"] if locked < 0 else entry + side * locked * distance,
        risk_lock_r=locked, risk_trigger_r=trigger,
        risk_trigger_price=entry + side * trigger * distance,
    )


def rm_e_stop(position, tick):
    """Keep POC until 2R; subsequent locks follow the same doubled ladder."""
    if "risk_trigger_r" not in position:
        position = dict(position, risk_trigger_r=2.0)
    return rm_a_stop(position, tick)


def apply_va_stop(entries, features, stop_anchor):
    """Resolve the initial stop from the frozen setup profile after confirmation."""
    favored = stop_anchor == "breakout_side_va_boundary"
    for entry in entries:
        closing = entry.get("breakout_timestamp_ms", entry["feature_available_at_ms"])
        column = "vah" if (entry["direction"] == "long") == favored else "val"
        stop = float(features.at[closing, column])
        if not np.isfinite(stop) or stop <= 0:
            raise ValueError("Invalid frozen value area stop")
        entry["stop"] = stop


def filter_flow_entries(entries, trace, minutes, window_minutes, entry_filter=None,
                        max_risk_distance_percentile=None):
    """Intersect entry filters without calibrating either on the other's survivors."""
    if entry_filter is None and max_risk_distance_percentile is None:
        return entries, trace, {}
    from model_development.models.quiet_breakout import strategy as quiet
    baseline = list(entries)
    accepted = baseline
    details = {}
    if entry_filter is not None:
        accepted, trace, details['entry_filter'] = quiet.filter_confirmed_entries(
            baseline, trace, minutes, window_minutes, entry_filter)
    if max_risk_distance_percentile is not None:
        risk_entries, trace, details['max_risk_distance'] = quiet.filter_confirmed_entries(
            baseline, trace, minutes, window_minutes,
            risk_percentile=max_risk_distance_percentile, audit_prefix='max_risk_distance')
        allowed = {e['sample_id'] for e in risk_entries}
        accepted = [e for e in accepted if e['sample_id'] in allowed]
        details['max_risk_distance'].update(
            anchor='selected initial stop', calibration_population='all baseline flow confirmations before any entry filter')
        audit = pd.DataFrame.from_records(
            ((entry["sample_id"], entry["decision_timestamp_ms"], entry["stop"], entry["entry_reference"])
             for entry in baseline),
            columns=["sample_id", "assessment_timestamp_ms", "max_risk_distance_initial_stop",
                     "max_risk_distance_reference_price"],
        )
        if not audit.empty:
            trace = trace.join(audit.set_index(["sample_id", "assessment_timestamp_ms"]),
                               on=["sample_id", "assessment_timestamp_ms"])
    from model_development.observation_cache import digest
    details['code'] = {str(Path(quiet.__file__).resolve()): digest(quiet.__file__)}
    return accepted, trace, details


def filter_direct_entries(entries, minutes, window, path_filter, risk_percentile):
    """Calibrate risk on all prior candidates and path only on complete windows."""
    trace = pd.DataFrame.from_records(
        ((entry["sample_id"], entry["decision_timestamp_ms"]) for entry in entries),
        columns=["sample_id", "assessment_timestamp_ms"],
    )
    accepted, details = entries, {}
    if path_filter is not None:
        complete = np.ones(len(trace), dtype=bool)
        if len(trace):
            ends = trace["assessment_timestamp_ms"].to_numpy(dtype="int64")
            required = ends[:, None] - 60_000 * np.arange(window, 0, -1)
            prices = pd.Index(minutes.dropna(subset=["open", "close"])["timestamp_ms"])
            complete = (prices.get_indexer(required.ravel()).reshape(required.shape) >= 0).all(axis=1)

        baseline = [entry for entry, available in zip(entries, complete, strict=True) if available]
        accepted, trace, details = filter_flow_entries(baseline, trace, minutes, window, path_filter)
        trace = trace.reindex(columns=[
            "sample_id", "assessment_timestamp_ms", "entry_filter_score", "entry_filter_threshold", "entry_filter_status",
        ])
        trace["entry_filter_status"] = trace["entry_filter_status"].astype("string").mask(~complete, "missing_window")
        summary = details["entry_filter"]
        summary["historical_candidates"] = summary.pop("historical_confirmations")
        summary.update(
            feature_window_minutes=window, evaluated_at="breakout candle close",
            calibration_population="prior direct-entry Burst candidates with complete windows",
            missing_window=int((~complete).sum()),
        )
    if risk_percentile is not None:
        risk_entries, trace, risk_details = filter_flow_entries(
            entries, trace, minutes, window, max_risk_distance_percentile=risk_percentile,
        )
        details.update(risk_details)
        summary = details["max_risk_distance"]
        summary["historical_candidates"] = summary.pop("historical_confirmations")
        summary.update(
            evaluated_at="breakout candle close",
            calibration_population="all prior direct-entry Burst candidates before any entry filter",
        )
        allowed = {entry["sample_id"] for entry in risk_entries}
        accepted = [entry for entry in accepted if entry["sample_id"] in allowed]
    return accepted, trace, details


def boost_direct_initiative(entries, minutes, window, risk_fraction):
    """Set the initial risk using two complete pre-entry aggressor windows."""
    flow_columns = ["buy_volume", "sell_volume"]
    if not set(flow_columns).issubset(minutes.columns):
        raise ValueError("Direct-entry initiative sizing requires aggressor-side minute volume")
    bars = minutes.set_index("timestamp_ms")[["open", "close", *flow_columns]]
    boosted, missing = 0, 0
    for entry in entries:
        end = entry["decision_timestamp_ms"]
        path = bars.reindex(pd.RangeIndex(end - 2 * window * 60_000, end, 60_000))
        if path.isna().any().any():
            missing += 1
            continue
        previous, current = path.iloc[:window], path.iloc[window:]
        long = entry["direction"] == "long"
        favorable, opposing = flow_columns if long else reversed(flow_columns)
        before = previous[flow_columns].sum()
        now = current[flow_columns].sum()
        progress = (1 if long else -1) * (current["close"].iat[-1] - current["open"].iat[0])
        if (progress > 0 and now[favorable] > now[opposing] and now[favorable] > before[favorable]
                and now[opposing] >= before[opposing]):
            entry["entry_risk_fraction"] = risk_fraction * 1.5
            boosted += 1
    return dict(
        multiplier=1.5, boosted_intentions=boosted, base_risk_intentions=len(entries) - boosted,
        missing_window=missing, feature_window_minutes=window, evaluated_at="breakout candle close",
        comparison="immediately preceding nonoverlapping window of the same length",
    )


def filter_ema200_slope(entries, minutes, source_start_ms):
    """Use only closed hourly bars available at the entry decision; no magnitude threshold."""
    from indicator.research.moving_average import moving_average
    from indicator.research._common import _seeded_average
    from model_development.observation_cache import digest

    hour = 3_600_000
    period = 200
    closes = minutes.groupby((minutes.timestamp_ms // hour + 1) * hour).close.last()
    # Discard the partially covered first source hour, without inventing earlier prices.
    first_full_open = (int(source_start_ms) + hour - 1) // hour * hour
    closes = closes.loc[closes.index >= first_full_open + hour]
    if closes.empty:
        closes = pd.Series(dtype=float)
    else:
        closes = closes.reindex(range(int(closes.index[0]), int(closes.index[-1]) + hour, hour))
    ema = pd.Series(np.nan, index=closes.index, dtype=float)
    segments = closes.notna().ne(closes.notna().shift()).cumsum()
    for _, segment in closes.groupby(segments):
        if segment.notna().all():
            ema.loc[segment.index] = moving_average(segment, period, method='ema')
    previous = ema.shift()
    slope = ema - previous
    accepted, rejected = [], []
    counts = dict(passed=0, opposite=0, flat=0, unavailable=0)
    for entry in entries:
        decision = int(entry['decision_timestamp_ms'])
        closing = decision // hour * hour
        value, before, change = (float(series.get(closing, np.nan)) for series in (ema, previous, slope))
        evidence = dict(sample_id=entry['sample_id'], direction=entry['direction'],
                        decision_timestamp_ms=decision, ema_feature_as_of_ms=closing)
        if not np.isfinite(change):
            status = 'unavailable'
        else:
            evidence.update(ema200=value, ema200_previous=before, ema200_slope=change)
            side = 1 if entry['direction'] == 'long' else -1
            status = 'passed' if side * change > 0 else 'flat' if change == 0 else 'opposite'
        counts[status] += 1
        if status == 'passed':
            entry.update(ema200=value, ema200_slope=change, ema_feature_as_of_ms=closing)
            accepted.append(entry)
        else:
            rejected.append(dict(evidence, reason='ema200_slope_' + status))
    code = {str(Path(sys.modules[fn.__module__].__file__).resolve()):
            digest(sys.modules[fn.__module__].__file__) for fn in (moving_average, _seeded_average)}
    return accepted, dict(enabled=True, timeframe='1h', period=period,
        method='SMA-seeded EMA alpha=2/(200+1); restart after an empty clock hour',
        slope='latest completed EMA minus the preceding completed hourly EMA',
        direction_rule='long: slope > 0; short: slope < 0; flat/unavailable: skip',
        evaluated_at='entry decision; last hourly close <= decision timestamp',
        calibration='path/risk percentiles retain their unfiltered baseline histories',
        input_signals=len(entries), status_counts=counts, rejected_entries=rejected, code=code)


TRAIL_X = "be_at_1r_double_r"
TRAIL_Y = "initial_stop_until_2r_double_r"
PARTIAL_L = "tp10_at_1r"
PARTIAL_M = "tp50_at_half_hold"
RM_COMPONENTS = {
    "none": ("none", "none"),
    "rm-a": (TRAIL_X, "none"),
    "rm-b": (TRAIL_X, PARTIAL_M),
    "rm-c": (TRAIL_X, "none"),
    "rm-d": (TRAIL_X, PARTIAL_L),
    "rm-e": (TRAIL_Y, PARTIAL_L),
}
HOLD_HOURS = (24, 48, 72)
STOP_ANCHORS = {
    "poc": "POC",
    "opposite_va_boundary": "Opposite VA line",
    "breakout_side_va_boundary": "Favored VA line",
}
DIRECT_FEATURE_WINDOWS = (5, 10, 12, 15, 30, 60)
DAILY_ENTRY_PROFILES = {"1x": (1, None), "2x": (2, None), "4x": (4, 2), "unlimited": (None, None)}
INITIATIVE_SIZING_MODES = ("initiative_1p5", "initiative_1p5_add_at_2r")
INITIATIVE_SIZING_FLOW_INTERPRETATIONS = ("static", "static_or_persistence")
PATH_FILTERS = ("path_p15", "path_p10", "path_p5", "path_p2", "path_p1")
RISK_DISTANCE_PERCENTILES = (85, 90, 95, 99)


SLOPE_FILTERS = {
    "off": "Off",
    "ema200": "EMA 200",
    "weekly_rolling_vwap": "Weekly Rolling VWAP",
    "session_rolling_vwap": "Session Rolling VWAP",
}
LEGACY_ANCHORED_SLOPES = {
    "weekly_vwap": "Weekly Anchored VWAP",
    "session_vwap": "Session Anchored VWAP",
}
PRICE_POSITION_FILTERS = {
    "off": "Off",
    "weekly_vwap": "Weekly Rolling VWAP",
    "session_vwap": "Session Rolling VWAP",
}
_VWAP_DAY_MS = 86_400_000
_VWAP_PERIODS = {"weekly_vwap": 7 * _VWAP_DAY_MS, "session_vwap": _VWAP_DAY_MS}
_VWAP_SLOPE_PERIODS = _VWAP_PERIODS | {
    "weekly_rolling_vwap": 7 * _VWAP_DAY_MS,
    "session_rolling_vwap": _VWAP_DAY_MS,
}


def _vwap_anchor(cutoff, indicator):
    period = _VWAP_PERIODS[indicator]
    monday = 4 * _VWAP_DAY_MS if indicator == "weekly_vwap" else 0
    # At a reset boundary, the last fully observable value is the period that just closed.
    return ((cutoff - 1 - monday) // period) * period + monday


def _slope_window_start(cutoff, indicator, period):
    return _vwap_anchor(cutoff, indicator) if indicator in LEGACY_ANCHORED_SLOPES else cutoff - period


def vwap_history_start(start_ms, slope, price_position):
    earliest = start_ms
    if slope in _VWAP_SLOPE_PERIODS:
        period = _VWAP_SLOPE_PERIODS[slope]
        earliest = _slope_window_start(start_ms - period, slope, period)
    if price_position in _VWAP_PERIODS:
        earliest = min(earliest, start_ms - _VWAP_PERIODS[price_position])
    return earliest


def filter_vwap_context(entries, minutes, source_start_ms, slope, price_position):
    """Filter VWAP slope at entry decision and price position at breakout close."""
    from indicator.research.vwap import candle_vwap_window_lookup

    lookup = candle_vwap_window_lookup(minutes) if entries else None

    def window_vwap(start, end):
        return lookup(start, end) if lookup is not None and start >= source_start_ms else None

    accepted = list(entries)
    details = {}
    for field, indicator in (("slope_filter", slope), ("price_position_filter", price_position)):
        is_slope = field == "slope_filter"
        periods = _VWAP_SLOPE_PERIODS if is_slope else _VWAP_PERIODS
        if indicator not in periods:
            continue
        period = periods[indicator]
        counts = dict(passed=0, opposite=0, flat=0, unavailable=0)
        kept, rejected = [], []
        for entry in accepted:
            if is_slope:
                cutoff = int(entry["decision_timestamp_ms"]) // 60_000 * 60_000
                previous = cutoff - period
                value = window_vwap(_slope_window_start(cutoff, indicator, period), cutoff)
                reference = window_vwap(_slope_window_start(previous, indicator, period), previous)
                difference = value - reference if value is not None and reference is not None else None
            else:
                cutoff = int(entry.get("breakout_timestamp_ms", entry["feature_available_at_ms"]))
                reference = float(entry.get("breakout_anchor", entry["entry_reference"]))
                value = window_vwap(cutoff - period, cutoff)
                difference = reference - value if value is not None else None
            side = 1 if entry["direction"] == "long" else -1
            if difference is None or not np.isfinite(difference):
                status = "unavailable"
            elif difference == 0:
                status = "flat"
            else:
                status = "passed" if side * difference > 0 else "opposite"
            counts[status] += 1
            evidence = dict(as_of_ms=cutoff, vwap=value, reference=reference, difference=difference)
            if status == "passed":
                entry[field] = evidence
                kept.append(entry)
            else:
                rejected.append(dict(sample_id=entry["sample_id"], direction=entry["direction"],
                                     reason=status, **evidence))
        if indicator in LEGACY_ANCHORED_SLOPES and is_slope:
            window = "UTC anchored VWAP compared with its as-of value one period earlier"
        elif is_slope:
            window = "two adjacent full rolling periods ending at the entry decision"
        else:
            window = "rolling full period ending at setup close"
        details[field] = dict(
            indicator=indicator, period_ms=period,
            basis="volume-weighted HLC3 of closed 1m bars",
            implementation="indicator.research.vwap.candle_vwap_window_lookup",
            source="hlc3", candle_timeframe="1m", timezone="UTC", window=window,
            direction_rule="long: difference > 0; short: difference < 0; flat/unavailable: skip",
            input_signals=len(accepted), status_counts=counts, rejected_entries=rejected,
        )
        accepted = kept
    return accepted, details



def prepare_backtest(request):
    """Prepare breakout intentions for the shared Phase 2 print replay."""
    from model_development.observation_cache import aggregate_candles, candle_cache
    from model_development.phase_2.backtest import Config

    start = pd.Timestamp(request.model_config["start_date"], tz="UTC")
    end = pd.Timestamp(request.model_config["end_date"], tz="UTC") + pd.Timedelta(days=1)
    if start != start.normalize() or end != end.normalize() or end <= start:
        raise ValueError("Expected ordered inclusive UTC calendar dates")
    hour_ms = 3_600_000
    start_ms = start.value // 1_000_000
    end_ms = end.value // 1_000_000
    mode = request.model_config.get("mode", "body_volume")
    if mode not in ("body_volume", "profile_aggression", "profile_burst"):
        raise ValueError("Unknown breakout mode")
    profile_timeframe = request.model_config.get("profile_timeframe", "1h")
    if profile_timeframe not in ("1h", "1d") or (profile_timeframe == "1d" and mode != "profile_burst"):
        raise ValueError("1d profiles are supported for profile_burst")
    daily = profile_timeframe == "1d"
    bar_ms = (24 if daily else 1) * hour_ms
    flow_confirmation = request.model_config.get("flow_entry_confirmation", False)
    if type(flow_confirmation) is not bool:
        raise ValueError("flow_entry_confirmation must be boolean")
    if daily and (flow_confirmation or request.model_config.get("flow_observation_minutes", 0)):
        raise ValueError("Daily Burst runs without minute order-flow confirmation or observation")
    entry_filter = request.model_config.get("entry_filter")
    feature_window = request.model_config.get("feature_window_minutes")
    direct_path = not flow_confirmation and entry_filter in PATH_FILTERS
    if entry_filter is not None and (
        entry_filter not in ("risk_p85", "risk_p90") + PATH_FILTERS
        or mode != "profile_burst" or daily or (not flow_confirmation and not direct_path)
    ):
        raise ValueError("Entry filter requires hourly Burst and a supported risk or path percentile")
    stop_anchor = request.model_config.get("stop_anchor", "poc")
    if "stop_anchor" in request.model_config and (
        not isinstance(stop_anchor, str) or stop_anchor not in STOP_ANCHORS or mode != "profile_burst" or daily
    ):
        raise ValueError("stop_anchor must be poc, opposite_va_boundary or breakout_side_va_boundary for hourly Burst")
    max_risk_distance_percentile = request.model_config.get("max_risk_distance_percentile")
    if max_risk_distance_percentile is not None:
        if (type(max_risk_distance_percentile) is not int or max_risk_distance_percentile not in RISK_DISTANCE_PERCENTILES
                or mode != "profile_burst" or daily):
            allowed = "/".join(map(str, RISK_DISTANCE_PERCENTILES))
            raise ValueError(f"Maximum risk distance requires {allowed} and hourly profile_burst")
        if entry_filter in ("risk_p85", "risk_p90"):
            raise ValueError("Declare the maximum risk distance filter only once")
    ema_slope_filter = request.model_config.get("ema_slope_filter", False)
    if type(ema_slope_filter) is not bool or (ema_slope_filter and (mode != "profile_burst" or daily)):
        raise ValueError("EMA slope filter must be boolean and requires hourly profile_burst")
    legacy_slope = "ema200" if ema_slope_filter else "off"
    slope_filter = request.model_config.get("slope_filter", legacy_slope)
    price_position = request.model_config.get("price_position_filter", "off")
    if (not isinstance(slope_filter, str) or slope_filter not in (SLOPE_FILTERS | LEGACY_ANCHORED_SLOPES)
            or not isinstance(price_position, str) or price_position not in PRICE_POSITION_FILTERS):
        raise ValueError("Unknown Slope Filter or Price Position Relative to Indicator value")
    if "ema_slope_filter" in request.model_config and slope_filter != legacy_slope:
        raise ValueError("slope_filter conflicts with legacy ema_slope_filter")
    if (slope_filter != "off" or price_position != "off") and (mode != "profile_burst" or daily):
        raise ValueError("Slope and price position filters require hourly profile_burst")
    max_fee_r = request.model_config.get("max_fee_r")
    if max_fee_r is not None and (type(max_fee_r) not in (int, float)
            or not np.isfinite(max_fee_r) or max_fee_r <= 0 or mode != "profile_burst" or daily):
        raise ValueError("Maximum fee/R requires a positive finite value and hourly profile_burst")
    daily_limit = request.model_config.get("one_entry_per_utc_day", mode != "body_volume")
    if type(daily_limit) is not bool:
        raise ValueError("one_entry_per_utc_day must be boolean")
    max_entries, max_losses = (1 if daily_limit else None), None
    daily_profile = request.model_config.get("daily_entry_profile")
    if "daily_entry_profile" in request.model_config:
        if mode != "profile_burst" or daily:
            raise ValueError("daily_entry_profile requires hourly profile_burst")
        if not isinstance(daily_profile, str) or daily_profile not in DAILY_ENTRY_PROFILES:
            raise ValueError("daily_entry_profile must be 1x, 2x, 4x or unlimited")
        if "one_entry_per_utc_day" in request.model_config:
            raise ValueError("Specify daily_entry_profile or one_entry_per_utc_day, not both")
        max_entries, max_losses = DAILY_ENTRY_PROFILES[daily_profile]
        daily_limit = max_entries == 1
    long_only = request.model_config.get("long_only", False)
    if type(long_only) is not bool:
        raise ValueError("long_only must be boolean")
    legacy_direction = "long_only" if long_only else "both"
    direction = request.model_config.get("direction", legacy_direction)
    if "direction" in request.model_config:
        if mode != "profile_burst" or daily or direction not in ("both", "long_only", "short_only"):
            raise ValueError("Hourly Burst direction must be both, long_only, or short_only")
        if "long_only" in request.model_config and direction != legacy_direction:
            raise ValueError("direction conflicts with legacy long_only")
    setup_variant = request.model_config.get("setup_variant", "b")
    risk_management = request.model_config.get("risk_management", "none")
    if setup_variant not in ("a", "b") or not isinstance(risk_management, str) or risk_management not in RM_COMPONENTS:
        raise ValueError("Expected setup_variant a/b and risk_management none/rm-a/rm-b/rm-c/rm-d/rm-e")
    if mode != "profile_burst" and (setup_variant != "b" or risk_management != "none"):
        raise ValueError("Setup variants and risk management require profile_burst")
    position_exit = request.model_config.get("position_exit", "baseline")
    if position_exit not in ("baseline", "hourly-atr"):
        raise ValueError("position_exit must be baseline or hourly-atr")
    hourly_atr = position_exit == "hourly-atr"
    trailing, partial_exit = RM_COMPONENTS[risk_management]
    if {"trailing", "partial_exit"} & request.model_config.keys():
        if mode != "profile_burst" or daily or hourly_atr:
            raise ValueError("Independent trailing and partial exit require baseline hourly Burst")
        trailing = request.model_config.get("trailing", "none")
        partial_exit = request.model_config.get("partial_exit", "none")
        if trailing not in ("none", TRAIL_X, TRAIL_Y) or partial_exit not in ("none", PARTIAL_L, PARTIAL_M):
            raise ValueError("Unknown Burst trailing or partial exit policy")
        if "risk_exit_hours" not in request.model_config:
            raise ValueError("Independent exits require an explicit risk_exit_hours")
        if "risk_management" in request.model_config and (trailing, partial_exit) != RM_COMPONENTS[risk_management]:
            raise ValueError("RM preset conflicts with the selected trailing and partial exit")
        if "risk_management" not in request.model_config:
            risk_management = next(
                (name for name, pair in RM_COMPONENTS.items() if pair == (trailing, partial_exit)), "custom",
            )
    position_sizing = request.model_config.get("position_sizing")
    if position_sizing is not None and (
        position_sizing not in ("initiative_1p5", "add_at_2r", "initiative_1p5_add_at_2r")
        or mode != "profile_burst" or daily or hourly_atr
    ):
        raise ValueError("Position sizing requires an hourly profile_burst baseline exit")
    initiative_sizing = position_sizing in INITIATIVE_SIZING_MODES
    direct_initiative = initiative_sizing and not flow_confirmation
    direct_features = direct_path or direct_initiative
    if direct_features and (type(feature_window) is not int or feature_window not in DIRECT_FEATURE_WINDOWS):
        allowed = ", ".join(map(str, DIRECT_FEATURE_WINDOWS))
        raise ValueError(f"Direct-entry features require feature_window_minutes in {allowed}")
    if not direct_features and feature_window is not None:
        raise ValueError("feature_window_minutes applies only to Flow Off with path efficiency or initiative sizing")
    if initiative_sizing and not 0 < request.risk_fraction * 1.5 < 1:
        raise ValueError("Initiative sizing requires valid boosted risk")
    profit_add = position_sizing in ("add_at_2r", "initiative_1p5_add_at_2r")
    default_exit_hours = 336 if daily else 48 if risk_management in ("rm-b", "rm-c") else 24
    risk_exit_hours = request.model_config.get("risk_exit_hours", None if hourly_atr else default_exit_hours)
    if hourly_atr:
        if (mode != "profile_burst" or daily or risk_management not in ("rm-a", "rm-c", "rm-d", "rm-e")
                or risk_exit_hours is not None):
            raise ValueError("Hourly ATR requires a 1H Burst RM-A/C/D/E setup and no risk_exit_hours")
    elif daily:
        if risk_management not in ("rm-a", "rm-d", "rm-e") or type(risk_exit_hours) is not int or risk_exit_hours != 336:
            raise ValueError("Daily Burst supports rm-a/rm-d/rm-e with a 14-day full time exit")
    else:
        flexible = mode == "profile_burst" and risk_management != "rm-c"
        allowed_exits = HOLD_HOURS if flexible else (default_exit_hours,)
        if type(risk_exit_hours) is not int or risk_exit_hours not in allowed_exits:
            raise ValueError(f"risk_exit_hours must be one of {allowed_exits}")
    default_lookback = 24 if mode == "profile_burst" else 12
    lookback_key = "lookback_days" if daily else "lookback_hours"
    incompatible_key = "lookback_hours" if daily else "lookback_days"
    if incompatible_key in request.model_config:
        raise ValueError(f"{profile_timeframe} profile expects {lookback_key}")
    lookback = request.model_config.get(lookback_key, default_lookback)
    if type(lookback) is not int or lookback < 2:
        raise ValueError(f"{lookback_key} must be an integer of at least 2")
    if mode == "profile_burst" and lookback not in (12, 16, 24):
        raise ValueError("Profile burst uses 12/16/24 completed candles for its profile and P85 baselines")
    if mode == "profile_aggression" and lookback != 12:
        raise ValueError("Profile breakout uses a fixed 12-hour profile")
    lookback_hours = lookback * (bar_ms // hour_ms)
    warmup_hours = 30 * 24 if mode == "profile_aggression" else lookback_hours + bar_ms // hour_ms
    vwap_start = vwap_history_start(start_ms, slope_filter, price_position)
    warmup_hours = max(warmup_hours, (start_ms - vwap_start) // hour_ms)
    if slope_filter == "ema200":
        warmup_hours = max(warmup_hours, 201)
    warmup_ms = start_ms - warmup_hours * hour_ms
    minutes, cache = candle_cache([request.input], request.cache_dir, id_policy=request.id_policy)
    source_first_day = pd.Timestamp(cache["source_start_ms"], unit="ms", tz="UTC").normalize()
    source_last_day = pd.Timestamp(cache["source_end_ms"], unit="ms", tz="UTC").normalize()
    if not source_first_day <= start <= end - pd.Timedelta(days=1) <= source_last_day:
        raise ValueError(f"UTC test dates must be within source coverage: "
                         f"{source_first_day.date()} through {source_last_day.date()}; "
                         "missing initial warm-up delays readiness instead of blocking the run")
    replay_end = min(end_ms, cache["source_end_ms"] + 1)
    first_full_source_hour = (cache["source_start_ms"] + hour_ms - 1) // hour_ms * hour_ms
    timed_scale_out = None
    if mode == "profile_aggression":
        timed_scale_out = (24 * hour_ms, 48 * hour_ms, 0.5)
    elif partial_exit == PARTIAL_M:
        hold_ms = risk_exit_hours * hour_ms
        timed_scale_out = (hold_ms // 2, hold_ms, 0.5)
    if mode != "body_volume":
        from indicator import volume_profile
        from model_development.observation_cache import digest

        profile_cache = {}
        if daily:
            features = _daily_profile_features(
                request, minutes, cache["source_start_ms"], start_ms, replay_end, lookback, profile_cache
            )
            signals = _burst_signals_from_features(features, replay_end, entry_window_ms=bar_ms)
        else:
            signals = _profile_signals(
                request.input, minutes, start_ms, replay_end, burst=mode == "profile_burst",
                cache_dir=request.cache_dir, cache_info=profile_cache, lookback_hours=lookback_hours,
            )
        signals = [signal for signal in signals if signal["entry_eligible_timestamp_ms"] < replay_end]
        if not daily and (setup_variant == "a" or stop_anchor != "poc"):
            features = pd.read_parquet(Path(profile_cache["path"]) / "profile_features.parquet").set_index("closing")
        if setup_variant == "a":
            if daily:
                features = features.set_index("closing")
            stamps = minutes.timestamp_ms.to_numpy()
            selected = []
            for signal in signals:
                closing = signal["feature_available_at_ms"]
                index = np.searchsorted(stamps, closing - bar_ms, side="left") - 1
                if index < 0:
                    raise ValueError("Previous close unavailable for variation A")
                previous_close = float(minutes.close.iloc[index])
                profile = features.loc[closing]
                crosses = (previous_close <= profile.vah if signal["direction"] == "long"
                           else previous_close >= profile.val)
                if crosses:
                    selected.append(signal)
            signals = selected
        details = dict(
            profile_bins=50, value_area_fraction=0.70, aggression_window_seconds=60,
            stop_basis="frozen_profile_poc", partial_exit_hours=24, max_entries_per_utc_day=max_entries,
            partial_exit_fraction=0.5, final_exit_hours=48, exit_clock="actual_entry_fill",
            aggression_baseline_days=30, aggression_quantile=0.85,
            entry_clock="first print with timestamp strictly after trigger, within 60 seconds",
            code={str(volume_profile.__file__): digest(volume_profile.__file__)},
        )
        if mode == "profile_burst":
            details = dict(
                profile_bins=50, value_area_fraction=0.70, body_quantile=0.85,
                setup_variant=setup_variant,
                baseline_checkpoint=f"breakout_kontol_cp001_{setup_variant}",
                risk_management=risk_management, risk_exit_hours=risk_exit_hours,
                trailing=trailing, partial_exit=partial_exit,
                percentile_lookback_hours=lookback_hours,
                price_partial_r=1.0 if partial_exit == PARTIAL_L else None,
                price_partial_fraction=0.1 if partial_exit == PARTIAL_L else None,
                risk_lock_milestones=("1R:POC unchanged, 2R:1R, 4R:2R, 8R:4R, doubling onward" if trailing == TRAIL_Y
                                      else "1R:0R, 2R:1R, 4R:2R, 8R:4R, doubling onward")
                                     if trailing != "none" else None,
                setup_close_rule=("previous close inside crossing side; current close outside"
                                  if setup_variant == "a" else "close > VAH or close < VAL; previous close unrestricted"),
                profile_cache=profile_cache,
                volume_quantile=0.85, stop_basis=f"frozen_profile_{stop_anchor}",
                final_exit_hours=risk_exit_hours,
                partial_exit_hours=risk_exit_hours // 2 if partial_exit == PARTIAL_M else None,
                partial_exit_fraction=0.5 if partial_exit == PARTIAL_M else None,
                exit_clock="actual_entry_fill", max_entries_per_utc_day=max_entries,
                code=details["code"],
            )
    else:
        observed_hours = np.unique(
            minutes.loc[minutes.timestamp_ms.between(max(warmup_ms, first_full_source_hour),
                                                      end_ms - 1), "timestamp_ms"]
            // hour_ms
        )
        blocks = np.split(observed_hours, np.flatnonzero(np.diff(observed_hours) != 1) + 1)
        frames = [aggregate_candles(minutes, "1h", int(block[0]) * hour_ms, int(block[-1] + 1) * hour_ms)
                  for block in blocks if len(block)]
        candles = (pd.concat(frames) if frames else
                   pd.DataFrame(columns=["open", "high", "low", "close", "volume"],
                                index=pd.DatetimeIndex([], tz="UTC"))).reindex(pd.date_range(
            pd.Timestamp(warmup_ms, unit="ms", tz="UTC"), end, freq="h", inclusive="left"
        ))
        result = detect_breakout_entries(candles, lookback_hours=lookback_hours)
        signals = []
        for stamp, row in result[result["breakout_side"].ne(0)].iterrows():
            eligible = stamp.value // 1_000_000 + hour_ms
            if not start_ms <= eligible < end_ms:
                continue
            long = row.breakout_side == 1
            signals.append(dict(
                sample_id=f"body-volume-{eligible}",
                session_day=pd.Timestamp(eligible, unit="ms", tz="UTC").date().isoformat(),
                direction="long" if long else "short",
                stop=float(row.breakout_stop),
                entry_reference=float(candles.at[stamp, "close"]),
                feature_as_of_ms=eligible, feature_available_at_ms=eligible,
                decision_timestamp_ms=eligible, entry_eligible_timestamp_ms=eligible,
                entry_deadline_timestamp_ms=eligible + hour_ms - 1,
                force_exit_timestamp_ms=eligible + 24 * hour_ms,
            ))

        details = dict(
            body_quantile=0.85, volume_quantile=0.85,
            empty_hours=[stamp.isoformat() for stamp in candles.index[candles["close"].isna()]],
        )

    flow_interpretation = request.model_config.get("flow_interpretation", "static")
    if flow_interpretation not in FLOW_INTERPRETATIONS:
        raise ValueError("flow_interpretation must be one of " + ", ".join(FLOW_INTERPRETATIONS))
    if flow_interpretation != "static" and not flow_confirmation:
        raise ValueError("Dynamic or price-persistence flow requires flow_entry_confirmation")
    if initiative_sizing and flow_confirmation and flow_interpretation not in INITIATIVE_SIZING_FLOW_INTERPRETATIONS:
        raise ValueError("Flow-confirmed initiative sizing requires Static or Static || Price Persistence")
    flow_timeframes = request.model_config.get("flow_timeframes", "1m_5m")
    flow_pairs = {"1m_5m": (1, 5), "5m_10m": (5, 10), "3m_12m": (3, 12)}
    if flow_timeframes not in flow_pairs:
        raise ValueError("flow_timeframes must be 1m_5m, 5m_10m or 3m_12m")
    step_minutes, window_minutes = flow_pairs[flow_timeframes]
    entry_gate = request.model_config.get("entry_gate", False)
    if type(entry_gate) is not bool:
        raise ValueError("entry_gate must be boolean")
    if entry_gate and not flow_confirmation:
        raise ValueError("Entry gate requires flow_entry_confirmation")
    entry_gate_minutes = window_minutes if entry_gate else 0
    setup_count = len(signals)
    observation_minutes = request.model_config.get("flow_observation_minutes", 0)
    if type(observation_minutes) is not int or observation_minutes not in (0, *range(5, 61)):
        raise ValueError("flow_observation_minutes must be zero or an integer from 5 through 60")
    if flow_confirmation:
        observation_minutes = 60
    if observation_minutes:
        if mode != "profile_burst":
            raise ValueError("Minute flow observation requires profile_burst")
        trace, flow_cache = _cached_flow_assessment(
            minutes, signals, observation_minutes, request.cache_dir, cache["sha256"],
            step_minutes=step_minutes, window_minutes=window_minutes,
        )
        if flow_confirmation:
            signals, trace = confirm_flow_entries(
                trace, signals, min(end_ms, cache["source_end_ms"] + 1),
                entry_gate_minutes=entry_gate_minutes,
                flow_interpretation=flow_interpretation, window_minutes=window_minutes,
            )
            terminal = trace.groupby("sample_id", sort=False).tail(1)
            details["flow_entry_confirmation"] = dict(
                status_counts=terminal.decision.value_counts().to_dict(),
                urgency_min_percentile=None if flow_interpretation in ("price_persistence", "static_or_persistence") else 75, deadline_minutes=60,
                require_anchor_reclaimed=True,
                **{f"require_positive_last_{step_minutes}m": flow_interpretation not in ("price_persistence", "static_or_persistence")},
                cancel_on_poc_touch=True, cancel_on_missing_minute=True,
                setup_count=setup_count, confirmed_signals=len(signals),
                interpretation=flow_interpretation,
                confirmation_union=(dict(
                    branches=["static", "price_persistence"], arbitration="first confirmation; simultaneous readiness recorded as both",
                    confirmed_by_route={
                        route: int(trace["confirmation_route"].eq(route).sum())
                        for route in ("static", "price_persistence", "both")
                    },
                    static_urgency_min_percentile=75, persistence_requires_urgency=False,
                    shared_lifecycle=True, shared_post_confirmation_filters=True,
                    calibration_population="all first confirmations from either branch before filtering",
                    gate_revalidation="either branch currently ready",
                ) if flow_interpretation == "static_or_persistence" else None),
                persistence_rules=(dict(
                    consecutive_assessments=2, cadence_minutes=step_minutes,
                    rule="Both closes strictly beyond the breakout anchor in bias direction; second progresses further",
                    reset="Close at/across anchor, incomplete window, or nonconsecutive assessment",
                    orderflow_role="Descriptive labels; no urgency or mechanism gate",
                ) if flow_interpretation in ("price_persistence", "static_or_persistence") else None),
                dynamic_rules=(dict(
                    comparison="Current window versus immediately preceding nonoverlapping window",
                    initiative="Favorable aggression dominates, with quantity and share holding or increasing",
                    exhaustion="Opposing quantity falls and favorable share improves",
                    absorption="Opposing aggression dominates and does not fall while price prints a new favorable extreme",
                    low_volume="Volume falls below its historical median while positive window progress accelerates and price prints a new favorable extreme",
                    first_low_volume_assessment_minutes=2 * window_minutes,
                    resting_order_book_observed=False,
                ) if flow_interpretation == "dynamic" else None),
                entry_gate=dict(
                    enabled=entry_gate, interval_minutes=entry_gate_minutes,
                    strict_next_boundary=True, revalidate_at_gate=True,
                    origin="breakout close", failed_gate="wait for a new provisional confirmation",
                ),
            )
            if stop_anchor != "poc":
                apply_va_stop(signals, features, stop_anchor)
            signals, trace, filter_details = filter_flow_entries(
                signals, trace, minutes, window_minutes, entry_filter, max_risk_distance_percentile)
            details["code"].update(filter_details.pop("code", {}))
            details.update(filter_details)
        write_trace = getattr(request, "write_model_artifacts", True)
        if write_trace:
            trace.to_parquet(request.output_dir / "orderflow.parquet", index=False)
        details["flow_observation"] = dict(
            path="orderflow.parquet" if write_trace else None, horizon_minutes=observation_minutes,
            window_minutes=window_minutes, update_minutes=step_minutes, baseline_hours=24,
            timeframes=flow_timeframes,
            profile_refresh=f"Hourly rolling {lookback_hours} completed 1H candles; each new setup uses its own frozen profile",
            candidates=setup_count, rows=len(trace), observation_only=not flow_confirmation,
            cache=flow_cache,
            labels="Descriptive candidates; no fitted probability or combined score",
            effort_comparison=f"Current {window_minutes} minutes versus preceding nonoverlapping {window_minutes} minutes",
        )

    if not flow_confirmation and stop_anchor != "poc":
        apply_va_stop(signals, features, stop_anchor)
    if not flow_confirmation and (direct_path or max_risk_distance_percentile is not None):
        signals, trace, filter_details = filter_direct_entries(
            signals, minutes, feature_window, entry_filter if direct_path else None, max_risk_distance_percentile,
        )
        details["code"].update(filter_details.pop("code"))
        details.update(filter_details)
        if getattr(request, "write_model_artifacts", True):
            artifact = "path_efficiency.parquet" if direct_path else "risk_distance.parquet"
            trace.to_parquet(request.output_dir / artifact, index=False)
            for summary in filter_details.values():
                summary["path"] = artifact
    if "stop_anchor" in request.model_config:
        details["stop_anchor"] = stop_anchor

    if slope_filter == "ema200":
        signals, ema_details = filter_ema200_slope(signals, minutes, cache["source_start_ms"])
        details["code"].update(ema_details.pop("code"))
        details["ema_slope_filter"] = ema_details
    if slope_filter in _VWAP_SLOPE_PERIODS or price_position != "off":
        from indicator.research import vwap as shared_vwap
        from model_development.phase_1.observe import sha

        vwap_source = Path(shared_vwap.__file__).resolve()
        details["code"][str(vwap_source)] = sha(vwap_source)
        signals, vwap_details = filter_vwap_context(
            signals, minutes, cache["source_start_ms"], slope_filter, price_position,
        )
        details.update(vwap_details)

    if max_fee_r is not None:
        for signal in signals:
            signal["max_fee_r"] = float(max_fee_r)
        details["fee_r_filter"] = dict(
            max_fee_r=float(max_fee_r), evaluated_at="actual candidate entry fill; before position acceptance",
            formula="2 * fee_bps_per_side / 10000 * entry_price / abs(entry_price - initial_stop)",
            fee_bps_per_side=request.fee_bps, exit_price_assumption="same as candidate entry; no future exit price",
            basis="estimated full round-trip fees divided by initial stop risk; quantity cancels",
            actual_costs="all realized execution fees still charged; estimate is not an actual-fee guarantee")

    if "direction" in request.model_config:
        details["direction"] = direction
    if direction == "long_only":
        # Apply direction after signal calibration and before occupancy and daily entry limits.
        confirmed_count = len(signals)
        signals = [signal for signal in signals if signal["direction"] == "long"]
        details.update(long_only=True, excluded_short_signals=confirmed_count - len(signals))
    elif direction == "short_only":
        confirmed_count = len(signals)
        signals = [signal for signal in signals if signal["direction"] == "short"]
        details["excluded_long_signals"] = confirmed_count - len(signals)

    if direct_initiative:
        details["initiative_risk_sizing"] = boost_direct_initiative(
            signals, minutes, feature_window, request.risk_fraction,
        )
    elif initiative_sizing:
        boosted_entries = 0
        for signal in signals:
            mechanisms = signal["confirmation_mechanisms"]
            if "initiative_candidate" in mechanisms and "exhaustion_candidate" not in mechanisms:
                signal["entry_risk_fraction"] = request.risk_fraction * 1.5
                boosted_entries += 1
        details["initiative_risk_sizing"] = dict(
            multiplier=1.5, boosted_intentions=boosted_entries, base_risk_intentions=len(signals) - boosted_entries,
            basis="initiative without exhaustion at the entry assessment, regardless of confirmation route",
        )

    if daily:
        details.update(profile_timeframe="1d", lookback_days=lookback,
                       percentile_lookback_days=lookback, final_exit_days=14,
                       entry_clock="first observed trade in the next UTC daily candle")
    risk_manager = {TRAIL_X: rm_a_stop, TRAIL_Y: rm_e_stop}.get(trailing)
    limit_add = dict(trigger_r=2.0, max_quantity_fraction=0.8, max_initial_risk_fraction=0.8) if profit_add else None
    if limit_add is not None:
        details["pyramid_add"] = dict(
            balance_mode="retracement_limit", **limit_add, placement="strictly beyond trigger",
            fill="strict retracement through limit on a subsequent print, at limit price",
            expiry="position exit, Max Hold or stop at/past limit",
        )
    exit_options = {}
    if hourly_atr:
        from model_development.models.burst_breakout_longer_trend import strategy as longer

        first_hour = max(start_ms - 30 * 24 * hour_ms,
                         (cache["source_start_ms"] + hour_ms - 1) // hour_ms * hour_ms)
        if start_ms - first_hour < (longer.DAILY_ATR_WINDOW + 1) * hour_ms:
            raise ValueError("Hourly ATR requires at least 15 warmup hours")
        for signal in signals:
            signal.pop("exit_after_fill_ms", None)
            signal["force_exit_timestamp_ms"] = sys.maxsize
        exit_actions = []
        exit_options = dict(
            position_boundaries=range(start_ms + hour_ms, replay_end, hour_ms),
            position_decision=longer._atr_exit_policy(
                minutes, first_hour, replay_end, exit_actions, bar_ms=hour_ms,
            ),
        )
        risk_manager = None
        details.update(position_exit=position_exit, exit_clock="hourly ATR stop only",
                       risk_lock_milestones=None, atr_window_hours=longer.DAILY_ATR_WINDOW,
                       atr_multiplier=longer.DAILY_ATR_MULTIPLIER, atr_seed_start_ms=first_hour,
                       atr_convention=longer.atr_common.TECHNICAL_CONVENTION,
                       position_exit_actions=exit_actions)
        details["code"].update({
            str(Path(module.__file__).resolve()): digest(module.__file__)
            for module in (longer, longer.atr_indicator, longer.atr_common)
        })
    elif risk_exit_hours != 24:
        exit_delay = risk_exit_hours * hour_ms
        for signal in signals:
            entry = signal["entry_eligible_timestamp_ms"]
            signal["force_exit_timestamp_ms"] = entry + exit_delay
            signal["exit_after_fill_ms"] = exit_delay

    def validate_timing(signal):
        entry = signal["entry_eligible_timestamp_ms"]
        if flow_confirmation:
            expected = entry % (step_minutes * 60_000) == 0 and entry == signal["decision_timestamp_ms"]
        else:
            expected = (entry % bar_ms == 0 if mode != "profile_aggression"
                        else entry == signal["decision_timestamp_ms"] + 1)
        if entry_gate:
            start = signal["breakout_timestamp_ms"]
            provisional = signal["provisional_confirmation_timestamp_ms"]
            gate_ms = entry_gate_minutes * 60_000
            expected_gate = start + ((provisional - start) // gate_ms + 1) * gate_ms
            if entry != expected_gate or not start < provisional < entry <= start + hour_ms:
                raise ValueError("Entry must follow its provisional confirmation at the strictly next gate")
        if hourly_atr:
            expected_exit = sys.maxsize
        else:
            final_delay = timed_scale_out[1] if timed_scale_out is not None else risk_exit_hours * hour_ms
            expected_exit = entry + final_delay
        if not expected or signal["force_exit_timestamp_ms"] != expected_exit:
            raise ValueError("Invalid breakout entry or exit deadline")

    if daily_profile is not None:
        details.update(daily_entry_profile=daily_profile, max_daily_loss_streak=max_losses)
    return dict(
        **exit_options,
        signals=signals,
        config=Config(request.initial_equity, request.risk_fraction,
                      request.fee_bps, request.max_leverage,
                      tp1_r=1.0 if partial_exit == PARTIAL_L else None,
                      tp1_fraction=0.1 if partial_exit == PARTIAL_L else None),
        start_day=start.date(),
        end_day=(end - pd.Timedelta(days=1)).date(),
        replay_window=(max(start_ms, cache["source_start_ms"]), replay_end),
        timing_validator=validate_timing,
        timed_scale_out=timed_scale_out,
        risk_manager=risk_manager,
        limit_add=limit_add,
        one_entry_per_utc_day=daily_limit,
        max_entries_per_utc_day=max_entries,
        max_daily_loss_streak=max_losses,
        metadata=dict(model_id="burst_breakout", timezone="UTC", mode=mode,
                      warmup_hours=warmup_hours, lookback_hours=lookback_hours,
                      warmup=dict(policy="use available history; wait per combination; no synthetic candles",
                                  required_start_ms=warmup_ms, source_start_ms=cache["source_start_ms"],
                                  history_shortfall_ms=max(0, cache["source_start_ms"] - warmup_ms),
                                  first_complete_bar_open_ms=((cache["source_start_ms"] + bar_ms - 1) // bar_ms * bar_ms),
                                  first_entry_candidate_ms=min((s["entry_eligible_timestamp_ms"] for s in signals), default=None)),
                      candidate_count=len(signals), one_entry_per_utc_day=daily_limit,
                      max_open_positions=1, **details),
    )
