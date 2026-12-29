"""Full-history LTC mean reversion: frozen location/distance rules, causal ATR sizing.

Run from the repository root. See README.md; old research-run files are not inputs.
"""
from __future__ import annotations

import argparse
from collections import OrderedDict, deque
from datetime import date, datetime, time, timedelta
import hashlib
import json
from pathlib import Path
import sys
from typing import NamedTuple
from zoneinfo import ZoneInfo

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from model_development.research_storage import write_json_atomic

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

NY = ZoneInfo("America/New_York")
DAY = 86_400_000
COLUMNS = ("timestamp", "price", "qty", "agg_trade_id")
MAKER = "is_buyer_maker"
ACTIVE = ("tp_first", "sl_first", "time_exit")
HOUR = 3_600_000
TP_ATR_BANDS = {"0.5-1": (.5, 1.), "0.5-2": (.5, 2.), "1-2": (1., 2.),
                "0.5-3": (.5, 3.), "1-3": (1., 3.), "2-3": (2., 3.),
                "0.5+": (.5, float("inf")), "1+": (1., float("inf")), "2+": (2., float("inf"))}


def validate_entry_filters(case):
    if case.get("session_entry_profile", "1x") not in ("1x", "2x", "4x"):
        raise ValueError("Unsupported NY session entry profile")
    if type(case.get("retry_failed_candidate", False)) is not bool:
        raise ValueError("Retry failed candidate must be boolean")
    if case.get("retry_failed_candidate", False) or case.get("session_entry_profile", "1x") != "1x":
        rules = setup_rules(case)
        if rules is None or rules.setup_pattern != "first_touch" or rules.outside_route != "wait":
            raise ValueError("Session retries require first_touch and wait for boundary")
    for name in ("max_fee_r", "max_fee_tp"):
        value = case.get(name)
        if value is not None and (type(value) not in (int, float) or not np.isfinite(value) or value < 0):
            raise ValueError(f"{name} must be finite and nonnegative, or Off")
    if case.get("tp_atr_band", "off") not in ("off", *TP_ATR_BANDS):
        raise ValueError("Unsupported TP/ATR band")
    if type(case.get("ema_endpoint_filter", False)) is not bool:
        raise ValueError("EMA endpoint filter must be boolean")


def entry_filter_features(hours, start_ms, *, atr=False, ema=False):
    """Causal hourly features, with fixed seeds independent of mixed sweep history."""
    from indicator.research.atr import average_true_range
    from indicator.research.moving_average import moving_average
    from utils.closed_candle_context import CandleContext

    first = start_ms // HOUR * HOUR
    result = hours.copy().set_index("timestamp_ms").sort_index()
    result = result.reindex(np.arange(first - (399 if ema else 24)*HOUR,
                                     int(result.index.max()) + HOUR, HOUR))
    for name, enabled, history in (("atr14_1h", atr, 24), ("ema200_1h", ema, 399)):
        if not enabled:
            continue
        result[name] = np.nan
        if ema and name == "ema200_1h":
            result["ema200_first"] = np.nan
        selected = result.loc[result.index >= first-history*HOUR]
        valid = selected.open.notna()
        for _, run in selected[valid].groupby((~valid).cumsum()[valid]):
            frame = run.reset_index()
            context = CandleContext(frame, as_of_ms=int(run.index[-1])+HOUR, base_timeframe="1h")
            bars = context.candles("1h")
            values = (average_true_range(bars.high, bars.low, bars.close, 14) if name == "atr14_1h"
                      else moving_average(bars.close, 200, method="ema"))
            result.loc[run.index, name] = values.to_numpy()
            if name == "ema200_1h":
                result.loc[run.index, "ema200_first"] = values.shift(199).to_numpy()
    result["feature_as_of_ms"] = result.index + HOUR
    return result.reset_index(drop=True)


def apply_entry_filters(trades, case, fee_bps, features=None):
    """Apply independent AND gates using candidate geometry before sizing/outcomes."""
    validate_entry_filters(case)
    d = trades.copy()
    d["estimated_fee_r"] = 2 * fee_bps * .0001 * d.entry / d.risk_price
    d["estimated_fee_tp"] = fee_bps * .0001 * (d.entry + d.tp) / (d.tp-d.entry).abs()
    hourly = case.get("tp_atr_band", "off") != "off" or case.get("ema_endpoint_filter", False)
    if hourly:
        if features is None:
            raise ValueError("Hourly entry filters require prepared features")
        d["entry_ms"] = d.entry_ms.astype("int64")
        d = pd.merge_asof(d.sort_values("entry_ms"), features.sort_values("feature_as_of_ms"),
                          left_on="entry_ms", right_on="feature_as_of_ms", direction="backward", tolerance=HOUR-1)
    mask = pd.Series(True, index=d.index)
    diagnostics = {}
    gates = {}
    for field, metric in (("max_fee_r", "estimated_fee_r"), ("max_fee_tp", "estimated_fee_tp")):
        threshold = case.get(field)
        if threshold is not None:
            passed = d[metric].le(threshold) | np.isclose(d[metric], threshold, rtol=1e-12, atol=0)
            diagnostics[field] = dict(evaluated=len(d), rejected=int((~passed).sum()))
            gates[field] = passed
            mask &= passed
    band = case.get("tp_atr_band", "off")
    if band != "off":
        d["tp_distance_atr"] = (d.tp-d.entry).abs() / d.atr14_1h.where(d.atr14_1h > 0)
        lower, upper = TP_ATR_BANDS[band]
        passed = d.tp_distance_atr.ge(lower) & d.tp_distance_atr.lt(upper)
        diagnostics["tp_atr_band"] = dict(evaluated=len(d), rejected=int((~passed).sum()),
                                          not_ready=int(d.tp_distance_atr.isna().sum()))
        gates["tp_atr_band"] = passed
        mask &= passed
    if case.get("ema_endpoint_filter", False):
        delta = d.ema200_1h-d.ema200_first
        flat = pd.Series(np.isclose(d.ema200_1h, d.ema200_first, rtol=1e-12, atol=0), index=d.index)
        delta = delta.mask(flat, 0.)
        d["ema200_endpoint_slope"] = delta / 199
        passed = delta.notna() & ((d.side * delta >= 0) | flat)
        diagnostics["ema_endpoint_filter"] = dict(evaluated=len(d), rejected=int((~passed).sum()),
            not_ready=int(delta.isna().sum()), period=200, points=200, lag_hours=199, timeframe="1h", flat="allow")
        gates["ema_endpoint_filter"] = passed
        mask &= passed
    diagnostics["accepted"] = int(mask.sum())
    diagnostics["rejected_entries"] = [dict(entry_ms=int(d.loc[index, "entry_ms"]),
        side=int(d.loc[index, "side"]), reasons=[name for name, passed in gates.items() if not passed.loc[index]])
        for index in d.index[~mask]]
    return d.loc[mask].reset_index(drop=True), diagnostics
CANDLE_MINUTES = {"aggtrades": 0, "30m": 30, "1h": 60, "2h": 120, "4h": 240}


class SetupRules(NamedTuple):
    candle_timeframe: str = "aggtrades"
    open_location: str = "any"
    outside_route: str = "wait"
    boundary_selection: str = "favored"
    setup_pattern: str = "first_touch"
    candle_open_rule: str = "any"
    candle_close_rule: str = "any"
    pullback_rule: str = "half_touch"
    entry_timing: str = "on_setup"
    order_flow_signal: str = "off"
    poc_before_entry: str = "allow"


def setup_rules(case):
    if not any(key in case for key in SetupRules._fields):
        if case.get("setup_variant") in {"open_poc", "first_edge"}:
            return None
        raise ValueError("Konfigurasi setup Volume Profile kosong atau tidak dikenal.")
    return SetupRules(**{key: case[key] for key in SetupRules._fields if key in case})


