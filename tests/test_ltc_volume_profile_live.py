from decimal import Decimal
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from live_trading.live_model.mean_reversion_by_volume_profile.ltcusdc import strategy as ltc
from test_futures_execution import FakeVenue, NOW


def translated(value):
    if isinstance(value, dict):
        return {k: translated(v) for k, v in value.items()}
    if isinstance(value, list):
        return [translated(v) for v in value]
    return "LTCUSDC" if value == "ETHUSDC" else value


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
    monkeypatch.setattr(ltc.time, "time", lambda: now[0]/1000)
    venue = Venue()
    model = ltc.create_model(tmp_path/ltc.DATABASE, venue, expected_account_uid=12345)
    try:
        yield model, venue, now
    finally:
        model.store.close()


def offer(env, direction="long", identity="first"):
    model, venue, now = env
    _, opening, end = ltc.session_bounds(now[0])
    side = 1 if direction == "long" else -1
    model.executor.offer(dict(sample_id=identity, direction=direction, initial_stop=str(1000-side*24),
        reference_close="1000", poc=str(1000+side*24), ny_session=opening,
        session_end_ms=end, touch_id=1, touch_ms=now[0],
        eligible_timestamp_ms=now[0], expires_timestamp_ms=now[0]+10_000), now[0])
    model.executor.cycle(now[0])


@pytest.mark.parametrize("direction", ["long", "short"])
def test_full_target_risk_deadline_and_restart(env, direction):
    model, venue, now = env
    offer(env, direction)
    session = model.store.active()
    assert session["state"] == "OPEN"
    plan = json.loads(session["plan"])
    assert Decimal(plan["risk_budget"]) == Decimal("1.200")
    assert plan["force_exit_ms"] == ltc.session_bounds(now[0])[2]
    target = next(params for role, params in venue.posts if role == "TP1")
    assert target["quantity"] == plan["actual_entry_quantity"]
    assert Decimal(target["price"]) == (1024 if direction == "long" else 976)
    count = len(venue.posts)
    model.executor = ltc.Executor(model.store, venue, model.executor.c)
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
    assert Decimal(plan["stop"]) > 976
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
    now[0] = ltc.session_bounds(NOW)[2]
    venue.clock = now[0]
    offer(env, identity="next-ny-session")
    assert sum(role == "ENTRY" for role, _ in venue.posts) == 2


def test_wrong_account_blocks_before_entry(env):
    model, venue, now = env
    venue.account_uid = lambda: 999
    offer(env)
    assert not venue.posts


def test_registry_selects_new_checkpoint_only():
    from live_trading.live_model import load_model
    module = load_model(ltc.ALLOCATION)
    config = module.Strategy.execution_config()
    assert config["risk_fraction"] == .012
    assert config["initial_equity"] == "100"
    assert config["model_config"]["reward_risk"] == 1.0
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


def test_profile_freeze_uses_only_prior_ny_session_and_gap_blocks(env):
    model, _, now = env
    first, opening, end = ltc.session_bounds(now[0])
    stamps = np.arange(first, opening, 60_000, dtype=np.int64)
    prices = 100+np.sin(np.arange(len(stamps))/20)
    model.store.db.executemany("INSERT INTO mr_prints VALUES (?,?,?,?)",
        [(int(i), int(stamp), float(price), 1.) for i, (stamp, price) in enumerate(zip(stamps, prices))])
    expected = ltc.build_basic_volume_profile(pd.DataFrame(dict(price=prices, qty=np.ones(len(prices)))),
                                            n_bins=50, value_area_pct=.7)
    actual = model._profile(opening, end, first)
    assert actual["poc"] == expected["poc_price"]
    model.store.db.execute("INSERT INTO mr_prints VALUES (?,?,?,?)", (len(stamps), opening, 100000., 10000.))
    assert model._profile(opening, end, first) == actual
    model.store.db.execute("DELETE FROM mr_prints WHERE stamp>=? AND stamp<?", (first, first+ltc.HOUR))
    assert model._profile(opening, end, first) is None


