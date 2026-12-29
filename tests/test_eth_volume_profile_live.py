from decimal import Decimal
import json
import hashlib
import sqlite3
from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from live_trading.live_model.mean_reversion_by_volume_profile.ethusdc import strategy as eth
from test_futures_execution import FakeVenue, NOW


def translated(value):
    if isinstance(value, dict):
        return {k: translated(v) for k, v in value.items()}
    if isinstance(value, list):
        return [translated(v) for v in value]
    return "ETHUSDC" if value == "ETHUSDC" else value


class Venue(FakeVenue):
    def account_uid(self):
        return 12345

    def get(self, path, **kwargs):
        return translated(super().get(path, **kwargs))

    def read(self, path, **kwargs):
        result = translated(super().read(path, **kwargs))
        if path == "/fapi/v1/symbolConfig":
            result[0].update(marginType="ISOLATED", isAutoAddMargin=False)
        return result


@pytest.fixture
def env(tmp_path, monkeypatch):
    now = [NOW]
    monkeypatch.setattr(eth.time, "time", lambda: now[0]/1000)
    venue = Venue()
    model = eth.create_model(tmp_path/eth.DATABASE, venue, expected_account_uid=12345)
    try:
        yield model, venue, now
    finally:
        model.store.close()


def offer(env, direction="long", identity="first"):
    model, venue, now = env
    _, opening, end = eth.session_bounds(now[0])
    side = 1 if direction == "long" else -1
    model.executor.offer(dict(sample_id=identity, direction=direction, initial_stop=str(1000-side*20),
        reference_close="1000", poc=str(1000+side*24), atr="10", ny_session=opening,
        session_end_ms=end, atr_available_ms=now[0]//eth.HOUR*eth.HOUR,
        eligible_timestamp_ms=now[0], expires_timestamp_ms=now[0]+10_000), now[0])
    model.executor.cycle(now[0])


@pytest.mark.parametrize("direction", ["long", "short"])
def test_full_target_risk_deadline_and_restart(env, direction):
    model, venue, now = env
    offer(env, direction)
    session = model.store.active()
    assert session["state"] == "OPEN"
    plan = json.loads(session["plan"])
    assert Decimal(plan["risk_budget"]) == Decimal("1.000")
    assert plan["force_exit_ms"] == eth.session_bounds(now[0])[2]
    target = next(params for role, params in venue.posts if role == "TP1")
    assert target["quantity"] == plan["actual_entry_quantity"]
    assert Decimal(target["price"]) == (1024 if direction == "long" else 976)
    count = len(venue.posts)
    model.executor = eth.Executor(model.store, venue, model.executor.c)
    now[0] += 1000
    venue.clock = now[0]
    model.executor.cycle(now[0])
    assert len(venue.posts) == count
    now[0] = venue.clock = plan["force_exit_ms"]
    model.executor.cycle(now[0], new_entries_ok=False)
    model.executor.cycle(now[0], new_entries_ok=False)
    assert model.store.active() is None
    assert venue.stop_at_close == [True]


@pytest.mark.parametrize("role", ["ENTRY", "STOP", "TP1"])
def test_lost_ack_reconciles_without_duplicate(env, role):
    model, venue, now = env
    venue.fail[role] = "timeout"
    offer(env)
    for _ in range(3):
        now[0] += 1000
        venue.clock = now[0]
        model.executor.cycle(now[0])
    assert model.store.active()["state"] == "OPEN"
    assert sum(r == role for r, _ in venue.posts) == 1


def test_rejected_target_exits_with_native_stop(env):
    model, venue, now = env
    venue.fail["TP1"] = "rejected"
    offer(env)
    model.executor.cycle(now[0])
    assert venue.position == 0 and venue.stop_at_close == [True]
    assert model.store.meta("entries_blocked") == "full_tp_rejected"


