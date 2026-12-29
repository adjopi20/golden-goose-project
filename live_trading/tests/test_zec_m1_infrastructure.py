"""Local deployment-source checks; syntax only, no Docker service or Telegram call."""
import json
from pathlib import Path
import subprocess

import pytest
import yaml

from live_trading.live_model.burst_breakout.zecusdc import strategy as zec
from utils.engine.monitoring import alerts,engine_alerts
from utils.engine.collectors.market_data.run import read_config

ROOT=Path(__file__).resolve().parents[2]
DEPLOY=ROOT/"live_trading/deploy"


def test_collector_keeps_all_existing_subscriptions_and_adds_zec_once():
    cfg=read_config(ROOT/"utils/engine/deploy/market_feed/burst-binance.json")
    assert cfg["symbols"]==["ETHUSDC","HYPEUSDT","INJUSDT","UNIUSDC","BNBUSDC","LTCUSDC","ZECUSDC","SOLUSDC"]
    assert cfg["venue"]=="binance" and cfg["nats_url"]=="nats://nats:4222"
    assert not any(k in cfg for k in ["api_key","secret"])


def test_worker_is_isolated_and_requires_explicit_preparation_profile():
    cfg=yaml.safe_load((DEPLOY/"zecusdc-m1.compose.yaml").read_text())
    worker=cfg["services"]["zecusdc-m1-prepared"]
    assert len(cfg["services"])==1 and worker["profiles"]==["zec-m1-prepared"]
    assert worker["networks"]==["market"] and cfg["networks"]["market"]["external"]
    assert worker["read_only"] and worker["cap_drop"]==["ALL"]
    assert not any(k in worker for k in ["env_file","ports","privileged"])
    assert "--armed" not in worker["command"] and worker["command"][0]=="--worker"
    mounts={v["target"]:v for v in worker["volumes"]}
    assert mounts["/run/settings/account.json"]["read_only"]
    assert "PREPARED_STATE" in mounts["/data"]["source"]
    assert all(not v["bind"]["create_host_path"] for v in mounts.values())


def test_one_central_notifier_preserves_every_existing_target():
    original=json.loads((DEPLOY/"burst-alerts.json").read_bytes())
    config=alerts.load_config(DEPLOY/"zecusdc-m1-alerts.json")
    assert config["monitor_id"]==original["monitor_id"]
    assert config["targets"][:-2]==original["targets"]
    assert {t["heartbeat_key"] for t in config["targets"][-2:]}=={"worker_heartbeat_ms","zec_feed_heartbeat_ms"}
    assert all(t["expected_metadata"]["worker_armed"]=="0" and t["start_when_present"] for t in config["targets"][-2:])
    overlay=yaml.safe_load((DEPLOY/"zecusdc-m1.alerts.compose.yaml").read_text())
    watcher=overlay["services"]["ops-alerts"]
    assert watcher["profiles"]==["zec-m1-prepared-monitor"]
    assert "depends_on" not in watcher and "zecusdc-m1-prepared" not in overlay["services"]
    assert all(v["read_only"] for v in watcher["volumes"])


def test_notifier_readonly_waits_for_first_feed_then_detects_outage(tmp_path):
    config=alerts.load_config(DEPLOY/"zecusdc-m1-alerts.json")
    venue=zec.BurstFuturesOrders(execution_enabled=False)
    model=zec.create_model(tmp_path/zec.Strategy.DATABASE,venue,allocation=100,expected_account_uid=12345)
    watcher=alerts.AlertStore(tmp_path/"alerts.sqlite",config["monitor_id"])
    now=1_800_000_000_000
    try:
        targets=[dict(t,path=str(model.store.path)) for t in config["targets"][-2:]]
        for t in targets:engine_alerts.poll_target(watcher,t,now,config)
        assert not watcher.db.execute("SELECT 1 FROM conditions").fetchall()
        for k,v in targets[0]["expected_metadata"].items():model.store.set_meta(k,v)
        model.store.set_meta("worker_heartbeat_ms",now)
        engine_alerts.poll_target(watcher,targets[0],now,config)
        engine_alerts.poll_target(watcher,targets[1],now,config)
        assert not watcher.db.execute("SELECT 1 FROM conditions WHERE active=1").fetchall()
        model.store.set_meta("zec_feed_heartbeat_ms",now)
        before=dict(model.store.db.execute("SELECT key,value FROM metadata"))
        for t in targets:
            assert engine_alerts.inspect_engine(t,now)==([],True)
            engine_alerts.poll_target(watcher,t,now,config)
            engine_alerts.poll_target(watcher,t,now+91_000,config)
        assert len(watcher.db.execute("SELECT 1 FROM conditions WHERE active=1 AND code='HEARTBEAT_STALE'").fetchall())==2
        assert dict(model.store.db.execute("SELECT key,value FROM metadata"))==before
        assert not model.store.db.execute("SELECT 1 FROM orders").fetchall()
    finally:watcher.close();model.store.close();venue.close()


