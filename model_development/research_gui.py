"""Local research results browser. Run from the project root with Streamlit."""

from datetime import datetime, timezone
from functools import partial
from hashlib import sha256
from itertools import product
import json
from math import ceil, isfinite
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from model_development.research_storage import read_progress

# Streamlit adds the script directory to sys.path when launched by filename.
from model_development.models.burst_breakout.strategy import (
    DAILY_ENTRY_PROFILES, DIRECT_FEATURE_WINDOWS, FLOW_INTERPRETATIONS, HOLD_HOURS, LEGACY_ANCHORED_SLOPES,
    PARTIAL_L, PARTIAL_M, PRICE_POSITION_FILTERS, RISK_DISTANCE_PERCENTILES, SLOPE_FILTERS, STOP_ANCHORS, TRAIL_X, TRAIL_Y,
)
from model_development.research_plan import (
    RM, RM_BY_PAIR, SIZING, SIZING_FIELDS, SIZING_RECIPES, VP_BOOSTS, VP_DISTANCES, VP_FILTER_FIELDS,
    VP_FILTERS, VP_HISTORY, VP_MULTIPLIERS, VP_OPEN_LOCATIONS, VP_PROFILE_WINDOWS, VP_REWARDS,
    VP_SETUP_LABELS, VP_SETUP_VALUES, VP_SETUPS,
    VWAP_ANCHORS, VWAP_CANDLES, VWAP_FLOW, VWAP_MODES,
    burst_cases, sizing_fields, volume_profile_cases, vwap_cases,
    ROLLING_PROFILE, load_rolling_catalogue, rolling_profile_cases,
)
from model_development.research_run import (
    ROOT, job_directory, SWEEP_STRATEGIES, VP_RUNS, VOLUME_PROFILE, VWAP, RunBusy, dataset_info, dataset_path,
    is_v31_replay, job_output, launch_run, list_datasets, make_grid, read_json, recent_jobs, run_status,
    PILOT_SOURCE, pilot_info, runner_args, validate_launch, burst_warmup_notice,
)
from model_development.research_results import (
    ADD_METRICS, BACKTEST_METRICS, METRICS, MODELS, OBSERVE_METRICS, TAIL_METRICS, capital_add_records,
    catalog, configuration, detail, entries, read_ledger, read_receipt,
)


# Streamlit reruns this script while imported modules can retain an older catalogue.
ROLLING_CATALOGUE = load_rolling_catalogue()

FLOW_INTERPRETATION_LABELS = {
    "static": "Static",
    "dynamic": "Dynamic",
    "price_persistence": "Price Persistence",
    "static_or_persistence": "Static || Price Persistence",
}
ADD_MODE_LABELS = {
    "retracement_limit": "Limit retracement +2R",
    "lock_1r": "Next print setelah SL mengunci +1R",
}
ADD_REASON_LABELS = {
    "exit_has_priority": "Exit diprioritaskan",
    "limit_at_or_beyond_stop": "SL mencapai atau melewati limit",
    "no_leverage_capacity": "Kapasitas leverage habis",
    "placed_quantity_exceeds_current_cap": "Kuantitas melebihi batas saat fill",
    "expired_or_invalid_fill": "Fill kedaluwarsa atau tidak valid",
}


VARIATION_LABELS = {
    "setup_variant": "Varian setup",
    "direction": "Direction",
    "profile_timeframe": "Candle",
    "timeframe": "Candle",
    "anchor_period": "Anchor VWAP",
    "sd_levels": "Band σ",
    "daily_er_max": "Max ER harian",
    "order_flow_entry": "Order flow entry",
    "breakout_volume_percentile": "Persentil volume breakout",
    "breakout_continuation": "Kelanjutan breakout",
    "require_volume_p75": "Volume P75",
    "one_entry_per_utc_day": "Batas satu entry per hari UTC",
    "daily_entry_profile": "Batas trade harian",
    "max_poc_distance": "Maksimum jarak POC ke entry",
    "atr_filter": "Filter ATR harian",
    "target_mode": "Target profit",
    "stop_mode": "Stop loss",
    "lookback_days": "Lookback (hari)",
    "start_date": "Tanggal mulai UTC",
    "end_date": "Tanggal akhir UTC",
    "lookback_hours": "Lookback (jam)",
    "flow_timeframes": "Flow cadence",
    "flow_interpretation": "Flow interpretation",
    "capital_add": "Capital addition",
    "capital_add_mode": "Mekanisme add",
    "flow_entry_confirmation": "Flow confirmation",
    "flow_interpretation": "Flow interpretation",
    "risk_management": "Risk management",
    "stop_anchor": "Stop Loss",
    "trailing": "Trailing",
    "partial_exit": "Partial TP",
    "risk_exit_hours": "Max hold (jam)",
    "entry_gate": "Next Gate",
    "ema_slope_filter": "EMA 200 slope",
    "ema_endpoint_filter": "EMA200 1H endpoint slope",
    "slope_filter": "Slope Filter",
    "price_position_filter": "Price Position Relative to Indicator",
    "max_risk_distance_percentile": "Max risk distance",
    "max_fee_r": "Max fee/R",
    "max_fee_tp": "Maksimum fee/TP",
    "entry_filter": "Entry filter historis",
    "entry_filter_preset": "Preset filter entry",
    "filter_location_enabled": "Syarat lokasi open",
    "filter_operator": "Gabungkan syarat",
    "min_target_distance_pct": "Jarak minimum entry ke POC (%)",
    "profile_window": "Lookback profile",
    "profile_bins": "Jumlah bin",
    "value_area_pct": "Value area (%)",
    "target_anchor": "Target",
    "reward_risk": "Reward:risk",
    "boost_condition": "Kondisi boost",
    "risk_multiplier": "Pengali risiko",
    "min_path_efficiency": "Min Path Efficiency",
    "feature_window_minutes": "Window fitur Direct Entry (menit)",
} | VP_SETUP_LABELS
LABELS = {
    "instrument": "Aset", "run": "Run ID", "job": "Job ID", "portfolio": "Portfolio ID",
    "pnl_unit": "Unit P&L", "start": "Mulai UTC", "end": "Akhir UTC",
    "run_status": "Status run", "job_status": "Status job", "created": "Run dibuat",
} | METRICS | OBSERVE_METRICS | BACKTEST_METRICS
PERCENTAGES = ("win_rate", "gross_win_rate", "return_geometric", "max_drawdown", "positive_quarter_ratio")
DEFAULT_VARIATIONS = (
    "profile_window", "setup_variant", "lookback_hours", "profile_timeframe", "timeframe", "sd_levels", "anchor_period",
    "flow_timeframes", "risk_management", "risk_exit_hours",
    "direction", "daily_entry_profile", "stop_anchor", "slope_filter", "price_position_filter",
    "max_risk_distance_percentile", "max_fee_r", "min_path_efficiency",
    "capital_add", "capital_add_mode", "entry_filter_preset", "min_target_distance_pct", "filter_location_enabled", "filter_operator", "reward_risk",
    "boost_condition", "risk_multiplier", "candle_timeframe", "open_location", "outside_route",
    "boundary_selection", "setup_pattern", "entry_timing",
)
SETUP_FIELDS = {
    VOLUME_PROFILE: ("profile_window", "candle_timeframe", "open_location", "outside_route",
                     "boundary_selection", "setup_pattern", "candle_open_rule", "candle_close_rule",
                     "pullback_rule", "setup_variant", "profile_bins", "value_area_pct"),
    VWAP: ("timeframe", "base_timeframe", "calculation_timeframe", "evaluation_timeframe",
           "anchor_period", "sd_levels", "retest_initiative", "micro_breakout", "micro_breakout_require_flow",
           "burst_flow_confirmation"),
    "burst_breakout": ("setup_variant", "mode", "profile_timeframe", "lookback_hours", "lookback_days",
                       "consolidation_baseline_days"),
    "quiet_breakout": ("setup_variant", "profile_timeframe", "lookback_hours", "lookback_days",
                       "require_volume_p75", "breakout_volume_percentile", "breakout_continuation"),
}
SHARED_GROUPS = {
    "Order flow": ("flow_timeframes", "flow_entry_confirmation", "flow_interpretation",
                   "flow_observation_minutes", "feature_window_minutes", "entry_gate", "order_flow_entry",
                   "order_flow_signal", "entry_timing", "poc_before_entry"),
    "Filter entry": ("slope_filter", "price_position_filter", "ema_slope_filter", "ema_endpoint_filter",
                     "max_risk_distance_percentile", "max_fee_r", "max_fee_tp", "min_reward_risk", "min_path_efficiency",
                     "tp_atr_band", "sl_atr_band",
                     "entry_filter", "additional_path_filter", "entry_filter_preset", "min_target_distance_pct",
                     "filter_location_enabled", "filter_operator", "daily_er_max"),
    "Risk management": ("stop_anchor", "risk_management", "trailing", "partial_exit", "risk_exit_hours",
                        "position_exit", "max_hold_days", "target_anchor", "reward_risk", "max_holding_hours",
                        "minimum_stop_to_target", "min_extreme_stop_to_target"),
    "Position sizing": ("capital_add", "capital_add_mode", "position_sizing", "initiative_risk_2x",
                        "initiative_risk_multiplier", "pyramid_add", "pyramid_balance",
                        "boost_condition", "risk_multiplier"),
    "Direction dan batas entry": ("direction", "daily_entry_profile", "one_entry_per_utc_day"),
    "Periode": ("start_date", "end_date"),
}


def variation_groups(fields, strategy):
    groups = {}
    remaining = set(fields)
    definitions = {"Setup": SETUP_FIELDS.get(strategy, ("setup_variant", "profile_timeframe",
                                                        "trigger_timeframe", "lookback_hours", "lookback_days"))}
    for title, names in (definitions | SHARED_GROUPS).items():
        columns = [f"config:{name}" for name in names if f"config:{name}" in remaining]
        if columns:
            groups[title] = columns
            remaining.difference_update(columns)
    if remaining:
        groups["Variabel lain"] = sorted(remaining)
    return groups


def variation_label(column):
    name = column.removeprefix("config:")
    if name in SHARED_CONTROL_TITLES:
        return SHARED_CONTROL_TITLES[name]
    for field in ROLLING_CATALOGUE["fields"]:
        if field["id"] == name and name not in VARIATION_LABELS:
            return field["gui_title"]
    return VARIATION_LABELS.get(name, name.replace("_", " ").capitalize())


def variation_value(name, value):
    if name == "ema_endpoint_filter":
        return "On" if value else "Off"
    if name == "tp_atr_band" and value in {"0.5+", "1+"}:
        return {"0.5+": "≥0,5 ATR", "1+": "≥1 ATR"}[value]
    if name == "max_fee_tp":
        return "Off" if value is None else f"{value * 100:g}%"
    if name == "max_fee_r" and isinstance(value, (int, float)):
        return f"{value:g}R"
    if name == "min_reward_risk":
        field = next(f for f in ROLLING_CATALOGUE["fields"] if f["id"] == name)
        legacy_labels = {1.: "Maks Risk:Reward 1:1", 1/1.2: "Maks Risk:Reward 1.2:1",
                         1.5: "Min Reward:Risk 1.5:1"}
        return next((a["label"] for a in field["alternatives"] if a["value"] == value),
                    legacy_labels.get(value, value))
    if name == "atr_filter":
        return {"off": "Off", "p15_p85": "P15-P85 (70% tengah)"}.get(value, value)
    if name in {"stop_mode", "tp_atr_band", "sl_atr_band", "max_holding_hours", "minimum_stop_to_target",
                "min_extreme_stop_to_target"}:
        field = next(f for f in ROLLING_CATALOGUE["fields"] if f["id"] == name)
        return next((a["label"] for a in field["alternatives"] if a["value"] == value), value)
    if name == "max_poc_distance" and value is not None:
        try:
            distance = float(value)
        except (TypeError, ValueError):
            return value
        return f"Tolak >{distance:.0%}" if distance else "Off"
    if name == "target_mode":
        return {"poc": "POC", "1r": "1:1 (1R)", "opposite_va": "Batas seberang Value Area"}.get(value, value)
    if value is None:
        return "Off" if name in {"max_risk_distance_percentile", "max_fee_r", "entry_filter", "min_path_efficiency",
                                 "flow_timeframes", "daily_er_max", "min_target_distance_pct"} else "null"
    if name == "filter_location_enabled":
        return "Open di luar VA" if value else "Off"
    if name == "filter_operator":
        return value.upper()
    labels = {"setup_variant": VP_SETUPS, "entry_filter_preset": VP_FILTERS, "boost_condition": VP_BOOSTS,
              "anchor_period": VWAP_ANCHORS, "order_flow_entry": VWAP_FLOW,
              "profile_window": VP_PROFILE_WINDOWS, **VP_SETUP_VALUES}
    if name in labels and isinstance(value, str):
        return labels[name].get(value, value)
    if name == "daily_entry_profile":
        return DAILY_ENTRY_LABELS.get(value, value)
    if isinstance(value, bool):
        return "On" if value else "Off"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value


@st.cache_data(show_spinner="Membaca histori run…")
def load_catalog(snapshots):
    rows, skipped = [], []
    for snapshot in snapshots:
        part, errors = load_run_catalog(snapshot)
        rows.extend(part); skipped.extend(errors)
    return rows, skipped


@st.cache_data(show_spinner=False)
def load_run_catalog(snapshot):
    return catalog([snapshot[0]])


def choose_filters(frame, scope):
    st.sidebar.header("Filter hasil")
    for column in ("instrument", "run", "run_status"):
        options = sorted(frame[column].dropna().unique())
        selected = st.sidebar.multiselect(LABELS[column], options, key=f"{scope}-{column}")
        if selected:
            frame = frame[frame[column].isin(selected)]

    return frame


def choose_variations(frame, groups, strategy, scope):
    shown = []
    selections = {}
    with st.expander("Filter histori"):
        for tab, (group, fields) in zip(st.tabs(list(groups)), groups.items(), strict=True):
            with tab:
                columns = st.columns(3)
                for index, field in enumerate(fields):
                    name = field.removeprefix("config:")
                    label = variation_label(field)
                    with columns[index % len(columns)]:
                        if name == "direction":
                            values = ["long", "short", "both"]
                            values.extend(sorted(set(frame[field].dropna()) - set(values), key=sort_value))
                        else:
                            values = sorted(frame[field].dropna().unique(), key=sort_value)
                        if frame[field].isna().any():
                            values.append("Tidak tercatat")
                        setup_help = None
                        if strategy == "burst_breakout" and name == "setup_variant":
                            setup_help = ("Setup A mensyaratkan previous close belum melewati batas VA sisi breakout. "
                                          "Setup B membebaskan previous close.")
                        formatter = lambda value, field=field: format_variation(field, value)
                        key = f"{scope}-filter-{field}"
                        if group in {"Setup", "Order flow", "Filter entry", "Risk management", "Position sizing"}:
                            selected = st.multiselect(label, values, format_func=formatter, key=key, help=setup_help,
                                                      placeholder="Tanpa filter")
                        else:
                            value = st.selectbox(label, [None, *values], format_func=formatter, key=key)
                            selected = [] if value is None else [value]
                        if selected:
                            selections[field] = selected
                        if st.checkbox(f"Kolom {label}", value=name in DEFAULT_VARIATIONS,
                                       key=f"{scope}-column-{field}"):
                            shown.append(field)

    for field, value in selections.items():
        frame = frame[frame[field].fillna("Tidak tercatat").isin(value)]
    return frame, shown


