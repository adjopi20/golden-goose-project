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
        if (job.get("job_id"), account.get("portfolio_id")) == (row["job"], row["portfolio"]):
            return run, job, receipt, account
    raise ValueError("Identitas job berubah. Muat ulang histori.")


def read_ledger(row, *, master=None, all_accounts=False):
    """Read only one account, by saved identities, from the master ledger."""
    receipt = Path(row["path"])
    if master is not None:
        if receipt.name == "audit.json":
            symbol, scenario = row["portfolio"].split("::", 1)
            mask = master.symbol.eq(symbol) & master.scenario.eq(scenario)
        elif "portfolio_id" in master:
            mask = master.portfolio_id.eq(row["portfolio"])
        elif "configuration_id" in master:
            mask = master.configuration_id.eq(row["portfolio"])
        else:
            raise ValueError("Identitas akun tidak tersedia di ledger.")
        if "instrument" in master:
            mask &= master.instrument.eq(row["instrument"])
        if "job_id" in master and row.get("job") is not None:
            mask &= master.job_id.eq(row["job"])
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
    if not row["portfolio"]:
        return None
    if not path.is_file():
        import pandas as pd
        parts = [ledger for record, ledger in checkpoint_records(receipt.parent)
                 if any(job.get("job_id") == row["job"] for job in record["jobs"])]
        if not parts:
            return None
        return pd.concat([pq.read_table(part, filters=[("portfolio_id", "=", row["portfolio"])]).to_pandas()
                          for part in parts], ignore_index=True)
    schema = pq.read_schema(path)
    if "portfolio_id" in schema.names:
        filters = [("portfolio_id", "=", row["portfolio"])]
    elif row["strategy"] in {"mean_reversion_by_vwap", "mean_reversion_with_rolling_volume profile"} and row["phase"] == "observation":
        filters = [("configuration_id", "=", row["portfolio"]), ("instrument", "=", row["instrument"])]
    else:
        return None
    return pq.read_table(path, filters=None if all_accounts else filters).to_pandas()