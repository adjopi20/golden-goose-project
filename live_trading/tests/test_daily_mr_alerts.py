"""Offline checks for the central notifier's two Daily MR subscriptions."""
from contextlib import closing
import json
from pathlib import Path

import pytest
import yaml

from utils.engine.monitoring import alerts, engine_alerts
from utils.engine.state.futures import FuturesStore

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "live_trading/deploy"
CONFIG = DEPLOY / "daily-mr-alerts.live.json"


def test_monitor_preserves_live_targets_and_mounts_read_only():
    previous = alerts.load_config(DEPLOY / "zecusdc-m1-alerts.live.json")
    current = alerts.load_config(CONFIG)
    assert current["targets"][:-2] == previous["targets"]
    assert current["monitor_id"] == previous["monitor_id"]
    overlay = yaml.safe_load((DEPLOY / "daily-mr.alerts.compose.yaml").read_text())
    assert set(overlay["services"]) == {"ops-alerts"}
    mounts = {v["target"]: v for v in overlay["services"]["ops-alerts"]["volumes"]}
    assert set(mounts) == {"/observed-zec", "/observed-vp", "/app/config/alerts.json"}
    assert all(v["read_only"] and not v["bind"]["create_host_path"] for v in mounts.values())
    assert mounts["/app/config/alerts.json"]["source"] == "./" + CONFIG.name
    assert mounts["/observed-vp"]["source"].startswith("${VP_STATE:")
    profiles = json.loads((DEPLOY / "burst-performance.json").read_bytes())
    assert profiles["schema"] == "closed_trade_shuffle_v1"
    assert {t["performance_contract"] for t in current["targets"] if "performance_contract" in t} == set(
        profiles["profiles"]
    )


@pytest.mark.parametrize("symbol,job,count", [
    ("BNBUSDC", "BNBUSDC_0003", 94),
    ("LTCUSDC", "LTCUSDC_0002", 120),
])
def test_daily_mr_performance_and_worker_alerts(tmp_path, symbol, job, count):
    package = ROOT / "live_trading/live_model/mean_reversion_by_volume_profile" / symbol.lower()
    live = json.loads((package / "contract.json").read_bytes())
    checkpoint = json.loads((ROOT / live["checkpoint"]["path"]).read_bytes())
    config = alerts.load_config(CONFIG)
    target = next(t for t in config["targets"] if t["id"] == symbol[:3].lower() + "-vp-live")
    assert target["path"] == "/observed-vp/" + live["journal"]
    assert target["performance_contract"] == target["expected_metadata"]["strategy_contract"] == live["contract"]
    assert target["expected_metadata"]["worker_symbol"] == symbol
    profiles = json.loads((DEPLOY / "burst-performance.json").read_bytes())["profiles"]
    profile = profiles[live["contract"]]
    assert profile["checkpoint_sha256"] == live["checkpoint"]["sha256"]
    assert profile["source_job"] == checkpoint["evidence"]["job"] == job
    assert profile["source_hashes"]["trades.parquet"] == checkpoint["evidence"]["ledger_sha256"]
    assert profile["risk_fraction"] == live["risk_fraction"] == 0.012
    assert profile["source_closed_trades"] == count == checkpoint["results"]["trade_count"]
    assert (profile["simulations"], profile["seed"], profile["minimum_closed_trades"]) == (500, 20260927, 20)
    assert all(len(band) == count for band in profile["bands"].values())

    target["path"] = str(tmp_path / live["journal"])
    now = 1_800_000_000_000
    with closing(FuturesStore(target["path"], {})) as journal, closing(
        alerts.AlertStore(tmp_path / "alerts.sqlite", config["monitor_id"])
    ) as watcher:
        for key, value in {"worker_symbol": symbol, "strategy_contract": live["contract"],
                           "worker_heartbeat_ms": now, "worker_armed": 1}.items():
            journal.set_meta(key, value)
        assert engine_alerts.inspect_engine(target, now) == ([], True)
        stale, valid = engine_alerts.inspect_engine(target, now + 91_000)
        assert valid and [item["code"] for item in stale] == ["HEARTBEAT_STALE"]
        for i in range(20):
            journal.audit("trade_closed", dict(plan=dict(equity_before_entry=str(100 - i)), net_pnl="-1"))
            engine_alerts.poll_target(watcher, target, now, config, profiles)
            if i == 18:
                assert not watcher.db.execute("SELECT 1 FROM outbox").fetchall()
        engine_alerts.poll_target(watcher, target, now + 15_000, config, profiles)
        rows = watcher.db.execute("SELECT text FROM outbox").fetchall()
        assert len(rows) == 3
        assert all(symbol in row[0] and "melewati P95" in row[0] for row in rows)
        assert {r[0] for r in watcher.db.execute("SELECT code FROM conditions")} == {
            "NET_LOSS", "DRAWDOWN", "LOSS_STREAK"
        }
        journal.set_meta("worker_symbol", "OTHER")
        issues, valid = engine_alerts.inspect_engine(target, now)
        assert not valid and issues[0]["code"] == "IDENTITY_MISMATCH"