def format_variation(field, value):
    if value is None:
        return "Semua"
    if field == "config:max_risk_distance_percentile" and isinstance(value, (int, float)):
        return f"P{value:g}"
    if field == "config:min_path_efficiency" and isinstance(value, str):
        return value.removeprefix("path_").upper() if value.startswith("path_") else value
    if field == "config:slope_filter":
        return (SLOPE_FILTERS | LEGACY_ANCHORED_SLOPES).get(value, str(value))
    if field == "config:price_position_filter":
        return PRICE_POSITION_FILTERS.get(value, str(value))
    if field == "config:flow_interpretation":
        return FLOW_INTERPRETATION_LABELS.get(value, str(value))
    if field == "config:capital_add_mode":
        return ADD_MODE_LABELS.get(value, str(value))
    if field == "config:stop_anchor":
        return STOP_ANCHORS.get(value, str(value))
    if field == "config:trailing":
        return TRAILING_LABELS.get(value, str(value))
    if field == "config:partial_exit":
        return PARTIAL_LABELS.get(value, str(value))
    if field == "config:daily_entry_profile":
        return DAILY_ENTRY_LABELS.get(value, str(value))
    if field in ("config:max_poc_distance", "config:target_mode", "config:stop_mode"):
        return variation_value(field.removeprefix("config:"), value)
    if field == "config:direction":
        return {"long": "Long", "short": "Short", "both": "Both"}.get(value, str(value))
    if field == "config:setup_variant" and isinstance(value, str) and len(value) == 1:
        return value.upper()
    return str(value)


def sort_value(value):
    if pd.isna(value):
        return None
    if isinstance(value, str):
        return (1, value.casefold())
    return (0, value)