@pytest.mark.parametrize("direction", ["long", "short"])
def test_outside_favored_touch_and_on_setup_entry(env, monkeypatch, direction):
    model, _, now = env
    captured = []
    model.executor = SimpleNamespace(offer=lambda signal, stamp: captured.append(signal))
    _, opening, end = ltc.session_bounds(now[0])
    monkeypatch.setattr(model, "_profile", lambda *args: dict(opening=opening, end=end, val=98.,
        vah=102., poc=100., cooldown_until=opening, rearmed=False, attempted=False, done=False))
    edge = 98. if direction == "long" else 102.
    open_price = 97. if direction == "long" else 103.
    for identity, price in [(1, open_price), (2, edge), (3, edge)]:
        stamp = opening+identity
        model.ingest(dict(symbol=ltc.SYMBOL, agg_trade_id=identity, timestamp_ms=stamp,
                          price=price, quantity=1., buy=True), stamp, allow_entry=True)
    assert len(captured) == 1 and captured[0]["direction"] == direction
    assert captured[0]["touch_id"] == 2 and captured[0]["eligible_timestamp_ms"] == opening+2


def test_inside_open_is_not_eligible_and_boundary_equality_is(env, monkeypatch):
    model, _, now = env
    _, opening, end = ltc.session_bounds(now[0])
    def profile(*args):return dict(opening=opening, end=end, val=98., vah=102., poc=100.,
        cooldown_until=opening, rearmed=False, attempted=False, done=False)
    monkeypatch.setattr(model, "_profile", profile)
    for i, price in enumerate([99., 98.]):
        model.reset_profile("fixture")
        captured=[];model.executor=SimpleNamespace(offer=lambda signal, stamp: captured.append(signal))
        model.ingest(dict(symbol=ltc.SYMBOL, agg_trade_id=1, timestamp_ms=opening, price=price,
                          quantity=1., buy=True), opening, allow_entry=True)
        assert len(captured) == i


def test_failed_distance_retries_after_hour_and_inside_rearm(env):
    model, _, _ = env
    captured = []
    model.executor = SimpleNamespace(offer=lambda signal, now: captured.append(signal))
    state = dict(opening=0, end=24*ltc.HOUR, val=99.5, vah=102., poc=100., edge="val",
                 attempted=False, rearmed=False, cooldown_until=0, done=False)
    def candidate(previous, price, stamp, identity):
        model._candidate(state, dict(price=previous), dict(price=price, timestamp_ms=stamp,
                         agg_trade_id=identity), stamp, True)
    candidate(99.,99.5,0,1)
    assert not captured and state["cooldown_until"] == ltc.HOUR
    candidate(99.5,100.,1,2)
    candidate(100.,98.9,ltc.HOUR-1,3)
    assert not captured
    candidate(98.9,99.5,ltc.HOUR,4)  # Not a fresh inside-to-boundary crossing.
    assert not captured
    candidate(99.5,100.,ltc.HOUR+1,5)
    candidate(100.,98.9,ltc.HOUR+2,6)
    assert len(captured)==1 and state["done"]


def test_repaired_valid_candidate_consumed_without_order(env):
    model, _, _ = env
    captured=[];model.executor=SimpleNamespace(offer=lambda *args: captured.append(args))
    state=dict(opening=0,end=24*ltc.HOUR,val=98.,vah=102.,poc=100.,edge="val",
               attempted=False,rearmed=False,cooldown_until=0,done=False)
    model._candidate(state,dict(price=97.),dict(price=98.,timestamp_ms=0,agg_trade_id=1),30000,False)
    assert state["done"] and not captured


def test_invalid_first_touch_geometry_consumes_session(env):
    model, _, _ = env
    captured = []
    model.executor = SimpleNamespace(offer=lambda *args: captured.append(args))
    state = dict(opening=0, end=24*ltc.HOUR, val=98., vah=102., poc=100., edge="val",
                 attempted=False, rearmed=False, cooldown_until=0, done=False)
    model._candidate(state, dict(price=97.),
                     dict(price=101., timestamp_ms=0, agg_trade_id=1), 0, True)
    assert state["done"] and not captured