def test_partial_entry_final_vwap_uses_guarded_stop_replacement(env):
    model, venue, now = env
    venue.initial_fill = ".01"
    offer(env)
    assert any(role == "STOP" for role, _ in venue.posts)
    assert not any(role == "TP1" for role, _ in venue.posts)
    cid = next(cid for cid, order in venue.orders.items() if order.get("type") == "MARKET")
    venue.fill(cid, price="1001")
    for _ in range(3):
        now[0] += 1000
        venue.clock = now[0]
        model.executor.cycle(now[0])
    assert model.store.active() is not None, [dict(r) for r in model.store.db.execute("SELECT kind,payload FROM audit")]
    plan = json.loads(model.store.active()["plan"])
    assert Decimal(plan["actual_entry_price"]) > 1000
    assert Decimal(plan["stop"]) > 980
    assert sum(role == "ENTRY" for role, _ in venue.posts) == 1
    assert any("-guard-" in params.get("clientAlgoId", "") for _, params in venue.posts)
    assert sum(order.get("algoStatus") == "NEW" for order in venue.orders.values()) == 1


def test_tp_fill_closes_and_ny_session_quota_is_durable(env):
    model, venue, now = env
    offer(env)
    target = next(cid for cid, order in venue.orders.items() if order.get("type") == "LIMIT")
    venue.fill(target)
    model.executor.cycle(now[0])
    assert model.store.active() is None
    now[0] += 1000
    venue.clock = now[0]
    offer(env, identity="duplicate-opportunity")
    row = model.store.db.execute("SELECT state,reason FROM sessions WHERE session='duplicate-opportunity'").fetchone()
    assert row["state"] == "SKIPPED" and row["reason"] == "one_entry_per_ny_session"
    assert sum(role == "ENTRY" for role, _ in venue.posts) == 1
    now[0] = int((pd.Timestamp(NOW, unit="ms", tz="UTC").normalize()+pd.Timedelta(days=1, minutes=1)).timestamp()*1000)
    venue.clock = now[0]
    offer(env, identity="same-ny-after-utc-midnight")
    assert sum(role == "ENTRY" for role, _ in venue.posts) == 1
    now[0] = eth.session_bounds(NOW)[2]
    venue.clock = now[0]
    offer(env, identity="next-ny-session")
    assert sum(role == "ENTRY" for role, _ in venue.posts) == 2


def test_wrong_account_blocks_before_entry(env):
    model, venue, now = env
    venue.account_uid = lambda: 999
    offer(env)
    assert not venue.posts


def test_atr_matches_canonical_closed_hour_values(env):
    from indicator.research.atr import average_true_range
    model, _, _ = env
    rows = []
    for hour in range(20):
        price = 100+hour/10
        for minute in range(60):
            value = price+1 if minute == 30 else price-.5 if minute == 59 else price
            result = model._hour(dict(timestamp_ms=(hour*60+minute)*60_000, price=value))
        rows.append(dict(high=price+1, low=price-.5, close=price-.5))
    result = model._hour(dict(timestamp_ms=20*eth.HOUR, price=102.))
    frame = pd.DataFrame(rows)
    expected = average_true_range(frame.high, frame.low, frame.close, 14).iloc[-1]
    assert result["value"] == pytest.approx(expected, abs=1e-12)
    assert result["available_ms"] == 20*eth.HOUR


def test_incomplete_profile_is_checked_once_per_session_across_restart(tmp_path, monkeypatch):
    venue = Venue()
    venue.armed = False
    path = tmp_path / eth.DATABASE
    model = eth.create_model(path, venue, expected_account_uid=12345)
    _, opening, end = eth.session_bounds(NOW)
    calls = []
    original = eth.Strategy._profile

    def profile(self, *bounds):
        calls.append(bounds[0])
        return original(self, *bounds)

    monkeypatch.setattr(eth.Strategy, "_profile", profile)

    def ingest(identity, stamp):
        model.ingest(dict(symbol=eth.SYMBOL, agg_trade_id=identity, timestamp_ms=stamp,
                          price=100., quantity=1., buy=True), stamp, allow_entry=True)

    try:
        ingest(1, opening+eth.HOUR)
        ingest(2, opening+eth.HOUR+1)
        assert calls == [opening]
        assert model.get("mr_state") == dict(opening=opening, end=end, done=True)
        model.store.close()
        model = eth.create_model(path, venue, expected_account_uid=12345)
        ingest(3, opening+eth.HOUR+2)
        assert calls == [opening]
        # A coverage reset invalidates the session marker and starts collection afresh.
        ingest(5, opening+eth.HOUR+3)
        assert calls == [opening, opening]
        assert model.get("public_cursor")["agg_trade_id"] == 5
        assert model.store.db.execute("SELECT COUNT(*) FROM mr_prints").fetchone()[0] == 1
        assert not model.store.active() and not venue.posts
    finally:
        model.store.close()


