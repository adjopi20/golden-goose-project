"""Read-only inventory of saved research run artifacts."""

from collections import Counter
import csv
import json
from math import isfinite
from pathlib import Path

import pyarrow.parquet as pq
from model_development.research_storage import read_batch, checkpoint_records


MODELS = Path(__file__).resolve().parent / "models"

METRICS = {
    "trade_count": "Trade ditutup",
    "total_r": "Net R",
    "expectancy_r": "Expectancy net R/trade",
    "net_pnl_after_fees_slippage": "Net P&L",
    "gross_pnl_before_fees_slippage": "Gross P&L",
    "total_fees": "Fee",
    "profit_factor": "PF net (uang)",
    "profit_factor_r": "PF net (R)",
    "win_rate": "Win rate net",
    "gross_win_rate": "Win rate gross",
    "longest_loss_streak": "Loss streak maksimum",
}
TAIL_METRICS = {
    "tail_trades": "Jumlah trade tail (net ≥5R)",
    "tail_net_R": "Net R dari trade tail (net ≥5R)",
}
OBSERVE_METRICS = {
    "complete_train_windows": "Train window lengkap",
    "positive_train_windows": "Train window positif",
}
BACKTEST_METRICS = {
    "return_geometric": "Return majemuk",
    "final_equity": "Ekuitas akhir",
    "max_drawdown": "Max DD posisi tertutup",
    "sharpe": "Sharpe",
    "sortino": "Sortino",
    "positive_quarters": "Kuartal positif",
    "quarters": "Jumlah kuartal",
    "positive_quarter_ratio": "Rasio kuartal positif",
    "median_quarter_r": "Median net R per kuartal",
    "worst_quarter_r": "Net R kuartal terburuk",
}


ADD_METRICS = {
    "add_placed": "Limit add terpasang",
    "add_filled": "Add terisi",
    "add_cancelled": "Add batal",
    "add_entry_vwap": "Harga fill add (VWAP)",
    "add_exit_vwap": "Harga keluar add (VWAP)",
    "add_resting": "Limit add menunggu",
    "add_net_pnl": "Net P&L add ditutup",
}


def read_receipt(path):
    record = read_batch(path)
    if (path.parent.parent.parent.name == "mean_reversion_with_rolling_volume profile"
            and record.get("protocol") == "global_observe_v3"):
        return rolling_profile_receipt(path, record)
    if path.name != "audit.json":
        return record
    # v31 stores one audited summary and a separate account ledger, with no run.json.
    if record.get("status") != "passed" or not (record.get("raw_pass_completed") or record.get("replay_source")):
        return {}
    snapshot = json.loads(path.with_name("config_snapshot.json").read_text(encoding="utf-8-sig"))
    rules = snapshot["rules"]
    if rules["version"] != "frozen_sizing_v31":
        return {}
    jobs = []
    with path.with_name("summary.csv").open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            def metric(name, unit=1):
                return float(row[name]) / unit if row.get(name) else None

            condition = {"none": "Off", "location": "Open di luar VA", "atr_high": "ATR tinggi",
                         "location_and_atr": "Open di luar VA AND ATR tinggi"}[row["condition"]]
            config = dict(
                setup_variant="Open relatif terhadap POC · first selected edge",
                profile_window="previous_ny_24h", profile_bins=rules["profile_bins"],
                value_area_pct=100*rules["value_area_fraction"], flow_entry_confirmation=False,
                entry_filter_preset={"intersection": "Irisan (AND)", "union": "Gabungan (OR)"}[row["parent"]],
                min_target_distance_pct=rules["distance_min_pct"], reward_risk=rules["reward_risk"],
                position_exit="NY open berikutnya", stop_anchor="Symmetric", target_anchor="POC",
                boost_condition=condition, risk_multiplier=float(row["multiplier"]),
                start_date=row["first_session"], end_date=row["last_session"], direction="both",
            )
            ret = metric("net_account_return_pct", 100)
            ident = f"{row['symbol']}::{row['scenario']}"
            jobs.append(dict(job_id=ident, instrument=row["symbol"], pnl_unit="Equity relatif",
                             status="complete", model_config=config,
                             execution=dict(initial_equity=1, risk_fraction=rules["normal_risk_fraction"],
                                            fee_bps=rules["fee_bps_per_side"], max_leverage=rules["max_notional_equity"]),
                             metadata={"accounts": [dict(portfolio_id=ident, metrics=dict(
                                 trade_count=int(row["trades"]), total_r=metric("total_net_r"),
                                 expectancy_r=metric("mean_net_r"), max_drawdown=metric("max_closed_dd_pct", 100),
                                 return_geometric=ret, final_equity=1 + ret,
                                 gross_win_rate=metric("gross_wr_pct", 100), win_rate=metric("net_wr_pct", 100),
                                 profit_factor_r=metric("profit_factor_net_r")))]}))
    return dict(phase="backtest", run_id=path.parent.name, status="complete", jobs=jobs,
                replay_source=record.get("replay_source"), raw_pass_completed=record.get("raw_pass_completed"))


def rolling_profile_receipt(path, record):
    """Adapt raw Observe in memory; retain the runner's receipt and ledger bytes."""
    from model_development.phase_2.lifecycle_output import observation_metrics
    import pandas as pd

    run = dict(record, phase="observation", jobs=[])
    closed = None
    if record.get("status") == "complete" and path.with_name("trades.parquet").is_file():
        closed = pq.read_table(path.with_name("trades.parquet"),
                               filters=[("record_type", "=", "closed_trade")]).to_pandas()
    for original in record.get("jobs", []):
        job = dict(original)
        ident = job["configuration_id"]
        config = dict(job["configuration"])
        window = config.pop("observation_window")
        config.update(start_date=pd.Timestamp(window["effective_start_utc"]).date().isoformat(),
                      end_date=(pd.Timestamp(window["effective_end_exclusive_utc"]) - pd.Timedelta(days=1)).date().isoformat())
        metrics = {}
        if record.get("status") == "complete" and path.with_name("trades.parquet").is_file():
            records = closed.loc[closed.configuration_id.eq(ident) & closed.instrument.eq(job["instrument"])].rename(
                columns={"net_pnl": "pnl", "gross_pnl": "gross_pnl_before_costs", "net_R": "r"}).to_dict("records")
            metrics = observation_metrics(records)
        elif record.get("status") == "complete":
            job["status"] = "incomplete"
            run["status"] = "incomplete"
        job.update(job_id=ident, model_config=config, pnl_unit=job["instrument"][-4:],
                   metadata=dict(accounts=[dict(portfolio_id=ident, metrics=metrics)]))
        run["jobs"].append(job)
    return run