def result_table(frame, fields, variations, mode, scope):
    metrics = METRICS | TAIL_METRICS | (BACKTEST_METRICS if mode == "Backtest" else OBSERVE_METRICS)
    core = ["instrument", "pnl_unit", "start", "end", "run", "job", "run_status", "job_status"]
    add_state = [field for field in ("config:capital_add", "config:capital_add_mode") if field in variations]
    add_metrics = {}
    if "config:capital_add" in frame:
        add_metrics = ADD_METRICS | {"add_cancel_reasons": "Alasan add batal"}
        metrics |= add_metrics
    label = LABELS | metrics | {field: variation_label(field) for field in fields}
    default_metrics = {"trade_count", "total_r", "expectancy_r", "profit_factor", "return_geometric", "max_drawdown",
                       "add_placed", "add_filled", "add_cancelled", "add_entry_vwap", "add_exit_vwap", "add_cancel_reasons"}
    with st.expander("Metrik dan urutan"):
        shown_metrics = []
        columns = st.columns(3)
        for index, (name, title) in enumerate(metrics.items()):
            if columns[index % len(columns)].checkbox(title, value=name in default_metrics,
                                                       key=f"{scope}-metric-{name}"):
                shown_metrics.append(name)
        left, right = st.columns(2)
        options = ["created", *core, *metrics, *fields]
        first = left.selectbox("Urutan utama (seluruh hasil)", options, format_func=label.get, key=f"{scope}-sort1")
        second = right.selectbox(
            "Urutan kedua", [None, *[name for name in options if name != first]],
            format_func=lambda name: label.get(name, "Tanpa urutan kedua"), key=f"{scope}-sort2",
        )
        ascending = [left.radio("Arah utama", ["Turun", "Naik"], horizontal=True, key=f"{scope}-asc1") == "Naik"]
        if second:
            ascending.append(right.radio("Arah kedua", ["Turun", "Naik"], horizontal=True, key=f"{scope}-asc2") == "Naik")

    order = [first] + ([second] if second else [])
    frame = frame.sort_values(order, ascending=ascending, na_position="last", key=lambda values: (
        values.map(sort_value) if values.name.startswith("config:") else values
    ))
    size_column, page_column = st.columns(2)
    size = size_column.selectbox("Baris per halaman", [50, 100, 250, "Semua"], key=f"{scope}-size")
    start = 0
    page_frame = frame
    if size != "Semua":
        pages = max(1, (len(frame) - 1) // size + 1)
        page_key = f"{scope}-page"
        if st.session_state.get(page_key, 1) > pages:
            st.session_state[page_key] = 1
        page = page_column.number_input("Halaman", min_value=1, max_value=pages, value=1, step=1, key=page_key)
        start = (page - 1) * size
        page_frame = frame.iloc[start:start + size]
    table = page_frame[
        core[:4] + [key for key in shown_metrics if key not in add_metrics] + add_state
        + [key for key in shown_metrics if key in add_metrics]
        + [key for key in variations if key not in add_state] + core[4:]
    ].copy()
    for field in variations:
        table[field] = table[field].map(lambda value: "—" if pd.isna(value) else format_variation(field, value))
    for field in PERCENTAGES:
        if field in table:
            table[field] *= 100
    table = table.rename(columns=label)
    formats = {label[field]: st.column_config.NumberColumn(format="%.2f%%") for field in PERCENTAGES}
    if "add_cancelled" in label:
        formats[label["add_cancelled"]] = st.column_config.NumberColumn(
            help="Termasuk kandidat add yang batal sebelum limit dipasang.",
        )
    for field, window in (("add_entry_vwap", "fill terisi"), ("add_exit_vwap", "leg yang sudah ditutup")):
        if field in label:
            formats[label[field]] = st.column_config.NumberColumn(
                format="%.8g", help=f"Harga rata-rata tertimbang kuantitas dari {window}. Klik baris untuk harga per add.",
            )
    identities = page_frame[["path", "job", "portfolio"]].values.tolist()
    table_key = sha256(repr(identities).encode()).hexdigest()[:16]

    if frame.empty:
        st.caption("Tidak ada hasil yang cocok.")
    else:
        st.caption(f"{len(frame):,} hasil · baris {start + 1:,}–{start + len(table):,} · klik baris untuk detail")
    selection = st.dataframe(
        table, hide_index=True, width="stretch", column_config=formats,
        on_select="rerun", selection_mode="single-row", key=f"{scope}-table-{table_key}",
    )
    if selection.selection.rows:
        return page_frame.index[selection.selection.rows[0]]
    return None



def result_name(row):
    return " · ".join(str(part) for part in (
        row["instrument"], Path(row["path"]).parent.name, row["portfolio"] or row["job"],
    ) if part)


def analysis_curve(row, mode, *, ledger=None, context=None):
    """Closed outcomes only, with explicit zero/start and end-of-period anchors."""
    if row.get("run_status") != "complete" or row.get("job_status") != "complete":
        raise ValueError("Run atau job belum selesai / gagal.")
    if context is None:
        _, job, receipt, account = detail(row)
    else:
        job, receipt, account = context
    window = job.get("window") or receipt.get("observation_window") or {}
    start = window.get("effective_start_utc", window.get("start_ms", row.get("start")))
    end = window.get("effective_end_exclusive_utc", window.get("end_ms"))
    if end is None and row.get("end"):
        end = pd.to_datetime(row["end"], utc=True, errors="coerce") + pd.Timedelta(days=1)
    def utc(value):
        return pd.to_datetime(value, unit="ms" if isinstance(value, (int, float)) else None,
                              utc=True, errors="coerce")
    start, end = utc(start), utc(end)
    if pd.isna(start) or pd.isna(end) or start >= end:
        raise ValueError("Cakupan awal/akhir periode tidak tercatat atau tidak valid.")
    if ledger is None:
        ledger = read_ledger(row)
    value = "net_R" if mode == "Observe" else "equity_after_exit"
    if ledger is None or not {"record_type", "exit_timestamp_ms", value}.issubset(ledger.columns):
        raise ValueError("Ledger atau kolom untuk chart belum tersedia.")
    trades = ledger.loc[ledger.record_type.eq("closed_trade"), ["exit_timestamp_ms", value]].copy()
    count = row.get("trade_count")
    if not isinstance(count, (int, float)) or not isfinite(count) or count < 0 or count != len(trades):
        raise ValueError("Jumlah trade ditutup tidak tercatat atau tidak cocok dengan ledger.")
    times = pd.to_datetime(trades.exit_timestamp_ms, unit="ms", utc=True, errors="coerce")
    values = pd.to_numeric(trades[value], errors="coerce")
    if (times.isna().any() or not values.map(lambda v: pd.notna(v) and isfinite(v)).all()
            or (times < start).any() or (times > end).any()):
        raise ValueError("Waktu exit atau nilai trade tidak valid dalam cakupan run.")
    trades = pd.DataFrame({"UTC": times, "Nilai": values}).sort_values("UTC", kind="stable")
    if mode == "Observe":
        trades["Nilai"] = trades.Nilai.cumsum()
    else:
        configs = [account, account.get("execution") or {}, account.get("config") or {},
                   job.get("execution") or {}, receipt.get("requested_execution") or {}, receipt.get("config") or {}]
        initial = next((config["initial_equity"] for config in configs if "initial_equity" in config), None)
        if type(initial) not in (int, float) or not isfinite(initial) or initial <= 0:
            raise ValueError("Ekuitas awal akun tidak tercatat atau tidak valid.")
        trades["Nilai"] = (trades.Nilai / initial - 1) * 100
    last = float(trades.Nilai.iloc[-1]) if not trades.empty else 0.
    output = pd.concat([pd.DataFrame({"UTC": [start], "Nilai": [0.]}), trades,
                        pd.DataFrame({"UTC": [end], "Nilai": [last]})], ignore_index=True)
    return output.assign(Hasil=result_name(row))


@st.cache_data(show_spinner=False)
def batch_master_ledger(path, size, modified_ns, _row):
    return read_ledger(_row, all_accounts=True)


@st.cache_data(show_spinner=False)
def batch_result_contexts(path, size, modified_ns):
    run = read_receipt(Path(path))
    return {(job.get("job_id"), account.get("portfolio_id"), job.get("instrument") or receipt.get("instrument")): (job, receipt, account)
            for job, receipt, account in entries(run)}


def curve_identity(row):
    return json.dumps([row.get(k) for k in ("path", "phase", "job", "portfolio", "instrument")], ensure_ascii=False)


def batch_curve_data(rows, mode):
    curves, unavailable = [], []
    if not rows:
        return curves, unavailable
    path = Path(rows[0]["path"])
    if len({(r["path"], r["strategy"], r["phase"]) for r in rows}) != 1:
        raise ValueError("Pilih tepat satu batch, strategi dan mode.")
    config_keys = sorted({k for r in rows for k in r if k.startswith("config:")})
    config_keys = [k for k in config_keys if len({json.dumps(x.get(k), sort_keys=True) for x in rows}) > 1]
    identities = sorted({curve_identity(r) for r in rows})
    ordinal = {identity: i for i, identity in enumerate(identities)}
    seen = set()
    account_jobs = {}
    for row in rows:
        account_jobs.setdefault((row.get("portfolio"), row.get("instrument")), set()).add(row.get("job"))
    master = contexts = None
    load_error = None
    try:
        ledger = path.with_name("sizing_ledger.parquet" if path.name == "audit.json" else "trades.parquet")
        stat = ledger.stat()  # Charts require a final master; never substitute partial checkpoint shards.
        master = batch_master_ledger(str(ledger), stat.st_size, stat.st_mtime_ns, rows[0])
        stat = path.stat()
        contexts = batch_result_contexts(str(path), stat.st_size, stat.st_mtime_ns)
    except (OSError, ValueError, TypeError, KeyError) as error:
        load_error = f"Ledger final / receipt tidak tersedia: {error}"
    for row in rows:
        identity = curve_identity(row)
        if identity in seen:
            continue
        seen.add(identity)
        parts = [f"{variation_label(k.removeprefix('config:'))}={variation_value(k.removeprefix('config:'), row.get(k))}"
                 for k in config_keys]
        label = str(row.get("instrument") or "Aset tidak tercatat") + (" · " + ", ".join(parts) if parts else "")
        if len(label) > 180:
            label = label[:177] + "…"
        # Stable ordinal distinguishes otherwise identical compact names without a hash as the primary label.
        label += f" · #{ordinal[identity] + 1}"
        try:
            if row.get("run_status") != "complete" or row.get("job_status") != "complete":
                raise ValueError("Run atau job belum selesai / gagal.")
            if load_error:
                raise ValueError(load_error)
            if master is None:
                raise ValueError("Ledger final tidak dapat dibaca.")
            if "job_id" not in master and len(account_jobs[(row.get("portfolio"), row.get("instrument"))]) > 1:
                raise ValueError("Identitas job/akun ambigu di ledger historis.")
            context = contexts[(row.get("job"), row.get("portfolio"), row.get("instrument"))]
            curve = analysis_curve(row, mode, ledger=read_ledger(row, master=master), context=context)
            config = {k.removeprefix("config:"): v for k, v in row.items() if k.startswith("config:")}
            curves.append(dict(id=identity, label=label, curve=curve,
                               hover=json.dumps(dict(job=row.get("job"), portfolio=row.get("portfolio"),
                                   instrument=row.get("instrument"), configuration=config), ensure_ascii=False),
                               color=f"hsl({ordinal[identity] * 137.508 % 360:.3f},65%,50%)"))
        except (OSError, ValueError, TypeError, KeyError) as error:
            unavailable.append({"Hasil": label, "Identitas": identity, "Alasan": str(error)})
    return curves, unavailable


def show_batch_chart(rows, mode, scope, batches, batch):
    st.subheader("Kurva seluruh konfigurasi batch")
    if not batch:
        batch = st.selectbox("Batch untuk chart", list(batches), index=None, format_func=batches.get,
                             placeholder="Pilih satu batch", key=f"{scope}-chart-batch")
        if not batch:
            st.info("Pilih satu batch untuk menampilkan kurva; hasil antar-batch tidak digabung.")
            return
    curves, unavailable = batch_curve_data([row for row in rows if row["path"] == batch], mode)
    by_id = {curve["id"]: curve for curve in curves}
    key = f"{scope}-chart-{sha256(batch.encode()).hexdigest()[:12]}"
    if key not in st.session_state:
        st.session_state[key] = list(by_id)
    else:
        st.session_state[key] = [ident for ident in st.session_state[key] if ident in by_id]
    all_col, clear_col, _ = st.columns([1, 1, 4])
    if all_col.button("Pilih semua", key=f"{key}-all"):
        st.session_state[key] = list(by_id)
    if clear_col.button("Kosongkan pilihan", key=f"{key}-clear"):
        st.session_state[key] = []
    selected = st.multiselect("Konfigurasi yang ditampilkan", list(by_id),
                              format_func=lambda ident: by_id[ident]["label"], key=key)
    st.caption(f"{len(selected):,} konfigurasi diplot · {len(curves):,} valid · {len(unavailable):,} tidak dapat ditampilkan.")
    if unavailable:
        with st.expander("Alasan hasil tidak dapat ditampilkan"):
            st.dataframe(pd.DataFrame(unavailable), hide_index=True, width="stretch")
    if not selected:
        st.info("Pilih konfigurasi untuk menampilkan kurva.")
        return
    figure = go.Figure()
    for ident in selected:
        item = by_id[ident]
        figure.add_trace(go.Scatter(x=item["curve"].UTC, y=item["curve"].Nilai, mode="lines",
            name=item["label"], uid=sha256(ident.encode()).hexdigest(), legendgroup=ident,
            line=dict(shape="hv", color=item["color"]), text=[item["hover"]]*len(item["curve"]),
            hovertemplate="%{text}<br>UTC: %{x|%Y-%m-%d %H:%M:%S}<br>Nilai: %{y:.4f}<extra></extra>"))
    figure.update_layout(uirevision=key, xaxis_title="Exit UTC", yaxis_title="Akumulasi net R" if mode == "Observe" else
                         "Return ekuitas posisi tertutup (%)", height=520, legend=dict(itemclick="toggle", itemdoubleclick="toggleothers"))
    st.plotly_chart(figure, key=f"{key}-plot", width="stretch")


@st.cache_data(show_spinner=False)
def sensitivity_records(path, size, modified_ns):
    run = read_receipt(Path(path))
    if run.get("status") != "complete":
        return {}
    observe = run.get("phase") == "observation"
    records = {}
    for job, receipt, account in entries(run):
        config = configuration(job, receipt)
        instrument = job.get("instrument") or receipt.get("instrument")
        dataset = receipt.get("source") or (run.get("source_manifest") or {}).get(instrument)
        execution = job.get("execution") or receipt.get("requested_execution") or receipt.get("config") or {}
        market = [job.get(key) or receipt.get(key) for key in ("venue", "product", "quantity_unit", "pnl_unit")]
        model_hash = job.get("model_sha256") or (receipt.get("code") or {}).get(receipt.get("model_path"))
        bounds = [config.get("start_date"), config.get("end_date")]
        observe_settings = job.get("observation") or {
            key: receipt.get(key, run.get(key)) for key in ("fixed_risk", "train_months", "train_step_months")
        }
        costs = [execution.get(key) for key in ("fee_bps", "initial_equity", "risk_fraction", "max_leverage")]
        have_execution = (costs[0] is not None and observe_settings.get("fixed_risk") is not None
                          if observe else None not in costs)
        if not (dataset and instrument and model_hash and all(bounds) and all(market) and have_execution):
            continue
        window = receipt.get("window") or {}
        effective = [window.get(key) for key in ("effective_start_utc", "effective_end_exclusive_utc")]
        context = json.dumps([
            run.get("phase"), instrument, dataset, bounds, effective, market, execution, model_hash,
            account.get("submodel_id"), receipt.get("id_policy"),
            (receipt.get("config") or {}).get("max_entry_delay_ms"), observe_settings if observe else None,
        ], sort_keys=True)
        settings = {key: json.dumps(value, sort_keys=True) for key, value in config.items()}
        records[job.get("job_id"), account.get("portfolio_id")] = (context, settings)
    return records


def sensitivity_cells(candidates, baseline, axes):
    fixed = {key: value for key, value in baseline.items() if key not in axes}
    cells = {}
    for row, settings in candidates:
        if all(settings[key] == value for key, value in fixed.items()):
            cell = tuple(settings[key] for key in axes)
            cells.setdefault(cell, []).append(row)
    return cells


def sensitivity_axis(field, tokens):
    values = {token: json.loads(token) for token in tokens}
    if field == "config:min_path_efficiency":
        scores = {"path_p1": 1, "path_p2": 2, "path_p5": 5, "path_p10": 10, "path_p15": 15}
        order = sorted(values, key=lambda token: (
            values[token] is not None, scores.get(values[token], 0), token,
        ))
    else:
        order = sorted(values, key=lambda token: (values[token] is not None, sort_value(values[token]), token))
    return {token: format_variation(field, variation_value(field.removeprefix("config:"), values[token]))
            for token in order}


def show_sensitivity(rows, mode, scope, batch):
    try:
        stat = Path(batch).stat()
        records = sensitivity_records(batch, stat.st_size, stat.st_mtime_ns)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        st.warning("Bukti konfigurasi untuk batch ini belum dapat dibaca.")
        return

    found = []
    for row in rows:
        if row["path"] == batch and row["run_status"] == row["job_status"] == "complete":
            record = records.get((row["job"], row["portfolio"]))
            if record:
                found.append((row, *record))
    if not found:
        st.info("Pilih batch selesai dengan bukti dataset dan konfigurasi yang lengkap.")
        return

    scope = f"{scope}-{sha256(batch.encode()).hexdigest()[:12]}"
    baseline = st.selectbox("Konfigurasi acuan", range(len(found)), format_func=lambda i: result_name(found[i][0]),
                            key=f"{scope}-baseline",
                            help="Aset, dataset, periode, biaya, versi model, dan variasi di luar sumbu mengikuti acuan.")
    base_row, context, base_settings = found[baseline]
    candidates = [(row, settings) for row, other_context, settings in found
                  if other_context == context and settings.keys() == base_settings.keys()]
    values = {key: {settings[key] for _, settings in candidates} for key in base_settings}
    variables = [key for key, tokens in values.items()
                 if len(tokens) > 1 and not any(token.startswith(("{", "[")) for token in tokens)]
    if not variables:
        st.info("Tidak ada variasi yang dapat dibandingkan dengan konfigurasi acuan ini.")
        return

    fields = {key: f"config:{key}" for key in variables}
    if "entry_filter" in fields and all(token == "null" or token.startswith('"path_p')
                                        for token in values["entry_filter"]):
        fields["entry_filter"] = "config:min_path_efficiency"
    preferred = ["max_risk_distance_percentile", "min_path_efficiency", "entry_filter", "max_fee_r", "risk_exit_hours"]
    variables = [key for key in preferred if key in fields] + sorted(set(variables) - set(preferred), key=variation_label)

    x_col, y_col, metric_col = st.columns(3)
    label = lambda key: variation_label(fields[key]) if key else "Satu variabel"
    x = x_col.selectbox("Sumbu X", variables, format_func=label, key=f"{scope}-x")
    y_options = [key for key in variables if key != x]
    y = y_col.selectbox("Sumbu Y", [*y_options, ""], format_func=label, key=f"{scope}-y")
    axes = (x, y) if y else (x,)
    cells = sensitivity_cells(candidates, base_settings, axes)
    x_ticks = sensitivity_axis(fields[x], {cell[0] for cell in cells})
    y_ticks = sensitivity_axis(fields[y], {cell[1] for cell in cells}) if y else {None: "Nilai"}
    if len(x_ticks) < 2 or (y and len(y_ticks) < 2):
        st.info("Kedua pilihan sumbu perlu bervariasi dengan konfigurasi lain tetap. Ganti sumbu atau konfigurasi acuan."
                if y else "Sumbu ini tidak bervariasi saat konfigurasi lain tetap. Ganti sumbu atau konfigurasi acuan.")
        return

    metrics = METRICS | TAIL_METRICS | (BACKTEST_METRICS if mode == "Backtest" else OBSERVE_METRICS)
    metrics = {name: title for name, title in metrics.items()
               if any(type(row.get(name)) in (int, float) and isfinite(row[name])
                      for group in cells.values() if len(group) == 1 for row in group)}
    if not metrics:
        st.info("Metrik belum tersedia untuk kombinasi yang cocok.")
        return
    options = list(metrics)
    metric = metric_col.selectbox("Metrik sensitivitas", options, format_func=metrics.get,
                                  index=options.index("expectancy_r") if "expectancy_r" in options else 0,
                                  key=f"{scope}-metric")
    scale = 100 if metric in PERCENTAGES else 1
    suffix = "%" if scale == 100 else ""
    if metric in {"net_pnl_after_fees_slippage", "gross_pnl_before_fees_slippage", "total_fees", "final_equity"}:
        suffix = f" {base_row['pnl_unit']}"
    baseline_value = base_row.get(metric)
    st.caption("Konfigurasi selain sumbu tetap. Filter tabel tidak mengubah heatmap.")
    z, text, hover = [], [], []
    shown = 0
    for y_token in y_ticks:
        values_row, labels_row, details_row = [], [], []
        for x_token in x_ticks:
            group = cells.get((x_token, y_token) if y else (x_token,), [])
            score = None
            if len(group) == 1:
                row = group[0]
                number = row.get(metric)
                if type(number) in (int, float) and isfinite(number):
                    score = number * scale
                    shown += 1
                    delta = ""
                    if type(baseline_value) in (int, float) and isfinite(baseline_value):
                        unit = " poin persentase" if scale == 100 else suffix
                        delta = f"<br>Selisih vs acuan: {(number - baseline_value) * scale:+.4g}{unit}"
                    detail = (f"{metrics[metric]}: {score:.4g}{suffix}<br>Trade ditutup: {row.get('trade_count')}"
                              f"{delta}<br>{result_name(row)}")
                else:
                    detail = "Metrik tidak tercatat"
            else:
                detail = f"{len(group)} hasil cocok untuk sel ini" if group else "Kombinasi tidak tercatat"
            values_row.append(score)
            labels_row.append(f"{score:.4g}{suffix}" if score is not None else "")
            details_row.append(detail)
        z.append(values_row)
        text.append(labels_row)
        hover.append(details_row)

    # Use receipt values as distinct tick IDs even if their display labels happen to coincide.
    figure = go.Figure(go.Heatmap(
        x=list(x_ticks), y=list(range(len(y_ticks))), z=z, text=text,
        colorscale="YlGn", reversescale=metric in {"max_drawdown", "longest_loss_streak", "total_fees"},
        texttemplate="%{text}", textfont={"color": "#111111"}, customdata=hover,
        hovertemplate="%{customdata}<extra></extra>", xgap=2, ygap=2,
        colorbar={"title": metrics[metric], "ticksuffix": suffix},
    ))
    figure.update_xaxes(type="category", title_text=label(x), tickvals=list(x_ticks), ticktext=list(x_ticks.values()))
    figure.update_yaxes(autorange="reversed", title_text=label(y) if y else "",
                        tickvals=list(range(len(y_ticks))), ticktext=list(y_ticks.values()))
    figure.update_layout(height=max(300, 135 + 40 * len(y_ticks)), margin={"t": 25, "b": 55})
    st.plotly_chart(figure, key=f"{scope}-heatmap")
    total = len(x_ticks) * len(y_ticks)
    if shown < total:
        st.caption(f"{shown:,}/{total:,} sel tersedia · sel kosong berarti kombinasi atau metrik tidak tercatat, "
                   "atau beberapa hasil menempati sel yang sama.")


def show_analysis(rows, matching, mode, scope, batches, batch):
    with st.expander("Analisis hasil", expanded=True):
        if not rows:
            st.caption("Analisis tersedia setelah ada hasil.")
            return
        view = st.radio("Jenis analisis", ["Sensitivitas", "Perbandingan antar-run"],
                        horizontal=True, key=f"{scope}-analysis")
        if view == "Sensitivitas":
            if not batch:
                batch = st.selectbox("Batch sensitivitas", list(batches), format_func=batches.get,
                                     key=f"{scope}-sensitivity-batch")
            show_sensitivity(rows, mode, scope, batch)
            return

        options = [idx for idx in matching
                   if rows[idx]["run_status"] == "complete" and rows[idx]["job_status"] == "complete"]
        label = lambda idx: result_name(rows[idx])
        selected = st.multiselect("Pilih hasil untuk dibandingkan", options, format_func=label,
                                  key=f"{scope}-compare")
        if len(selected) < 2:
            st.caption("Pilih minimal dua hasil dari tabel yang difilter.")
            return
        curves = []
        for idx in selected:
            try:
                curves.append(analysis_curve(rows[idx], mode))
            except (OSError, TypeError, ValueError, KeyError) as error:
                st.warning(f"{label(idx)} · {error}")
        if len(curves) >= 2:
            axis = "Akumulasi net R" if mode == "Observe" else "Return posisi tertutup (%)"
            st.plotly_chart(px.line(pd.concat(curves, ignore_index=True), x="UTC", y="Nilai", color="Hasil",
                                    labels={"Nilai": axis}, line_shape="hv"))


def show_trade_details(row, mode):
    if row["job_status"] != "complete":
        st.info("Job ini belum menyimpan hasil lengkap.")
        return
    if row["run_status"] in {"running", "pending"}:
        st.info("Ledger master masih bisa berubah. Muat ulang histori setelah run selesai.")
        return
    ledger = read_ledger(row)
    if ledger is None or "record_type" not in ledger:
        st.info("Ledger dengan identitas akun ini tidak tersedia.")
        return
    trades = ledger[ledger["record_type"].eq("closed_trade")].copy()
    if trades.empty:
        st.info("Tidak ada trade ditutup yang tersimpan.")
    else:
        trades = trades.sort_values("exit_timestamp_ms", kind="stable")
        trades["Exit UTC"] = pd.to_datetime(trades["exit_timestamp_ms"], unit="ms", utc=True)
        if mode == "Observe" and "net_R" in trades and trades["net_R"].notna().all():
            trades["Akumulasi net R"] = trades["net_R"].cumsum()
            st.plotly_chart(px.line(trades, x="Exit UTC", y="Akumulasi net R", line_shape="hv"))
        if mode == "Backtest" and "equity_after_exit" in trades and trades["equity_after_exit"].notna().all():
            st.plotly_chart(px.line(trades, x="Exit UTC", y="equity_after_exit", line_shape="hv",
                                  labels={"equity_after_exit": "Ekuitas posisi tertutup"}))
        if "stop" in trades:
            trades["initial_stop"] = trades.get("initial_stop", trades["stop"]).fillna(trades["stop"])
        columns = ["direction", "entry_timestamp_ms", "Exit UTC", "entry_price", "exit_price",
                   "initial_stop", "target", "tp1_filled", "exit_reason", "fees", "net_pnl", "net_R"]
        evidence_fields = {
            "confirmation_route": "Jalur konfirmasi OR",
            "capital_add_entry_timestamp_ms": "Fill add UTC", "capital_add_entry_price": "Harga fill add",
            "capital_add_exit_price": "Harga keluar add", "capital_add_quantity": "Kuantitas add",
            "capital_add_fees": "Fee add", "capital_add_net_pnl": "Net P&L add",
        }
        columns.extend(name for name in evidence_fields if name in trades and trades[name].notna().any())
        view = trades[[name for name in columns if name in trades]].copy()
        if "confirmation_route" in view:
            route_labels = FLOW_INTERPRETATION_LABELS | {"both": "Keduanya"}
            view["confirmation_route"] = view["confirmation_route"].map(route_labels)
        if "capital_add_entry_timestamp_ms" in view:
            view["capital_add_entry_timestamp_ms"] = pd.to_datetime(
                view["capital_add_entry_timestamp_ms"], unit="ms", utc=True,
            )
        view = view.rename(columns=evidence_fields)
        if "entry_timestamp_ms" in view:
            view["entry_timestamp_ms"] = pd.to_datetime(view["entry_timestamp_ms"], unit="ms", utc=True)
            view = view.rename(columns={"entry_timestamp_ms": "Entry UTC"})
        st.dataframe(view, hide_index=True, width="stretch")
    blocks = ledger[ledger["record_type"].eq("position_block")]
    if not blocks.empty:
        with st.expander(f"Sinyal diblokir posisi terbuka ({len(blocks):,})"):
            columns = ["setup_id", "direction", "blocking_setup_id", "decision_timestamp_ms"]
            if "confirmation_route" in blocks and blocks["confirmation_route"].notna().any():
                columns.append("confirmation_route")
            st.dataframe(blocks[[name for name in columns if name in blocks]], hide_index=True)


def show_capital_add(receipt):
    orders, fills = capital_add_records(receipt)
    if orders is None and fills is None:
        st.info("Rincian eksekusi per add tidak tercatat untuk hasil ini.")
        return

    def show(records, columns):
        table = pd.DataFrame.from_records(records).reindex(columns=columns)
        for key in columns:
            if key.endswith("_timestamp_ms"):
                table[key] = pd.to_datetime(table[key], unit="ms", utc=True, errors="coerce")
        st.dataframe(table.rename(columns=columns), hide_index=True, width="stretch")

    if orders:
        st.markdown("**Order limit**")
        statuses = {"triggered": "Terpicu, belum dipasang", "resting": "Menunggu di akhir replay",
                    "filled": "Terisi", "cancelled": "Batal"}
        show([
            {**order, "status": statuses.get(order.get("status"), order.get("status")),
             "reason": ADD_REASON_LABELS.get(order.get("reason"), order.get("reason"))} for order in orders
        ], {"sample_id": "Setup", "status": "Status", "limit_price": "Harga limit", "quantity": "Kuantitas",
            "trigger_timestamp_ms": "Trigger UTC", "placed_timestamp_ms": "Pasang UTC",
            "end_timestamp_ms": "Selesai UTC", "stop_at_placement": "SL saat dipasang", "reason": "Alasan batal"})
    if fills:
        st.markdown("**Fill Capital addition**")
        show(fills, {"sample_id": "Setup", "direction": "Direction", "status": "Status leg",
                     "entry_timestamp_ms": "Fill UTC", "entry_price": "Harga fill add", "quantity": "Kuantitas",
                     "stop_at_fill": "SL saat fill", "stop_risk": "Risiko ke SL", "entry_fee": "Fee masuk",
                     "exit_timestamp_ms": "Exit UTC", "exit_price": "Harga keluar add", "exit_reason": "Alasan exit",
                     "exit_fee": "Fee keluar", "gross_pnl": "Gross P&L add", "net_pnl": "Net P&L add"})
    elif fills is not None:
        st.info("Tidak ada fill Capital addition pada hasil ini.")


def show_detail(row, mode):
    st.divider()
    st.subheader("Detail hasil")
    run, job, receipt, account = detail(row)
    if run.get("replay_source"):
        st.caption("Replay sizing dari ledger v31 yang diaudit. Sumber: " + run["replay_source"])
    st.caption(f"{row['instrument'] or '—'} · {row['job'] or 'ID job tidak tercatat'}")
    st.code(str(Path(row["path"]).parent), language="text")
    tabs = ["Konfigurasi dan bukti", "Trade dan chart"]
    if row.get("config:capital_add") == "On":
        tabs.append("Capital addition")
    config, trades, *add = st.tabs(tabs)
    with config:
        model_config = configuration(job, receipt)
        st.markdown("**Konfigurasi model yang tercatat**")
        if model_config:
            st.code(json.dumps(model_config, ensure_ascii=False, indent=2), language="json")
        else:
            st.info("Konfigurasi model tidak tercatat.")
        evidence = {
            key: receipt[key] for key in (
                "variation", "risk_management", "trailing", "partial_exit", "stop_anchor", "stop_basis", "final_exit_hours",
                "partial_exit_hours",
                "partial_exit_fraction", "price_partial_r", "price_partial_fraction", "risk_lock_milestones",
                "daily_entry_profile", "max_entries_per_utc_day", "max_daily_loss_streak",
                "fixed_risk", "config", "cost_limits",
                "entry_filter", "max_risk_distance", "initiative_risk_sizing", "flow_entry_confirmation",
                "pyramid_add", "pyramid_add_limit_orders", "pyramid_add_fills",
                "entry_rejection_counts", "event_counts", "censoring",
            ) if key in receipt and (mode == "Backtest" or key != "config")
        }
        evidence["eksekusi"] = job.get("observation" if mode == "Observe" else "execution")
        evidence["status_run"] = run.get("status")
        evidence["status_job"] = job.get("status")
        evidence["portfolio_id"] = account.get("portfolio_id")
        evidence["error"] = job.get("error") or run.get("error")
        with st.expander("RM, eksekusi, dan bukti yang tersimpan"):
            st.json(evidence, expanded=False)
        if run.get("command"):
            with st.expander("Argumen CLI historis"):
                st.caption("Argumen yang tersimpan pada run ini, termasuk path output aslinya.")
                st.code(json.dumps(run["command"], ensure_ascii=False, indent=2), language="json")
    with trades:
        exits = job.get("diagnostics", {}).get("exit_counts")
        if exits is not None:
            st.caption(f"Exit TP: {exits['tp']} · Exit SL: {exits['sl']} · Exit waktu: {exits['time']} · "
                       f"Masih terbuka: {exits['open']}")
        show_trade_details(row, mode)
        diagnostics = job.get("diagnostics", {})
        quality = diagnostics.get("data_quality", {})
        if quality.get("entry_blocked_intervals"):
            st.warning(f"{len(quality.get('empty_candles', []))} candle kosong. "
                       "Entry ditahan sampai jendela profil lengkap kembali.")
            notes = pd.DataFrame(quality["entry_blocked_intervals"])
            for name in ("start_ms", "end_exclusive_ms"):
                notes[name] = pd.to_datetime(notes[name], unit="ms", utc=True)
            st.dataframe(notes.rename(columns={"start_ms": "Mulai UTC",
                "end_exclusive_ms": "Akhir UTC (eksklusif)", "reason": "Alasan"}),
                hide_index=True, width="stretch")
        episodes = diagnostics.get("episodes")
        if episodes is not None:
            show_profile_episodes(episodes)
        windows = diagnostics.get("trade_windows")
        if windows:
            with st.expander("Batas trade per jendela 24 jam"):
                frame = pd.DataFrame(windows)
                for name in ("start_ms", "end_exclusive_ms"):
                    frame[name] = pd.to_datetime(frame[name], unit="ms", utc=True)
                st.dataframe(frame.rename(columns={"start_ms": "Mulai UTC", "end_exclusive_ms": "Akhir UTC (eksklusif)",
                    "filled": "Entry terisi", "net_loss_streak": "Rugi net berturut-turut", "loss_streak_halt": "Henti karena loss streak",
                    "blocked_by_limit": "Diblokir kuota / loss streak", "blocked_by_poc_distance": "Diblokir jarak POC",
                    "blocked_by_tp_atr": "Diblokir TP / ATR 1H", "blocked_by_sl_atr": "Diblokir SL / ATR 1H",
                    "blocked_by_extreme_stop_ratio": "Diblokir jarak SL ekstrem"}),
                    hide_index=True, width="stretch")
    if add:
        with add[0]:
            show_capital_add(receipt)


def show_profile_episodes(episodes):
    st.markdown("**Observasi episode volume profile**")
    if not episodes:
        st.info("Tidak ada episode dalam periode ini.")
        return
    frame = pd.DataFrame(episodes)
    complete = frame[frame.complete_horizon]
    counts = complete.first_outcome.value_counts().reindex(["poc_first", "stop_first", "neither"], fill_value=0)
    st.dataframe(counts.rename_axis("Urutan sentuhan").rename("Episode horizon lengkap").reset_index(), hide_index=True)
    st.caption(f"{len(complete)} horizon lengkap dari {len(frame)} episode. Urutan memakai sentuhan harga pada level beku. "
               "Entry dan exit trade memakai replay next-print. Pemulihan setelah stop dihitung dari sentuhan stop.")
    stopped = complete[complete.first_outcome.eq("stop_first")]
    st.write(f"Stop lebih dulu: {len(stopped)} episode · kembali ke harga calon entry: "
             f"{stopped.return_to_entry_after_stop_ms.notna().sum()} · mencapai POC setelah stop: "
             f"{stopped.poc_after_stop_ms.notna().sum()}")
    if not complete.empty:
        st.plotly_chart(px.scatter(complete, x="recent_volume_outside_fraction",
            y="recent_va_overlap_fraction", color="first_outcome", hover_data=["setup_id", "direction", "entry_status"],
            labels={"recent_volume_outside_fraction": "Fraksi volume terbaru di luar batas lama",
                    "recent_va_overlap_fraction": "Fraksi VA pendek di dalam VA panjang", "first_outcome": "Urutan sentuhan"}))
    view = frame.copy()
    for name in view.columns:
        if name.endswith("_ms"):
            view[name] = pd.to_datetime(view[name], unit="ms", utc=True, errors="coerce")
    st.dataframe(view.drop(columns=["signal_scheduled"], errors="ignore"), hide_index=True, width="stretch")


BURST_DIRECTION_LABELS = {"both": "Both", "long_only": "Long", "short_only": "Short"}
DAILY_ENTRY_LABELS = {"1x": "1×", "2x": "2×", "4x": "4×", "unlimited": "Unlimited"}
TRAILING_LABELS = {"none": "Off", TRAIL_X: "X · Breakeven di +1R", TRAIL_Y: "Y · Stop awal sampai +2R"}
PARTIAL_LABELS = {"none": "Off", PARTIAL_L: "L · 10% di +1R", PARTIAL_M: "M · 50% di separuh Max Hold"}


BURST_TIPS = {
    "setup": (
        "A · Previous close tidak melampaui VAH untuk long atau tidak di bawah VAL untuk short, memakai profil setup.",
        "B · Previous close bebas. Candle breakout tetap harus lolos kualifikasi burst.",
    ),
    "lookback": tuple(f"{h} candle 1H sebelumnya membentuk profil dan baseline P85 body/volume." for h in (12, 16, 24)),
    "direction": (
        "Both · Kandidat long dan short dinilai dengan satu akun per kombinasi.",
        "Long · Ambil kandidat long saja.",
        "Short · Ambil kandidat short saja.",
    ),
    "daily_entry_profile": (
        "1× · Maksimal satu entry terisi per hari UTC. Kontrol.",
        "2× · Maksimal dua entry terisi per hari UTC.",
        "4× · Maksimal empat entry. Berhenti setelah dua trade berturut-turut ditutup rugi net pada hari UTC yang sama.",
        "Unlimited · Kuota harian bebas. Tetap maksimal satu posisi terbuka.",
    ),
    "confirmation": (
        "Off · Entry di print pertama yang memenuhi syarat pada candle 1H berikutnya. Cadence dan Next Gate tidak aktif.",
        "On · Tunggu konfirmasi order flow menurut cadence dan interpretasi yang dipilih.",
    ),
    "cadence": (
        "1m/5m · Evaluasi tiap 1 menit dengan rolling window 5 menit.",
        "3m/12m · Evaluasi tiap 3 menit dengan rolling window 12 menit.",
        "5m/10m · Evaluasi tiap 5 menit dengan rolling window 10 menit.",
    ),
    "interpretation": (
        "Static · Gunakan mekanisme flow baseline. Initiative sizing saat ini memakai interpretasi ini.",
        "Dynamic · Nilai perubahan komposisi agresor dan respons harga dibanding window sebelumnya.",
        "Price Persistence · Dua close evaluasi cadence berturut-turut berada di sisi breakout. "
        "Close kedua harus bergerak lebih jauh searah breakout.",
        "Static || Price Persistence · Satu job dengan logika ATAU. Setup lolos jika salah satu cabang memenuhi "
        "kondisi. Jika keduanya lolos, tetap satu sinyal. Next Gate memeriksa ulang salah satu cabang.",
    ),
    "gate": (
        "Off · Entry pada print yang memenuhi syarat setelah konfirmasi.",
        "On · Tunggu gate yang benar-benar berikutnya dan validasi ulang. Jarak gate mengikuti panjang window.",
    ),
    "slope": (
        "Off · Entry tidak mensyaratkan kemiringan indikator.",
        "EMA 200 · Selisih dua EMA 200 pada candle 1H terakhir yang sudah tutup.",
        "Weekly Rolling VWAP · Bandingkan VWAP 7 hari terakhir dengan 7 hari sebelumnya.",
        "Session Rolling VWAP · Bandingkan VWAP 24 jam terakhir dengan 24 jam sebelumnya.",
    ),
    "price_position": (
        "Off · Posisi close setup terhadap VWAP tidak diperiksa.",
        "Weekly Rolling VWAP · Close setup harus di atas untuk long atau di bawah untuk short. Window 7 hari.",
        "Session Rolling VWAP · Close setup harus di atas untuk long atau di bawah untuk short. Window 24 jam.",
    ),
    "distance": (
        "Off · Tanpa batas persentil jarak ke stop awal.",
        *(f"P{p} · Maksimum jarak relatif ke stop awal yang dipilih, dikalibrasi dari kandidat historis "
          "pada mode flow yang sama. Ambang diperiksa kembali pada harga calon fill." for p in RISK_DISTANCE_PERCENTILES),
    ),
    "fees": (
        "Off · Tanpa batas fee terhadap risiko awal. Fee tetap dibayar.",
        *(f"Maksimum estimasi fee round-trip {risk:.2f}R pada calon harga fill dan stop awal."
          for risk in (0.10, 0.20, 0.30)),
    ),
    "path": (
        "Off · Tanpa minimum path efficiency.",
        *(f"P{p} · Minimum persentil historis efisiensi jalur harga. Flow On memakai window cadence; "
          "Flow Off memakai window fitur sebelum breakout close." for p in (15, 10, 5, 2, 1)),
    ),
    "feature_window_minutes": tuple(
        f"Pakai {window} candle 1m yang sudah selesai saat breakout 1H tutup. Dynamic sizing juga memakai {window} "
        "candle sebelumnya sebagai pembanding."
        for window in DIRECT_FEATURE_WINDOWS
    ),
    "stop": (
        "POC · Stop awal pada point of control profil yang dibekukan saat setup.",
        "Opposite VA line · VAL untuk long, VAH untuk short. Level berasal dari profil setup.",
        "Favored VA line · VAH untuk long, VAL untuk short. Level berasal dari profil setup.",
    ),
    "hold": tuple(f"Tutup sisa posisi setelah {h} jam dari fill entry jika stop belum menutupnya." for h in HOLD_HOURS),
    "trailing": (
        "Off · Pertahankan stop awal. Partial TP masih dapat digunakan.",
        "X · Breakeven di +1R. Kunci +1R di +2R, +2R di +4R, +4R di +8R, dan seterusnya.",
        "Y · Pertahankan stop awal sampai +2R. Dari +2R ikuti tangga penguncian yang sama dengan X.",
    ),
    "partial": (
        "Off · Posisi ditutup penuh oleh stop atau Max Hold.",
        "L · Ambil 10% kuantitas awal di +1R. Stop atau Max Hold mengatur sisanya.",
        "M · Ambil 50% kuantitas awal di separuh Max Hold sejak fill. Stop atau Max Hold mengatur sisanya.",
    ),
    "presets": ("RM-A · X + Partial Off.", "RM-B · X + M.", "RM-D · X + L.", "RM-E · Y + L."),
    "sizing": (
        "Off · Gunakan risiko dasar yang dipilih untuk batch ini.",
        "Dynamic sizing · Boost 1,5× jika ada initiative tanpa exhaustion saat keputusan entry. "
        "Flow On mendukung Static dan Static || Price Persistence. Flow Off memakai window fitur Direct Entry.",
        "Capital addition · Tambah sekali pada posisi yang sudah terbuka sesuai pemicu dan batas yang dipilih.",
        "Keduanya · Terapkan inisiatif sizing dan capital addition di job yang sama.",
    ),
    "dynamic_multiplier": ("Risiko awal 1,5× dari risiko dasar untuk kandidat initiative yang lolos.",),
    "dynamic_precondition": (
        "Boost jika ada initiative tanpa exhaustion pada penilaian entry. Pada Flow On, gunakan cadence "
        "terpilih untuk semua jalur konfirmasi yang didukung. Flow Off memakai window fitur Direct Entry.",
    ),
    "addition_limit": ("Maksimum 80% kuantitas awal, 80% budget risiko awal pada SL aktif, dan sisa leverage.",),
    "addition_trigger": ("Pasang limit di +2R setelah harga bergerak melewati +2R ke arah profit. "
                         "Fill hanya jika print berikutnya atau sesudahnya melewati limit saat retracement.",),
    "addition_stop": ("Gunakan stop posisi yang sedang aktif dan tenggat Max Hold dari entry awal.",),
}


def sweep_option_tooltips(scope, descriptions):
    # shortcut: native pills expose help only per widget, attach option titles until Streamlit supports them.
    tips = json.dumps({f"{scope}-{name}": values for name, values in descriptions.items()}).replace("<", "\\u003c")
    st.html(
        """<script>
(() => {
    const tips = """ + tips + """;
    const attach = () => {
        for (const [key, descriptions] of Object.entries(tips)) {
            const field = document.querySelector("." + CSS.escape("st-key-" + key));
            const options = field?.querySelectorAll('[data-variant="pills"], [data-testid="stRadioOption"]');
            if (options?.length !== descriptions.length) continue;
            options.forEach((option, i) => {
                option.title = descriptions[i];
                option.setAttribute("aria-description", descriptions[i]);
                option.querySelector('input[type="radio"]')?.setAttribute("aria-description", descriptions[i]);
            });
        }
    };
    window.sweepTooltipObserver?.disconnect();
    window.sweepTooltipObserver = new MutationObserver(attach);
    window.sweepTooltipObserver.observe(document.body, {subtree: true, childList: true});
    attach();
})();
</script>""",
        unsafe_allow_javascript=True,
    )


def sync_exit_controls(scope, changed=None):
    state = st.session_state
    pairs_key = f"{scope}-exit-pairs"
    presets_key, trailing_key, partial_key = (f"{scope}-{name}" for name in ("presets", "trailing", "partial"))
    off = ("none", "none")
    pairs = set(state.get(pairs_key, [off]))
    if changed == "presets":
        selected = {RM[name] for name in state[presets_key] or []}
        custom = pairs - set(RM.values())
        if selected and pairs == {off}:
            custom.discard(off)
        pairs = custom | selected
    elif changed == "components":
        pairs = set(product(state[trailing_key] or ["none"], state[partial_key] or ["none"]))

    pairs = pairs or {off}
    state[pairs_key] = [pair for pair in product(TRAILING_LABELS, PARTIAL_LABELS) if pair in pairs]
    state[presets_key] = [name for name, pair in RM.items() if pair in pairs]
    state[trailing_key] = [value for value in TRAILING_LABELS if any(a == value for a, _ in pairs)]
    state[partial_key] = [value for value in PARTIAL_LABELS if any(b == value for _, b in pairs)]


@st.cache_data(show_spinner=False)
def dataset_metadata(dataset, size, modified_ns):
    return dataset_info(dataset)


def batch_progress(receipt):
    if "completed" in receipt:
        return receipt["completed"], receipt.get("active"), receipt.get("recent", [])
    completed = 0
    active = None
    recent = []
    for number, case in enumerate(receipt.get("jobs", []), start=1):
        started = case.get("started_at")
        if case.get("status") == "running":
            active = dict(number=number, started_at=started, config=case.get("model_config") or case.get("configuration"))
        elif case.get("status") == "complete":
            completed += 1
            finished = case.get("finished_at")
            if started and finished:
                recent.append((datetime.fromisoformat(finished) - datetime.fromisoformat(started)).total_seconds())
    # Once another job completes, leave the first job's cache warmup out of the estimate.
    return completed, active, [duration for duration in recent[1:] or recent if duration > 0][-5:]


def format_elapsed(seconds):
    minutes, seconds = divmod(max(0, ceil(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} jam {minutes:02d} mnt"
    return f"{minutes} mnt {seconds:02d} dtk" if minutes else f"{seconds} dtk"


@st.cache_data(ttl=30, show_spinner=False)
def previous_vp_failure(mode, newer_than):
    """Read failures from the old GUI layout without adding them to worker dispatch."""
    for path in sorted(VP_RUNS.glob("gui_*/progress.json"), reverse=True):
        run_id = path.parent.name
        if run_id <= newer_than:
            break
        directory = ROOT / "tmp" / "research_gui" / run_id
        if not (directory / "job.json").is_file():
            continue
        progress = read_progress(path.parent)
        if not progress or progress.get("status") != "failed":
            continue
        job = read_json(directory / "job.json")
        if (job and job["id"] == run_id and job["status"] == "failed"
                and job["settings"].get("strategy") == VOLUME_PROFILE and job["settings"]["mode"] == mode):
            return job, directory
    return None


@st.fragment(run_every="3s")
def show_run_status(strategy, mode):
    job, busy = run_status()
    scope = f"research-run-status-{strategy}-{mode}"
    previous = st.session_state.get(scope)
    if previous and previous[1] and not busy:
        st.session_state[scope] = None
        st.rerun()
    if not busy and job and (job["settings"].get("strategy", "burst_breakout"), job["settings"]["mode"]) != (strategy, mode):
        job = next((entry for entry in recent_jobs()
                    if (entry["settings"].get("strategy", "burst_breakout"), entry["settings"]["mode"]) == (strategy, mode)
                    and entry["status"] not in {"queued", "running"}), None)
    previous_directory = None
    if not busy and strategy == VOLUME_PROFILE:
        failure = previous_vp_failure(mode, job["id"] if job else "")
        if failure:
            job, previous_directory = failure
    if job is None:
        st.caption("Belum ada batch untuk strategi dan mode ini.")
        with st.expander("Log batch terakhir"):
            st.caption("Log tersedia setelah batch dijalankan.")
        return
    state = (job["id"], busy, job["status"])
    st.session_state[scope] = state
    legacy_replay = is_v31_replay(job["settings"])
    try:
        receipt = read_progress(job_output(job))
        if receipt is None:
            legacy = job_output(job) / "run.json"
            if legacy.is_file() and legacy.stat().st_size > 16_000_000 and job["status"] not in {"queued", "running"}:
                st.caption("Batch lama memakai manifest besar; rincian tersimpan tersedia di histori dan log.")
            else:
                receipt = read_json(legacy)
    except (OSError, ValueError) as error:
        st.warning(f"Progress belum dapat dibaca: {type(error).__name__}. Status terakhir dipertahankan.")
        receipt = None
    progress_key = "research-run-progress"
    if receipt is not None:
        st.session_state[progress_key] = (job["id"], batch_progress(receipt))
    saved_id, progress = st.session_state.get(progress_key, (None, None))
    completed, active, recent = progress if saved_id == job["id"] else (0, None, [])
    total = job["total"]
    status = job["status"]
    if status == "complete" and not (receipt or {}).get("schema_version"):
        completed = total
    labels = {"queued": "Menunggu worker", "running": "Menyiapkan sumber dan runner",
              "complete": "Selesai", "failed": "Gagal", "interrupted": "Terputus"}
    stage = labels[status]
    if status == "running":
        if job.get("preparing_data"):
            stage = "Menyiapkan snapshot data"
        elif (receipt or {}).get("stage"):
            stage = {"candles": "Membangun atau membaca cache candle",
                     "setups": "Membangun atau membaca cache setup",
                     "replay": f"Replay job {active['number']} dari {total}" if active else "Replay",
                     "finalizing": "Finalisasi hasil"}.get(receipt["stage"]["name"], stage)
        elif active:
            stage = f"Job {active['number']} dari {total} berjalan"
        elif completed >= total:
            stage = "Finalisasi hasil"
        elif completed:
            stage = f"Menyiapkan job {completed + 1} dari {total}"
    model_name = job["settings"].get("strategy", "burst_breakout").replace("_", " ").title()
    title = f"{model_name} · {job['settings']['mode']} · {job['instrument']} · {stage}"
    bar_state = "running" if busy else "complete" if status == "complete" else "error"
    st.status(title, state=bar_state, expanded=False)
    if legacy_replay and status == "running":
        st.caption("Runner v31 menerbitkan hasil skenario setelah satu batch selesai. Progres scan raw tersedia di log.")
    else:
        st.progress(completed / total, text=f"{completed} dari {total} job selesai")

    now = datetime.now(timezone.utc)
    clock_start = datetime.fromisoformat(job.get("started_at") or job["created"])
    end = job.get("finished_at") or (receipt or {}).get("finished_at")
    elapsed = (now - clock_start).total_seconds() if busy else (
        (datetime.fromisoformat(end) - clock_start).total_seconds() if end else None
    )
    times = [f"Waktu berjalan {format_elapsed(elapsed)}"] if elapsed is not None else []
    preparation = (receipt or {}).get("stage")
    if status == "running" and preparation and preparation["name"] in {"candles", "setups"}:
        duration = max(0., (now-datetime.fromisoformat(preparation["started_at"])).total_seconds())
        times.append(f"Tahap ini {format_elapsed(duration)}")
    if status == "running" and completed < total:
        if not recent:
            times.append("Estimasi sisa tersedia setelah satu job selesai tercatat.")
        else:
            typical = sum(recent) / len(recent)
            active_elapsed = max(0., (now - datetime.fromisoformat(active["started_at"])).total_seconds()) \
                if active and active["started_at"] else 0.
            if active_elapsed >= typical:
                times.append("Job aktif melampaui durasi tipikal. Estimasi diperbarui setelah job ini selesai.")
            else:
                remaining = (total - completed) * typical - active_elapsed
                times.append(f"Estimasi sisa ~{format_elapsed(remaining)} · berdasarkan {len(recent)} job selesai")
    if times:
        st.caption(" · ".join(times))
    st.caption(job["id"])
    if status == "running" and active and active["config"]:
        with st.expander(f"Konfigurasi job {active['number']}"):
            st.json(active["config"], expanded=False)
    error = job.get("error") or (receipt or {}).get("error")
    if error:
        if status == "failed" and completed == total:
            st.error(f"Semua job selesai, tetapi finalisasi hasil gagal. {error}")
        else:
            st.error(error)
    log = (previous_directory or job_directory(job)) / "worker.log"
    if log.is_file():
        with st.expander("Log batch terakhir"):
            with log.open("rb") as handle:
                handle.seek(max(0, log.stat().st_size - 12000))
                tail = handle.read().decode("utf-8", errors="replace")
            if tail:
                st.code(tail, language="text")



SWEEP_TABS = ["Setup", "Order Flow", "Filter entry", "Risk management", "Position sizing", "Dataset dan periode"]


# Shared display contract. Catalogue runner keys and widget keys remain model-owned.
SHARED_CONTROL_TITLES = {
    "stop": "Stop Loss", "stop_mode": "Stop Loss", "stop_anchor": "Stop Loss",
    "target_mode": "Take Profit", "target_anchor": "Take Profit",
    "reward": "Reward:Risk", "reward_risk": "Reward:Risk",
    "hold": "Max Holding Period", "max_holding_hours": "Max Holding Period",
    "risk_exit_hours": "Max Holding Period", "fees": "Maksimum fee/R", "max_fee_r": "Maksimum fee/R",
    "max_fee_tp": "Maksimum fee/TP", "daily_entry_profile": "Batas trade harian",
    "lookback": "Lookback profil", "profile_window": "Lookback profil",
    "confirmation": "Konfirmasi order flow", "flow_enabled": "Konfirmasi order flow",
    "flow_entry_confirmation": "Konfirmasi order flow",
}
RISK_CONTROL_ORDER = {"target_mode": 0, "stop_mode": 10, "reward_risk": 20,
                      "max_holding_hours": 80, "daily_entry_profile": 90}
FILTER_CONTROL_ORDER = {"max_fee_r": 0, "max_fee_tp": 10, "tp_atr_band": 20}


def sweep_position_sizing(strategy, mode, scope):
    if mode == "Observe":
        quote_risk = st.number_input(
            "Risiko tetap per trade (quote)", min_value=0.01, value=None,
            key=f"{scope}-quote-risk",
            help="Nominal risiko awal per trade dalam mata uang quote, tanpa compounding.",
        )
        return dict(quote_risk=quote_risk)
    equity, risk, leverage = st.columns(3)
    ny = strategy == VOLUME_PROFILE
    initial_equity = equity.number_input(
        "Ekuitas awal", min_value=0.01, value=1. if ny else 1000., key=f"{scope}-equity")
    risk_pct = risk.number_input(
        "Risiko per trade (%)", min_value=0.01, max_value=99.99,
        value=.5 if ny else 1., key=f"{scope}-risk-pct",
        help="Persentase ekuitas berjalan yang menjadi risiko awal per trade, sebelum boost.")
    max_leverage = leverage.number_input(
        "Leverage maksimum", min_value=0.01, value=5., key=f"{scope}-leverage",
        help="Batas notional posisi sebagai kelipatan ekuitas.")
    return dict(initial_equity=initial_equity, risk_pct=risk_pct, leverage=max_leverage)


def sweep_pills(scope, name, label, options, default, *, format_func=str, disabled=False, help=None):
    label=SHARED_CONTROL_TITLES.get(name,label)
    return st.pills(label, options, default=default, format_func=format_func, disabled=disabled, help=help,
                    selection_mode="multi", key=f"{scope}-{name}") or []


@st.cache_data(ttl=30, show_spinner=False)
def pilot_metadata(source):
    return pilot_info(source)


def sweep_dataset(strategy, mode, cutoff):
    observe = mode == "Observe"
    pilot = None
    dataset = None
    info = None
    catalogue_strategy = strategy in ("burst_breakout", ROLLING_PROFILE, VOLUME_PROFILE)
    sources = (["Katalog bulanan", "PostgreSQL (pilot)", "Arsip Parquet"]
               if strategy == "burst_breakout" else ["Katalog bulanan", "Arsip Parquet"])
    pilot_selected = (catalogue_strategy and st.selectbox(
        "Sumber data", sources, key=f"{cutoff}-data-source"
    ) != "Arsip Parquet")
    if pilot_selected:
        monthly=st.session_state[f"{cutoff}-data-source"] == "Katalog bulanan"
        from utils.dataset_store import local_assets, local_root
        assets=local_assets(local_root()) if monthly else [PILOT_SOURCE]
        assets=[a for a in assets if a["venue"]=="binance" and a["product"]=="usd-m"]
        if monthly:
            groups={symbol:sorted((a for a in assets if a["symbol"]==symbol),key=lambda a:a["first"])
                    for symbol in sorted({a["symbol"] for a in assets})}
            labels={f"{symbol} · terakhir {pd.to_datetime(max(a['last'] for a in group),unit='ms',utc=True):%Y-%m}":symbol
                    for symbol,group in groups.items()}
        else:
            labels={PILOT_SOURCE["symbol"]:PILOT_SOURCE["symbol"]}
        asset = st.selectbox("Aset", list(labels), index=None, key=f"{cutoff}-asset")
        if asset:
            if monthly:
                choices=groups[labels[asset]]
                if len(choices)>1:
                    periods=[f"{pd.to_datetime(a['first'],unit='ms',utc=True):%Y-%m-%d} sampai "
                             f"{pd.to_datetime(a['last'],unit='ms',utc=True):%Y-%m-%d}"
                             for a in choices]
                    period=st.selectbox("Rentang data", periods, index=len(periods)-1,
                                        key=f"{cutoff}-segment")
                    selected=choices[periods.index(period)]
                    st.caption("ID trade di-reset di antara rentang ini; satu run memakai satu rentang.")
                else:
                    selected=choices[0]
            else:
                selected=PILOT_SOURCE
            pilot = {k:v for k,v in selected.items() if k not in ("first","last","aggressor_side")}
            st.caption(f"{selected['symbol']} · Binance USD-M Futures")
            try:
                info = pilot_metadata(pilot)
                first_trade, last_trade = pd.to_datetime([info["first"], info["last"]], unit="ms", utc=True)
                st.caption(f"Data tersedia · {first_trade:%Y-%m-%d %H:%M} sampai {last_trade:%Y-%m-%d %H:%M} UTC")
            except (OSError, ValueError) as error:
                st.warning(f"Data belum bisa digunakan. {error}")
    else:
        dataset = st.selectbox("Dataset dari storage", list_datasets(), index=None,
                               key=f"{cutoff}-dataset", placeholder="Pilih satu file aggTrades Parquet")
    if dataset:
        try:
            path = dataset_path(dataset)
            stat = path.stat()
            info = dataset_metadata(dataset, stat.st_size, stat.st_mtime_ns)
            first_trade, last_trade = pd.to_datetime([info["first"], info["last"]], unit="ms", utc=True)
            st.caption(f"{info['instrument']} · {first_trade:%Y-%m-%d %H:%M} sampai {last_trade:%Y-%m-%d %H:%M} UTC")
        except (OSError, ValueError) as error:
            st.warning(f"Dataset belum bisa digunakan. {error}")

    start, end = st.columns(2)
    ny = strategy == VOLUME_PROFILE
    entire = ny and st.checkbox("Seluruh dataset", key=f"{cutoff}-entire",
                                help="Pakai seluruh cakupan tanggal sesi dari arsip. Sesi parsial atau terputus dikecualikan.")
    st.caption("Basis tanggal: sesi New York 09:30 sampai 09:30 berikutnya, mengikuti DST."
               if ny else "Basis tanggal: UTC.")
    first = start.date_input("Tanggal mulai", value=None, key=f"{cutoff}-start", disabled=entire)
    last = end.date_input("Tanggal terakhir (inklusif)", value=None, key=f"{cutoff}-end", disabled=entire)
    if entire and info:
        from utils.market_session import NY
        first, last = (pd.Timestamp(info[name], unit="ms", tz="UTC").tz_convert(NY).date()
                       for name in ("first", "last"))
        st.caption(f"Sesi NY {first} sampai {last}. Sesi parsial dan sesi dengan data terputus dikecualikan.")
    if strategy == ROLLING_PROFILE:
        iteration, inspection, venue = ROLLING_CATALOGUE["iteration"], "development", "binance"
    else:
        identity, evidence, venue_column = st.columns(3)
        iteration = identity.text_input("ID iterasi riset", key=f"{cutoff}-iteration")
        inspection = evidence.selectbox("Status inspeksi", ["development", "uninspected", "unknown"],
                                       key=f"{cutoff}-inspection")
        venue = pilot["venue"] if pilot else venue_column.selectbox("Venue sumber", ["binance"], index=None, key=f"{cutoff}-venue")
    fee, gaps = st.columns(2)
    fee_bps = fee.number_input("Fee per sisi (bps)", min_value=0., max_value=9999., value=4.,
                               key=f"{cutoff}-fee",
                               help="Dibebankan pada notional entry dan exit. 4 bps = 0,04% per sisi." if ny else None)
    id_policy = gaps.selectbox("Kontinuitas ID", ["error"] if pilot or ny or strategy == ROLLING_PROFILE or (strategy == VWAP and not observe) else ["error", "record"],
                              key=f"{cutoff}-ids",
                              format_func=lambda value: (
                                  "Kecualikan sesi terputus" if ny else
                                  {"error": "Tolak diskontinuitas", "record": "Catat untuk development"}[value]
                              ))
    settings = dict(strategy=strategy, mode=mode, dataset=dataset, first=first.isoformat() if first else None,
                    last=last.isoformat() if last else None, iteration=iteration, inspection=inspection,
                    fee_bps=fee_bps, id_policy=id_policy, venue=venue)
    if pilot:
        settings["pilot"] = pilot
    return settings, info


def burst_preview(ready):
    columns = ["profile_timeframe", "stop_anchor", "setup_variant", "lookback_hours", "direction", "daily_entry_profile",
               "flow_entry_confirmation", "flow_timeframes", "flow_interpretation",
               "entry_gate", "slope_filter", "price_position_filter", "max_risk_distance_percentile",
               "max_fee_r", "entry_filter",
               "feature_window_minutes", "trailing", "partial_exit", "risk_exit_hours", "position_sizing"]
    preview = pd.DataFrame(ready[:100]).reindex(columns=columns)
    preview["stop_anchor"] = preview["stop_anchor"].map(STOP_ANCHORS)
    preview["flow_interpretation"] = preview["flow_interpretation"].map(FLOW_INTERPRETATION_LABELS)
    preview["slope_filter"] = preview["slope_filter"].map(SLOPE_FILTERS)
    preview["price_position_filter"] = preview["price_position_filter"].map(PRICE_POSITION_FILTERS)
    preview["direction"] = preview["direction"].map(BURST_DIRECTION_LABELS)
    preview["daily_entry_profile"] = preview["daily_entry_profile"].map(DAILY_ENTRY_LABELS)
    preview["RM preset"] = [
        RM_BY_PAIR.get((trail, partial), "Custom").upper() if (trail, partial) != ("none", "none") else "—"
        for trail, partial in zip(preview["trailing"], preview["partial_exit"], strict=True)
    ]
    preview["trailing"] = preview["trailing"].map(TRAILING_LABELS)
    preview["partial_exit"] = preview["partial_exit"].map(PARTIAL_LABELS)
    sizing_names = {config: mode_name for (mode_name, _), config in SIZING_RECIPES.items()}
    preview["position_sizing"] = preview["position_sizing"].map(
        lambda value: "Off" if pd.isna(value) else sizing_names[value],
    )
    preview = preview.rename(columns=VARIATION_LABELS | SHARED_CONTROL_TITLES | {
        "entry_filter": "Min Path Efficiency", "position_sizing": "Varian sizing",
    })
    return preview


def sweep_preview(cases):
    return pd.DataFrame([
        {variation_label(name): variation_value(name, value) for name, value in case.items()}
        for case in cases
    ])


def finish_sweep(settings, info, choices, required, expand, cutoff, preview=sweep_preview):
    preview_col, run_col = st.columns([3, 1])
    run_button = run_col.empty()
    run_key = f"{cutoff}-run"
    if not preview_col.toggle("Pratinjau kombinasi", key=f"{cutoff}-preview"):
        run_button.button("Run", key=run_key, disabled=True, help="Buka pratinjau sebelum menjalankan batch.")
        return
    missing = [SHARED_CONTROL_TITLES.get(name,title) for name,title in required.items() if not choices[name]]
    if missing:
        run_button.button("Run", key=run_key, disabled=True)
        st.warning("Pilih minimal satu opsi untuk " + ", ".join(missing) + ".")
        return
    observe = settings["mode"] == "Observe"
    strategy = settings["strategy"]
    ready, blocked, reasons = expand(choices, observe=observe)
    st.subheader(f"{len(ready):,} siap · {blocked:,} belum didukung")
    if reasons:
        st.table(pd.DataFrame([{"Batas runner": reason, "Kombinasi terdampak": count}
                               for reason, count in reasons.items()]))
    if ready:
        st.dataframe(preview(ready[:100]), hide_index=True, width="stretch")
        if len(ready) > 100:
            st.caption("Pratinjau menampilkan 100 kombinasi pertama.")
    reason = None
    partial = strategy == VOLUME_PROFILE and bool(blocked) and bool(ready)
    if not ready or (blocked and not partial):
        reason = "Sesuaikan pilihan agar ada kombinasi yang bisa dijalankan."
    elif not info:
        reason = "Pilih dataset yang valid di tab Dataset dan periode."
    elif observe and settings["quote_risk"] is None:
        reason = "Isi Risiko tetap per trade (quote) di tab Position sizing."
    else:
        try:
            validate_launch(settings, ready, info)
        except ValueError as error:
            reason = str(error)

    if reason:
        st.info(reason)
    else:
        notice = burst_warmup_notice(settings, ready, info)
        if notice:
            st.info(notice)
    _, busy = run_status()
    if busy:
        st.info("Satu batch GUI sedang aktif.")
    run_label = f"Run {len(ready):,} kombinasi valid" if partial else "Run"
    if run_button.button(run_label, type="primary", key=run_key, disabled=bool(reason) or busy,
                         help=reason or ("Satu batch GUI sedang aktif." if busy else None)):
        try:
            launch_run(settings, ready)
        except (OSError, ValueError, RunBusy) as error:
            st.error(str(error))
        else:
            st.rerun()

    if ready and (not blocked or partial) and settings["first"] and settings["last"] and settings["first"] <= settings["last"]:
        filename = {"burst_breakout": "burst-sweep.json", VWAP: "vwap-sweep.json",
                    VOLUME_PROFILE: "volume-profile-sweep.json",
                    ROLLING_PROFILE: "rolling-volume-profile-sweep.json"}[strategy]
        grid = make_grid(settings, ready)
        st.download_button("Unduh grid" if strategy == VOLUME_PROFILE else "Unduh grid CLI",
                           json.dumps(grid, indent=2), filename, "application/json")
        if not reason and strategy != VOLUME_PROFILE and not settings.get("pilot"):
            module, args = runner_args(settings, info, Path(filename), job_output({"settings": settings, "id": "GANTI_RUN_ID"}))
            with st.popover("Command CLI alternatif"):
                st.caption("Ganti RUN_ID dan sesuaikan path grid, lalu jalankan dari root repo.")
                command = ["python", "-B", "-m", module, *args]
                st.code("& " + " ".join("'" + value.replace("'", "''") + "'" for value in command),
                        language="powershell")


def burst_plan(mode):
    observe = mode == "Observe"
    cutoff = f"plan-{mode}"

    def pick(name, label, options, default, **kwargs):
        return sweep_pills(cutoff, name, label, options, default, **kwargs)

    def toggle_label(value):
        return "On" if value else "Off"

    choices = {}
    setup, flow, filters, risk, size, period = st.tabs(SWEEP_TABS)
    with setup:
        choices["candle"] = pick("candle", "Candle", ["1h"], ["1h"], format_func=str.upper)
        choices["setup"] = pick("setup", "Varian setup", ["a", "b"], ["b"], format_func=str.upper)
        choices["lookback"] = pick("lookback", "Lookback profil", [12, 16, 24], [24], format_func=lambda h: f"{h}H")
        choices["direction"] = st.radio("Direction", list(BURST_DIRECTION_LABELS), horizontal=True,
                                        format_func=BURST_DIRECTION_LABELS.get, key=f"{cutoff}-direction")
    with flow:
        choices["confirmation"] = pick("confirmation", "Flow confirmation", [False, True], [False],
                                       format_func=toggle_label)
        flow_off = True not in choices["confirmation"]
        choices["cadence"] = pick("cadence", "Flow cadence", ["1m_5m", "3m_12m", "5m_10m"], ["1m_5m"],
                                  format_func=lambda value: value.replace("_", "/"), disabled=flow_off)
        choices["interpretation"] = pick("interpretation", "Flow interpretation", list(FLOW_INTERPRETATIONS), ["static"],
                                         format_func=FLOW_INTERPRETATION_LABELS.get, disabled=flow_off)
        choices["gate"] = pick("gate", "Next Gate", [False, True], [False], format_func=toggle_label, disabled=flow_off)
        st.caption("Flow Off memakai print pertama yang memenuhi syarat di candle 1H berikutnya. "
                   "Next Gate dan Flow interpretation berlaku pada varian Flow On.")
    with filters:
        choices["fees"] = pick("fees", "Max fee/R", ["Off", 0.10, 0.20, 0.30], ["Off"],
                               format_func=lambda value: value if value == "Off" else f"{value:.2f}R")
        choices["slope"] = pick("slope", "Slope Filter", list(SLOPE_FILTERS), ["off"],
                                format_func=SLOPE_FILTERS.__getitem__)
        choices["price_position"] = pick("price_position", "Price Position Relative to Indicator",
                                         list(PRICE_POSITION_FILTERS), ["off"],
                                         format_func=PRICE_POSITION_FILTERS.__getitem__)
        choices["distance"] = pick("distance", "Max risk distance", ["Off", *RISK_DISTANCE_PERCENTILES], ["Off"],
                                   format_func=lambda value: value if value == "Off" else f"P{value}")
        choices["path"] = pick("path", "Min Path Efficiency", ["Off", "path_p15", "path_p10", "path_p5", "path_p2", "path_p1"],
                               ["Off"], format_func=lambda value: value.removeprefix("path_").upper() if value != "Off" else value)
    with risk:
        choices["stop"] = pick("stop", "Stop Loss", list(STOP_ANCHORS.values()), ["POC"])
        st.caption("Stop awal diambil dari profil setup. Pada Flow On, sentuhan POC tetap membatalkan konfirmasi.")
        choices["hold"] = pick("hold", "Max Holding Period", HOLD_HOURS, [24], format_func=lambda h: f"{h}H")
        if any(f"{cutoff}-{name}" not in st.session_state for name in ("trailing", "partial", "presets")):
            sync_exit_controls(cutoff)
        trailing_slot, tp_slot = st.columns(2)
        trailing_slot.pills("Trailing", list(TRAILING_LABELS), format_func=TRAILING_LABELS.get,
                            selection_mode="multi", key=f"{cutoff}-trailing",
                            on_change=sync_exit_controls, args=(cutoff, "components"))
        tp_slot.pills("Partial TP", list(PARTIAL_LABELS), format_func=PARTIAL_LABELS.get,
                      selection_mode="multi", key=f"{cutoff}-partial",
                      on_change=sync_exit_controls, args=(cutoff, "components"))
        st.pills("RM preset", list(RM), format_func=str.upper, selection_mode="multi", key=f"{cutoff}-presets",
                 on_change=sync_exit_controls, args=(cutoff, "presets"))
        choices["exit_pairs"] = st.session_state[f"{cutoff}-exit-pairs"]
        st.caption(f"{len(choices['exit_pairs'])} pasangan exit. Pilihan manual menyilangkan Trailing dan Partial TP. "
                   "Klik preset untuk menambah atau melepas pasangannya. Stop Loss dan Max Hold wajib dipilih.")
        choices["daily_entry_profile"] = pick(
            "daily_entry_profile", "Batas trade harian", list(DAILY_ENTRY_PROFILES),
            ["1x"], format_func=DAILY_ENTRY_LABELS.get,
        )
    with size:
        sizing_settings=sweep_position_sizing("burst_breakout",mode,cutoff)
        choices["sizing"] = pick("sizing", "Varian sizing", list(SIZING), ["Off"])
        st.caption("Off memakai risiko standar 1% per trade untuk Backtest. Isi risiko quote tetap di tab Position sizing.")
        active_sizing = {group for mode_name in choices["sizing"] for group in SIZING[mode_name]}
        for group, fields in SIZING_FIELDS.items():
            if group not in active_sizing:
                continue
            st.markdown(f"**{group}**")
            columns = st.columns(len(fields))
            for column, (name, (label, options)) in zip(columns, fields.items(), strict=True):
                with column:
                    choices[name] = pick(name, label, list(options), [next(iter(options))], format_func=options.get)
            if group == "Dynamic sizing":
                st.caption("Flow On mendukung Static dan Static || Price Persistence. "
                           "Boost hanya saat cadence terpilih menunjukkan initiative tanpa exhaustion. "
                           "Flow Off memakai Window fitur Direct Entry di tab Order flow.")
            else:
                st.caption("Limit add dipasang di +2R setelah harga melewati level itu, lalu menunggu retracement. "
                           "SL, Max Hold, dan Partial TP diproses lebih dulu. Berlaku untuk Trailing Off, X, atau Y.")
    if False in choices["confirmation"] and (
        any(value != "Off" for value in choices["path"]) or "Dynamic sizing" in active_sizing
    ):
        with flow:
            choices["feature_window_minutes"] = pick(
                "feature_window_minutes", "Window fitur Direct Entry", list(DIRECT_FEATURE_WINDOWS),
                [5], format_func=lambda window: f"{window}m",
            )
    with period:
        settings, info = sweep_dataset("burst_breakout", mode, cutoff)
        settings.update(sizing_settings)

    sweep_option_tooltips(cutoff, BURST_TIPS)
    required = {
        "candle": "Candle", "setup": "Varian setup", "lookback": "Lookback profil", "confirmation": "Flow confirmation",
        "stop": "Stop Loss", "hold": "Max Holding Period", "slope": "Slope Filter",
        "price_position": "Price Position Relative to Indicator",
        "distance": "Max risk distance", "fees": "Max fee/R", "path": "Min Path Efficiency",
        "sizing": "Varian sizing", "daily_entry_profile": "Batas trade harian",
    }
    for mode_name in choices["sizing"]:
        required.update({name: label for name, (label, _) in sizing_fields(mode_name).items()})
    if True in choices["confirmation"]:
        required.update(cadence="Flow cadence", interpretation="Flow interpretation", gate="Next Gate")
    if "feature_window_minutes" in choices:
        required["feature_window_minutes"] = "Window fitur Direct Entry"
    finish_sweep(settings, info, choices, required, burst_cases, cutoff, burst_preview)




VP_OPTION_TIPS = {
    **{name: {option["value"]: option["help"] for option in field["alternatives"]}
       for name, field in VP_FILTER_FIELDS.items()},
    "candle_timeframe": {
        "aggtrades": "Gunakan urutan transaksi untuk touch. Aturan open/close candle dan Next candle tidak aktif.",
        **{clock: f"Gunakan candle {clock.upper() if clock.endswith('h') else clock} pada grid UTC. "
                  "Aturan open/close candle dan Next candle tersedia."
           for clock in ("30m", "1h", "2h", "4h")},
    },
    "profile_window": {
        "previous_ny_24h": "Gunakan transaksi sejak 09:30 NY kemarin sampai tepat sebelum 09:30 NY hari ini. Lookback v31.",
        "pre_ny": "Gunakan transaksi hari ini dari 01:30 NY sampai tepat sebelum 09:30 NY.",
    },
    "open_location": {
        "inside": "Sesi lolos jika VAL < NY open < VAH.",
        "outside_inclusive": "Sesi lolos jika NY open ≤ VAL atau ≥ VAH. Termasuk open tepat di batas atau di luar seluruh range profil.",
        "both": "Izinkan semua lokasi NY open dan jalankan cabang yang sesuai untuk sesi tersebut.",
    },
    "outside_route": {
        "wait": "Mulai menunggu batas yang dipilih, lalu evaluasi Pola setup. Ini jalur v31.",
        "direct": "Setup siap pada print NY open. Di VAH atau lebih tinggi, rencanakan short ke POC. Di VAL atau lebih rendah, rencanakan long.",
    },
    "boundary_selection": {
        "first": "Kunci batas pertama yang disentuh. VAH untuk short, VAL untuk long.",
        "favored": "Pada sisi open terhadap POC. Open di bawah POC menunggu VAL, open di atas POC menunggu VAH.",
        "adverse": "Pada sisi seberang open terhadap POC. Open di bawah POC menunggu VAH, open di atas POC menunggu VAL.",
    },
    "setup_pattern": {
        "first_touch": "Cari transaksi pertama yang menyentuh atau melintasi batas terpilih. Aturan close candle, bila aktif, menunggu candle tutup.",
        "second_touch": "Kontak pertama → pullback sesuai aturan → kontak kedua di batas yang sama.",
        "first_push": "Tunggu candle selesai. Body open–close harus mencakup batas dan ada sentuhan atau crossing dari transaksi.",
        "second_push": "First push → candle pullback terpisah → retest batas yang sama dengan body final.",
        "second_push_intrabar": "First push → candle pullback terpisah → body yang sedang terbentuk mencapai batas yang sama. Candle close harus Bebas.",
    },
    "candle_open_rule": {
        "any": "Harga pembuka candle boleh berada di sisi mana pun.",
        "inside": "Open candle harus di sisi batas menuju POC. Di bawah VAH untuk short, di atas VAL untuk long.",
        "outside": "Open candle harus di sisi batas menjauhi POC. Di atas VAH untuk short, di bawah VAL untuk long.",
    },
    "candle_close_rule": {
        "any": "Close candle boleh berada di sisi mana pun. Pola body final tetap menunggu candle selesai.",
        "inside": "Close final harus di sisi batas menuju POC. Di bawah VAH untuk short, di atas VAL untuk long.",
        "outside": "Close final harus di sisi batas menjauhi POC. Di atas VAH untuk short, di bawah VAL untuk long.",
    },
    "pullback_rule": {
        "inside_closer": "Candle pullback harus close di antara VAL dan VAH, lebih dekat ke POC daripada kontak pertama atau close first push.",
        "half_touch": "Harus menyentuh titik tengah antara batas dan POC. Pada second push, candle pullback juga harus close di dalam VA dan lebih dekat ke POC.",
        "half_close": "Close candle pullback harus mencapai atau melewati titik tengah menuju POC. Pada second push, close juga harus di dalam VA dan lebih dekat ke POC.",
    },
    "flow_enabled": {
        False: "Gunakan salah satu pilihan Entry execution langsung setelah setup siap.",
        True: "Tunggu sinyal order flow setelah setup siap. Dataset perlu kolom is_buyer_maker.",
    },
    "entry_timing": {
        "on_setup": "Untuk setup berbasis transaksi, gunakan print saat setup siap. Untuk setup saat candle close, gunakan print pertama sejak batas close.",
        "next_print": "Tunggu aggregate trade berikutnya setelah setup berbasis transaksi, walaupun milidetiknya sama. Setelah candle close, gunakan print pertama sejak batas close.",
        "next_candle": "Jika setup siap intrabar, tunggu awal candle UTC berikutnya. Jika sudah siap saat close, gunakan print pertama sejak batas close.",
    },
    "order_flow_signal": {
        "cvd": "Tunggu print setelah setup yang menunjukkan akumulasi net buy dari NY open untuk long atau net sell untuk short. Fill pada print berikutnya.",
        "delta15": "Tunggu penutupan interval 15m setelah setup. Tekanan agresif menuju batas harus melemah pada tiga interval lengkap sementara harga masih bergerak ke arah batas.",
    },
    "poc_before_entry": {
        "allow": "Lanjutkan evaluasi fill walau POC sempat tersentuh. POC harus tetap berada di sisi target dari harga fill.",
        "cancel": "Batalkan kandidat jika POC tersentuh atau dilintasi sejak kontak setup terakhir hingga calon fill, termasuk wick setelah kontak.",
    },
    "entry_filter": {
        "off": "Setiap kandidat yang lolos Setup lanjut tanpa syarat jarak tambahan.",
        "distance": "Calon fill hanya lolos jika jarak entry aktual ke POC mencapai ambang yang dipilih.",
        "union": "Calon fill lolos jika jarak mencapai ambang ATAU NY open berada di luar VA, termasuk tepat di VAL/VAH. Setup tetap berlaku.",
    },
    "distance": {
        distance: f"Calon fill memenuhi syarat jarak jika |POC − entry aktual| ÷ entry aktual × 100% ≥ {distance:g}%."
        for distance in VP_DISTANCES
    },
    "reward": {
        rr: f"Target tetap POC. Jarak stop dari entry adalah jarak entry ke POC dibagi {rr:g}."
        for rr in VP_REWARDS
    },
    "boost": {
        "none": "Gunakan sizing dasar sesuai mode.",
        "location": "Naikkan risiko jika NY open berada di luar VA, termasuk tepat di VAL atau VAH.",
        "atr_high": "Naikkan risiko jika ATR% SMA 30 hari di atas P66⅔ dari delapan bulan sebelumnya. Ambang diperbarui tiap dua bulan.",
        "location_and_atr": "Naikkan risiko jika NY open di luar VA DAN ATR% berada di regime tinggi.",
    },
    "multiplier": {
        value: f"Kalikan risiko dasar dengan {value:g} saat kondisi boost terpenuhi. Batas notional tetap berlaku."
        for value in VP_MULTIPLIERS
    },
}

def volume_profile_plan(mode):
    scope = f"plan-{VOLUME_PROFILE}-{mode}"
    observe = mode == "Observe"
    setup, flow, filters, risk, size, period = st.tabs(SWEEP_TABS)
    choices, required, hover = {}, {}, {}

    def pick(name, label, options, default, *, format_func=str, help=None):
        descriptions = VP_OPTION_TIPS[name]
        hover[name] = [descriptions[value] for value in options]
        detail = "\n".join(f"- **{format_func(value)}** · {descriptions[value]}" for value in options)
        choices[name] = sweep_pills(scope, name, label, options, default, format_func=format_func,
                                    help=f"{help}\n\n{detail}" if help else detail)
        required[name] = label

    def variant(name, default, options=None, help=None):
        labels = VP_SETUP_VALUES[name]
        pick(name, VP_SETUP_LABELS[name], list(labels) if options is None else options,
             default, format_func=labels.get, help=help)

    with setup:
        variant("candle_timeframe", ["aggtrades"], help="Candle agregasi mengikuti grid UTC.")
        candles = any(value != "aggtrades" for value in choices["candle_timeframe"])
        pick("profile_window", "Lookback profile", list(VP_PROFILE_WINDOWS), ["previous_ny_24h"],
             format_func=VP_PROFILE_WINDOWS.get, help="Semua waktu NY. Profil dibekukan pada 09:30.")
        variant("open_location", ["outside_inclusive"], VP_OPEN_LOCATIONS,
                help="Di dalam: VAL < open < VAH. Di luar: open ≤ VAL atau open ≥ VAH.")
        if any(value != "inside" for value in choices["open_location"]):
            variant("outside_route", ["wait"], help="Cabang langsung membentuk kandidat dari NY open menuju POC.")
        else:
            choices["outside_route"] = ["wait"]
        direct_only = (choices["open_location"] == ["outside_inclusive"]
                       and choices["outside_route"] == ["direct"])
        if not direct_only:
            variant("boundary_selection", ["favored"],
                    help="Favored memilih batas pada sisi open terhadap POC. Adverse memilih batas di sisi seberang.")
            patterns = list(VP_SETUP_VALUES["setup_pattern"]) if candles else ["first_touch", "second_touch"]
            variant("setup_pattern", ["first_touch"], patterns,
                    help="Touch memakai transaksi. Push memakai body candle. Pola hanya menentukan kesiapan setup.")
        else:
            choices["boundary_selection"] = ["favored"]
            choices["setup_pattern"] = ["first_touch"]
        if candles and not direct_only:
            variant("candle_open_rule", ["any"])
            variant("candle_close_rule", ["any"], help="Sisi diukur terhadap batas yang dipilih. Aturan close menunggu candle selesai.")
        else:
            choices["candle_open_rule"] = choices["candle_close_rule"] = ["any"]
        if any(pattern.startswith("second") for pattern in choices["setup_pattern"]):
            variant("pullback_rule", ["half_touch"], None if candles else ["half_touch"])
        else:
            choices["pullback_rule"] = ["half_touch"]
        st.caption("50 bin · VA 70% · sesi NY09:30 sampai NY09:30 berikutnya.")
    with flow:
        pick("flow_enabled", "Gunakan konfirmasi order flow", [False, True], [False],
             format_func=lambda value: "On" if value else "Off")
        choices["entry_timing"] = []
        choices["order_flow_signal"] = []
        if False in choices["flow_enabled"]:
            timings = ["on_setup", "next_print", "next_candle"] if candles else ["on_setup", "next_print"]
            variant("entry_timing", ["on_setup"], timings,
                    help="Setup berbasis transaksi: next print menunggu ID berikutnya. "
                         "Next candle menunggu batas UTC berikutnya. Setelah konfirmasi close, keduanya memakai print pertama candle berikutnya.")
        if True in choices["flow_enabled"]:
            variant("order_flow_signal", ["cvd"], ["cvd", "delta15"],
                    help="Sinyal dihitung setelah setup siap. CVD memakai transaksi, Delta 15m memakai interval selesai.")
        variant("poc_before_entry", ["allow"], help="Batalkan bila TP POC sudah disentuh atau dilintasi setelah kontak setup terakhir hingga calon fill.")
    with filters:
        def filter_pick(name, default):
            field = VP_FILTER_FIELDS[name]
            labels = {option["value"]: option["label"] for option in field["alternatives"]}
            pick(name, field["gui_title"], list(labels), default, format_func=labels.get)

        for name in ("max_fee_r", "max_fee_tp", "tp_atr_band", "ema_endpoint_filter"):
            filter_pick(name, [VP_FILTER_FIELDS[name]["default"]])
        filter_pick("distance_filter", [1.0])
        filter_pick("location_filter", [False])
        if any(value is not None for value in choices["distance_filter"]) and True in choices["location_filter"]:
            filter_pick("filter_operator", ["and"])
            st.caption("AND dan OR yang dipilih bersama menjadi job terpisah. "
                       "Untuk membandingkan keduanya, gunakan Di dalam OR di luar VA di Setup.")
        else:
            choices["filter_operator"] = ["and"]
        filter_pick("retry_failed_candidate", [False])
        st.caption("Filter biaya, TP/ATR dan EMA yang aktif harus seluruhnya lolos. EMA memakai 200 titik terakhir candle 1H selesai.")
        st.caption("Lokasi di Setup disaring lebih dulu. Syarat lokasi di sini dapat digabung dengan jarak melalui AND atau OR.")
    with risk:
        pick("reward", "Reward:risk", VP_REWARDS, [1.0], format_func=lambda x: f"{x:g}:1",
             help="TP tetap di POC. Jarak SL sama dengan jarak ke POC dibagi rasio.")
        field = VP_FILTER_FIELDS["session_entry_profile"]
        labels = {option["value"]: option["label"] for option in field["alternatives"]}
        pick("session_entry_profile", field["gui_title"], list(labels), ["1x"], format_func=labels.get)
        st.caption("Posisi yang masih terbuka ditutup pada print terakhir sebelum sesi NY berikutnya.")
    with size:
        sizing_settings=sweep_position_sizing(VOLUME_PROFILE,mode,scope)
        pick("boost", "Kondisi boost", ["none"] if observe else list(VP_BOOSTS), ["none"],
             format_func=VP_BOOSTS.get)
        if any(value != "none" for value in choices["boost"]):
            pick("multiplier", "Pengali risiko", VP_MULTIPLIERS, [1.5, 2.0], format_func=lambda x: f"{x:g}×")
            st.caption("ATR tinggi: ATR% SMA 30 hari, di atas P66⅔ dari delapan bulan sebelumnya, diperbarui tiap dua bulan.")
        else:
            choices["multiplier"] = []
        if observe:
            st.caption("Observe mengukur hasil dengan risiko quote tetap.")
    with period:
        settings, info = sweep_dataset(VOLUME_PROFILE, mode, scope)
        settings.update(sizing_settings)
    sweep_option_tooltips(scope, hover)
    finish_sweep(settings, info, choices, required, volume_profile_cases, scope)


def rolling_profile_plan(mode):
    scope = f"plan-{ROLLING_PROFILE}-{mode}"
    choices, required = {}, {}
    tabs = dict(zip(SWEEP_TABS, st.tabs(SWEEP_TABS)))
    stop_controls = {"stop_buffer_fraction": "profile", "reward_risk": "reward_risk",
                     "minimum_stop_to_target": "attempt_extreme_minimum",
                     "min_extreme_stop_to_target": "attempt_extreme"}
    fields=sorted(ROLLING_CATALOGUE["fields"],key=lambda f: (
        SWEEP_TABS.index(f["tab"]),
        (RISK_CONTROL_ORDER if f["tab"]=="Risk management" else
         FILTER_CONTROL_ORDER if f["tab"]=="Filter entry" else {}).get(f["id"],50)))
    for field in fields:
        modes = choices.get("entry_mode", ["touch"])
        extreme_only = modes == ["extreme"]
        if extreme_only and field["id"] in ("recent_bars", "confirmation_hours", "max_poc_distance", "horizon_hours"):
            choices[field["id"]] = [field["default"]]
            continue
        stop_method = stop_controls.get(field["id"])
        if stop_method is not None and stop_method not in choices.get("stop_mode", []):
            choices[field["id"]] = [field["default"]]
            continue
        labels = {option["value"]: option["label"] for option in field["alternatives"]}
        default = field["default"]
        if field["id"] == "stop_mode":
            allowed = {"profile", "reward_risk"}
            if "extreme" in modes:
                allowed.update(("attempt_extreme", "attempt_extreme_minimum"))
            if extreme_only:
                allowed.remove("profile")
            labels = {key: label for key, label in labels.items() if key in allowed}
            if extreme_only:
                default = "attempt_extreme"
        if field["id"] == "target_mode" and extreme_only:
            default = "opposite_va"
        with tabs[field["tab"]]:
            widget_scope = scope
            if field["id"] in ("target_mode", "stop_mode") or stop_method is not None:
                widget_scope += "-extreme" if extreme_only else "-legacy"
            choices[field["id"]] = sweep_pills(widget_scope, field["id"], field["gui_title"],
                list(labels), [default], format_func=labels.get, help=field.get("help"))
        required[field["id"]] = field["gui_title"]
    if "extreme" in choices.get("entry_mode", []):
        with tabs["Setup"]:
            st.caption("Extreme: setelah uji ekstrem, tunggu candle melintasi batas VA dan tutup di dalam VA. Long close > open, short close < open. Entry pada candle berikutnya.")
    with tabs["Filter entry"]:
        st.caption("Fee/R membagi estimasi biaya dengan risiko awal dan memakai harga entry sebagai estimasi exit. Fee/TP memakai harga target untuk estimasi exit dan membandingkan biaya dengan potensi profit.")
    with tabs["Risk management"]:
        st.caption("Reward:Risk menghitung jarak stop dari entry ke target yang dipilih. TP dan SL tetap setelah entry.")
    with tabs["Position sizing"]:
        sizing_settings=sweep_position_sizing(ROLLING_PROFILE,mode,scope)
        st.caption("Observe memakai risiko quote tetap. Backtest memakai persentase ekuitas berjalan dengan batas notional dari leverage maksimum.")
    with tabs["Dataset dan periode"]:
        settings, info = sweep_dataset(ROLLING_PROFILE, mode, scope)
        settings.update(sizing_settings)
    expand = partial(rolling_profile_cases, catalogue=ROLLING_CATALOGUE)
    finish_sweep(settings, info, choices, required, expand, scope)


def vwap_plan(mode):
    scope = f"plan-{VWAP}-{mode}"
    setups, flow, filters, risk, size, period = st.tabs(SWEEP_TABS)
    choices, required = {}, {}

    def pick(name, label, options, default, **kwargs):
        choices[name] = sweep_pills(scope, name, label, options, default, **kwargs)
        required[name] = label

    with setups:
        pick("candle", "Candle", VWAP_CANDLES, ["8h"], format_func=str.upper)
        options = list(VWAP_MODES) if mode == "Observe" else ["base", "retest"]
        pick("setup", "Varian setup", options, ["base"], format_func=VWAP_MODES.get)
        pick("anchor", "Anchor VWAP", list(VWAP_ANCHORS), ["week"], format_func=VWAP_ANCHORS.get)
        pick("sd", "Band σ", [1, 1.5, 2, 3], [2], format_func=lambda x: f"{x:g}σ")
    with flow:
        if "base" in choices["setup"]:
            pick("flow", "Order flow entry", list(VWAP_FLOW), ["off"], format_func=VWAP_FLOW.get)
        else:
            choices["flow"] = []
            st.caption("Flow mengikuti varian setup.")
    with filters:
        if "base" in choices["setup"]:
            pick("er", "Max Efficiency Ratio harian", ["off", 0.30], ["off"],
                 format_func=lambda x: "Off" if x == "off" else f"{x:.2f}")
            choices["er"] = [None if value == "off" else value for value in choices["er"]]
        else:
            choices["er"] = []
            st.caption("Filter ER tersedia pada setup Band touch.")
    with risk:
        st.caption("TP di VWAP saat sinyal · SL simetris 1:1.")
    with size:
        sizing_settings=sweep_position_sizing(VWAP,mode,scope)
        st.caption("Risiko quote tetap pada Observe. Backtest memakai fraksi ekuitas dengan batas leverage.")
    with period:
        settings, info = sweep_dataset(VWAP, mode, scope)
        settings.update(sizing_settings)
        st.caption("Runner memakai minggu UTC lengkap untuk anchor mingguan, atau bulan UTC lengkap untuk anchor bulanan dan harian.")
        if mode == "Observe" and settings["id_policy"] == "record":
            settings["vwap_segment_source"] = st.checkbox("Pisahkan sumber saat ada gap ID",
                key=f"{scope}-segment", help="Tersedia untuk Micro breakout dan Burst flow raw-print.")
    finish_sweep(settings, info, choices, required, vwap_cases, scope)


def volume_profile_history(mode):

    with st.expander("Variasi historis · Mean Reversion by Volume Profile", expanded=False):
        st.caption("Pilih satu studi untuk melihat definisi dan hasil yang sudah tersimpan.")
        for category, tab in zip(VP_HISTORY, st.tabs(list(VP_HISTORY)), strict=True):
            with tab:
                studies = VP_HISTORY[category]
                study = st.selectbox("Studi", studies, format_func=lambda name, labels=studies: f"{labels[name]} · {name}",
                                     key=f"vp-{mode}-{category}")
                folder = VP_RUNS / study
                st.code(str(folder), language="text")
                notes = next((folder/name for name in ("FINDINGS.md", "REPORT.md", "DEFINITIONS.md", "DESIGN.md")
                              if (folder/name).is_file()), None)
                if notes:
                    with st.expander("Baca catatan studi"):
                        st.markdown(notes.read_text(encoding="utf-8-sig"))
                else:
                    st.caption("Bukti studi: " + ", ".join(path.name for path in sorted(folder.glob("*.csv"))))
        st.caption("Uji sizing order flow di percakapan: pre-touch dan dorongan awal. Keduanya belum menjadi preset v31.")

def show_history(rows, indices, mode, strategy, scope):
    subset = [rows[idx] for idx in indices]
    fields = sorted({"config:direction"} | {key for row in subset for key in row if key.startswith("config:")})
    # Preserve the distinction between a present null (Off where defined) and an absent field.
    frame = (pd.DataFrame(subset, index=indices) if subset else
             pd.DataFrame(columns=[*LABELS, *TAIL_METRICS, *fields, "path"]))
    if "config:capital_add" in frame:
        for field in ADD_METRICS:
            if field not in frame:
                frame[field] = None
        frame["add_cancel_reasons"] = [
            " · ".join(f"{ADD_REASON_LABELS.get(reason, reason)} ×{count}" for reason, count in
                       sorted(row.get("add_cancel_reasons", {}).items())) or None
            for row in subset
        ]
    for field in fields:
        frame[field] = pd.Series(
            [variation_value(field.removeprefix("config:"), row[field]) if field in row else None for row in subset],
            index=indices, dtype=object,
        )
    filtered, variations = choose_variations(frame, variation_groups(fields, strategy), strategy, scope)
    base_filters = choose_filters(frame, scope)
    matching = filtered.index.intersection(base_filters.index)
    selected = result_table(frame.loc[matching], fields, variations, mode, scope)
    if selected is not None:
        try:
            show_detail(rows[selected], mode)
        except (OSError, ValueError, TypeError, KeyError) as error:
            st.warning(f"Detail belum dapat dibaca. {error}")
    return matching


def main():
    st.set_page_config(page_title="Golden Goose Research", layout="wide")
    st.title("Golden Goose Research")
    if st.sidebar.button("Muat ulang histori"):
        load_catalog.clear()
        load_run_catalog.clear()

    # shortcut: cache the compact inventory in memory, add a disk index when JSON scans become slow.
    snapshots = []
    paths = [*MODELS.glob("*/runs/*/run.json"), *VP_RUNS.glob("*/audit.json")]
    for path in sorted(paths):
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        progress = path.with_name("progress.json")
        revision = progress.stat().st_mtime_ns if progress.exists() else 0
        snapshots.append((str(path), stat.st_mtime_ns, stat.st_size, revision))
    rows, skipped = load_catalog(tuple(snapshots))
    if skipped:
        with st.expander(f"{len(skipped)} receipt belum dapat dibaca"):
            st.write(skipped)
    strategies = sorted({row["strategy"] for row in rows} | set(SWEEP_STRATEGIES))
    strategy_col, mode_col = st.columns(2)
    strategy = strategy_col.selectbox("Strategi", strategies, format_func=lambda name: ROLLING_CATALOGUE["strategy_title"] if name == ROLLING_PROFILE else name.replace("_", " ").title())
    mode = mode_col.radio("Mode", ["Observe", "Backtest"], horizontal=True)
    show_run_status(strategy, mode)
    plans = {"burst_breakout": burst_plan, VOLUME_PROFILE: volume_profile_plan, VWAP: vwap_plan, ROLLING_PROFILE: rolling_profile_plan}
    with st.expander("Konfigurasi Sweep"):
        if strategy in plans:
            plans[strategy](mode)
        else:
            st.caption("Strategi ini memiliki histori. Konfigurasi sweep GUI belum tersedia.")
    phase = "observation" if mode == "Observe" else "backtest"
    visible = [row for row in rows if row["phase"] == phase and row["strategy"] == strategy]
    scope = f"{mode}-{strategy}"
    batch_rows = {}
    for idx, row in enumerate(visible):
        batch_rows.setdefault(row["path"], []).append(idx)
    batches = {
        path: f"{Path(path).parent.name} · {len(batch_rows[path]):,} hasil"
        for path in sorted(batch_rows, key=lambda path: (
            visible[batch_rows[path][0]]["created"] or "", path,
        ), reverse=True)
    }
    batch_col, table_col = st.columns([3, 1], vertical_alignment="bottom")
    batch = batch_col.selectbox("Batch run", [*batches, ""],
                                format_func=lambda path: batches.get(path, "Semua batch"), key=f"{scope}-batch")
    show_batch_chart(visible, mode, scope, batches, batch)
    matching = batch_rows[batch] if batch else list(range(len(visible)))
    if table_col.toggle("Tampilkan tabel histori", value=True, key=f"{scope}-show-table"):
        table_scope = f"{scope}-{sha256(batch.encode()).hexdigest()[:12]}" if batch else scope
        matching = show_history(visible, matching, mode, strategy, table_scope)
    show_analysis(visible, matching, mode, scope, batches, batch)
    if strategy == VOLUME_PROFILE:
        volume_profile_history(mode)


if __name__ == "__main__":
    main()