def test_candidate_retry_cooldown_and_single_session_slot(env):
    model, _, _ = env
    captured = []
    model.executor = SimpleNamespace(offer=lambda signal, now: captured.append(signal))
    state = dict(opening=0, end=24*eth.HOUR, val=98., vah=102., poc=100., edge="val",
                 attempted=False, rearmed=False, cooldown_until=0, done=False)
    model._candidate(state, dict(price=100.), dict(price=98., timestamp_ms=0),
                     dict(value=.6, available_ms=0), 0, True)
    assert not captured and state["cooldown_until"] == eth.HOUR
    model._candidate(state, dict(price=98.), dict(price=100., timestamp_ms=1),
                     dict(value=1., available_ms=0), 1, True)
    model._candidate(state, dict(price=100.), dict(price=98., timestamp_ms=eth.HOUR-1),
                     dict(value=1., available_ms=0), eth.HOUR-1, True)
    assert not captured
    model._candidate(state, dict(price=100.), dict(price=98., timestamp_ms=eth.HOUR),
                     dict(value=1., available_ms=eth.HOUR), eth.HOUR, True)
    assert len(captured) == 1 and state["done"]


def test_ready_profile_still_rejects_candidate_without_completed_atr(env):
    model, _, _ = env
    captured = []
    model.executor = SimpleNamespace(offer=lambda signal, now: captured.append(signal))
    state = dict(opening=0, end=24*eth.HOUR, val=98., vah=102., poc=100., edge="val",
                 attempted=False, rearmed=False, cooldown_until=0, done=False)
    model._candidate(state, dict(price=100.), dict(price=98., timestamp_ms=0),
                     dict(value=None, available_ms=None), 0, True)
    assert not captured and not state["done"]
    assert state["cooldown_until"] == eth.HOUR
    assert json.loads(model.store.db.execute("SELECT payload FROM audit WHERE kind='candidate_rejected'").fetchone()[0])["reason"] == "atr_unready"


def test_registry_selects_new_checkpoint_only():
    from live_trading.live_model import load_model
    module = load_model(eth.ALLOCATION)
    config = module.Strategy.execution_config()
    assert config["risk_fraction"] == .01
    assert config["initial_equity"] == "100"
    assert config["model_config"]["reward_risk"] == 1.2
    assert config["model_config"]["tp_atr_band"] == "0.5-3"
    assert config["model_config"]["retry_failed_candidate"] is True


@pytest.mark.parametrize("direction", ["long", "short"])
def test_partial_target_then_stop_reconciles_remaining_position(env, direction):
    model, venue, now = env
    offer(env, direction)
    target = next(cid for cid, order in venue.orders.items() if order.get("type") == "LIMIT")
    quantity = Decimal(venue.orders[target]["origQty"])/2
    venue.fill(target, quantity=str(quantity), terminal=False)
    venue.stop_out(price="980" if direction == "long" else "1020")
    model.executor.cycle(now[0])
    model.executor.cycle(now[0])
    assert model.store.active() is None and venue.position == 0
    assert sum(role == "ENTRY" for role, _ in venue.posts) == 1


@pytest.mark.parametrize("failure", ["timeout", "rejected"])
def test_guard_failure_keeps_initial_native_protection(env, failure):
    model, venue, now = env
    venue.initial_fill = ".01"
    offer(env)
    cid = next(cid for cid, order in venue.orders.items() if order.get("type") == "MARKET")
    venue.fill(cid, price="1001")
    venue.fail["STOP"] = failure
    now[0] += 1000
    venue.clock = now[0]
    model.executor.cycle(now[0])
    assert any(order.get("algoStatus") == "NEW" for order in venue.orders.values())
    assert sum(role == "ENTRY" for role, _ in venue.posts) == 1
    if failure == "rejected":
        assert model.store.meta("entries_blocked") == "fixed_stop_replacement_rejected"
        assert venue.position == 0


