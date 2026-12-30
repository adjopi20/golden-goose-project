"""Offline checks for the central notifier's four Daily MR subscriptions."""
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
    assert current["targets"][:-4] == previous["targets"]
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
    for profile in profiles["profiles"].values():
        assert profile["minimum_closed_trades"] == 20
        assert (profile["simulations"], profile["seed"]) == (500, 20260927)
        assert set(profile["p99"]) == {"net_loss", "drawdown", "loss_streak"}
        for key, limits in profile["p99"].items():
            assert len(limits) == profile["source_closed_trades"]
            assert all(limit >= pair[1] for limit, pair in zip(limits, profile["bands"][key]))


@pytest.mark.parametrize("symbol,job,count", [
    ("BNBUSDC", "BNBUSDC_0003", 94),
    ("LTCUSDC", "LTCUSDC_0002", 120),
    ("ETHUSDC", "ETHUSDC_0008", 201),
    ("SOLUSDC", "SOLUSDC_0049", 90),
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
    assert profile["risk_fraction"] == live["risk_fraction"] == (0.012 if symbol in ("BNBUSDC", "LTCUSDC") else 0.01)
    assert profile["source_closed_trades"] == count == checkpoint["results"]["trade_count"]
    assert (profile["simulations"], profile["seed"], profile["minimum_closed_trades"]) == (500, 20260927, 20)
    assert all(len(band) == count for band in profile["bands"].values())
    assert profile["p99"].keys() == profile["bands"].keys()
    for key, limits in profile["p99"].items():
        assert len(limits) == count
        assert all(limit >= pair[1] for limit, pair in zip(limits, profile["bands"][key]))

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
        # Equality with P99 is quiet even when both metrics exceed their means.
        exact = dict(profile, p99={key: [value] * count for key, value in
                                   {"drawdown": 0.2, "loss_streak": 20}.items()})
        assert engine_alerts.performance_alerts(target, exact) == []
        engine_alerts.poll_target(watcher, target, now + 15_000, config, profiles)
        rows = watcher.db.execute("SELECT text FROM outbox").fetchall()
        assert len(rows) == 1
        assert symbol in rows[0][0] and rows[0][0].count("· P99") == 2
        assert "Kerugian net kumulatif" not in rows[0][0]
        assert {r[0] for r in watcher.db.execute("SELECT code FROM conditions")} == {"UNDERPERFORMANCE_P99"}
        journal.set_meta("worker_symbol", "OTHER")
        issues, valid = engine_alerts.inspect_engine(target, now)
        assert not valid and issues[0]["code"] == "IDENTITY_MISMATCH"


def test_p99_daily_reminder_and_recovery_survive_restart(tmp_path):
    config = alerts.load_config(CONFIG)
    target = config["targets"][-1]
    store_path = tmp_path / "outbox.sqlite"
    now = 1_800_000_000_000
    day = 86_400_000
    alert = alerts.issue("UNDERPERFORMANCE_P99", "P99", severity=engine_alerts.PERFORMANCE)
    with closing(alerts.AlertStore(store_path, config["monitor_id"])) as watcher:
        engine_alerts.observe_p99(watcher, target, alert, now, config["monitor_id"])
        watcher.db.execute("UPDATE outbox SET status='SENT',delivered_ms=?", (now+1000,))
    with closing(alerts.AlertStore(store_path, config["monitor_id"])) as watcher:
        for offset, condition in [(day, alert), (day+1000, alert), (day+2000, None),
                                  (day+3000, None), (day+4000, alert), (2*day+1000, alert)]:
            engine_alerts.observe_p99(watcher, target, condition, now+offset, config["monitor_id"])
        assert [tuple(row) for row in watcher.db.execute("SELECT kind,created_ms FROM outbox")] == [
            ("OPEN", now), ("OPEN", now+day+1000), ("RECOVERY", now+day+2000),
            ("OPEN", now+day+4000)
        ]
        # The undelivered reminder was superseded by recovery; only one new warning is pending.
        assert watcher.db.execute("SELECT COUNT(*) FROM outbox WHERE status='PENDING' AND kind='OPEN'").fetchone()[0] == 1


def test_warmup_only_suppresses_initial_disarmed_alert(tmp_path):
    config = alerts.load_config(CONFIG)
    target = dict(config["targets"][-1], path=str(tmp_path / "sol.sqlite"))
    now = 1_800_000_000_000
    with closing(FuturesStore(target["path"], {})) as journal, closing(
        alerts.AlertStore(tmp_path / "outbox.sqlite", config["monitor_id"])
    ) as watcher:
        for key, value in target["expected_metadata"].items():
            journal.set_meta(key, value)
        journal.set_meta("worker_heartbeat_ms", now)
        for offset, armed in [(0, 0), (15_000, 1), (30_000, 0), (90_000, 0)]:
            journal.set_meta("worker_armed", armed)
            engine_alerts.poll_target(watcher, target, now+offset, config)
        rows = watcher.db.execute("SELECT created_ms FROM outbox").fetchall()
        assert [r[0] for r in rows] == [now+90_000]
