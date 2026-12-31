"""Prepare a local extension to the central notifier from verified Rolling VP ledgers."""
import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from live_trading.live_model import ROOT, verify_release
from model_development.phase_3.monte_carlo import shuffle_trade_paths, shuffled_performance_metrics
from utils.engine.monitoring.alerts import load_config
from utils.model_registry import sha256, verify_model
from utils.engine.collectors.market_data.run import read_config

DEPLOY = Path(__file__).parent


def target(package, variant):
    """Use the same read-only journal identity and heartbeat as other futures workers."""
    name = variant["display_name"]
    return {
        "id": variant["allocation_id"].replace("_", "-"),
        "label": name,
        "kind": "futures_executor",
        "start_when_present": True,
        "path": "/observed-rolling-vp/" + variant["journal"],
        "expected_metadata": {
            "owner": "binance_futures_pilot", "schema": "1", "environment": "production",
            "worker_symbol": package["symbol"], "strategy_contract": variant["contract"],
            "allocation_id": variant["allocation_id"], "configuration_id": variant["configuration_id"],
        },
        "heartbeat_key": "worker_heartbeat_ms", "max_age_seconds": 90,
        "freshness_key": "last_reconciliation_ms", "freshness_max_age_seconds": 90,
        "performance_contract": variant["contract"], "allow_initial_warmup": True,
    }


def performance(net_r, risk_fraction):
    if type(risk_fraction) not in (float, int) or not 0 < risk_fraction < 1:
        raise ValueError("Explicit live equity risk fraction required")
    paths = shuffle_trade_paths(np.asarray(net_r) * risk_fraction, 1.0, simulations=500, seed=20260927)
    metrics = shuffled_performance_metrics(paths)
    return {
        "risk_fraction": risk_fraction, "return_basis": "net_R * live_risk_fraction",
        "simulations": 500, "seed": 20260927, "minimum_closed_trades": 20,
        "source_closed_trades": len(net_r),
        "bands": {key: np.column_stack((v.mean(axis=0), np.quantile(v, .95, axis=0))).tolist()
                  for key, v in metrics.items()},
        "p99": {key: np.quantile(v, .99, axis=0).tolist() for key, v in metrics.items()},
    }


def profile(package, variant, risk_fraction):
    research = package["research"]
    run = ROOT / research["source_run"]
    sources = {"run.json": research["receipt_sha256"], "trades.parquet": research["master_sha256"],
               variant["ledger"]: variant["ledger_sha256"]}
    for filename, pin in sources.items():
        if sha256(run / filename) != pin:
            raise ValueError(f"Rolling VP source mismatch: {filename}")
    trades = pq.read_table(run / variant["ledger"], filters=[("record_type", "=", "closed_trade")],
                           columns=["configuration_id", "model_version", "instrument", "run_id",
                                    "exit_timestamp_ms", "net_R"]).to_pandas()
    if (len(trades) != variant["closed_trades"]
            or not trades.configuration_id.eq(variant["configuration_id"]).all()
            or not trades.model_version.eq(research["strategy_sha256"]).all()
            or not trades.instrument.eq(package["symbol"]).all()
            or not trades.run_id.eq(run.name).all()
            or trades.exit_timestamp_ms.isna().any()):
        raise ValueError("Rolling VP closed trade identity mismatch")
    returns = trades.sort_values("exit_timestamp_ms", kind="stable").net_R.to_numpy(dtype=float)
    return dict(performance(returns, risk_fraction), source_run=research["source_run"],
                source_hashes=sources, checkpoint=research["checkpoint"],
                source_job=variant["ledger"], configuration_id=variant["configuration_id"],
                model_config_sha256=package["model_files"][variant["model_config"]])


def prepare(identifiers):
    """Build the central candidate from registered variants and their pinned live risks."""
    registry = verify_release()
    config = load_config(DEPLOY / "daily-mr-alerts.live.json")
    profiles = json.loads((DEPLOY / "burst-performance.json").read_bytes())
    if not identifiers:
        raise ValueError("Missing Rolling VP selection")
    for identifier in identifiers:
        package = verify_model(ROOT / registry["models"][identifier] / "strategy.py")
        if package["model"] != "mean_reversion_with_rolling_volume_profile":
            raise ValueError("Unexpected model family")
        variant = package["variants"][identifier]
        subscription = target(package, variant)
        key = subscription["performance_contract"]
        if key in profiles["profiles"] or any(
            t["id"] == subscription["id"] or t["path"] == subscription["path"] for t in config["targets"]
        ):
            raise ValueError("Duplicate central notifier identity")
        profiles["profiles"][key] = profile(package, variant, variant["risk_fraction"])
        config["targets"].append(subscription)
    return config, profiles


def collector_config():
    """Candidate only. Keep the existing feed configuration until BTC is verified."""
    current = read_config(ROOT / "utils/engine/deploy/market_feed/burst-binance.json")
    if "BTCUSDC" not in current["symbols"]:
        current["symbols"].append("BTCUSDC")
    return current
