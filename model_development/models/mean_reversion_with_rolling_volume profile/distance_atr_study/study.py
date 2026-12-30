"""Rolling VP distance study on a completed single-instrument Observe sweep."""
from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pandas as pd
import pyarrow as pa

MODEL = Path(__file__).resolve().parents[1]
ROOT = MODEL.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from indicator.research.atr import average_true_range
from model_development.observation_cache import RawPrints, aggregate_candles, candle_cache, source_identity
from model_development.phase_1.observe_batch import Lane
from model_development.research_storage import digest, physical_path, read_json_file, write_json_atomic

vp = importlib.import_module(f"model_development.models.{MODEL.name}.strategy")
BINS = [0, .5, 1, 2, np.inf]
FEE_BINS = [0, .1, .2, .5, np.inf]
MINUTE = 60_000
TP = "fixed_target_next_print"
SL = "initial_stop_next_print"
TIME = "time_exit_next_print"


def load_job(run, index, plan):
    record = read_json_file(run / "checkpoints" / f"{index:08d}.json")
    job, = record["jobs"]
    ledger = run / "checkpoints" / f"{index:08d}.parquet"
    if (job["status"] != "complete" or record["ledger"] != ledger.name
            or digest(ledger) != record["sha256"]):
        raise ValueError(f"Invalid Observe checkpoint {index}")
    if any(job["configuration"].get(k) != v for k, v in plan["grid"][index].items()):
        raise ValueError(f"Grid mismatch at index {index}")
    source = record["context"]["sources"][job["instrument"]]
    trades = pd.read_parquet(ledger)
    if len(trades) != record["rows"] or not trades.configuration_id.eq(job["configuration_id"]).all():
        raise ValueError(f"Ledger mismatch at index {index}")
    return job, source, trades[trades.record_type == "closed_trade"].copy()


def market_context(minutes, window, atr_by_end):
    """All features use completed hours, aligned to the close available at the fill."""
    start, end = window["start_ms"], window["end_ms"]
    bars = aggregate_candles(minutes, "1h", window["warmup_start_ms"], end)
    bars.index = bars.index + pd.Timedelta(hours=1)
    bars["available_at_ms"] = bars.index.as_unit("ms").asi8
    bars["atr14_1h"] = average_true_range(bars.high, bars.low, bars.close, window=14)
    bars["atr_pct"] = 100 * bars.atr14_1h / bars.close
    bars["return_24h_pct"] = 100 * bars.close.pct_change(24)
    bars["efficiency_24h"] = bars.close.diff(24).abs() / bars.close.diff().abs().rolling(24).sum()
    bars["range_24h_pct"] = 100 * (bars.high.rolling(24).max() - bars.low.rolling(24).min()) / bars.close
    bars["volatility_24h_pct"] = 100 * bars.close.pct_change().rolling(24).std()
    bars = bars[bars.available_at_ms.between(start, end, inclusive="left")].copy()
    if not np.allclose(bars.atr14_1h, bars.available_at_ms.map(atr_by_end), rtol=1e-12):
        raise ValueError("ATR differs from Rolling VP preparation")
    return bars


