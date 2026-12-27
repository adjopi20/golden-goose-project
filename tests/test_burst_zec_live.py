"""ZEC M1 operational conformance, fake venue only; no credentials or endpoints."""
from decimal import Decimal
import hashlib
import json
import socket
import sqlite3
from unittest.mock import patch

import pandas as pd
import pytest

from live_trading.live_model.burst_breakout.zecusdc import strategy as package
from live_trading.burst_runtime import DAY, HOUR, MINUTE
from utils.engine.execution.burst_futures import BurstFuturesStore
from test_futures_execution import FakeVenue, NOW


class ZecVenue(FakeVenue):
    def convert(self, value):
        if isinstance(value, list):
            return [self.convert(v) for v in value]
        if isinstance(value, dict):
            return {k:self.convert(v) for k,v in value.items()}
        return "ZECUSDC" if value == "ETHUSDC" else value

    def get(self, path, **kwargs):
        return self.convert(super().get(path, **kwargs))

    def read(self, path, **kwargs):
        value = self.convert(super().read(path, **kwargs))
        if path == "/fapi/v1/symbolConfig":
            value[0].update(marginType="ISOLATED", isAutoAddMargin=False)
        return value


@pytest.fixture
def env(tmp_path, monkeypatch):
    clock = [NOW]
    monkeypatch.setattr("utils.engine.execution.preny_futures.time.time", lambda: clock[0]/1000)
    # Armed synthetic venue bypasses the prepared-only factory deliberately.
    config = package.Strategy.execution_config(Decimal(100), False)
    config.update(execution_enabled=True, accept_new_entries=True)
    store = BurstFuturesStore(tmp_path/package.Strategy.DATABASE, config)
    venue = ZecVenue()
    venue.account_uid = lambda: 12345
    store.set_meta("portfolio_account_uid", hashlib.sha256(b"12345").hexdigest())
    engine = package.Executor(store, venue, config)
    try:
        yield engine, store, venue, clock
    finally:
        store.close()


def opened(env, direction="long"):
    engine, store, venue, clock = env
    engine.offer(dict(sample_id="zec-test", direction=direction,
        initial_stop=990 if direction=="long" else 1010,
        eligible_timestamp_ms=clock[0], expires_timestamp_ms=clock[0]+59_999,
        confirmation_mechanisms=["initiative_candidate"]), clock[0])
    engine.cycle(clock[0])
    assert store.active()["state"] == "OPEN"
    plan = json.loads(store.active()["plan"])
    assert plan["force_exit_ms"] == plan["first_fill_ms"]+DAY
    assert engine.entry_risk_fraction({"confirmation_mechanisms":["initiative_candidate"]}) == Decimal(".01")
    assert not any(role=="ADD" for role,_ in venue.posts)
    return plan


def test_registry_import_and_describe_are_offline(capsys):
    from live_trading.live_model import load_model, verify_release
    with patch.object(socket.socket,"connect",side_effect=AssertionError("network")), patch.object(sqlite3,"connect",side_effect=AssertionError("database")):
        module = load_model(package.Strategy.ALLOCATION_ID)
        assert module is package
        assert package.main(["--describe"]) == 0
    assert json.loads(capsys.readouterr().out)["arming_allowed"] is False
    assert package.Strategy.ALLOCATION_ID in verify_release()["models"]


def test_prepared_arming_and_mutable_config_are_blocked(tmp_path):
    with pytest.raises(ValueError,match="not_authorized_for_arming"):
        package.Strategy.execution_config(100, True)
    policy = package.Strategy.model_config()
    policy["position_sizing"] = "initiative_1p5"
    assert package.Strategy.model_config()["position_sizing"] is None
    with pytest.raises(ValueError,match="not_authorized_for_arming"):
        package.create_model(tmp_path/package.Strategy.DATABASE,ZecVenue(),allocation=100,expected_account_uid=12345)
    assert not list(tmp_path.glob("*.sqlite"))


def test_factory_requires_external_identity_and_keeps_fresh_disarmed_journal(tmp_path):
    venue = ZecVenue(armed=False)
    with pytest.raises(ValueError,match="external_account_uid"):
        package.create_model(tmp_path/package.Strategy.DATABASE,venue,allocation=100,expected_account_uid=None)
    with pytest.raises(ValueError,match="canonical_journal"):
        package.create_model(tmp_path/"wrong.sqlite",venue,allocation=100,expected_account_uid=12345)
    with patch.object(socket.socket,"connect",side_effect=AssertionError("network")):
        model=package.create_model(tmp_path/package.Strategy.DATABASE,venue,allocation=100,expected_account_uid=12345)
    try:
        assert model.store.active() is None
        assert model.store.equity("100") == Decimal(100)
        assert model.executor.c["risk_fraction"] == .01
        assert not model.executor.c["execution_enabled"] and not model.executor.c["accept_new_entries"]
    finally:
        model.store.close()