def test_repaired_candidate_is_consumed_without_order(env):
    model, _, _ = env
    captured = []
    model.executor = SimpleNamespace(offer=lambda *args: captured.append(args))
    state = dict(opening=0, end=24*eth.HOUR, val=98., vah=102., poc=100., edge="val",
                 attempted=False, rearmed=False, cooldown_until=0, done=False)
    model._candidate(state, dict(price=100.), dict(price=98., timestamp_ms=0),
                     dict(value=1., available_ms=0), 30_000, False)
    assert state["done"] and not captured


def test_profile_freeze_uses_only_prior_ny_session_and_gap_blocks(env):
    model, _, now = env
    first, opening, end = eth.session_bounds(now[0])
    stamps = np.arange(first, opening, 60_000, dtype=np.int64)
    prices = 100+np.sin(np.arange(len(stamps))/20)
    model.store.db.executemany("INSERT INTO mr_prints VALUES (?,?,?,?)",
        [(int(i), int(stamp), float(price), 1.) for i, (stamp, price) in enumerate(zip(stamps, prices))])
    expected = eth.build_basic_volume_profile(pd.DataFrame(dict(price=prices, qty=np.ones(len(prices)))),
                                            n_bins=50, value_area_pct=.7)
    actual = model._profile(opening, end, first)
    assert actual["poc"] == expected["poc_price"]
    model.store.db.execute("INSERT INTO mr_prints VALUES (?,?,?,?)", (len(stamps), opening, 100000., 10000.))
    assert model._profile(opening, end, first) == actual
    model.store.db.execute("DELETE FROM mr_prints WHERE stamp>=? AND stamp<?", (first, first+eth.HOUR))
    assert model._profile(opening, end, first) is None


@pytest.mark.parametrize("side", [1, -1])
def test_distance_and_atr_cutoffs(side):
    assert eth.entry_geometry(100, 100 + side * .5, side, 1) > 0
    assert eth.entry_geometry(100, 100 + side * 2.99, side, 1) > 0
    for distance, atr in ((.49, .5), (.5, 1.01), (3, 1), (3.01, 1)):
        with pytest.raises(ValueError, match="distance_or_atr_gate_failed"):
            eth.entry_geometry(100, 100 + side * distance, side, atr)


@pytest.mark.parametrize("price,edge", [(97., "val"), (98., "val"), (102., "vah"),
                                        (103., "vah"), (100., None)])
def test_open_locks_favored_edge(env, monkeypatch, price, edge):
    model, _, now = env
    _, opening, end = eth.session_bounds(now[0])
    profile = dict(opening=opening, end=end, val=98., vah=102., poc=100.,
                   attempted=False, rearmed=False, cooldown_until=opening, done=False)
    monkeypatch.setattr(model, "_profile", lambda *args: profile)
    monkeypatch.setattr(model, "_hour", lambda tick: dict(value=1., available_ms=opening))
    captured = []
    model.executor = SimpleNamespace(offer=lambda signal, stamp: captured.append(signal))
    model.ingest(dict(symbol=eth.SYMBOL, agg_trade_id=1, timestamp_ms=opening, price=price,
                      quantity=1., buy=True), opening, allow_entry=True)
    assert model.get("mr_state").get("edge") == edge
    assert model.get("mr_state")["done"] == (edge is None or price in (98., 102.))
    assert len(captured) == int(price in (98., 102.))


def test_quiet_account_cannot_be_reused(tmp_path):
    path = tmp_path / eth.DATABASE
    with pytest.raises(ValueError, match="Quiet Breakout"):
        eth.create_model(path, Venue(), expected_account_uid=12345, account_group="quiet-core")
    with closing(sqlite3.connect(tmp_path / "portfolio-accounts.sqlite")) as db, db:
        db.execute("CREATE TABLE account_uids(name TEXT PRIMARY KEY, uid_hash TEXT UNIQUE)")
        db.execute("INSERT INTO account_uids VALUES (?,?)", ("quiet-core", hashlib.sha256(b"12345").hexdigest()))
    with pytest.raises(ValueError, match="Quiet Breakout"):
        eth.create_model(path, Venue(), expected_account_uid=12345, account_group="different")
    assert not path.exists()