def entries(run):
    for job in run.get("jobs") or [{}]:
        if run.get("storage_format") and not job:
            continue
        if job.get("status") == "pending" and not (job.get("metadata") or {}).get("accounts"):
            continue
        receipt = job.get("metadata") or ({} if run.get("orchestration") else run)
        for account in receipt.get("accounts") or [job]:
            yield job, receipt, account


def configuration(job, receipt):
    return job.get("model_config", receipt.get("requested_model_config")) or {}


def saved_variations(config, receipt, strategy):
    values = dict(config)
    if strategy == "burst_breakout" and type(values.get("ema_slope_filter")) is bool:
        values.setdefault("slope_filter", "ema200" if values.pop("ema_slope_filter") else "off")
    direction = values.get("direction")
    if isinstance(direction, str):
        values["direction"] = {
            "long_only": "long", "short_only": "short", "long_and_short": "both",
        }.get(direction.lower(), direction.lower())
    elif strategy == "burst_breakout" and "direction" not in values and type(values.get("long_only")) is bool:
        values["direction"] = "long" if values.pop("long_only") else "both"
    if strategy == "burst_breakout" and "daily_entry_profile" not in values:
        legacy_limit = values.get("one_entry_per_utc_day", receipt.get("one_entry_per_utc_day"))
        if type(legacy_limit) is bool:
            values["daily_entry_profile"] = "1x" if legacy_limit else "unlimited"
    if strategy == "burst_breakout" and receipt.get("stop_basis") == "frozen_profile_poc":
        values.setdefault("stop_anchor", "poc")
    if strategy == "quiet_breakout" and "variation" in receipt:
        values.setdefault("setup_variant", receipt["variation"])
    if strategy in {"burst_breakout", "quiet_breakout"} and "entry_filter" in values:
        entry_filter = values["entry_filter"]
        if entry_filter is None or (isinstance(entry_filter, str) and entry_filter.startswith("path_p")):
            values.setdefault("min_path_efficiency", values.pop("entry_filter"))
    if ("trailing" in values or "partial_exit" in values) and "risk_management" in receipt:
        values.setdefault("risk_management", receipt["risk_management"])
    return values


def capital_add_records(receipt):
    # Existing order records identify their setup, so they can only be assigned to a single-account job.
    if len(receipt.get("accounts") or receipt.get("jobs") or []) > 1:
        return None, None
    orders = receipt.get("pyramid_add_limit_orders")
    fills = receipt.get("pyramid_add_fills")
    return tuple(records if isinstance(records, list) and all(isinstance(row, dict) for row in records) else None
                 for records in (orders, fills))


def add_vwap(fills, price_field):
    values = [(fill.get(price_field), fill.get("quantity")) for fill in fills]
    if not values or any(
        type(price) not in (float, int) or not isfinite(price) or price <= 0
        or type(qty) not in (float, int) or not isfinite(qty) or qty <= 0
        for price, qty in values
    ):
        return None
    return sum(price * qty for price, qty in values) / sum(qty for _, qty in values)


def capital_add_summary(config, receipt):
    orders, fills = capital_add_records(receipt)
    policy = receipt.get("pyramid_add")
    mode = (policy.get("balance_mode") if isinstance(policy, dict) else None) or config.get("pyramid_balance")
    enabled = bool(policy or orders or fills) or (
        config.get("position_sizing") in ("add_at_2r", "initiative_1p5_add_at_2r")
        or config.get("pyramid_add") is True
    )
    state = "On" if enabled else "Off" if config else "Tidak tercatat"
    summary = {"config:capital_add": state}
    if enabled:
        summary["config:capital_add_mode"] = mode or ("retracement_limit" if orders is not None else "Tidak tercatat")
    if not enabled and config:
        summary["add_filled"] = 0
    if orders is not None:
        cancelled = [order for order in orders if order.get("status") == "cancelled"]
        reasons = Counter(order.get("reason") or "Tidak tercatat" for order in cancelled)
        summary.update(add_placed=sum(order.get("placed_timestamp_ms") is not None for order in orders),
                       add_cancelled=len(cancelled), add_resting=sum(order.get("status") == "resting" for order in orders),
                       add_cancel_reasons=dict(reasons))
    if fills is not None:
        closed = [fill for fill in fills if fill.get("exit_price") is not None]
        summary.update(add_filled=len(fills), add_entry_vwap=add_vwap(fills, "entry_price"),
                       add_exit_vwap=add_vwap(closed, "exit_price"))
        if all(type(fill.get("net_pnl")) in (float, int) and isfinite(fill["net_pnl"]) for fill in closed):
            summary["add_net_pnl"] = sum(fill["net_pnl"] for fill in closed)
    return summary


def catalog(paths):
    rows, skipped = [], []
    for path in paths:
        path = Path(path)
        try:
            saved = compact_summary(path)
            if saved is not None:
                rows.extend(saved)
                continue
            run = read_receipt(path)
            phase = run.get("phase")
            if phase not in ("observation", "backtest"):
                continue
            strategy = path.parent.parent.parent.name
            run_rows = []
            for job, receipt, account in entries(run):
                config = configuration(job, receipt)
                metrics = account.get("metrics") or {}
                reward = account.get("loss_reward") or {}
                if reward.get("tail_threshold_net_R") == 5:
                    metrics = {**{name: reward.get(name) for name in TAIL_METRICS}, **metrics}
                periods = account.get("observation_periods") or {}
                run_rows.append({
                    "path": str(path),
                    "phase": phase,
                    "strategy": strategy,
                    "run": run.get("run_id"),
                    "job": job.get("job_id"),
                    "ledger_job": account.get("job_id") or job.get("job_id"),
                    "ledger_configuration": account.get("configuration_id") or job.get("configuration_id") or run.get("configuration_id"),
                    "portfolio": account.get("portfolio_id"),
                    "instrument": job.get("instrument") or receipt.get("instrument"),
                    "pnl_unit": job.get("pnl_unit") or receipt.get("pnl_unit"),
                    "start": config.get("start_date"),
                    "end": config.get("end_date"),
                    "run_status": run.get("status"),
                    "job_status": job.get("status"),
                    "created": run.get("created_at"),
                    **{name: metrics.get(name) for name in METRICS | BACKTEST_METRICS | TAIL_METRICS},
                    **{name: periods.get(name) for name in OBSERVE_METRICS},
                    **{f"config:{name}": value for name, value in saved_variations(config, receipt, strategy).items()},
                    **(capital_add_summary(config, receipt)
                       if phase == "backtest" and strategy in {"burst_breakout", "quiet_breakout"} else {}),
                })
            rows.extend(run_rows)
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
            skipped.append(f"{path.parent.name}: {error}")
    return rows, skipped