@pytest.mark.parametrize("direction,sign",[("long",1),("short",-1)])
def test_rme_partial_and_native_double_r_locks_then_full_exit_24h(env,direction,sign):
    engine,store,venue,clock=env
    opened(env,direction)
    partial=next((cid for cid,row in venue.orders.items() if "-tp1" in cid),None)
    assert partial is not None
    assert Decimal(venue.orders[partial]["origQty"])>0
    for move,lock in [(10,None),(20,1),(40,2),(80,4)]:
        clock[0]+=1000;venue.clock=clock[0]
        store.set_meta("live_excursion",json.dumps(dict(setup_id="zec-test",timestamp_ms=clock[0],price=1000+sign*move)))
        if move==10:
            venue.fill(partial,price=str(1000+sign*10))
        engine.cycle(clock[0])
        native=[v for v in venue.orders.values() if v.get("algoStatus")=="NEW"]
        assert len(native)==1
        expected=990 if direction=="long" else 1010
        if lock is not None:expected=1000+sign*lock*10
        assert Decimal(native[0]["triggerPrice"])==expected
        assert not any(role=="ADD" for role,_ in venue.posts)
    clock[0]=venue.clock=NOW+DAY-1
    engine.cycle(clock[0],new_entries_ok=False)
    assert store.active() is not None and not any(role=="CLOSE" for role,_ in venue.posts)
    clock[0]=venue.clock=NOW+DAY
    engine.cycle(clock[0],new_entries_ok=False);engine.cycle(clock[0],new_entries_ok=False)
    assert store.active() is None
    closed=json.loads(store.db.execute("SELECT payload FROM audit WHERE kind='trade_closed'").fetchone()[0])
    assert closed["reason"]=="time_exit_24h"
    assert len([role for role,_ in venue.posts if role=="CLOSE"])==1
    assert venue.stop_at_close==[True]


def test_restart_rebinds_accidental_48h_plan_before_management(env):
    engine,store,venue,clock=env
    plan=opened(env);plan["force_exit_ms"]=NOW+2*DAY
    store.db.execute("UPDATE sessions SET plan=?",(json.dumps(plan),))
    restarted=package.Executor(store,venue,engine.c)
    clock[0]=venue.clock=NOW+DAY
    restarted.cycle(clock[0],new_entries_ok=False);restarted.cycle(clock[0],new_entries_ok=False)
    assert store.active() is None
    closed=json.loads(store.db.execute("SELECT payload FROM audit WHERE kind='trade_closed'").fetchone()[0])
    assert closed["reason"]=="time_exit_24h"
    assert len([role for role,_ in venue.posts if role=="ENTRY"])==1


def test_first_fill_deadline_is_not_confirmation_time_and_duplicate_entry_is_blocked(env):
    engine,store,venue,clock=env
    clock[0]=venue.clock=NOW+4000
    engine.offer(dict(sample_id="zec-test",direction="long",initial_stop=990,
        eligible_timestamp_ms=NOW,expires_timestamp_ms=NOW+59_999),clock[0])
    engine.cycle(clock[0])
    plan=json.loads(store.active()["plan"])
    assert plan["first_fill_ms"]==NOW+4000 and plan["force_exit_ms"]==NOW+4000+DAY
    engine.offer(dict(sample_id="second",direction="short",initial_stop=1010,
        eligible_timestamp_ms=NOW,expires_timestamp_ms=NOW+59_999),NOW)
    engine.cycle(NOW+5000)
    assert len([role for role,_ in venue.posts if role=="ENTRY"])==1


@pytest.mark.parametrize("allow_entry,delay",[(True,0),(False,0),(True,MINUTE)])
def test_fresh_confirmations_only_and_no_extra_efficiency_or_initiative_gate(env,monkeypatch,allow_entry,delay):
    import live_trading.burst_runtime as runtime
    _,store,_,_=env
    class Recording:
        symbol="ZECUSDC"
        offers=[]
        def offer(self,signal,now):self.offers.append(signal)
    recording=Recording();model=package.Strategy(store,recording)
    closing=NOW//HOUR*HOUR+15*MINUTE
    active=dict(sample_id="profile-test",feature_available_at_ms=closing-10*MINUTE)
    model.put("active_setup",active)
    monkeypatch.setattr(model,"minutes",lambda *a:pd.DataFrame(dict(timestamp_ms=[closing-MINUTE])))
    trace=pd.DataFrame([dict(assessment_timestamp_ms=closing,decision_reason="confirmed",decision="confirmed")])
    monkeypatch.setattr(runtime,"assess_breakout_flow",lambda *a,**k:trace)
    signal=dict(sample_id="profile-test",entry_eligible_timestamp_ms=closing,direction="long",stop=990.,entry_reference=1000.,confirmation_mechanisms=["initiative_candidate"])
    monkeypatch.setattr(runtime,"confirm_flow_entries",lambda *a,**k:([signal],trace))
    model.evaluate(closing,closing+delay,allow_entry=allow_entry)
    assert len(recording.offers)==int(allow_entry and delay<MINUTE)
    assert model.get("active_setup") is None


def test_delayed_reconciliation_of_first_fill_exits_immediately_at_24h(env):
    engine,store,venue,clock=env
    plan=opened(env)
    for field in ("actual_entry_price","actual_entry_quantity","first_fill_ms","actual_initial_price_risk"):
        plan.pop(field,None)
    plan["force_exit_ms"]=NOW+59_999+2*DAY
    store.db.execute("UPDATE sessions SET plan=?,state='ENTRY_PENDING'",(json.dumps(plan),))
    clock[0]=venue.clock=NOW+DAY+1000
    restarted=package.Executor(store,venue,engine.c)
    restarted.cycle(clock[0],new_entries_ok=False)
    restarted.cycle(clock[0],new_entries_ok=False)
    assert store.active() is None
    closed=json.loads(store.db.execute("SELECT payload FROM audit WHERE kind='trade_closed'").fetchone()[0])
    assert closed["reason"]=="time_exit_24h"
    assert len([role for role,_ in venue.posts if role=="ENTRY"])==1
    assert len([role for role,_ in venue.posts if role=="CLOSE"])==1