def validate_setup_rules(rules):
    if rules is None:
        return
    options = (
        CANDLE_MINUTES, {"any", "inside", "outside", "inside_or_outside", "outside_inclusive", "both"},
        {"wait", "direct"},
        {"first", "favored", "adverse"},
        {"first_touch", "second_touch", "first_push", "second_push", "second_push_intrabar"},
        {"any", "inside", "outside"}, {"any", "inside", "outside"},
        {"inside_closer", "half_touch", "half_close"},
        {"on_setup", "next_print", "next_candle", "flow"}, {"off", "cvd", "delta15"}, {"allow", "cancel"},
    )
    for field, value, allowed in zip(SetupRules._fields, rules, options, strict=True):
        if not isinstance(value, str) or value not in allowed:
            raise ValueError(f"Nilai {field} tidak didukung: {value}")
    if (rules.entry_timing == "flow") != (rules.order_flow_signal != "off"):
        raise ValueError("Timing order flow memerlukan pilihan sinyal konfirmasi.")
    if rules.candle_timeframe == "aggtrades" and (
        "push" in rules.setup_pattern or rules.entry_timing == "next_candle"
        or rules.candle_open_rule != "any" or rules.candle_close_rule != "any"
        or (rules.setup_pattern == "second_touch" and rules.pullback_rule != "half_touch")
    ):
        raise ValueError("Pola atau timing ini memerlukan candle.")
    if rules.setup_pattern == "second_push_intrabar" and rules.candle_close_rule != "any":
        raise ValueError("Retest intrabar memerlukan aturan candle close Any.")
DEFAULT_PROFILE_WINDOW = "previous_ny_24h"
PROFILE_WINDOWS = {
    DEFAULT_PROFILE_WINDOW: (-1, time(9, 30)),
    "pre_ny": (0, time(1, 30)),
}
CASES = {1: ("union", "location"), 2: ("intersection", "location"),
         3: ("intersection", "atr_high"), 4: ("union", "atr_high"),
         5: ("union", "location_and_atr"), 6: ("intersection", "location_and_atr")}
RULES = dict(version="frozen_sizing_v31", profile_bins=50, value_area_fraction=.7,
             distance_min_pct=1., location="outside_va_strict", reward_risk=1.,
             fee_bps_per_side=4., normal_risk_fraction=.005, max_notional_equity=5.,
             atr_days=30, atr_quantile=2/3, calibration_months=8,
             calibration_min_valid_days=60, calibration_step_months=2,
             calibration_anchor="January/March/May/July/September/November, midnight NY",
             missing_atr="normal sizing; preserve entries", atr_smoother="SMA",
             max_internal_gap_seconds=300, max_boundary_gap_seconds=60,
             entry="v21 open-to-POC bias, first selected-edge touch from either direction",
             exit="observed TP/SL trigger print or last print before next 09:30 NY",
             training_selection="none: opening location always outside VA",
             provenance="Local archives; exchange/product provenance unverified")