def detail(row):
    run = read_receipt(Path(row["path"]))
    for job, receipt, account in entries(run):
        selected = row.get("portfolio") or row.get("ledger_configuration") or row.get("job")
        account_id = (account.get("portfolio_id") or account.get("configuration_id")
                      or job.get("configuration_id") or job.get("job_id"))
        if (job.get("job_id"), account_id) == (row["job"], selected):
            return run, job, receipt, account
    raise ValueError("Identitas job berubah. Muat ulang histori.")


def _ledger_filters(row, columns):
    """Batch job labels and account ledger IDs belong to different namespaces."""
    ledger_job = row.get("ledger_job", row.get("job"))
    identities = (("portfolio_id", row.get("portfolio")),
                  ("configuration_id", row.get("ledger_configuration") or row.get("portfolio") or row.get("job")),
                  ("job_id", ledger_job))
    identity = next(((name, value) for name, value in identities
                     if name in columns and value is not None), None)
    if identity is None:
        raise ValueError("Identitas akun tidak tersedia di ledger.")
    filters = [identity]
    for name, value in (("instrument", row.get("instrument")), ("job_id", ledger_job),
                        ("configuration_id", row.get("ledger_configuration")),
                        ("submodel_id", row.get("submodel"))):
        if name in columns and value is not None and name != identity[0]:
            filters.append((name, value))
    return [(name, "=", value) for name, value in filters]


def read_ledger(row, *, master=None, all_accounts=False):
    """Read only one account, by saved identities, from the master ledger."""
    import pandas as pd
    receipt = Path(row["path"])
    if master is not None:
        if all_accounts:
            return master.copy()
        if receipt.name == "audit.json":
            symbol, scenario = row["portfolio"].split("::", 1)
            mask = master.symbol.eq(symbol) & master.scenario.eq(scenario)
        else:
            mask = pd.Series(True, index=master.index)
            for name, _, value in _ledger_filters(row, master.columns):
                mask &= master[name].eq(value)
        return master.loc[mask].copy()
    if receipt.name == "audit.json" and row["portfolio"]:
        symbol, scenario = row["portfolio"].split("::", 1)
        ledger = pq.read_table(receipt.with_name("sizing_ledger.parquet"),
                               filters=None if all_accounts else [("symbol", "=", symbol), ("scenario", "=", scenario)]).to_pandas()
        return ledger.rename(columns={"entry_ms": "entry_timestamp_ms", "exit_ms": "exit_timestamp_ms",
                                      "entry": "entry_price", "sl": "stop", "status": "exit_reason",
                                      "net_r": "net_R", "fee_cash": "fees", "net_cash_pnl": "net_pnl",
                                      "equity_after": "equity_after_exit"}).assign(
                                          record_type="closed_trade", direction=ledger.side.map({1: "long", -1: "short"}))
    path = receipt.with_name("trades.parquet")
    if not path.is_file():
        import pandas as pd
        parts = [ledger for record, ledger in checkpoint_records(receipt.parent)
                 if any(job.get("job_id") == row["job"] for job in record["jobs"])]
        if not parts:
            return None
        return pd.concat([pq.read_table(part, filters=None if all_accounts else
                              _ledger_filters(row, pq.read_schema(part).names)).to_pandas()
                          for part in parts], ignore_index=True)
    schema = pq.read_schema(path)
    filters = None if all_accounts else _ledger_filters(row, schema.names)
    return pq.read_table(path, filters=filters).to_pandas()

# Analysis outputs are derived artifacts. The original receipt and ledger stay immutable.
ANALYSIS_VERSION = 3


