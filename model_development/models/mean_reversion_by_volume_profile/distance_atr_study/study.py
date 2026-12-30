"""One fixed setup, before distance/cost filters, with causal ATR and path evidence."""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from indicator.volume_profile import build_basic_volume_profile
from indicator.research import atr, moving_average, _common
from model_development.models.mean_reversion_by_volume_profile.frozen_sizing_v31 import backtest as vp
from model_development.research_storage import digest, physical_path, write_json_atomic
from utils import closed_candle_context

PERCENT_BINS = [0, .5, 1, 2, np.inf]
ATR_BINS = [0, .5, 1, 2, np.inf]
FEE_BINS = [0, .1, .2, .5, np.inf]


def annotate_paths(candidates, archive):
    """Excursions and POC touches through the NY session end, including after SL."""
    result = []
    for row in candidates.itertuples(index=False):
        timestamps, prices, _, ids = archive.window(int(row.entry_ms), int(row.end_ms))
        entry_id = int(row.entry_agg_trade_id)
        index = int(np.searchsorted(ids, entry_id))
        if index == len(ids) or ids[index] != entry_id or timestamps[index] != row.entry_ms:
            raise ValueError("Candidate entry identity does not match pinned source")
        if prices[index] != row.entry:
            raise ValueError("Candidate entry price does not match pinned source")
        signed = row.side * (prices[index:] - row.entry)
        touched = np.flatnonzero(signed >= abs(row.tp - row.entry))
        result.append(dict(
            mfe_price=float(signed.max()), mae_price=float(-signed.min()),
            poc_hit_by_session_end=bool(len(touched)),
            minutes_to_poc=(float((timestamps[index + touched[0]] - row.entry_ms) / 60000)
                            if len(touched) else np.nan),
            remaining_minutes=(row.end_ms - row.entry_ms) / 60000,
        ))
    return pd.concat([candidates.reset_index(drop=True), pd.DataFrame(result)], axis=1)


def summarize(candidates):
    ready = candidates.atr14_1h.gt(0)
    data = candidates.assign(
        percent_band=pd.cut(candidates.distance_pct, PERCENT_BINS, right=False).astype(str),
        atr_band=pd.cut(candidates.tp_distance_atr, ATR_BINS, right=False).astype(str),
        fee_band=pd.cut(candidates.estimated_fee_r, FEE_BINS, right=False).astype(str),
        period=candidates.session_date.str[:4],
        tp_first=candidates.status.eq("tp_first"),
        sl_first=candidates.status.eq("sl_first"),
        time_exit=candidates.status.eq("time_exit"),
        atr_ready=ready,
    )
    data.loc[~ready, "atr_band"] = "unavailable"
    records = []
    # Annual, directional and fee views share the same candidate population.
    for period, frame in [("all", data), *data.groupby("period", sort=True)]:
        for dimensions in [("percent_band", "atr_band"), ("percent_band",), ("atr_band",), ("fee_band",), ("side",)]:
            for levels, group in frame.groupby(list(dimensions), observed=True, sort=True):
                if not isinstance(levels, tuple):
                    levels = (levels,)
                records.append(dict(
                    period=period, dimensions="+".join(dimensions), **dict(zip(dimensions, levels)),
                    candidates=len(group), atr_ready=int(group.atr_ready.sum()),
                    tp_first_rate=float(group.tp_first.mean()),
                    sl_first_rate=float(group.sl_first.mean()),
                    time_exit_rate=float(group.time_exit.mean()),
                    poc_hit_rate=float(group.poc_hit_by_session_end.mean()),
                    gross_expectancy_r=float(group.gross_r.mean()),
                    net_expectancy_r=float(group.net_r.mean()),
                    gross_total_r=float(group.gross_r.sum()), net_total_r=float(group.net_r.sum()),
                    fees_r=float(group.fee_r.sum()), median_fee_r=float(group.estimated_fee_r.median()),
                    median_mfe_atr=float(group.mfe_atr.median()),
                    median_mae_atr=float(group.mae_atr.median()),
                    median_remaining_minutes=float(group.remaining_minutes.median()),
                ))
    return pd.DataFrame(records)