def path_evidence(reader, minutes, row, cutoff):
    """Use complete minute extrema and raw boundary prints over [entry, deadline)."""
    start = row["entry_timestamp_ms"]
    deadline = row["force_exit_timestamp_ms"]
    end = min(deadline, cutoff)
    sign = 1 if row["direction"] == "long" else -1
    ref = reader.first(start // MINUTE * MINUTE)
    first = reader.tick(ref)
    if (first["timestamp_ms"], first["agg_trade_id"], first["price"]) != (
            start, row["entry_agg_trade_id"], row["entry_price"]):
        raise ValueError("Expected the first print of the confirmation boundary")
    stamps = minutes.timestamp_ms.to_numpy()
    left, right = np.searchsorted(stamps, [start // MINUTE * MINUTE, end // MINUTE * MINUTE])
    full = minutes.iloc[left:right]
    prices = [row["entry_price"]]
    if not full.empty:
        prices.extend([full.high.max(), full.low.min()])
    # A fractional deadline may fall inside a minute. Do not include later prints.
    if end % MINUTE:
        group, offset = reader.first(end // MINUTE * MINUTE)
        while group < len(reader.groups) and reader.groups[group][2] < end:
            ts, values, _ = reader.arrays(group)
            tail = values[offset:np.searchsorted(ts, end)]
            if len(tail):
                prices.extend([tail.min(), tail.max()])
            group, offset = group + 1, 0
    signed = sign * (np.asarray(prices) - row["entry_price"])
    hit = signed.max() >= abs(row["target"] - row["entry_price"])
    elapsed = np.nan
    if hit:
        crossing = reader.crossing(reader.next(ref), reader.first(end),
                                   -sign * np.inf, row["target"], sign)
        if crossing is None:
            raise ValueError("POC hit disagrees with raw prints")
        elapsed = (reader.tick(crossing)["timestamp_ms"] - start) / MINUTE
    return dict(mfe_price=float(signed.max()), mae_price=float(-signed.min()),
                poc_hit_by_deadline=bool(hit) if hit or deadline <= cutoff else None,
                minutes_to_poc=elapsed, path_complete=bool(deadline <= cutoff),
                remaining_minutes=(end - start) / MINUTE)


def candidates(model, schedule, reader, minutes, job, plan, cutoff):
    """Give every prepared signal a fresh independent lane, using the shared fill engine."""
    args = SimpleNamespace(risk=plan["fixed_risk"], entry_fee_bps=plan["entry_fee_bps"],
                           exit_fee_bps=plan["exit_fee_bps"])
    identity = dict(instrument=job["instrument"], configuration_id=job["configuration_id"],
                    model_id=MODEL.name)
    limit = reader.first(cutoff)
    rows = []
    for opening, closing in schedule:
        signal = model.signals[opening]
        key = signal["setup_id"]
        day = signal["daily_start_ms"]
        # Retain the original touch window but isolate quota and loss streak per candidate.
        original = model.daily_windows[day]
        model.daily_windows[day] = original.copy()
        exits = []
        lane = Lane(model, reader, identity, args, [], exits.append)
        lane.decision(opening, closing)
        lane.advance(limit)
        model.daily_windows[day] = original
        model.open_trade_window = None
        if key not in model.entry_geometry:
            rows.append(dict(**signal, status="invalid_entry"))
            continue
        row = dict(signal)
        row.update(model.entry_geometry[key])
        row.update(path_evidence(reader, minutes, row, cutoff))
        if exits:
            row.update(exits[0])
            row["status"] = {TP: "tp_first", SL: "sl_first", TIME: "time_exit"}[row["exit_reason"]]
        else:
            row["status"] = "open"
            model.positions.clear()
        rows.append(row)
    return pd.DataFrame(rows)


def compare(data, trades, index):
    """Match original IDs, prices, fills and accounting, including overlapping setups."""
    fields = ["entry_agg_trade_id", "exit_agg_trade_id", "entry_timestamp_ms", "exit_timestamp_ms",
              "direction", "entry_price", "exit_price", "stop", "target", "exit_reason",
              "gross_R", "net_R", "fees"]
    matched = data.set_index("setup_id").loc[trades.setup_id, fields]
    pd.testing.assert_frame_equal(matched, trades.set_index("setup_id")[fields],
                                  check_dtype=False, rtol=1e-12, atol=1e-12)
    data[f"observe_{index}"] = data.setup_id.isin(trades.setup_id)
    data[f"exit_year_{index}"] = data.setup_id.map(
        trades.set_index("setup_id").exit_timestamp_ms.map(lambda ms: pd.Timestamp(ms, unit="ms", tz="UTC").year))
    return len(trades)


def summarize(data):
    records = []
    for year, frame in [("all", data), *data.groupby("period")]:
        for dimensions in [("percent_band", "atr_band"), ("percent_band",), ("atr_band",),
                           ("fee_band",), ("side",), ("sl_tp_band", "atr_band")]:
            for levels, group in frame.groupby(list(dimensions), observed=True, sort=True):
                closed = group[group.status != "open"]
                paths = group[group.path_complete]
                records.append(dict(
                    period=year, dimensions="+".join(dimensions), **dict(zip(dimensions, levels)),
                    candidates=len(group), closed=len(closed), open=len(group)-len(closed),
                    atr_ready=int(group.atr14_1h.notna().sum()), complete_paths=len(paths),
                    tp_first_rate=closed.status.eq("tp_first").mean(),
                    sl_first_rate=closed.status.eq("sl_first").mean(),
                    time_exit_rate=closed.status.eq("time_exit").mean(),
                    poc_hit_rate=paths.poc_hit_by_deadline.mean(),
                    gross_expectancy_r=closed.gross_R.mean(), net_expectancy_r=closed.net_R.mean(),
                    gross_total_r=closed.gross_R.sum(), net_total_r=closed.net_R.sum(),
                    fees_r=closed.fee_R.sum(), median_fee_r=group.estimated_fee_r.median(),
                    median_mfe_atr=paths.mfe_atr.median(), median_mae_atr=paths.mae_atr.median(),
                    median_remaining_minutes=paths.remaining_minutes.median()))
    return pd.DataFrame(records)


def plot_heatmap(summary, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    selected = summary[(summary.period == "all") & (summary.dimensions == "percent_band+atr_band")]
    labels = [str(value) for value in pd.IntervalIndex.from_breaks(BINS, closed="left")]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.8))
    for axis, metric, title in zip(axes, ("net_expectancy_r", "tp_first_rate", "candidates"),
                                   ("Net expectancy (R)", "TP before SL / time exit", "Candidates")):
        matrix = selected.pivot(index="percent_band", columns="atr_band", values=metric)
        matrix = matrix.reindex(index=labels, columns=labels)
        mesh = axis.imshow(matrix.to_numpy(dtype=float), aspect="auto", cmap="viridis")
        for y, x in np.ndindex(matrix.shape):
            value = matrix.iloc[y, x]
            if pd.notna(value):
                label = f"{value:.0f}" if metric == "candidates" else f"{value:.2f}"
                color = "black" if mesh.norm(value) > .6 else "white"
                axis.text(x, y, label, ha="center", va="center", color=color)
        axis.set(title=title, xlabel="Entry to POC / ATR14 1H", ylabel="Entry to POC (%)")
        axis.set_xticks(range(4), labels, rotation=30)
        axis.set_yticks(range(4), labels)
        fig.colorbar(mesh, ax=axis, shrink=.7)
    fig.suptitle("Rolling VP | Independent Extreme candidates before distance and cost gates")
    fig.tight_layout()
    fig.savefig(output, dpi=150)
    plt.close(fig)


def run(input_path, output, config):
    root = physical_path(MODEL / "runs")
    input_path, output = physical_path(input_path), physical_path(output)
    if input_path.parent != root or output.parent != root:
        raise ValueError("Use direct children of Rolling VP runs/ for input and output")
    plan = read_json_file(input_path / "plan.json")
    if (plan["protocol"] != "global_observe_v3" or plan["run_id"] != input_path.name
            or read_json_file(input_path / "analysis.json")["status"] != "complete"):
        raise ValueError("Expected completed Observe sweep with analysis")
    index = config["baseline_index"]
    indices = [index, *config["compare_indices"]]
    jobs = {i: load_job(input_path, i, plan) for i in indices}
    job, source, _ = jobs[index]
    settings = job["configuration"].copy()
    window = settings.pop("observation_window")
    if (settings["entry_mode"] != "extreme" or settings["target_mode"] != "poc"
            or settings["stop_mode"] != "attempt_extreme" or settings["calculation_timeframe"] != "1h"
            or settings["lookback_bars"] != 24 or settings["daily_entry_profile"] is None
            or settings["max_holding_hours"] is None or settings["ema_slope_filter"]
            or settings["atr_filter"] != "off" or settings["tp_atr_band"] != "off"
            or settings["sl_atr_band"] != "off" or any(settings[key] is not None for key in
                 ("max_fee_r", "max_fee_tp", "min_reward_risk", "min_extreme_stop_to_target"))):
        raise ValueError("Choose an unfiltered 24 x 1H Extreme to POC baseline with a holding deadline")
    if any(j["window"] != window or s["identity"] != source["identity"] for j, s, _ in jobs.values()):
        raise ValueError("Comparisons must share window and source")
    dependencies = {Path(path): sha for path, sha in plan["dependencies"].items()
                    if Path(path).is_relative_to(ROOT) and ".venv" not in Path(path).parts}
    # The study reads a pinned snapshot with the current dataset reader. Record
    # both versions and require exact ledger parity for the compared strategies.
    reader_path = ROOT / "utils" / "dataset_store.py"
    original_reader = dependencies[reader_path]
    dependencies[reader_path] = digest(reader_path)
    dependencies[Path(__file__).resolve()] = digest(__file__)
    if any(digest(path) != sha for path, sha in dependencies.items()):
        raise ValueError("Original Observe implementation changed")
    raw = [physical_path(s["path"]) for s in source["identity"]["sources"]]
    cache = physical_path(source["path"])
    if any(not path.is_relative_to(root) for path in [cache, *raw]):
        raise ValueError("Use the pinned model-local cache and snapshot")
    if source_identity(raw) != source["identity"]["sources"] or source["discontinuities"]:
        raise ValueError("Original raw snapshot changed or has discontinuities")
    if digest(cache / "candles_1m.parquet") != source["sha256"]:
        raise ValueError("Original minute cache changed")
    output.mkdir(exist_ok=False)
    receipt_path = output / "receipt.json"
    receipt = dict(status="running", phase="development_observation", config=config,
                   observe_dataset_reader_sha256=original_reader,
                   input=str(input_path), instrument=job["instrument"], window=window,
                   setup=settings, source=source["identity"], minute_sha256=source["sha256"],
                   risk_quote=plan["fixed_risk"], entry_fee_bps=plan["entry_fee_bps"],
                   exit_fee_bps=plan["exit_fee_bps"], dependencies={str(k): v for k, v in dependencies.items()},
                   checkpoints={str(i): digest(input_path / "checkpoints" / f"{i:08d}.json") for i in indices},
                   horizon="Entry inclusive to holding deadline exclusive, including after SL, censored at cutoff",
                   population="Independent candidates before distance, fee, position, quota and loss streak gates",
                   interpretation="Descriptive inspected history. Observe flags identify actual constrained trades.")
    write_json_atomic(receipt_path, receipt)
    reader = None
    try:
        snapshot_pins = {path: digest(path) for path in raw}
        for path, sha in snapshot_pins.items():
            if read_json_file(path.with_name("snapshot.json"))["sha256"] != sha:
                raise ValueError("Snapshot checksum mismatch")
        receipt["snapshot_sha256"] = {str(k): v for k, v in snapshot_pins.items()}
        minutes, meta = candle_cache(raw, cache.parent)
        if meta["identity"] != source["identity"] or meta["sha256"] != source["sha256"]:
            raise ValueError("Cache provenance mismatch")
        reader = RawPrints(raw)
        model = vp.create_observer(dict(plan["base_configuration"], **plan["grid"][index]))
        if vp.asdict(model.config) != dict(settings, observation_window=None):
            raise ValueError("Effective strategy configuration mismatch")
        actual = model.prepare_observation_window(window["effective_start_utc"],
                    window["effective_end_exclusive_utc"], meta["source_start_ms"], meta["source_end_ms"])
        if actual != window:
            raise ValueError("Effective window mismatch")
        schedule = model.prepare_observation_cached(
            minutes, start_ms=window["start_ms"], as_of_ms=window["end_ms"], prints=reader,
            directory=cache.parent / "prepared", identity=dict(source=meta["identity"], pyarrow=pa.__version__))
        prepared = model.observation_diagnostics["prepared_setup_cache"]
        if prepared["key"] != job["diagnostics"]["prepared_setup_cache"]["key"]:
            raise ValueError("Prepared signal fingerprint mismatch")
        receipt["prepared"] = prepared
        bars = market_context(minutes, window, model.distance_atr)
        bars.to_parquet(output / "market_1h.parquet")
        print(f"Replaying {len(schedule)} candidate signals", flush=True)
        signals = candidates(model, schedule, reader, minutes, job, plan, window["end_ms"])
        data = signals[signals.status != "invalid_entry"].copy()
        if data.empty or not data.setup_id.is_unique:
            raise ValueError("No unique valid candidates")
        data["path_complete"] = data.path_complete.astype(bool)
        data["side"] = data.direction.map({"long": 1, "short": -1})
        data["period"] = pd.to_datetime(data.entry_timestamp_ms, utc=True, unit="ms").dt.year.astype(str)
        data["distance_pct"] = data.tp_distance_pct
        data["risk_price"] = (data.entry_price - data.stop).abs()
        data["sl_tp"] = 1 / data.reward_risk
        data["estimated_fee_r"] = data.estimated_fee_at_tp_r
        data["atr_pct"] = 100 * data.atr / data.entry_price
        for name in ("mfe", "mae"):
            data[f"{name}_atr"] = data[f"{name}_price"] / data.atr
            data[f"{name}_r"] = data[f"{name}_price"] / data.risk_price
        data = data.join(bars.set_index("available_at_ms")[["atr14_1h", "return_24h_pct",
                         "efficiency_24h", "range_24h_pct", "volatility_24h_pct"]], on="atr_available_at_ms")
        if not np.allclose(data.atr14_1h, data.atr, rtol=1e-12):
            raise ValueError("Missing or inconsistent entry ATR")
        for name, field, bins in [("percent", "distance_pct", BINS), ("atr", "tp_distance_atr", BINS),
                                  ("fee", "estimated_fee_r", FEE_BINS), ("sl_tp", "sl_tp", [0, 1, 1.2, 1.5, np.inf])]:
            data[f"{name}_band"] = pd.cut(data[field], bins, right=False).astype(str)
        receipt["matched_closed"] = {str(i): compare(data, trades, i) for i, (_, _, trades) in jobs.items()}
        signals.to_parquet(output / "signals.parquet", index=False)
        data.to_parquet(output / "candidates.parquet", index=False)
        summary = summarize(data)
        summary.to_csv(output / "summary.csv", index=False)
        plot_heatmap(summary, output / "heatmap.png")
        if (source_identity(raw) != source["identity"]["sources"]
                or any(digest(path) != sha for path, sha in dependencies.items())
                or digest(cache / "candles_1m.parquet") != source["sha256"]):
            raise ValueError("Input changed during study")
        receipt.update(status="complete", signal_count=len(signals), candidate_count=len(data),
                       open_count=int(data.status.eq("open").sum()),
                       incomplete_paths=int(data.path_complete.eq(False).sum()),
                       checksums={path.name: digest(path) for path in output.iterdir() if path != receipt_path})
        write_json_atomic(receipt_path, receipt)
        print(f"Complete: {len(data)} candidates; {output}", flush=True)
    except BaseException as error:
        receipt.update(status="failed", error=f"{type(error).__name__}: {error}")
        write_json_atomic(receipt_path, receipt)
        raise
    finally:
        if reader is not None:
            reader.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument("--input", type=Path, help="Completed Observe run directory")
    parser.add_argument("--output", type=Path, help="New directory directly under model runs/")
    args = parser.parse_args()
    config = read_json_file(args.config)
    root = MODEL / "runs"
    run(args.input or root / config["observe_run"], args.output or root / f"distance_atr_{uuid4().hex}", config)


if __name__ == "__main__":
    main()
