"""Offline CP007 checks with a local journal and simulated Futures venue."""
from decimal import Decimal
import json
from pathlib import Path

import pytest

from live_trading.live_model import load_model
from live_trading.live_model.mean_reversion_by_volume_profile.solusdc import strategy as sol
from test_futures_execution import FakeVenue, NOW


class Venue(FakeVenue):
    def account_uid(self):
        return 12345

    def get(self, path, **kwargs):
        return json.loads(json.dumps(super().get(path, **kwargs)).replace("ETHUSDC", sol.SYMBOL))

    def read(self, path, **kwargs):
        data = json.loads(json.dumps(super().read(path, **kwargs)).replace("ETHUSDC", sol.SYMBOL))
        if path == "/fapi/v1/symbolConfig":
            data[0].update(marginType="ISOLATED", isAutoAddMargin=False)
        return data


@pytest.fixture
def model(tmp_path, monkeypatch):
    venue = Venue()
    monkeypatch.setattr(sol.time, "time", lambda: venue.clock / 1000)
    monkeypatch.setattr(sol.Strategy, "_hour", lambda self, tick: {
        "value": 15., "available_ms": tick["timestamp_ms"] // sol.HOUR * sol.HOUR
    })
    worker = sol.create_model(tmp_path / sol.DATABASE, venue, expected_account_uid=12345)
    try:
        yield worker
    finally:
        worker.store.close()


def tick(model, identity, price, stamp=NOW, *, fresh=True):
    model.ingest(dict(symbol=sol.SYMBOL, agg_trade_id=identity, price=price, quantity=1.,
                      timestamp_ms=stamp), stamp, allow_entry=fresh)


def setup_profile(model, side):
    _, opening, end = sol.session_bounds(NOW)
    model.put("mr_state", dict(opening=opening, end=end, val=995. if side == 1 else 980.,
                               vah=1020. if side == 1 else 1005., poc=1000.+side*10,
                               edge="val" if side == 1 else "vah", cooldown_until=opening,
                               rearmed=False, attempted=False, done=False, pending_touch=None))
    tick(model, 1, 1000.-side*10)
    tick(model, 2, 1000.-side*5)
    assert model.get("mr_state")["pending_touch"]["id"] == 2
    assert not model.store.active()


def test_registry_and_checkpoint():
    assert load_model(sol.ALLOCATION) is sol
    config = sol.Strategy.execution_config()
    contract = json.loads(Path(sol.__file__).with_name("contract.json").read_bytes())
    cp = json.loads(Path(contract["checkpoint"]["path"]).read_bytes())
    assert cp["evidence"]["job"] == "SOLUSDC_0049"
    assert config["model_config"] == cp["model_config"]
    assert config["model_config"]["entry_timing"] == "next_print"
    assert config["model_config"]["tp_atr_band"] == "0.5-1"
    assert config["model_config"]["reward_risk"] == 1
    assert not config["execution_enabled"] and not cp["live_activated"]


@pytest.mark.parametrize("side", [1, -1])
def test_next_print_after_restart_and_native_bracket(model, side):
    setup_profile(model, side)
    venue = model.executor.v
    model.store.close()
    restarted = sol.create_model(model.store.path, venue, expected_account_uid=12345)
    try:
        tick(restarted, 2, 1000.-side*5)
        assert not restarted.store.active()
        tick(restarted, 3, 1000.)
        signal = json.loads(restarted.store.active()["intention"])
        assert (signal["touch_id"], signal["entry_observation_id"]) == (2, 3)
        assert Decimal(signal["reference_close"]) == 1000
        assert Decimal(signal["initial_stop"]) == 1000-side*10
        restarted.executor.cycle(NOW)
        session = restarted.store.active()
        assert session["state"] == "OPEN"
        plan = json.loads(session["plan"])
        assert Decimal(plan["risk_budget"]) == 1
        assert plan["force_exit_ms"] == sol.session_bounds(NOW)[2]
        target = next(params for role, params in venue.posts if role == "TP1")
        assert target["quantity"] == plan["actual_entry_quantity"]
        assert Decimal(target["price"]) == 1000+side*10
        assert target["reduceOnly"] == "true"
        venue.fill(target["newClientOrderId"])
        restarted.executor.cycle(NOW)
        assert not restarted.store.active()
        assert restarted.store.db.execute("SELECT count(*) FROM audit WHERE kind='trade_closed'").fetchone()[0] == 1
        tick(restarted, 4, 1005.)
        tick(restarted, 5, 1000.)
        assert not restarted.store.active()
        assert sum(role == "ENTRY" for role, _ in venue.posts) == 1
    finally:
        restarted.store.close()


def test_rejection_cooldown_starts_at_next_print(model):
    setup_profile(model, 1)
    tick(model, 3, 1006., NOW+1)
    eligible = NOW+1+sol.HOUR
    assert model.get("mr_state")["cooldown_until"] == eligible
    tick(model, 4, 1000., NOW+2)
    # Keep the source continuous through cooldown, below the five-minute gap limit.
    for i in range(1, 15):
        tick(model, 4+i, 1000., NOW+i*240_000)
    tick(model, 19, 995., eligible-1)
    tick(model, 20, 994., eligible)
    tick(model, 21, 995., eligible+1)
    assert not model.get("mr_state")["pending_touch"]
    tick(model, 22, 1000., eligible+2)
    tick(model, 23, 995., eligible+3)
    tick(model, 24, 1000., eligible+4)
    assert json.loads(model.store.active()["intention"])["entry_observation_id"] == 24


@pytest.mark.parametrize("reason", ["gap", "repaired", "expired"])
def test_unusable_next_print_cannot_send_order(model, reason):
    setup_profile(model, 1)
    tick(model, 4 if reason == "gap" else 3, 1000., fresh=reason != "repaired")
    if reason == "expired":
        model.executor.cycle(NOW+10_001)
    assert not model.store.active() and not model.executor.v.posts


@pytest.mark.parametrize("side", [1, -1])
def test_distance_and_atr_cutoffs(side):
    assert sol.entry_geometry(100, 100+side*.5, side, 1) == Decimal(str(100-side*.5))
    for distance, atr in [(.49, .6), (.5, 1.01), (1, 1)]:
        with pytest.raises(ValueError, match="distance_or_atr_gate_failed"):
            sol.entry_geometry(100, 100+side*distance, side, atr)