LEGACY_CODE_SHA256 = "86a1d8f5accb3b2d53d7cc0dfccfcda94d3d2ac5786cad808b9eed1cd76c26bf"
DATA_PREPARATION = "v31.1: remove repeated aggregate IDs only when timestamp/price/qty agree exactly; preserve first-occurrence order; record raw/used/dropped counts"


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def stamp(value):
    return int(pd.Timestamp(value).value//1_000_000)


def ny_midnight(value):
    return stamp(pd.Timestamp(value).tz_localize(NY))


def bounds(day, profile_window=DEFAULT_PROFILE_WINDOW):
    offset, start_clock = PROFILE_WINDOWS[profile_window]
    # Match the historical Pre-NY clock: 01:30 is its first occurrence when DST ends.
    start = datetime.combine(day+timedelta(days=offset), start_clock, NY)
    opening = datetime.combine(day, time(9, 30), NY)
    end = datetime.combine(day+timedelta(days=1), time(9, 30), NY)
    return tuple(int(clock.timestamp()*1000) for clock in (start, opening, end))


def iso(ms):
    return datetime.fromtimestamp(int(ms)/1000, NY).isoformat()


def empty_arrays(include_flow=False):
    types = (np.int64, float, float, np.int64, bool) if include_flow else (np.int64, float, float, np.int64)
    return [np.array([], dtype=t) for t in types]


def unique_trades(arrays):
    """Drop verified copies, preserving raw order; conflicts still fail explicitly."""
    ids = arrays[3]
    if len(ids) < 2 or (np.diff(ids) > 0).all():
        return arrays, 0
    _, first, inverse = np.unique(ids, return_index=True, return_inverse=True)
    originals = first[inverse]
    repeated = np.flatnonzero(np.arange(len(ids)) != originals)
    for name, values in zip((*COLUMNS[:3], MAKER), [*arrays[:3], *arrays[4:]]):
        mismatch = repeated[values[repeated] != values[originals[repeated]]]
        if len(mismatch):
            raise ValueError(f"Conflicting repeated aggregate ID {int(ids[mismatch[0]])}: different {name}; source repair required")
    keep = np.sort(first)
    return [a[keep] for a in arrays], len(ids)-len(keep)


def compatible_resume(previous, current):
    if previous == current:
        return False
    if previous.get("code_sha256") == LEGACY_CODE_SHA256 and "data_preparation" not in previous:
        upgraded = dict(previous, code_sha256=current["code_sha256"], data_preparation=DATA_PREPARATION)
        if upgraded == current:
            return True
    raise ValueError("Resume requires unchanged sources, rules, indicators and environment; only the known original v31 code can upgrade to this duplicate-handling patch")




class Archive:
    """Same bounded row-group window pattern as observe_half_pullback.WindowReader.

    Multiple non-overlapping Parquet files are supported; overlapping archives fail
    explicitly rather than double-counting or silently deduplicating transactions.
    """
    def __init__(self, folder=None, *, paths=None, include_flow=False):
        self.columns = (*COLUMNS, MAKER) if include_flow else COLUMNS
        self.files, self.groups, self.sources = [], [], []
        self.cache, self.groups_read = OrderedDict(), 0
        paths = sorted(Path(folder).rglob("*.parquet") if paths is None else paths)
        if not paths:
            raise ValueError(f"No Parquet archives in {folder}")
        try:
            for path in paths:
                f = pq.ParquetFile(path)
                self.files.append(f)
                if not set(self.columns).issubset(f.schema_arrow.names) or not f.metadata.num_rows:
                    raise ValueError(f"Missing columns or empty archive: {path}")
                if include_flow and str(f.schema_arrow.field(MAKER).type) != "bool":
                    raise ValueError(f"Boolean {MAKER} required: {path}")
                for col in COLUMNS:
                    dtype = str(f.schema_arrow.field(col).type)
                    allowed = ("int64", "int32") if col in ("timestamp", "agg_trade_id") else ("int64", "double", "float", "int32")
                    if dtype not in allowed:
                        raise ValueError(f"Numeric epoch-ms/price/qty/id columns required: {path}: {col}={dtype}")
                index = f.schema_arrow.names.index("timestamp")
                ranges = []
                for n in range(f.num_row_groups):
                    s = f.metadata.row_group(n).column(index).statistics
                    if s is None or not s.has_min_max or s.null_count:
                        raise ValueError(f"Timestamp min/max statistics without nulls required: {path}, group {n}")
                    ranges.append((int(s.min), int(s.max)))
                lo, hi = np.array(ranges).T
                if (lo > hi).any() or (lo[1:] < hi[:-1]).any():
                    raise ValueError(f"Unordered row-group timestamps: {path}")
                if lo.min() < 946684800000 or hi.max() >= 4102444800000:
                    raise ValueError(f"Expected millisecond timestamps between 2000 and 2100: {path}")
                record = dict(path=str(path.resolve()), bytes=path.stat().st_size,
                              mtime_ns=path.stat().st_mtime_ns, rows=f.metadata.num_rows,
                              first_ms=int(lo.min()), last_ms=int(hi.max()))
                self.sources.append(record)
                self.groups.extend((a, b, len(self.files)-1, n) for n, (a, b) in enumerate(ranges))
            self.sources.sort(key=lambda x: x["first_ms"])
            for a, b in zip(self.sources, self.sources[1:]):
                if a["last_ms"] >= b["first_ms"]:
                    raise ValueError(f"Overlapping archives: {a['path']} and {b['path']}")
            self.groups.sort(key=lambda x: (x[0], x[2], x[3]))
            self.mins = np.array([r[0] for r in self.groups])
            self.maxs = np.array([r[1] for r in self.groups])
            self.first_ms, self.last_ms = int(self.mins.min()), int(self.maxs.max())
        except BaseException:
            self.close()
            raise

    def window(self, start, end):
        parts = []
        for i in np.flatnonzero((self.maxs >= start) & (self.mins < end)):
            i = int(i)
            if i not in self.cache:
                _, _, file_no, group_no = self.groups[i]
                t = self.files[file_no].read_row_group(group_no, columns=list(self.columns))
                if any(t[c].null_count for c in self.columns):
                    raise ValueError(f"Null transaction field in row group {i}")
                self.cache[i] = [t[c].combine_chunks().to_numpy(zero_copy_only=c != MAKER)
                                 for c in self.columns]
                self.groups_read += 1
                if len(self.cache) > 8:
                    self.cache.popitem(last=False)
            self.cache.move_to_end(i)
            a = self.cache[i]
            keep = (a[0] >= start) & (a[0] < end)
            parts.append([v[keep] for v in a])
        return ([np.concatenate([p[i] for p in parts]) for i in range(len(self.columns))]
                if parts else empty_arrays(MAKER in self.columns))

    def unchanged(self):
        return all(Path(r["path"]).stat().st_size == r["bytes"] and
                   Path(r["path"]).stat().st_mtime_ns == r["mtime_ns"] for r in self.sources)

    def close(self):
        self.cache.clear()
        for f in self.files:
            f.close()


def quality(arrays, start, end, boundaries=True):
    ts, price, qty, ids = arrays
    if not len(ts):
        return "no_data"
    if (np.diff(ts) < 0).any() or (np.diff(ids) <= 0).any():
        i = int(np.flatnonzero((np.diff(ts) < 0) | (np.diff(ids) <= 0))[0])
        raise ValueError(f"Raw ordering conflict at indices {i}/{i+1}: timestamps {int(ts[i])}/{int(ts[i+1])}, "
                         f"aggregate IDs {int(ids[i])}/{int(ids[i+1])}; source repair required")
    if not np.isfinite(price).all() or not np.isfinite(qty).all() or (price <= 0).any() or (qty <= 0).any():
        return "invalid_price_or_volume"
    if (np.diff(ids) != 1).any():
        return "aggregate_id_gaps"
    if boundaries and len(ts) > 1 and np.diff(ts).max() > RULES["max_internal_gap_seconds"]*1000:
        return "large_trade_gap"
    if boundaries and max(ts[0]-start, end-ts[-1]) > RULES["max_boundary_gap_seconds"]*1000:
        return "boundary_gap"
    return "valid"


def daily_bar(arrays, start, first_ms, last_ms, previous_id):
    ts, p, _, ids = arrays
    reason = quality(arrays, start, start+DAY, boundaries=False)
    # The first/last raw print may be away from midnight even in a complete
    # archive. Permit <=60s at dataset ends, matching existing session tolerance.
    covered = (first_ms <= start+60_000 and last_ms >= start+DAY-60_000)
    if len(ids) and previous_id is not None and ids[0] != previous_id+1:
        reason = "aggregate_id_gap_at_utc_boundary"
    row = dict(start_ms=start, available_ms=start+DAY, valid=bool(covered and reason == "valid"),
               quality=reason if covered else "partial_source_day", observations=len(ts))
    if len(p):
        row.update(first_id=int(ids[0]), last_id=int(ids[-1]),
                   first_observation_ms=int(ts[0]), last_observation_ms=int(ts[-1]))
        if np.isfinite(p).all() and (p > 0).all():
            row.update(open=float(p[0]), high=float(p.max()), low=float(p.min()), close=float(p[-1]))
    return row


def analyse(day, arrays, builder, *, variants=None, fee_bps=4., profile_window=DEFAULT_PROFILE_WINDOW):
    """Build one frozen profile and score the setups using it."""
    if variants is None:
        return analyse(day, arrays, builder, variants=[("open_poc", 1.)],
                       fee_bps=fee_bps, profile_window=profile_window)[0]
    def skip(reason):
        return [dict(row, status=reason) for _ in variants]
    start, opening, end = bounds(day, profile_window)
    ts, price, qty, ids = arrays[:4]
    i, j, k = np.searchsorted(ts, (start, opening, end))
    row = dict(session_date=str(day), valid_session=False, profile_start_ms=start,
               opening_ms=opening, end_ms=end, period_hours=(end-opening)/3_600_000)
    for label, left, right, lo, hi in (("profile", i, j, start, opening),
                                      ("observation", j, k, opening, end)):
        reason = quality([a[left:right] for a in arrays[:4]], lo, hi)
        if reason != "valid":
            return skip(label+"_"+reason)
    if ids[j] != ids[j-1]+1:
        return skip("aggregate_id_gap_at_ny_open")
    vp = builder(pd.DataFrame(dict(price=price[i:j], qty=qty[i:j])), n_bins=50, value_area_pct=.7)
    poc, val, vah = (float(vp[c]) for c in ("poc_price", "val", "vah"))
    row.update(poc=poc, val=val, vah=vah, profile_volume=float(vp["total_volume"]),
               profile_rows=int(j-i), observation_rows=int(k-j), opening_price=float(price[j]))
    if not 0 < val < poc < vah:
        return skip("degenerate_profile")
    row.update(valid_session=True, location=bool(price[j] < val or price[j] > vah))
    p, t, trade_ids = price[j:k], ts[j:k], ids[j:k]
    previous = np.r_[p[0], p[:-1]]
    levels = {"val": val, "vah": vah}
    touches = {edge: np.flatnonzero((p == level) | ((previous-level)*(p-level) < 0))
               for edge, level in levels.items()}
    hits = {edge: (int(indices[0]), levels[edge]) for edge, indices in touches.items() if len(indices)}
    candidates = {}
    for method in dict.fromkeys(variant[0] for variant in variants if len(variant) == 2 or variant[2] is None):
        if method == "open_poc":
            side = int(np.sign(poc-p[0]))
            edge = "val" if side == 1 else "vah"
            candidates[method] = side, edge, "open_at_poc" if not side else None
        elif method == "first_edge":
            edge = min(hits, key=lambda name: hits[name][0], default=None)
            candidates[method] = (1 if edge == "val" else -1), edge, (
                None if val < p[0] < vah else "open_outside_va"
            )
        else:
            raise ValueError(f"Unknown volume profile setup: {method}")
    result = []
    candle_cache = {}
    signal_cache = {}
    for variant in variants:
        method, reward = variant[:2]
        rules = variant[2] if len(variant) == 3 else None
        if rules is not None:
            result.append(score_setup(row.copy(), arrays, j, k, touches, rules, reward, fee_bps,
                                      candle_cache, signal_cache))
            continue
        side, edge, reason = candidates[method]
        setup = dict(row, side=side)
        if reason or edge not in hits:
            result.append(dict(setup, status=reason or "no_selected_edge_touch"))
            continue
        a, boundary = hits[edge]
        result.append(score_touch(setup, p, t, trade_ids, a, edge, boundary, poc, reward, fee_bps))
    return result


class SetupEvent(NamedTuple):
    contact: int
    seen: int | None
    ready_ms: int


def session_candles(ts, price, start, stop, opening, end, width):
    if not width:
        return ()
    starts = np.arange(opening // width * width, end, width, dtype=np.int64)
    ends = starts + width
    first = np.searchsorted(ts, starts)
    last = np.minimum(np.searchsorted(ts, ends), stop)
    return [(int(right_ms), int(max(a, start)-start), int(b-start), float(price[a]), float(price[b-1]))
            for right_ms, a, b in zip(ends, first, last, strict=True) if b > max(a, start)]


def candle_side(rule, price, level, side):
    return rule == "any" or side*(price-level)*(1 if rule == "inside" else -1) > 0


def contact_event(indices, prices, ts, candles, level, side, start, end, rules, *, body="none"):
    """Return the first eligible contact, with the print or clock at which it is known."""
    first = np.searchsorted(indices, start)
    if first == len(indices):
        return None
    if body == "none" and rules.candle_open_rule == rules.candle_close_rule == "any":
        i = int(indices[first])
        return SetupEvent(i, i, int(ts[i]))
    confirm_close = body == "close" or rules.candle_close_rule != "any"
    for bar_end, left, right, op, cl in candles:
        if right <= start or (confirm_close and bar_end > end):
            continue
        if not candle_side(rules.candle_open_rule, op, level, side):
            continue
        i = np.searchsorted(indices, max(left, start))
        candidates = indices[i:np.searchsorted(indices, right)]
        if body == "close" and not min(op, cl) <= level <= max(op, cl):
            continue
        if body == "intrabar":
            candidates = candidates[(op-level)*(prices[candidates]-level) <= 0]
        if not len(candidates) or (confirm_close and not candle_side(rules.candle_close_rule, cl, level, side)):
            continue
        contact = int(candidates[0])
        return SetupEvent(contact, None if confirm_close else contact,
                          bar_end if confirm_close else int(ts[contact]))
    return None


def pullback_end(event, prices, ts, candles, row, level, side, rules):
    """Earliest index at which a later retest may qualify."""
    pattern = rules.setup_pattern
    start = event.seen + 1 if event.seen is not None else int(np.searchsorted(ts, event.ready_ms))
    if start >= len(ts):
        return len(ts)
    mid = (row["poc"] + level) / 2
    if pattern == "second_touch" and rules.pullback_rule == "half_touch":
        hits = np.flatnonzero(side*(prices[start:]-mid) >= 0)
        return start+int(hits[0])+1 if len(hits) else len(ts)
    reference = prices[start-1]
    for bar_end, left, right, _, close in candles:
        if right <= start or bar_end >= row["end_ms"]:
            continue
        if pattern.startswith("second_push") and left < start:
            continue
        if (pattern.startswith("second_push") or rules.pullback_rule == "inside_closer") and not (
            row["val"] < close < row["vah"] and abs(close-row["poc"]) < abs(reference-row["poc"])
        ):
            continue
        if rules.pullback_rule == "half_close" and side*(close-mid) < 0:
            continue
        if rules.pullback_rule == "half_touch" and not np.any(side*(prices[max(left, start):right]-mid) >= 0):
            continue
        return right
    return len(ts)


def flow_fill(ts, prices, qty, maker, opening, event, side, signal, cache):
    if signal not in cache:
        delta = np.where(maker, -qty, qty)
        if signal == "cvd":
            cumulative = np.cumsum(delta)
            cache[signal] = {s: np.flatnonzero(s*cumulative > 0) for s in (-1, 1)}
        else:
            width = 15*60_000
            ends = np.arange(opening, ts[-1]+1, width, dtype=np.int64)
            positions = np.searchsorted(ts, ends)
            sums = np.r_[0., np.cumsum(delta)]
            bins = np.diff(sums[positions])
            valid = np.diff(positions) > 0
            closes = prices[np.maximum(positions[1:]-1, 0)]
            cache[signal] = {}
            for s in (-1, 1):
                pressure = -s*bins
                ready = valid[:-2] & valid[1:-1] & valid[2:] & (pressure[:-2] > pressure[1:-1]) & (
                    pressure[1:-1] > pressure[2:]) & (-s*(closes[2:]-closes[:-2]) > 0)
                cache[signal][s] = (ends[3:][ready], positions[3:][ready])
    if signal == "cvd":
        indices = cache[signal][side]
        start = event.seen+1 if event.seen is not None else int(np.searchsorted(ts, event.ready_ms))
        i = np.searchsorted(indices, start)
        return int(indices[i])+1 if i < len(indices) else len(ts)
    clocks, indices = cache[signal][side]
    i = np.searchsorted(clocks, event.ready_ms, side="right")
    return int(indices[i]) if i < len(indices) else len(ts)


def score_setup(row, arrays, start, stop, touches, rules, reward, fee_bps, candle_cache, signal_cache, *, start_index=0):
    full_ts, full_price, qty, ids = arrays[:4]
    ts, prices = full_ts[start:stop], full_price[start:stop]
    touches = {edge: indices[indices >= start_index] for edge, indices in touches.items()}
    if start_index:
        from_inside = np.r_[False, (prices[:-1] > row["val"]) & (prices[:-1] < row["vah"])]
        touches = {edge: indices[from_inside[indices]] for edge, indices in touches.items()}
    poc = row["poc"]
    levels = {"val": row["val"], "vah": row["vah"]}
    opening_price = prices[0]
    inside = levels["val"] < opening_price < levels["vah"]
    # The old IDs keep their strict opening classification for saved grids.
    outside = not inside if rules.open_location in {"outside_inclusive", "both"} else row["location"]
    row["location"] = outside
    allowed = {"any": True, "both": True, "inside": inside, "outside": outside,
               "outside_inclusive": outside, "inside_or_outside": inside or outside}
    if not allowed[rules.open_location]:
        return dict(row, status="open_location_rejected")
    width = CANDLE_MINUTES[rules.candle_timeframe]*60_000
    if outside and rules.outside_route == "direct" and start_index == 0:
        edge = "val" if opening_price <= levels["val"] else "vah"
        event = SetupEvent(0, 0, int(ts[0]))
    else:
        favored = "val" if opening_price < poc else "vah"
        if rules.boundary_selection == "first":
            contacts = [(int(indices[0]), edge) for edge, indices in touches.items() if len(indices)]
            if not contacts:
                return dict(row, status="no_selected_edge_touch")
            _, edge = min(contacts, key=lambda hit: (hit[0], abs(prices[max(0, hit[0]-1)]-levels[hit[1]])))
        elif opening_price == poc:
            return dict(row, status="open_at_poc")
        else:
            edge = favored if rules.boundary_selection == "favored" else ("vah" if favored == "val" else "val")
        if width not in candle_cache:
            candle_cache[width] = session_candles(full_ts, full_price, start, stop,
                                                  row["opening_ms"], row["end_ms"], width)
        candles = candle_cache[width]
        side = 1 if edge == "val" else -1
        event = contact_event(touches[edge], prices, ts, candles, levels[edge], side,
                              0, row["end_ms"], rules, body="close" if "push" in rules.setup_pattern else "none")
        if event is None:
            return dict(row, status="no_selected_edge_touch")
        if rules.setup_pattern.startswith("second"):
            after = pullback_end(event, prices, ts, candles, row, levels[edge], side, rules)
            body = {"second_push": "close", "second_push_intrabar": "intrabar"}.get(rules.setup_pattern, "none")
            event = contact_event(touches[edge], prices, ts, candles, levels[edge], side,
                                  after, row["end_ms"], rules, body=body)
            if event is None:
                return dict(row, status="no_completed_retest")
    side = 1 if edge == "val" else -1
    row.update(side=side, setup_touch_ms=int(ts[event.contact]), setup_ready_ms=event.ready_ms,
               setup_touch_agg_trade_id=int(ids[start+event.contact]))
    if rules.entry_timing == "flow":
        fill = flow_fill(ts, prices, qty[start:stop], arrays[4][start:stop],
                         row["opening_ms"], event, side, rules.order_flow_signal, signal_cache)
    elif rules.entry_timing == "next_candle" and event.seen is not None:
        fill = int(np.searchsorted(ts, (event.ready_ms//width+1)*width))
    elif event.seen is None:
        fill = int(np.searchsorted(ts, event.ready_ms))
    else:
        fill = event.seen + (rules.entry_timing == "next_print")
    if fill >= len(ts):
        return dict(row, status="no_entry_before_session_end")
    if rules.poc_before_entry == "cancel" and np.any(side*(prices[event.contact:fill+1]-poc) >= 0):
        return dict(row, status="poc_reached_before_entry")
    return score_touch(row, prices, ts, ids[start:stop], fill, edge, levels[edge], poc, reward, fee_bps)


def score_touch(row, p, t, trade_ids, a, edge, boundary, poc, reward, fee_bps):
    side = row["side"]
    entry, target = float(p[a]), float(side*(poc-p[a]))
    risk = target / reward
    stop = 2*entry-poc if reward == 1 else entry-side*risk
    row.update(touch_edge=edge, touch_boundary=boundary, entry=entry, entry_ms=int(t[a]),
               entry_agg_trade_id=int(trade_ids[a]))
    if target <= 0 or stop <= 0:
        return dict(row, status="invalid_first_touch_geometry")
    delta = side*(p[a+1:]-entry)
    barriers = np.flatnonzero((delta >= target) | (delta <= -risk))
    b = a+1+int(barriers[0]) if len(barriers) else len(p)-1
    status = ("tp_first" if side*(p[b]-entry) >= target else "sl_first") if len(barriers) else "time_exit"
    exit_price = float(p[b])
    gross = float(side*(exit_price-entry)/risk)
    cost = fee_bps*.0001*(entry+exit_price)/risk
    distance = 100*target/entry
    return dict(row, status=status, risk_price=risk, sl=stop, tp=poc,
                exit_ms=int(t[b]), exit_agg_trade_id=int(trade_ids[b]), exit_price=exit_price,
                gross_r=gross, net_r=gross-cost, fee_r=cost, distance_pct=distance,
                distance=bool(distance >= RULES["distance_min_pct"]),
                hold_minutes=float((t[b]-t[a])/60_000))


def read_checkpoint(path, resume):
    if not path.exists():
        return []
    if not resume:
        raise FileExistsError(path)
    raw = path.read_bytes()
    complete = raw.rfind(b"\n")+1
    if complete != len(raw):
        print(f"Discarding incomplete final checkpoint line: {path.name}", flush=True)
        with path.open("r+b") as f:
            f.truncate(complete)
    rows = [json.loads(line) for line in raw[:complete].splitlines()]
    days = [r["utc_start_ms"] for r in rows]
    if len(days) > 1 and not np.all(np.diff(days) == DAY):
        raise ValueError("Checkpoint days are duplicated, missing or unordered")
    return rows


def raw_pass(archive, path, builder, resume, *, variants=None, first_date=None, last_date=None, fee_bps=4., hourly_features=False):
    if variants is not None and resume:
        raise ValueError("Sweep uses a fresh session scan")
    by_window = {}
    for window, *variant in variants or ():
        by_window.setdefault(window, []).append(tuple(variant))
    rows = read_checkpoint(path, resume)
    first = archive.first_ms//DAY*DAY
    last = archive.last_ms//DAY*DAY+DAY  # flush final partial NY session visibly
    if last_date is not None:
        last = min(last, bounds(last_date)[-1] // DAY * DAY)
    begin = rows[-1]["utc_start_ms"]+DAY if rows else first
    if rows and rows[0]["utc_start_ms"] != first:
        raise ValueError("Checkpoint does not start at the archive's first UTC day")
    buffer = deque(maxlen=3)
    previous_id = None
    hours = []
    if rows:
        previous_id = next((r["daily"]["last_id"] for r in reversed(rows) if "last_id" in r["daily"]), None)
    for d in range(max(first, begin-2*DAY), begin, DAY):
        a, _ = unique_trades(archive.window(d, d+DAY))
        buffer.append(a)
        if len(a[3]):
            previous_id = int(a[3][-1])
    first_session = datetime.fromtimestamp(archive.first_ms/1000, NY).date()
    last_session = datetime.fromtimestamp(archive.last_ms/1000, NY).date()
    if first_date is not None:
        first_session = max(first_session, first_date)
    if last_date is not None:
        last_session = min(last_session, last_date)
    with path.open("a", encoding="utf-8") as log:
        for d in range(begin, last+1, DAY):
            raw = archive.window(d, d+DAY)
            a, dropped = unique_trades(raw)
            if hourly_features and len(a[0]):
                frame = pd.DataFrame(dict(timestamp_ms=a[0]//HOUR*HOUR, price=a[1], volume=a[2]))
                measured = frame.groupby("timestamp_ms", sort=False).agg(open=("price", "first"), high=("price", "max"),
                    low=("price", "min"), close=("price", "last"), volume=("volume", "sum")).reset_index()
                bad = np.flatnonzero(np.diff(a[3]) != 1)
                bad_hours = set(a[0][bad]//HOUR*HOUR) | set(a[0][bad+1]//HOUR*HOUR)
                if previous_id is not None and a[3][0] != previous_id+1:
                    bad_hours.add(int(a[0][0]//HOUR*HOUR))
                invalid = measured.timestamp_ms.isin(bad_hours) | (measured.timestamp_ms < archive.first_ms) | (
                    measured.timestamp_ms+HOUR > archive.last_ms+1)
                measured.loc[invalid, ["open", "high", "low", "close", "volume"]] = np.nan
                hours.append(measured)
            bar = daily_bar(a[:4], d, archive.first_ms, archive.last_ms, previous_id)
            bar.update(raw_observations=len(raw[0]), exact_duplicates_removed=dropped)
            if dropped:
                print(f"{path.stem}: {pd.Timestamp(d, unit='ms').date()} | "
                      f"removed {dropped:,} identical repeated trades; raw archive unchanged", flush=True)
            buffer.append(a)
            if len(a[3]):
                previous_id = int(a[3][-1])
            session_day = pd.Timestamp(d, unit="ms", tz="UTC").date()-timedelta(days=1)
            session = None
            if first_session <= session_day <= last_session:
                combined = [np.concatenate([b[c] for b in buffer]) for c in range(len(a))]
                if (np.diff(combined[0]) < 0).any() or (np.diff(combined[3]) <= 0).any():
                    raise ValueError("Raw ordering/duplicate failure across UTC days")
                if variants is None:
                    session = analyse(session_day, combined, builder, fee_bps=fee_bps)
                else:
                    session = [
                        dict(row, profile_window=window)
                        for window, cases in by_window.items()
                        for row in analyse(session_day, combined, builder, variants=cases,
                                           fee_bps=fee_bps, profile_window=window)
                    ]
            record = dict(utc_start_ms=d, daily=bar, session=session)
            log.write(json.dumps(record, allow_nan=False)+"\n")
            log.flush()
            rows.append(record)
            if len(rows) % 30 == 0 or d == last:
                print(f"{path.stem}: {pd.Timestamp(d, unit='ms').date()} | "
                      f"days {len(rows)} | row groups read {archive.groups_read}", flush=True)
    if not archive.unchanged():
        raise ValueError("Source archives changed during the backtest")
    selected = [r["session"] for r in rows if r["session"] is not None]
    if variants is None:
        sessions = pd.DataFrame(selected)
    else:
        keys = [(window, *variant) for window, cases in by_window.items() for variant in cases]
        sessions = {key: pd.DataFrame([row[i] for row in selected]) for i, key in enumerate(keys)}
    daily = pd.DataFrame([r["daily"] for r in rows])
    if hourly_features:
        daily.attrs["entry_hours"] = pd.concat(hours, ignore_index=True)
    return sessions, daily


def atr_states(bars, true_range):
    b = bars.sort_values("start_ms").reset_index(drop=True).copy()
    for c in ("open", "high", "low", "close"):
        if c not in b:
            b[c] = np.nan
    ohlc = b[["high", "low", "close"]].where(b.valid)
    tr = true_range(ohlc.high, ohlc.low, ohlc.close).where(b.valid & b.valid.shift(1, fill_value=False))
    b["true_range"] = tr
    b["atr30_pct"] = 100*tr.rolling(30, min_periods=30).mean()/ohlc.close
    return b


def block_start(value):
    v = pd.Timestamp(value)
    return pd.Timestamp(v.year, 1+2*((v.month-1)//2), 1)


def add_regimes(trades, states, first_ms):
    d = trades.copy().reset_index(drop=True)
    cuts = []
    first_day = pd.Timestamp(first_ms, unit="ms", tz="UTC").tz_convert(NY).tz_localize(None)
    earliest = block_start(first_day)
    latest = block_start(pd.Timestamp(states.available_ms.max(), unit="ms", tz="UTC").tz_convert(NY).tz_localize(None))
    for start in pd.date_range(earliest, latest, freq="2MS"):
        train_start = start-pd.DateOffset(months=8)
        known = states.loc[states.available_ms.ge(ny_midnight(train_start)) &
                           states.available_ms.lt(ny_midnight(start)), "atr30_pct"].dropna()
        full_history = first_ms <= ny_midnight(train_start)
        supported = full_history and len(known) >= RULES["calibration_min_valid_days"]
        cuts.append(dict(block_start=str(start.date()), block_end_exclusive=str((start+pd.DateOffset(months=2)).date()),
                         train_start=str(train_start.date()), train_end_exclusive=str(start.date()),
                         train_days=len(known), full_eight_month_history=bool(full_history),
                         supported=bool(supported), high_cut=float(known.quantile(2/3)) if supported else np.nan))
    cut_table = pd.DataFrame(cuts)
    if d.empty:
        for col in ("atr30_pct", "atr_high_cut", "macro_available_ms"):
            d[col] = pd.Series(dtype=float)
        for col in ("atr_ready", "atr_high"):
            d[col] = pd.Series(dtype=bool)
        d["atr_block_start"] = pd.Series(dtype=str)
        return d, cut_table
    pos = np.searchsorted(states.available_ms.to_numpy(), d.entry_ms.to_numpy(), side="right")-1
    if (pos < 0).any():
        raise ValueError("No completed UTC daily state before an entry")
    latest_states = states.iloc[pos]
    d["macro_available_ms"] = latest_states.available_ms.to_numpy()
    if not (d.macro_available_ms <= d.entry_ms).all():
        raise ValueError("Future ATR state joined to entry")
    if not (d.entry_ms-d.macro_available_ms < DAY).all():
        raise ValueError("Stale macro state joined to entry")
    d["atr30_pct"] = latest_states.atr30_pct.to_numpy()
    # The calibration block follows the actual entry timestamp, including entries
    # after midnight in a session opened on the preceding date.
    d["atr_block_start"] = [str(block_start(pd.Timestamp(v, unit="ms", tz="UTC").tz_convert(NY).tz_localize(None)).date()) for v in d.entry_ms]
    d["atr_high_cut"] = d.atr_block_start.map(cut_table.set_index("block_start").high_cut)
    d["atr_ready"] = d.atr30_pct.notna() & d.atr_high_cut.notna()
    d["atr_high"] = d.atr_ready & d.atr30_pct.gt(d.atr_high_cut)
    return d, cut_table


def scenarios():
    result = [("baseline_union", "union", "none", 1.),
              ("baseline_intersection", "intersection", "none", 1.)]
    result += [(f"case{n}_x{m:g}", parent, condition, m)
               for n, (parent, condition) in CASES.items() for m in (1.5, 2.)]
    return result


def entry_filter_preset(case):
    if "filter_location_enabled" not in case:
        return case["entry_filter_preset"]
    location = case["filter_location_enabled"]
    threshold = case.get("min_target_distance_pct")
    operator = case.get("filter_operator", "and")
    if type(location) is not bool or operator not in {"and", "or"}:
        raise ValueError("Syarat lokasi atau operator filter tidak valid.")
    if threshold is not None and (isinstance(threshold, bool) or not isinstance(threshold, (int, float))
                                  or not np.isfinite(threshold) or threshold <= 0):
        raise ValueError("Jarak minimum harus positif atau Off.")
    if threshold is not None and location:
        return "intersection" if operator == "and" else "union"
    if threshold is not None:
        return "distance"
    return "location" if location else "off"


def select_trades(trades, parent):
    mask = {
        "off": pd.Series(True, index=trades.index),
        "distance": trades.distance, "location": trades.location,
        "union": trades.distance | trades.location,
        "intersection": trades.distance & trades.location,
    }[parent]
    return trades.loc[mask].sort_values("entry_ms").reset_index(drop=True).copy()


def session_trades(sessions, archive, case, fee_bps, features=None):
    """Replay one candidate at a time, rearming only on a later inside-VA print."""
    validate_entry_filters(case)
    rules = setup_rules(case)
    limit = {"1x": 1, "2x": 2, "4x": 4}[case.get("session_entry_profile", "1x")]
    retry = case.get("retry_failed_candidate", False)
    records, events = [], []
    for session in sessions.to_dict("records"):
        if not session["valid_session"]:
            continue
        arrays = archive.window(int(session["opening_ms"]), int(session["end_ms"]))
        timestamps, prices = arrays[:2]
        previous = np.r_[prices[0], prices[:-1]]
        touches = {edge: np.flatnonzero((prices == session[edge]) |
                   ((previous-session[edge])*(prices-session[edge]) < 0)) for edge in ("val", "vah")}
        inside = np.flatnonzero((prices > session["val"]) & (prices < session["vah"]))
        start_index = filled = losses = 0
        while start_index < len(prices) and filled < limit:
            row = score_setup(session.copy(), arrays, 0, len(prices), touches, rules,
                              case["reward_risk"], fee_bps, {}, {}, start_index=start_index)
            if row["status"] not in ACTIVE:
                events.append(dict(session_date=session["session_date"], reason=row["status"]))
                break
            candidate = pd.DataFrame([row])
            candidate["distance"] = candidate.distance_pct.ge(case.get("min_target_distance_pct") or 0)
            accepted = select_trades(candidate, entry_filter_preset(case))
            diagnostics = {}
            if not accepted.empty:
                accepted, diagnostics = apply_entry_filters(accepted, case, fee_bps, features)
            passed = not accepted.empty
            events.append(dict(session_date=session["session_date"], entry_ms=int(row["entry_ms"]),
                               accepted=passed, diagnostics=diagnostics))
            if passed:
                filled += 1
                losses = losses + 1 if row["net_r"] < 0 else 0
                accepted["session_entry_number"] = filled
                accepted["session_net_loss_streak"] = losses
                records.append(accepted)
                if limit == 4 and losses >= 2:
                    break
                consumed = int(np.searchsorted(arrays[3], int(row["exit_agg_trade_id"])))
                eligible_ms = int(row["exit_ms"]) + 1
            else:
                if not retry:
                    break
                consumed = int(np.searchsorted(arrays[3], int(row["entry_agg_trade_id"])))
                eligible_ms = int(row["entry_ms"]) + HOUR
            rearm = int(np.searchsorted(inside, consumed + 1))
            if rearm == len(inside):
                break
            start_index = max(int(inside[rearm])+1, int(np.searchsorted(timestamps, eligible_ms)))
    # Preserve the normal empty-ledger schema and optional filter feature columns.
    empty = sessions.loc[sessions.status.isin(ACTIVE)].head(0).copy()
    for name in ("entry_ms", "exit_ms", "entry_agg_trade_id", "exit_agg_trade_id", "entry",
                 "exit_price", "side", "sl", "tp", "risk_price", "net_r", "gross_r", "fee_r",
                 "location", "distance_pct"):
        if name not in empty:
            empty[name] = pd.Series(dtype=float)
    empty["distance"] = pd.Series(dtype=bool)
    return (pd.concat(records, ignore_index=True) if records else empty), dict(
        session_entry_profile=case.get("session_entry_profile", "1x"),
        retry_failed_candidate=retry, cooldown_minutes=60, candidates=events)


def simulate(trades, parent, condition, multiplier, *, base_risk=.005, max_notional=5.):
    d = select_trades(trades, parent)
    flag = (d.location if condition == "location" else d.atr_high if condition == "atr_high" else
            d.location & d.atr_high if condition == "location_and_atr" else pd.Series(False, index=d.index))
    distance = d.risk_price/d.entry
    normal = np.minimum(base_risk, max_notional*distance)
    target = base_risk*np.where(flag, multiplier, 1.)
    actual = np.minimum(target, max_notional*distance)
    returns = actual*d.net_r
    if (returns <= -1).any():
        raise ValueError("Account exhausted in print-proxy simulation; no liquidation model")
    curve = np.r_[1., np.cumprod(1+returns)]
    if not np.isfinite(curve).all() or (curve <= 0).any():
        raise ValueError("Non-finite or exhausted account")
    d["boost_condition"] = flag
    d["normal_risk_fraction"], d["target_risk_fraction"], d["actual_risk_fraction"] = normal, target, actual
    d["actual_size_multiple"] = actual/normal
    d["notional_equity"] = actual/distance
    d["cap_binding"] = actual < target-1e-15
    d["net_trade_return_fraction"] = returns
    d["capital_weighted_net_r"] = d.net_r*actual/base_risk
    d["equity_before"], d["equity_after"] = curve[:-1], curve[1:]
    d["net_cash_pnl"] = curve[:-1]*returns
    d["fee_cash"] = curve[:-1]*actual*d.fee_r
    d["closed_drawdown_fraction"] = 1-curve[1:]/np.maximum.accumulate(curve)[1:]
    if len(d) > 1 and (d.entry_ms.iloc[1:].to_numpy() <= d.exit_ms.iloc[:-1].to_numpy()).any():
        raise ValueError("Overlapping trades in one account")
    return d


def metrics(d):
    n = len(d)
    curve = np.r_[1., np.cumprod(1+d.net_trade_return_fraction.to_numpy())]
    dd = float(100*(1-curve/np.maximum.accumulate(curve)).max())
    wins, losses = d.net_r[d.net_r > 0].sum(), -d.net_r[d.net_r < 0].sum()
    raw = d.net_r.to_numpy()
    pos_mean = lambda s: float(s.mean()) if n else None
    return dict(trades=n, boost_condition_trades=int(d.boost_condition.sum()),
                actual_increased_trades=int((d.actual_risk_fraction > d.normal_risk_fraction+1e-15).sum()),
                capped_trades=int(d.cap_binding.sum()), atr_ready_trades=int(d.atr_ready.sum()),
                atr_unavailable_trades=int((~d.atr_ready).sum()),
                gross_wr_pct=100*pos_mean(d.gross_r > 0) if n else None,
                net_wr_pct=100*pos_mean(d.net_r > 0) if n else None,
                mean_gross_r=pos_mean(d.gross_r), mean_net_r=pos_mean(d.net_r),
                median_net_r=float(np.median(raw)) if n else None, total_net_r=float(raw.sum()),
                weighted_total_net_r=float(d.capital_weighted_net_r.sum()),
                risk_weighted_mean_net_r=float((d.actual_risk_fraction*d.net_r).sum()/d.actual_risk_fraction.sum()) if n else None,
                net_account_return_pct=float(100*(curve[-1]-1)), max_closed_dd_pct=dd,
                return_over_closed_dd=float(100*(curve[-1]-1)/dd) if dd else None,
                profit_factor_net_r=float(wins/losses) if losses else None,
                mean_net_position_pct=100*pos_mean(d.net_r*d.risk_price/d.entry) if n else None,
                mean_target_pct=pos_mean(d.distance_pct), mean_fee_r=pos_mean(d.fee_r),
                tp=int(d.status.eq("tp_first").sum()), sl=int(d.status.eq("sl_first").sum()),
                time_exits=int(d.status.eq("time_exit").sum()))


def validate_ledger(d):
    equity = 1.
    for r in d.itertuples():
        units = equity*r.actual_risk_fraction/r.risk_price
        fees = units*(r.entry+r.exit_price)*.0004
        pnl = units*r.side*(r.exit_price-r.entry)-fees
        np.testing.assert_allclose([r.net_r, r.net_cash_pnl, r.equity_before, r.equity_after, r.fee_cash],
                                   [r.gross_r-r.fee_r, pnl, equity, equity+pnl, fees], atol=1e-10, rtol=1e-10)
        if r.notional_equity > 5+1e-10 or not r.opening_ms <= r.entry_ms <= r.exit_ms < r.end_ms:
            raise ValueError("Notional cap or execution time violated")
        equity += pnl


def period_labels(dates, kind):
    dates = pd.to_datetime(dates)
    if kind == "year":
        return dates.dt.year.astype(str)
    if kind == "semester":
        return dates.dt.year.astype(str)+"-H"+((dates.dt.month-1)//6+1).astype(str)
    return dates.map(lambda d: str(block_start(d).date()))


def reports(all_sessions, all_trades, out):
    summaries, common_rows, period_rows, ledgers, stability = [], [], [], [], []
    valid_sets = [set(g.loc[g.valid_session, "session_date"]) for _, g in all_sessions.groupby("symbol")]
    common = set.intersection(*valid_sets)
    for symbol in sorted(all_sessions.symbol.unique()):
        raw = all_trades.loc[all_trades.symbol.eq(symbol)]
        dates = all_sessions.loc[all_sessions.symbol.eq(symbol), "session_date"]
        coverage = dict(first_session=dates.min(), last_session=dates.max(),
                        valid_sessions=int(all_sessions.loc[all_sessions.symbol.eq(symbol), "valid_session"].sum()))
        for scenario, parent, condition, mult in scenarios():
            ledger = simulate(raw, parent, condition, mult)
            validate_ledger(ledger)
            meta = dict(symbol=symbol, scenario=scenario, parent=parent, condition=condition, multiplier=mult)
            summaries.append(dict(meta, **coverage, **metrics(ledger)))
            ledgers.append(ledger.assign(**meta))
            shared = ledger.loc[ledger.session_date.isin(common)]
            common_rows.append(dict(meta, common_valid_sessions=len(common), **metrics(shared)))
            by_two_month = []
            for kind in ("year", "semester", "two_month"):
                labels = period_labels(dates, kind)
                trade_labels = period_labels(ledger.session_date, kind)
                for label in sorted(labels.unique()):
                    p = ledger.loc[trade_labels.eq(label)]
                    count = int((labels == label).sum())
                    period_dates = dates.loc[labels.eq(label)]
                    valid_count = int(all_sessions.loc[all_sessions.symbol.eq(symbol) &
                        all_sessions.session_date.isin(set(period_dates)), "valid_session"].sum())
                    r = dict(meta, kind=kind, period=label, sessions=count, valid_sessions=valid_count,
                             first_session=period_dates.min(), last_session=period_dates.max(), **metrics(p))
                    period_rows.append(r)
                    if kind == "two_month":
                        by_two_month.append(r)
            nonempty = [r for r in by_two_month if r["trades"]]
            stability.append(dict(meta, two_month_periods=len(by_two_month), nonempty_periods=len(nonempty),
                                  positive_account_periods=sum(r["net_account_return_pct"] > 0 for r in nonempty),
                                  negative_account_periods=sum(r["net_account_return_pct"] < 0 for r in nonempty),
                                  positive_unweighted_r_periods=sum(r["total_net_r"] > 0 for r in nonempty),
                                  periods_under_10_trades=sum(r["trades"] < 10 for r in nonempty),
                                  worst_two_month_return_pct=min((r["net_account_return_pct"] for r in nonempty), default=None),
                                  best_two_month_return_pct=max((r["net_account_return_pct"] for r in nonempty), default=None),
                                  worst_two_month_mean_net_r=min((r["mean_net_r"] for r in nonempty), default=None),
                                  best_two_month_mean_net_r=max((r["mean_net_r"] for r in nonempty), default=None)))
    summary, periods = pd.DataFrame(summaries), pd.DataFrame(period_rows)
    ledger = pd.concat(ledgers, ignore_index=True)
    for symbol in all_sessions.symbol.unique():
        for mult in (1.5, 2.):
            a = ledger.loc[ledger.symbol.eq(symbol) & ledger.scenario.eq(f"case3_x{mult:g}")]
            b = ledger.loc[ledger.symbol.eq(symbol) & ledger.scenario.eq(f"case6_x{mult:g}")]
            np.testing.assert_array_equal(a.entry_agg_trade_id, b.entry_agg_trade_id)
            np.testing.assert_allclose(a.actual_risk_fraction, b.actual_risk_fraction)
    summary.to_csv(out/"summary.csv", index=False)
    pd.DataFrame(common_rows).to_csv(out/"common_dates_summary.csv", index=False)
    periods.to_csv(out/"period_metrics.csv", index=False)
    pd.DataFrame(stability).to_csv(out/"stability.csv", index=False)
    ledger.to_parquet(out/"sizing_ledger.parquet", index=False)
    all_trades.to_parquet(out/"trades.parquet", index=False)
    all_sessions.to_csv(out/"sessions.csv", index=False)
    all_sessions.groupby(["symbol", "status"]).size().rename("sessions").reset_index().to_csv(out/"quality.csv", index=False)
    lines = ["# Full-history frozen LTC sizing — v31", "", "Status: completed and accounting checks passed.", "",
             "Full available raw history, including partial/invalid sessions in quality.csv. "
             "This is historical robustness evidence, not a new temporal holdout. "
             "Old v30 returns are not expected to match: location is now fixed outside VA, dates expand, and initial ATR warm-up uses normal risk.", "",
             "Normal equity risk 0.5%; boosts 0.75% / 1%; RR 1:1; fees 4 bps per side; notional cap 5x. "
             "Cases 3 and 6 are identical; case 2 boosts every intersection trade. "
             "Trade count, gross/net WR and unweighted R are unchanged by sizing within the same parent model.", "",
             "ATR is SMA30 true range / last completed UTC daily close. High means > train q(2/3). "
             "Every odd calendar month at NY midnight, recompute thresholds using the previous eight calendar months. "
             "A full source-history window and >=60 valid ATR states are required. "
             "Before availability, entries remain at normal sizing. Thresholds are pair-specific and use no P&L.", "",
             "Verified repeated aggregate IDs with identical timestamp, price and qty are counted once before profiles/ATR. "
             "Raw archives are unchanged; conflicting repeats or remaining ordering problems still stop the run. "
             "Per-pair raw_quality.csv records source rows, used rows and copies removed. Missing days remain excluded, never filled.", "",
             "| Pair | Scenario | Trades | Boost | Gross WR | Mean net R | Weighted net R | Return | Closed DD |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in summary.to_dict("records"):
        f = lambda k, suffix="": "—" if pd.isna(r[k]) else f"{r[k]:.3f}{suffix}"
        lines.append(f"| {r['symbol']} | {r['scenario']} | {r['trades']} | {r['boost_condition_trades']} | "
                     +" | ".join(f(k, "%" if "pct" in k else "") for k in
                                 ("gross_wr_pct", "mean_net_r", "weighted_total_net_r", "net_account_return_pct", "max_closed_dd_pct"))+" |")
    lines += ["", "## Stability by time", "",
              "period_metrics.csv includes every calendar year, semester and two-month block, including zero-entry periods. "
              "Periods are attributed to NY session-open date; all entries are closed before the next NY open. "
              "Returns/DD within each period reset equity to 1, while sizing_ledger.parquet carries the full continuous account. "
              "Weighted R uses normal 0.5%-risk units at each trade's equity; total_net_r is unweighted trade R. "
              "Partial first/last periods remain included; read first_session/last_session in summary.csv. "
              "Common-date summary uses the intersection of valid NY session dates across the two pairs, with original causal ATR labels.", "",
              "| Pair | Scenario | Period | Trades | Mean net R | Return | Closed DD |", "|---|---|---|---:|---:|---:|---:|"]
    for r in periods.loc[periods.kind.eq("year")].to_dict("records"):
        mean = "—" if pd.isna(r["mean_net_r"]) else f"{r['mean_net_r']:+.3f}"
        lines.append(f"| {r['symbol']} | {r['scenario']} | {r['period']} | {r['trades']} | {mean} | "
                     f"{r['net_account_return_pct']:+.2f}% | {r['max_closed_dd_pct']:.2f}% |")
    lines += ["", "## Limits", "",
              "Execution uses observed touch/trigger prints, not guaranteed boundary fills. "
              "Spread, latency, market impact, funding, liquidation and intratrade DD are unmodeled. "
              "Venue/product provenance is not established by file names. Fees are the requested common assumption. "
              "Results for LTCUSDC and LTCUSDT share the same underlying and are not independent confirmations. "
              "A larger return under sizing can reflect larger risk; compare DD and risk_weighted_mean_net_r. "
              "No automatic stable/unstable label is assigned from a small trade count."]
    (out/"REPORT.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    return summary, len(ledger)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[3], help="Repository root")
    p.add_argument("--output", type=Path, required=True, help="New run folder, relative to --root or absolute")
    p.add_argument("--resume", action="store_true", help="Reuse completed UTC days with unchanged sources/rules/environment; known original-v31 checkpoints can upgrade")
    for pair in ("ltcusdc", "ltcusdt"):
        p.add_argument(f"--{pair}-input", type=Path, help="Explicit selected archive; no filesystem links")
    args = p.parse_args(argv)
    root = args.root.resolve()
    out = (root/args.output).resolve()
    if any(out.is_relative_to((root/"storage"/s).resolve()) for s in ("ltcusdc", "ltcusdt")):
        raise ValueError("Output must not be inside either input folder")
    sys.path.insert(0, str(root))
    from indicator.volume_profile import build_basic_volume_profile
    from indicator.trend import true_range
    archives = {}
    try:
        for symbol in ("LTCUSDC", "LTCUSDT"):
            selected = getattr(args, symbol.lower()+"_input")
            archives[symbol] = Archive(root/"storage"/symbol.lower(), paths=[selected] if selected else None)
        snapshot = dict(rules=RULES, sources={s: a.sources for s, a in archives.items()},
                        code_sha256=sha(__file__),
                        data_preparation=DATA_PREPARATION,
                        dependencies={str(Path(sys.modules[f.__module__].__file__).resolve()):
                                      sha(sys.modules[f.__module__].__file__) for f in (build_basic_volume_profile, true_range)},
                        raw_fingerprint="path/size/mtime/Parquet row count/timestamp statistics; no full raw content hash",
                        environment=dict(python=sys.version, numpy=np.__version__, pandas=pd.__version__))
        if args.resume:
            if not out.is_dir():
                raise ValueError("Resume requires an existing output folder")
            previous = json.loads((out/"config_snapshot.json").read_text())
            if compatible_resume(previous, snapshot):
                backup = out/"config_snapshot.original_v31.json"
                if backup.exists() and json.loads(backup.read_text()) != previous:
                    raise ValueError("Existing original-v31 snapshot backup differs; refusing overwrite")
                if not backup.exists():
                    write_json_atomic(backup, previous)
                write_json_atomic(out/"config_snapshot.json", snapshot)
                print("Compatible v31 checkpoint upgraded; original snapshot preserved. Completed days will be reused.", flush=True)
        else:
            out.mkdir(parents=True, exist_ok=False)
            (out/"config_snapshot.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
        # An interrupted re-report must never retain a successful completion marker.
        (out/"audit.json").write_text(json.dumps(dict(status="running")), encoding="utf-8")
        sessions, trades, counts = [], [], {}
        for symbol, archive in archives.items():
            print(f"{symbol}: {sum(r['rows'] for r in archive.sources):,} raw rows; full archive", flush=True)
            daily_sessions, bars = raw_pass(archive, out/(symbol+"_checkpoint.jsonl"), build_basic_volume_profile, args.resume)
            # Original v31 stopped before it could checkpoint any duplicate day;
            # legacy rows therefore have raw count == used count and zero copies.
            if "raw_observations" not in bars:
                bars["raw_observations"] = bars.observations
            bars["raw_observations"] = bars.raw_observations.fillna(bars.observations).astype(np.int64)
            if "exact_duplicates_removed" not in bars:
                bars["exact_duplicates_removed"] = 0
            bars["exact_duplicates_removed"] = bars.exact_duplicates_removed.fillna(0).astype(np.int64)
            if not (bars.raw_observations == bars.observations+bars.exact_duplicates_removed).all():
                raise ValueError("Raw/used/duplicate checkpoint counts do not reconcile")
            if int(bars.raw_observations.sum()) != sum(r["rows"] for r in archive.sources):
                raise ValueError("UTC-day scan did not account for every source transaction")
            counts[symbol] = dict(raw_rows=int(bars.raw_observations.sum()),
                                  used_rows=int(bars.observations.sum()),
                                  exact_duplicates_removed=int(bars.exact_duplicates_removed.sum()),
                                  sessions=len(daily_sessions), valid_daily_bars=int(bars.valid.sum()))
            raw_quality = bars[["start_ms", "quality", "valid", "raw_observations", "observations", "exact_duplicates_removed"]].copy()
            raw_quality.insert(0, "utc_date", pd.to_datetime(raw_quality.start_ms, unit="ms").dt.strftime("%Y-%m-%d"))
            raw_quality.to_csv(out/(symbol+"_raw_quality.csv"), index=False)
            states = atr_states(bars, true_range)
            selected = daily_sessions.loc[daily_sessions.status.isin(ACTIVE)].copy()
            required = ("location", "distance", "entry_ms", "exit_ms", "risk_price", "entry", "gross_r", "net_r", "fee_r", "distance_pct",
                        "entry_agg_trade_id", "exit_agg_trade_id", "exit_price", "side", "opening_ms", "end_ms", "status", "session_date")
            for c in required:
                if c not in selected:
                    selected[c] = pd.Series(dtype=bool if c in ("location", "distance") else float)
            selected["location"] = selected.location.astype(bool)
            selected["distance"] = selected.distance.astype(bool)
            selected, cuts = add_regimes(selected, states, archive.first_ms)
            states.to_parquet(out/(symbol+"_daily_atr.parquet"), index=False)
            cuts.to_csv(out/(symbol+"_atr_cutpoints.csv"), index=False)
            daily_sessions["symbol"], selected["symbol"] = symbol, symbol
            sessions.append(daily_sessions)
            trades.append(selected)
        all_sessions, all_trades = pd.concat(sessions, ignore_index=True), pd.concat(trades, ignore_index=True)
        if all_sessions.duplicated(["symbol", "session_date"]).any():
            raise ValueError("Duplicate session")
        if not all(a.unchanged() for a in archives.values()):
            raise ValueError("Source changed before report completion")
        summary, steps = reports(all_sessions, all_trades, out)
        outputs = {f.name: sha(f) for f in out.iterdir() if f.is_file() and f.name != "audit.json"}
        (out/"audit.json").write_text(json.dumps(dict(status="passed", raw_pass_completed=True,
            accounting_steps_checked=steps, sessions=len(all_sessions), parent_trades=len(all_trades),
            sources_unchanged=True, source_counts=counts, outputs=outputs), indent=2), encoding="utf-8")
        print(summary[["symbol", "scenario", "trades", "mean_net_r", "net_account_return_pct", "max_closed_dd_pct"]].to_string(index=False), flush=True)
        print(f"Completed: {out/'REPORT.md'}", flush=True)
    finally:
        for a in archives.values():
            a.close()


if __name__ == "__main__":
    main()