def test_live_lifecycle_and_performance_monitor_are_separate_from_preparation():
    original=json.loads((DEPLOY/"burst-alerts.json").read_bytes())
    config=alerts.load_config(DEPLOY/"zecusdc-m1-alerts.live.json")
    assert config["targets"][:-1]==original["targets"]
    target=config["targets"][-1]
    assert target["kind"]=="futures_executor" and target["freshness_key"]=="last_reconciliation_ms"
    assert "worker_armed" not in target["expected_metadata"]
    assert target["performance_contract"] == zec.Strategy.CONTRACT
    profiles = json.loads((DEPLOY / "burst-performance.json").read_bytes())["profiles"]
    profile = profiles[target["performance_contract"]]
    assert profile["source_job"] == "ZECUSDC_aad915e3479316d7"
    assert profile["source_closed_trades"] == 189
    assert all(len(band) == 189 for band in profile["bands"].values())
    assert "zecusdc-m1-alerts.live.json" not in (DEPLOY/"zecusdc-m1.alerts.compose.yaml").read_text()


def test_live_templates_are_opt_in_and_use_main_collateral_coordination():
    cfg=yaml.safe_load((DEPLOY/"zecusdc-m1.live.compose.yaml").read_text())
    preflight=cfg["services"]["zecusdc-m1-preflight"];live=cfg["services"]["zecusdc-m1-live"]
    assert preflight["profiles"]==["zec-m1-preflight"] and live["profiles"]==["zec-m1-live"]
    assert preflight["command"][0]=="--preflight" and live["command"][0]=="--armed"
    assert live["environment"]["BINANCE_REST_BUDGET_DB"]=="/rest-budget/binance.sqlite"
    assert "ZEC_M1_MAIN_GROUP" in live["environment"]["BINANCE_REST_ACCOUNT"]
    assert "ports" not in live and live["cap_drop"]==["ALL"] and live["read_only"]
    mounts={v["target"]:v for v in live["volumes"]}
    assert mounts["/run/account-secrets"]["read_only"] and not mounts["/data"].get("read_only",False)
    assert all(not v["bind"]["create_host_path"] for v in mounts.values())
    from utils.model_registry import verify_model
    policy=verify_model(zec.__file__)["approved_live_policy"]
    assert policy["account_profile"]=="main" and policy["initial_allocation_usdc"]==100
    assert policy["margin_mode"]=="ISOLATED" and policy["auto_add_margin"] is False and policy["risk_fraction"]==.01

def test_zec_performance_alerts_begin_at_twenty_closed_trades(tmp_path):
    import sqlite3
    from contextlib import closing

    config = alerts.load_config(DEPLOY / "zecusdc-m1-alerts.live.json")
    target = dict(config["targets"][-1], path=str(tmp_path / "zec.sqlite"))
    profile = json.loads((DEPLOY / "burst-performance.json").read_bytes())["profiles"][zec.Strategy.CONTRACT]
    with closing(sqlite3.connect(target["path"])) as db:
        db.execute("CREATE TABLE metadata(key TEXT, value TEXT)")
        db.executemany("INSERT INTO metadata VALUES (?,?)", target["expected_metadata"].items())
        db.execute("CREATE TABLE audit(id INTEGER PRIMARY KEY, kind TEXT, payload TEXT)")
        for count in range(1, 21):
            payload = dict(plan=dict(equity_before_entry=str(101-count)), net_pnl="-1")
            db.execute("INSERT INTO audit(kind,payload) VALUES ('trade_closed', ?)", (json.dumps(payload),))
            db.commit()
            if count == 19:
                assert engine_alerts.performance_alerts(target, profile) == []
        issues = engine_alerts.performance_alerts(target, profile)
        assert {item["code"] for item in issues} == {"NET_LOSS", "DRAWDOWN", "LOSS_STREAK"}
        assert all(item["severity"] == engine_alerts.PERFORMANCE and "melewati P95" in item["detail"]
                   for item in issues)