def plot_heatmap(summary, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    selected = summary[(summary.period == "all") & (summary.dimensions == "percent_band+atr_band")]
    percent_labels = [str(value) for value in pd.IntervalIndex.from_breaks(PERCENT_BINS, closed="left")]
    atr_labels = [str(value) for value in pd.IntervalIndex.from_breaks(ATR_BINS, closed="left")]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
    for axis, metric, title in zip(axes,
            ("net_expectancy_r", "tp_first_rate", "candidates"),
            ("Net expectancy (R)", "TP before SL / time exit", "Candidate count")):
        matrix = selected.pivot(index="percent_band", columns="atr_band", values=metric)
        matrix = matrix.reindex(index=percent_labels, columns=atr_labels)
        mesh = axis.imshow(matrix.to_numpy(dtype=float), aspect="auto", cmap="viridis")
        for y, x in np.ndindex(matrix.shape):
            value = matrix.iloc[y, x]
            if pd.notna(value):
                label = f"{value:.0f}" if metric == "candidates" else f"{value:.2f}"
                axis.text(x, y, label, ha="center", va="center", color="white")
        axis.set(title=title, xlabel="Entry-to-POC / ATR14 1H", ylabel="Entry-to-POC (%)")
        axis.set_xticks(range(4), atr_labels, rotation=30)
        axis.set_yticks(range(4), percent_labels)
        fig.colorbar(mesh, ax=axis, shrink=.7)
    fig.suptitle("One fixed setup, candidates before distance and cost gates")
    fig.tight_layout()
    fig.savefig(output, dpi=150)
    plt.close(fig)


def run(input_path, first, last, output, config):
    input_path, output = physical_path(input_path), physical_path(output)
    if first > last:
        raise ValueError("Start must not follow end")
    if config["profile_window"] not in vp.PROFILE_WINDOWS:
        raise ValueError("Unsupported profile window")
    if not np.isfinite(config["reward_risk"]) or config["reward_risk"] <= 0:
        raise ValueError("Reward/risk must be positive")
    if not np.isfinite(config["fee_bps"]) or config["fee_bps"] < 0:
        raise ValueError("Fee must be finite and nonnegative")
    rules = vp.SetupRules(**config["setup"])
    vp.validate_setup_rules(rules)
    if rules.order_flow_signal != "off":
        raise ValueError("This experiment requires order flow Off")
    modules = (vp, atr, moving_average, _common, closed_candle_context,
               sys.modules[build_basic_volume_profile.__module__])
    pins = {str(Path(module.__file__).resolve()): digest(module.__file__) for module in modules}
    pins[str(Path(__file__).resolve())] = digest(__file__)
    output.mkdir(parents=True, exist_ok=False)
    receipt_path = output / "receipt.json"
    receipt = dict(status="running", config=config, first=str(first), last=str(last),
                   phase="development_observation", dependencies=pins,
                   setup=dict(rules._asdict()), risk_quote=1., fee_bps_per_side=config["fee_bps"])
    write_json_atomic(receipt_path, receipt)
    archive = None
    try:
        archive = vp.Archive(paths=[input_path])
        warmup = min(vp.bounds(first, config["profile_window"])[0],
                     vp.bounds(first)[1] // vp.HOUR * vp.HOUR - 24 * vp.HOUR)
        if archive.first_ms > warmup or archive.last_ms < vp.bounds(last)[2] - 60000:
            raise ValueError("Input must cover profile/ATR warm-up and the last NY session")
        receipt["source"] = dict(path=str(input_path.resolve()), sha256=digest(input_path),
                                  identity=archive.sources)
        if not archive.unchanged():
            raise ValueError("Input changed while hashing")
        variant = (config["profile_window"], None, config["reward_risk"], rules)
        sessions, daily = vp.raw_pass(archive, output / "sessions.jsonl", build_basic_volume_profile,
            False, variants=[variant], first_date=first, last_date=last,
            fee_bps=config["fee_bps"], hourly_features=True)
        hours = daily.attrs.pop("entry_hours")
        features = vp.entry_filter_features(hours, vp.bounds(first)[1], atr=True)
        population = sessions[variant]
        population.to_parquet(output / "sessions.parquet", index=False)
        candidates = population.loc[population.status.isin(vp.ACTIVE)].copy()
        if candidates.empty:
            raise ValueError("No eligible raw candidates in this fixed setup")
        candidates["entry_ms"] = candidates.entry_ms.astype("int64")
        candidates = pd.merge_asof(candidates.sort_values("entry_ms"),
            features[["feature_as_of_ms", "atr14_1h"]].sort_values("feature_as_of_ms"),
            left_on="entry_ms", right_on="feature_as_of_ms", direction="backward", tolerance=vp.HOUR-1)
        # shortcut: a second bounded source visit measures paths; optimize if I/O dominates.
        candidates = annotate_paths(candidates, archive)
        valid_atr = candidates.atr14_1h.where(candidates.atr14_1h > 0)
        candidates["tp_distance_atr"] = (candidates.tp-candidates.entry).abs() / valid_atr
        candidates["atr_pct"] = 100 * valid_atr / candidates.entry
        candidates["estimated_fee_r"] = 2 * config["fee_bps"] * .0001 * candidates.entry / candidates.risk_price
        candidates["mfe_atr"] = candidates.mfe_price / valid_atr
        candidates["mae_atr"] = candidates.mae_price / valid_atr
        candidates["mfe_r"] = candidates.mfe_price / candidates.risk_price
        candidates["mae_r"] = candidates.mae_price / candidates.risk_price
        candidates.to_parquet(output / "candidates.parquet", index=False)
        summary = summarize(candidates)
        summary.to_csv(output / "summary.csv", index=False)
        plot_heatmap(summary, output / "heatmap.png")
        if not archive.unchanged() or any(digest(path) != pin for path, pin in pins.items()):
            raise ValueError("Source or implementation changed during experiment")
        receipt.update(status="complete", candidate_count=len(candidates),
            atr_unavailable=int(valid_atr.isna().sum()),
            session_status_counts={str(k): int(v) for k, v in population.status.value_counts().items()},
            checksums={path.name: digest(path) for path in output.iterdir() if path != receipt_path},
            interpretation="Conditional descriptive study of one fixed setup on inspected history; no controls or OOS test.",
            horizon="MFE/MAE and POC touch use remaining NY session, including prices after policy exit; P&L uses original TP/SL/time exit.",
            ids="Existing source-compatible replay identifiers; exchange/native identity follows input provenance.")
        write_json_atomic(receipt_path, receipt)
        print(f"Complete: {len(candidates)} candidates; {output}", flush=True)
    except BaseException as error:
        receipt.update(status="failed", error=f"{type(error).__name__}: {error}")
        try:
            write_json_atomic(receipt_path, receipt)
        except Exception:
            pass
        raise
    finally:
        if archive is not None:
            archive.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Explicit Parquet source, including warm-up")
    parser.add_argument("--start", type=date.fromisoformat, required=True, help="First NY session, inclusive")
    parser.add_argument("--end", type=date.fromisoformat, required=True, help="Last NY session, inclusive")
    parser.add_argument("--output", type=Path, required=True, help="New output directory")
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    args = parser.parse_args()
    run(args.input, args.start, args.end, args.output,
        json.loads(args.config.read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