def _json_key(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _off_levels(strategy):
    """Use the maintained catalogue's explicit Off semantics."""
    path = Path(__file__).parents[1] / "docs/catalogue" / (strategy + ".json")
    result = {}
    if path.is_file():
        for field in json.loads(path.read_text(encoding="utf-8-sig")).get("fields", []):
            for option in field.get("alternatives", []):
                if option.get("label", "").lower() == "off":
                    result[field.get("runner_key", field["id"])] = _json_key(option.get("value"))
    return result


def _holm(rows):
    valid = sorted((r["p_value"], i) for i, r in enumerate(rows) if r.get("p_value") is not None)
    previous = 0.
    for rank, (p, i) in enumerate(valid):
        previous = max(previous, min(1., p * (len(valid) - rank)))
        rows[i]["p_adjusted"] = previous
        rows[i]["significant"] = previous < .05



def period_stability(trades, start=None, end=None, *, months=8, step=2):
    """Closed outcome attribution by exit month in UTC; complete windows only."""
    import numpy as np
    import pandas as pd
    from model_development.phase_2.lifecycle_output import observation_metrics
    if not 1 <= months <= 120 or not 1 <= step <= 120:
        raise ValueError("Stability calendar months/step must be 1..120")
    if trades.empty and (not start or not end):
        return dict(stability_status="calendar_coverage_unavailable"), []
    def utc(value):
        stamp=pd.Timestamp(value)
        return stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp.tz_convert("UTC")
    first=utc(start) if start else pd.to_datetime(trades.entry_timestamp_ms.min(),unit="ms",utc=True).normalize()
    last=(utc(end)+(pd.Timedelta(days=1) if len(str(end))==10 else pd.Timedelta(0))) if end else (
        pd.to_datetime(trades.exit_timestamp_ms.max(),unit="ms",utc=True).normalize()+pd.Timedelta(days=1))
    if first>=last:
        raise ValueError("Invalid stability calendar bounds")
    if not trades.exit_timestamp_ms.is_monotonic_increasing:
        trades=trades.sort_values("exit_timestamp_ms",kind="stable")
    exits=trades.exit_timestamp_ms.to_numpy()
    results=[]
    def emit(left,right,kind,partial=False):
        a,b=utc(left).value//1000000,utc(right).value//1000000
        low,high=np.searchsorted(exits,[a,b],side="left")
        selected=trades.iloc[low:high]
        records=selected.rename(columns={"net_R":"r","net_pnl":"pnl","gross_pnl":"gross_pnl_before_costs"}).to_dict("records")
        metrics=observation_metrics(records)
        values=selected.net_R.to_numpy(dtype=float)
        curve=np.r_[0.,np.cumsum(values)]
        metrics["max_drawdown_r"]=float(np.max(np.maximum.accumulate(curve)-curve))
        results.append(dict(period_kind=kind,start=left.isoformat(),end_exclusive=right.isoformat(),
                            partial=partial,**metrics))
    cursor=first.normalize().replace(day=1)
    while cursor<last:
        stop=cursor+pd.DateOffset(months=1)
        emit(max(first,cursor),min(last,stop),"month",cursor<first or stop>last)
        cursor=stop
    cursor=first.normalize().replace(day=1)
    if cursor<first:cursor+=pd.DateOffset(months=1)
    while cursor+pd.DateOffset(months=months)<=last:
        stop=cursor+pd.DateOffset(months=months)
        emit(cursor,stop,"rolling")
        cursor+=pd.DateOffset(months=step)
    monthly=[r for r in results if r["period_kind"]=="month" and not r["partial"]]
    active=[r for r in monthly if r["trade_count"]]
    rolling=[r for r in results if r["period_kind"]=="rolling"]
    positive=sum(max(0.,r["total_r"]) for r in monthly)
    ordered=sorted((max(0.,r["total_r"]) for r in monthly),reverse=True)
    summary=dict(stability_status="declared_calendar" if start and end else "observed_trade_envelope",
        stability_complete_months=len(monthly),stability_active_months=len(active),
        stability_zero_trade_months=len(monthly)-len(active),
        stability_positive_month_fraction=sum(r["total_r"]>0 for r in active)/len(active) if active else None,
        stability_worst_month_r=min((r["total_r"] for r in monthly),default=None),
        stability_median_month_r=float(np.median([r["total_r"] for r in monthly])) if monthly else None,
        stability_month_r_std=float(np.std([r["total_r"] for r in monthly],ddof=1)) if len(monthly)>1 else None,
        stability_best_month_positive_share=ordered[0]/positive if positive else None,
        stability_best_three_months_positive_share=sum(ordered[:3])/positive if positive else None,
        stability_rolling_windows=len(rolling),
        stability_positive_rolling_fraction=sum(r["total_r"]>0 for r in rolling)/len(rolling) if rolling else None,
        stability_worst_rolling_r=min((r["total_r"] for r in rolling),default=None))
    return summary,results

def parameter_effects(summary, daily, days, *, period_data=None, iterations=1000, block_days=7, seed=1729):
    """Matched contrasts with fixed design weights and synchronized calendar blocks.

    Inference concerns the observed closed-trade time series conditional on the
    tested configurations. A grid is not a set of independent market samples.
    """
    import itertools
    import numpy as np

    effects = []
    off = {}
    for strategy in {row["strategy"] for row in summary}:
        off.update(_off_levels(strategy))
    metric_names = sorted({k for r in summary for k, v in r.items()
                           if isinstance(v, (int, float)) and not isinstance(v, bool)
                           and k not in {"index"}})
    strata = {}
    for row in summary:
        key = _json_key([row.get(k) for k in
                         ("strategy", "phase", "instrument", "pnl_unit", "start", "end", "submodel")])
        strata.setdefault(key, []).append(row)
    for stratum, rows in strata.items():
        configs = {r["index"]: dict(json.loads(r["configuration"]),
                    **{"execution."+k:v for k,v in json.loads(r.get("execution","{}")).items()}) for r in rows}
        names = sorted(set().union(*(c.keys() for c in configs.values())))
        varying = [name for name in names if len({_json_key(c.get(name)) for c in configs.values()}) > 1]
        for parameter in varying:
            contexts = {}
            for row in rows:
                c = configs[row["index"]]
                context = _json_key({k: v for k, v in c.items() if k != parameter})
                level = _json_key(c.get(parameter))
                levels = contexts.setdefault(context, {})
                if level in levels:
                    raise ValueError("Duplicate effective configuration in parameter analysis")
                levels[level] = row
            levels = sorted({_json_key(c.get(parameter)) for c in configs.values()})
            disabled = off.get(parameter)
            if disabled is None and '"off"' in levels:
                disabled='"off"'
            if disabled is None and "false" in levels and "true" in levels:
                disabled = "false"
            contrasts = [("value", a, b, [(g[a], [g[b]]) for g in contexts.values() if a in g and b in g])
                         for a, b in itertools.combinations(levels, 2)]
            active = [v for v in levels if v != disabled]
            if disabled in levels:
                contrasts.append(("activation", disabled, "on",
                    [(g[disabled], [g[v] for v in active])
                     for g in contexts.values() if disabled in g and all(v in g for v in active)]))
            for kind, reference, level, pairs in contrasts:
                for metric in metric_names:
                    valid = [(a, bs) for a, bs in pairs
                             if all(isinstance(x.get(metric), (int, float)) and isfinite(x[metric])
                                    for x in [a, *bs])]
                    deltas = [sum(b[metric] for b in bs) / len(bs) - a[metric] for a, bs in valid]
                    result = dict(stratum=stratum, parameter=parameter, comparison=kind,
                        reference=reference, level=level, metric=metric, effect=float(np.mean(deltas)) if deltas else None,
                        matched_contexts=len(valid), available_contexts=len(contexts),
                        coverage=len(valid)/len(contexts), positive_fraction=float(np.mean(np.array(deltas)>0)) if deltas else None,
                        min_context_effect=min(deltas) if deltas else None,
                        max_context_effect=max(deltas) if deltas else None,
                        ci_low=None, ci_high=None, p_value=None, p_adjusted=None, significant=None,
                        preferred_direction=("lower" if metric in {"max_drawdown","max_drawdown_r","longest_loss_streak","total_fees"}
                                             else "higher" if metric in {"total_r","expectancy","expectancy_r","profit_factor","profit_factor_r",
                                                                         "net_pnl_after_fees_slippage","gross_pnl_before_fees_slippage","win_rate","return_geometric"}
                                             else None),
                        inference_status="descriptive", block_days=block_days, iterations=iterations, seed=seed)
                    # Total closed R/cash admit a linear calendar-block statistic:
                    # average across fixed matched contexts first, then bootstrap
                    # the single shared time axis. Memory is O(days + iterations).
                    slot = {"total_r": 0, "net_pnl_after_fees_slippage": 1}.get(metric)
                    if not valid:
                        result["inference_status"] = "no_matched_comparisons"
                    elif slot is not None:
                        eligible = all(x["index"] in daily for a, bs in valid for x in [a, *bs])
                        if not eligible:
                            result["inference_status"] = "ledger_or_units_unavailable"
                        elif len(days) < block_days * 20:
                            result["inference_status"] = "insufficient_time_blocks"
                        else:
                            series = np.zeros(len(days),dtype=float)
                            for a,bs in valid:
                                series -= daily[a["index"]][:,slot]/len(valid)
                                for b in bs:
                                    series += daily[b["index"]][:,slot]/(len(valid)*len(bs))
                            rng = np.random.default_rng(seed)
                            count = (len(days)+block_days-1)//block_days
                            boot = np.empty(iterations)
                            # Bounded vectorization, common draws for every contrast.
                            offsets = np.arange(block_days)
                            for begin in range(0, iterations, 64):
                                size = min(64, iterations-begin)
                                starts = rng.integers(0, len(days), size=(size, count))
                                sampled = (starts[:, :, None]+offsets) % len(days)
                                boot[begin:begin+size] = series[sampled.reshape(size, -1)[:, :len(days)]].sum(axis=1)
                            estimate = float(series.sum())
                            if not np.isclose(estimate, result["effect"], rtol=1e-8, atol=1e-8):
                                raise ValueError("Summary and calendar ledger totals disagree")
                            result.update(ci_low=float(np.quantile(boot,.025)), ci_high=float(np.quantile(boot,.975)),
                                p_value=float((1+np.sum(np.abs(boot-estimate)>=abs(estimate)))/(iterations+1)),
                                inference_status="conditional_calendar_block_bootstrap")
                    # Retain the same matched contexts in every common complete month.
                    # A month with undefined PF is excluded for that metric, not imputed.
                    period_pairs=[]
                    if period_data and valid:
                        identifiers=[x["index"] for a,bs in valid for x in [a,*bs]]
                        common=set.intersection(*(set(period_data.get(index,{})) for index in identifiers))
                        for period in sorted(common):
                            values=[period_data[x["index"]][period].get(metric) for a,bs in valid for x in [a,*bs]]
                            if not all(isinstance(v,(int,float)) and isfinite(v) for v in values):
                                continue
                            changes=[sum(period_data[b["index"]][period][metric] for b in bs)/len(bs)
                                     -period_data[a["index"]][period][metric] for a,bs in valid]
                            period_pairs.append(float(np.mean(changes)))
                    result.update(matched_complete_months=len(period_pairs),
                        positive_month_effect_fraction=float(np.mean(np.array(period_pairs)>0)) if period_pairs else None,
                        worst_month_effect=min(period_pairs) if period_pairs else None,
                        best_month_effect=max(period_pairs) if period_pairs else None)
                    preferred=result["preferred_direction"]
                    result["improved_fraction"]=(float(np.mean(np.array(deltas)*(1 if preferred=="higher" else -1)>0))
                                                 if deltas and preferred else None)
                    effects.append(result)
            # A metric-specific descriptive importance across balanced complete contexts.
            complete = [g for g in contexts.values() if all(v in g for v in levels)]
            for metric in metric_names:
                ranges = [max(g[v][metric] for v in levels)-min(g[v][metric] for v in levels)
                          for g in complete if all(isinstance(g[v].get(metric),(int,float))
                                                   and isfinite(g[v][metric]) for v in levels)]
                effects.append(dict(stratum=stratum,parameter=parameter,comparison="importance",reference=None,
                    level=None,metric=metric,effect=float(np.mean(ranges)) if ranges else None,
                    matched_contexts=len(ranges),available_contexts=len(contexts),coverage=len(ranges)/len(contexts),
                    inference_status="descriptive_grid_range",p_value=None))
        # Difference-in-differences measures conditional two-parameter interactions.
        # Only observed complete 2x2 contexts contribute; never impute missing cases.
        for first, second in itertools.combinations(varying, 2):
            contexts = {}
            first_levels = sorted({_json_key(c.get(first)) for c in configs.values()})
            second_levels = sorted({_json_key(c.get(second)) for c in configs.values()})
            first_ref = off.get(first) if off.get(first) in first_levels else first_levels[0]
            second_ref = off.get(second) if off.get(second) in second_levels else second_levels[0]
            for row in rows:
                c=configs[row["index"]]
                context=_json_key({k:v for k,v in c.items() if k not in (first,second)})
                contexts.setdefault(context,{})[(_json_key(c.get(first)),_json_key(c.get(second)))]=row
            for a,b in itertools.product([v for v in first_levels if v!=first_ref],
                                         [v for v in second_levels if v!=second_ref]):
                cells=[(a,b),(first_ref,b),(a,second_ref),(first_ref,second_ref)]
                complete=[g for g in contexts.values() if all(cell in g for cell in cells)]
                for metric in metric_names:
                    differences=[g[cells[0]][metric]-g[cells[1]][metric]-g[cells[2]][metric]+g[cells[3]][metric]
                                 for g in complete if all(isinstance(g[cell].get(metric),(int,float))
                                                           and isfinite(g[cell][metric]) for cell in cells)]
                    effects.append(dict(stratum=stratum,parameter=first,other_parameter=second,
                        comparison="interaction",reference=_json_key([first_ref,second_ref]),
                        level=_json_key([a,b]),metric=metric,effect=float(np.mean(differences)) if differences else None,
                        matched_contexts=len(differences),available_contexts=len(contexts),
                        coverage=len(differences)/len(contexts),inference_status="descriptive_interaction",p_value=None))
    # One declared family per artifact, including all strata, metrics and contrasts.
    _holm(effects)
    for stratum, metric in itertools.product(strata, metric_names):
        ranked = sorted([r for r in effects if r["comparison"]=="importance" and r["stratum"]==stratum
                         and r["metric"]==metric and r["effect"] is not None],
                        key=lambda r:r["effect"],reverse=True)
        for rank, row in enumerate(ranked,1):
            row["importance_rank"] = rank
    return effects



def _compact_run(path):
    """Stream top-level jobs and discard verbose period reports immediately."""
    decoder=json.JSONDecoder()
    with Path(path).open(encoding="utf-8-sig") as handle:
        buffer=""
        position=0
        def read_value():
            nonlocal buffer,position
            while True:
                try:
                    value,end=decoder.raw_decode(buffer,position)
                    if end==len(buffer):
                        chunk=handle.read(65536)
                        if chunk:
                            buffer=buffer[position:]+chunk
                            position=0
                            continue
                    position=end
                    return value
                except json.JSONDecodeError:
                    chunk=handle.read(65536)
                    if not chunk:
                        raise ValueError("Incomplete run receipt")
                    buffer=buffer[position:]+chunk
                    position=0
                    whitespace()
        def whitespace():
            nonlocal buffer,position
            while True:
                while position<len(buffer) and buffer[position].isspace():
                    position+=1
                if position<len(buffer):
                    return
                buffer=handle.read(65536)
                position=0
                if not buffer:
                    return
        def punctuation(expected):
            nonlocal position
            whitespace()
            if buffer[position:position+1]!=expected:
                raise ValueError("Invalid run receipt structure")
            position+=1
        punctuation("{")
        result={}
        while True:
            whitespace()
            if buffer[position:position+1]=="}":
                break
            key=read_value()
            punctuation(":")
            whitespace()
            if key=="jobs":
                punctuation("[")
                jobs=[]
                while True:
                    whitespace()
                    if buffer[position:position+1]=="]":
                        position+=1
                        break
                    job=read_value()
                    job.pop("observation_periods",None)
                    for account in (job.get("metadata") or {}).get("accounts",[]):
                        periods=account.pop("observation_periods",{})
                        account.setdefault("metrics",{}).update(
                            {k:v for k,v in periods.items() if isinstance(v,(int,float))})
                    jobs.append(job)
                    whitespace()
                    if buffer[position:position+1]==",":
                        position+=1
                result[key]=jobs
            else:
                value=read_value()
                if key not in {"grid","observation_periods"}:
                    result[key]=value
            whitespace()
            if buffer[position:position+1]==",":
                position+=1
        return result

def analyze_run(path, *, iterations=1000, block_days=7, seed=1729):
    """Create/cache compact results from a completed receipt, without replay.

    Derived publication uses a separate lock and immutable generation directory.
    A final analysis.json pointer commits both outputs together.
    """
    import hashlib
    import math
    import shutil
    import tempfile
    import numpy as np
    import pandas as pd
    import pyarrow as pa
    from model_development.research_storage import exclusive_lock, write_json_atomic

    path = Path(path).resolve()
    if path.is_dir():
        path = path/"run.json"
    if not 100 <= iterations <= 10000 or not 1 <= block_days <= 365:
        raise ValueError("Require 100..10000 bootstrap iterations and 1..365 block days")
    ledger = path.with_name("trades.parquet")
    files = [path, Path(__file__), Path(__file__).parent/"phase_2/lifecycle_output.py",
             Path(__file__).parent/"phase_2/backtest.py"]
    if ledger.is_file():
        files.append(ledger)
    strategy = path.parent.parent.parent.name
    catalogue = Path(__file__).parents[1]/"docs/catalogue"/(strategy+".json")
    if catalogue.is_file():
        files.append(catalogue)
    identities = [dict(path=str(p),size=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns) for p in files]
    settings = dict(version=ANALYSIS_VERSION,iterations=iterations,block_days=block_days,seed=seed,sources=identities)
    key = hashlib.sha256(_json_key(settings).encode()).hexdigest()
    root = path.parent/"analysis"
    root.mkdir(exist_ok=True)
    destination = root/key
    with exclusive_lock(root/"writer.lock"):
        if (destination/"receipt.json").is_file():
            receipt = json.loads((destination/"receipt.json").read_text())
            for name, digest in receipt["checksums"].items():
                if hashlib.sha256((destination/name).read_bytes()).hexdigest()!=digest:
                    raise ValueError("Derived analysis checksum mismatch")
            write_json_atomic(path.with_name("analysis.json"),receipt,allow_nan=False)
            return receipt
        raw = _compact_run(path)
        if raw.get("status") != "complete":
            raise ValueError("Parameter analysis requires a completed run")
        run = raw
        summary = []
        for job, metadata, account in entries(run):
            if job.get("status","complete")!="complete":
                continue
            config = dict(configuration(job,metadata) or job.get("configuration")
                          or metadata.get("requested_config") or metadata.get("configuration") or {})
            window=config.pop("observation_window",{})
            if window:
                config.setdefault("start_date",window.get("effective_start_utc"))
                config.setdefault("end_date",window.get("effective_end_exclusive_utc"))
            if run.get("start_ms") is not None:
                config.setdefault("start_date",pd.to_datetime(run["start_ms"],unit="ms",utc=True).isoformat())
            if run.get("end_ms") is not None:
                config.setdefault("end_date",pd.to_datetime(run["end_ms"],unit="ms",utc=True).isoformat())
            row = dict(index=len(summary),strategy=strategy,
                phase=run.get("phase","observation" if "observe" in run.get("protocol","") else None),
                path=str(path),run=run.get("run_id"),created=run.get("created_at"),
                run_status="complete",job_status="complete",
                instrument=job.get("instrument",metadata.get("instrument")),
                pnl_unit=job.get("pnl_unit",metadata.get("pnl_unit")),
                start=config.get("start_date",run.get("start_date")),
                end=config.get("end_date",run.get("end_date")),job=job.get("job_id",job.get("configuration_id",run.get("configuration_id"))),
                ledger_job=account.get("job_id") or job.get("job_id"),
                ledger_configuration=account.get("configuration_id") or job.get("configuration_id") or run.get("configuration_id"),
                portfolio=account.get("portfolio_id"),submodel=account.get("submodel_id"),
                configuration=_json_key({k:v for k,v in config.items() if k not in ("start_date","end_date")}),
                execution=_json_key(job.get("execution",run.get("config",{}))))
            row.update(account.get("metrics",{}))
            summary.append(row)
        if not summary:
            raise ValueError("No completed accounts in receipt")
        def merge_metrics(row, calculated):
            for name in ("trade_count", "trades", "total_r", "net_pnl_after_fees_slippage",
                         "gross_pnl_before_fees_slippage", "total_fees"):
                if row.get(name) is not None and not math.isclose(float(row[name]), calculated[name], rel_tol=1e-8, abs_tol=1e-8):
                    raise ValueError(f"Summary and account ledger totals disagree: batch_job={row['job']!r}, "
                                     f"ledger_job={row['ledger_job']!r}, portfolio={row['portfolio']!r}, "
                                     f"metric={name}, summary={row[name]!r}, ledger={calculated[name]!r}")
            for name, value in calculated.items():
                row.setdefault(name, value)

        daily = {}
        period_rows=[]
        period_data={}
        days = []
        if ledger.is_file():
            schema = pq.read_schema(ledger)
            wanted = ["job_id","portfolio_id","configuration_id","instrument","record_type","entry_timestamp_ms",
                      "exit_timestamp_ms","net_R","net_pnl","gross_pnl","fees","submodel_id"]
            columns = [c for c in wanted if c in schema.names]
            filters = [("record_type","=","closed_trade")] if "record_type" in schema.names else None
            frame = pq.read_table(ledger,columns=columns,filters=filters).to_pandas()
            if len(frame) and "exit_timestamp_ms" in frame:
                frame = frame.sort_values("exit_timestamp_ms",kind="stable")
                frame["day"] = (frame.exit_timestamp_ms//86400000).astype("int64")
                days = np.arange(int(frame.day.min()),int(frame.day.max())+1)
                identity = "portfolio_id" if "portfolio_id" in frame else "configuration_id" if "configuration_id" in frame else None
                group_columns = ([identity] if identity else []) + (["instrument"] if "instrument" in frame else [])
                groups = {tuple(k) if isinstance(k,tuple) else (k,):v
                          for k,v in frame.groupby(group_columns,dropna=False,sort=False)} if group_columns else {():frame}
                def account_trades(row):
                    filters = dict((name, value) for name, _, value in _ledger_filters(row, frame.columns))
                    selected = (groups.get(tuple(filters[name] for name in group_columns), frame.iloc[:0])
                                if all(name in filters for name in group_columns) else frame)
                    return read_ledger(row, master=selected)

                expanded=[]
                for row in summary:
                    trades=account_trades(row)
                    variants=trades.submodel_id.dropna().unique() if "submodel_id" in trades and row["submodel"] is None else []
                    if len(variants)>1:
                        for submodel in variants:
                            expanded.append(dict(row,submodel=str(submodel)))
                    else:expanded.append(row)
                summary=expanded
                for index,row in enumerate(summary):
                    row["index"]=index
                    trades = account_trades(row)
                    if not {"net_R","net_pnl","gross_pnl","fees"}<=set(frame):
                        continue
                    records = trades.rename(columns={"net_R":"r","net_pnl":"pnl","gross_pnl":"gross_pnl_before_costs"}).to_dict("records")
                    from model_development.phase_2.lifecycle_output import observation_metrics
                    calculated = observation_metrics(records)
                    # Reconcile the selected account before preserving its phase-specific metrics.
                    merge_metrics(row, calculated)
                    stability,periods=period_stability(trades,row["start"],row["end"],
                        months=int(run.get("train_months",8)),step=int(run.get("train_step_months",2)))
                    row.update(stability)
                    period_data[row["index"]]={r["start"]:r for r in periods
                                               if r["period_kind"]=="month" and not r["partial"]}
                    period_rows.extend(dict(account_index=row["index"],job=row["job"],portfolio=row["portfolio"],
                                            instrument=row["instrument"],submodel=row["submodel"],**r) for r in periods)
                    values = trades.net_R.to_numpy(dtype=float)
                    if np.isfinite(values).all():
                        cumulative=np.r_[0.,np.cumsum(values)]
                        row["max_drawdown_r"]=float(np.max(np.maximum.accumulate(cumulative)-cumulative))
                        row.setdefault("profit_factor_r",float(values[values>0].sum()/-values[values<0].sum())
                                       if np.any(values<0) else None)
                        grouped=trades.groupby("day")[["net_R","net_pnl"]].sum().reindex(days,fill_value=0)
                        daily[row["index"]]=grouped.to_numpy(dtype=float)
                    if len(trades) and "entry_timestamp_ms" in trades:
                        duration=(trades.exit_timestamp_ms-trades.entry_timestamp_ms).max()
                        block_days=max(block_days,int(math.ceil(duration/86400000)))
        if ledger.is_file() and "frame" in locals() and frame.empty:
            from model_development.phase_2.lifecycle_output import observation_metrics
            for row in summary:
                merge_metrics(row, observation_metrics([]))
                row.setdefault("max_drawdown_r",0.)
        effects=parameter_effects(summary,daily,days,period_data=period_data,iterations=iterations,block_days=block_days,seed=seed)
        # Fail closed if any source changed while reading.
        if identities != [dict(path=str(p),size=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns) for p in files]:
            raise ValueError("Analysis source changed")
        temporary=Path(tempfile.mkdtemp(prefix=".analysis-",dir=root))
        try:
            checksums={}
            for name,rows in (("summary.parquet",summary),("parameter_effects.parquet",effects),("period_metrics.parquet",period_rows)):
                columns=sorted(set().union(*(r.keys() for r in rows))) if rows else []
                normalized=[{name:row.get(name) for name in columns} for row in rows]
                table=pa.Table.from_pylist(normalized) if rows else pa.table({"parameter":pa.array([],type=pa.string())})
                pq.write_table(table,temporary/name,compression="zstd")
                checksums[name]=hashlib.sha256((temporary/name).read_bytes()).hexdigest()
            receipt=dict(status="complete",identity=key,settings=settings,effective_block_days=block_days,
                accounts=len(summary),effects=len(effects),checksums=checksums,
                directory=str(destination),inference="Conditional on observed ledgers and tested grid; no selection-adjusted OOS claim",
                inference_metrics=["total_r","net_pnl_after_fees_slippage"],
                metric_notes="Drawdown R is peak-to-trough closed cumulative net R. Undefined PF remains null. Other metrics have descriptive matched effects.",
                stability_notes="UTC closed exit attribution, complete months and rolling windows; zero-trade months explicit, partial months excluded from stability ratios. Rolling windows overlap. These are descriptive development metrics.",
                interaction_notes="Two-factor difference-in-differences on observed complete 2x2 contexts; descriptive only.")
            write_json_atomic(temporary/"receipt.json",receipt,allow_nan=False)
            temporary.rename(destination)
            write_json_atomic(path.with_name("analysis.json"),receipt,allow_nan=False)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
        return receipt



def compact_summary(path):
    """Return display rows from a valid generation, with no ledger/receipt parsing."""
    import hashlib
    path=Path(path)
    pointer=path.with_name("analysis.json")
    if not pointer.is_file():
        return None
    record=json.loads(pointer.read_text(encoding="utf-8"))
    if record.get("status")!="complete":
        return None
    for source in record["settings"]["sources"]:
        p=Path(source["path"])
        if not p.is_file() or (p.stat().st_size,p.stat().st_mtime_ns)!=(source["size"],source["mtime_ns"]):
            return None
    summary=Path(record["directory"])/"summary.parquet"
    if hashlib.sha256(summary.read_bytes()).hexdigest()!=record["checksums"]["summary.parquet"]:
        raise ValueError("Summary checksum mismatch")
    result=pq.read_table(summary).to_pylist()
    for row in result:
        # Raw Observe identifies its account by configuration_id. Match the
        # legacy receipt adapter so GUI detail can still select its ledger.
        row.setdefault("created", None)
        if row.get("portfolio") is None:
            row["portfolio"] = row.get("ledger_configuration") or row.get("job")
        row.update({"config:"+k:v for k,v in saved_variations(
            json.loads(row["configuration"]),{},row["strategy"]).items()})
    return result


def publish_analysis(path):
    """Optional derived failure cannot turn committed simulation into failed replay."""
    import logging
    path=Path(path)
    if not path.with_name("trades.parquet").is_file():
        return
    try:
        analyze_run(path)
    except Exception:
        logging.getLogger(__name__).exception("Derived parameter analysis failed; retry with research_results --analyze-run")
        from model_development.research_storage import write_json_atomic
        write_json_atomic(path.with_name("analysis.json"),dict(status="failed",
            error_class="derived_analysis_failed",retry="python -m model_development.research_results --analyze-run RUN_DIRECTORY"))


def analysis_output(table, *, compact=False, columns=None, limit=20):
    """Project saved analysis for readers while preserving available account identity."""
    identity = ("index", "job", "portfolio", "ledger_job", "ledger_configuration",
                "strategy", "phase", "instrument", "submodel", "pnl_unit")
    metrics = ("trade_count", "gross_pnl_before_fees_slippage", "net_pnl_after_fees_slippage",
               "total_r", "expectancy_r", "profit_factor_r", "max_drawdown_r", "longest_loss_streak",
               "stability_positive_month_fraction", "stability_worst_month_r")
    if columns is not None:
        wanted = [name.strip() for name in columns.split(",") if name.strip()]
        if not wanted:
            raise ValueError("Choose at least one analysis column")
        missing = set(wanted) - set(table.column_names)
        if missing:
            raise ValueError("Unknown analysis columns: " + ", ".join(sorted(missing)))
        names = list(dict.fromkeys([name for name in identity if name in table.column_names] + wanted))
    elif compact:
        # Effect rows already contain the statistical context, sample sizes and caveats.
        names = ([name for name in identity + metrics if name in table.column_names]
                 if "configuration" in table.column_names else table.column_names)
    else:
        names = table.column_names
    return table.select(names).slice(0, max(0, min(limit, 1000))).to_pylist()


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description="Saved research metrics and matched parameter effects")
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--analyze-run",type=Path)
    choice.add_argument("--read-analysis",type=Path)
    parser.add_argument("--parameter")
    parser.add_argument("--comparison",choices=("activation","value","importance","interaction"))
    parser.add_argument("--summary",action="store_true")
    parser.add_argument("--compact",action="store_true",help="Omit full configurations from summary output")
    parser.add_argument("--columns",help="Comma-separated saved columns, with account identity preserved")
    parser.add_argument("--metric",default="total_r")
    parser.add_argument("--limit",type=int,default=20)
    parser.add_argument("--iterations",type=int,default=1000)
    parser.add_argument("--block-days",type=int,default=7)
    parser.add_argument("--seed",type=int,default=1729)
    args=parser.parse_args()
    if args.analyze_run:
        print(json.dumps(analyze_run(args.analyze_run,iterations=args.iterations,block_days=args.block_days,seed=args.seed)))
    else:
        path=args.read_analysis
        if path.is_dir():path=path/"run.json"
        if compact_summary(path) is None:
            raise ValueError("No current analysis; use --analyze-run on the saved run")
        pointer=json.loads(path.with_name("analysis.json").read_text())
        if args.summary:
            table=pq.read_table(Path(pointer["directory"])/"summary.parquet")
            if args.metric in table.column_names:
                table=table.sort_by([(args.metric,"descending")])
        else:
            filters=[("metric","=",args.metric)]
            if args.parameter:filters.append(("parameter","=",args.parameter))
            if args.comparison:filters.append(("comparison","=",args.comparison))
            table=pq.read_table(Path(pointer["directory"])/"parameter_effects.parquet",filters=filters)
        print(json.dumps(analysis_output(table,compact=args.compact,columns=args.columns,limit=args.limit),allow_nan=False,
                         separators=(",", ":") if args.compact else None))
