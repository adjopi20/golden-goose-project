"""Prepared ZEC worker transport/shutdown and readiness; no real endpoints."""
from argparse import Namespace
import json
from pathlib import Path
import signal
import socket
import sqlite3
from unittest.mock import patch

import pytest
import requests

from live_trading.live_model.burst_breakout.zecusdc import strategy as zec
from test_futures_execution import NOW


@pytest.fixture
def settings(tmp_path,monkeypatch):
    monkeypatch.delenv("BINANCE_REST_BUDGET_DB",raising=False)
    path=tmp_path/"account.json"
    path.write_text(json.dumps(dict(allocation_usdc="100",expected_account_uid="12345")))
    return Namespace(database=tmp_path/zec.Strategy.DATABASE,account_settings=path,
                     market_nats_url="nats://nats:4222",duration=1)


def tick(stamp=NOW,seq=1):
    return dict(symbol="ZECUSDC",timestamp_ms=stamp,agg_trade_id=seq,price=1000.,quantity=1.,buy=True)


@pytest.mark.parametrize("args",[["--armed"],["--worker"],["--duration","1"],
    ["--worker","--database","db","--account-settings","settings","--market-nats-url","nats://nats:4222","--duration","0"]])
def test_bad_or_armed_cli_does_no_io(args):
    with patch.object(socket.socket,"connect",side_effect=AssertionError("network")),patch.object(sqlite3,"connect",side_effect=AssertionError("database")):
        with pytest.raises(SystemExit) as exc:zec.main(args)
    assert exc.value.code==2


@pytest.mark.parametrize("change",[{"api_key":"forbidden"},{"allocation_usdc":0},{"expected_account_uid":None}])
def test_invalid_external_settings_fail_closed(settings,change,monkeypatch):
    account=json.loads(settings.account_settings.read_text());account.update(change)
    settings.account_settings.write_text(json.dumps(account))
    monkeypatch.setattr(zec,"run_stream",lambda *a,**k:pytest.fail("stream entered"))
    with pytest.raises((ValueError,TypeError)):
        zec.run_worker(settings)
    assert not settings.database.exists()


@pytest.mark.parametrize("ending",["return","sigterm","failure"])
def test_worker_public_only_and_cleanup_releases_writer(settings,monkeypatch,ending):
    seen=[];previous=signal.getsignal(signal.SIGTERM)
    def run(models,venue,market,**kwargs):
        model=models["ZECUSDC"];seen.append((model,venue))
        assert not venue.armed and venue.api_key_file is None and venue.hmac_secret_file is None
        assert market.model is model and market.symbol=="ZECUSDC" and kwargs==dict(duration=1)
        assert model.store.meta("worker_armed")=="0"
        model.ingest(tick(),NOW,allow_entry=True)
        assert model.store.meta("zec_feed_heartbeat_ms")==str(NOW)
        assert not model.store.db.execute("SELECT 1 FROM orders").fetchall()
        if ending=="sigterm":signal.getsignal(signal.SIGTERM)(signal.SIGTERM,None)
        if ending=="failure":raise RuntimeError("synthetic stream failure")
    monkeypatch.setattr(zec,"run_stream",run)
    with patch.object(requests.Session,"request",side_effect=AssertionError("HTTP")),patch.object(socket.socket,"connect",side_effect=AssertionError("network")):
        if ending=="failure":
            with pytest.raises(RuntimeError,match="synthetic"):zec.run_worker(settings)
        else:assert zec.run_worker(settings)==0
    assert signal.getsignal(signal.SIGTERM)==previous
    with pytest.raises(sqlite3.ProgrammingError):seen[0][0].store.db.execute("SELECT 1")
    # Same process can restart: the old writer lease/DB handle was released.
    venue=zec.BurstFuturesOrders(execution_enabled=False)
    model=zec.create_model(settings.database,venue,allocation=100,expected_account_uid=12345)
    try:
        assert not model.store.db.execute("SELECT 1 FROM orders").fetchall()
    finally:model.store.close();venue.close()


def test_catchup_and_gap_do_not_fabricate_fresh_feed(settings,monkeypatch):
    def run(models,*_,**kwargs):
        m=models["ZECUSDC"]
        m.ingest(tick(),NOW,allow_entry=False)
        m.ingest(tick(NOW+60_000,2),NOW+86_400_000,allow_entry=False)
        assert m.store.meta("zec_feed_heartbeat_ms")==str(NOW)
        with pytest.raises(ValueError,match="unreconciled"):
            m.ingest(tick(NOW+120_000,4),NOW+120_000,allow_entry=False)
        assert m.store.meta("zec_feed_heartbeat_ms")==str(NOW)
    monkeypatch.setattr(zec,"run_stream",run)
    zec.run_worker(settings)


def test_preparation_refuses_preexisting_execution_history(settings,monkeypatch):
    venue=zec.BurstFuturesOrders(execution_enabled=False)
    model=zec.create_model(settings.database,venue,allocation=100,expected_account_uid=12345)
    model.store.db.execute("INSERT INTO funding VALUES ('real','0.01','{}')")
    model.store.close();venue.close()
    monkeypatch.setattr(zec,"run_stream",lambda *a,**k:pytest.fail("real journal reused"))
    with pytest.raises(ValueError,match="requires_nonexecuted_journal"):
        zec.run_worker(settings)
    with sqlite3.connect(settings.database) as db:
        assert db.execute("SELECT amount FROM funding").fetchone()[0]=="0.01"


def test_worker_cli_routes_only_explicit_preparation(settings,monkeypatch):
    called=[];monkeypatch.setattr(zec,"run_worker",lambda args:called.append(args) or 0)
    assert zec.main(["--worker","--database",str(settings.database),"--account-settings",str(settings.account_settings),"--market-nats-url",settings.market_nats_url])==0
    assert len(called)==1
