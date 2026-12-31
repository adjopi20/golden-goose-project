"""Offline account-level checks for the opt-in Rolling VP INJ workers."""
from contextlib import ExitStack, closing
from decimal import Decimal
import json

import pytest

from live_trading import rolling_vp_runtime as runtime
from live_trading.burst_runtime import portfolio_models
from live_trading.live_model import load_model
from live_trading.live_model.mean_reversion_with_rolling_volume_profile.worker import (
    incumbent_journals, roster_hash,
)
from utils.engine.execution.burst_futures import BurstFuturesStore
from test_inj_volume_profile_live import Venue, NOW


@pytest.mark.parametrize("group,identifier", [
    ("quiet-core", "mr_rolling_vp_inj_2_injusdt"),
    ("quiet-tail", "mr_rolling_vp_inj_3_injusdt"),
])
def test_reciprocal_orders_margin_and_recovery(tmp_path, monkeypatch, group, identifier):
    venue = Venue()
    venue.sync_time = lambda: None
    monkeypatch.setattr(runtime.time, "time", lambda: NOW / 1000)
    account = dict(account_group=group, expected_account_uid=12345, rolling_vp_id=identifier)
    original = incumbent_journals(tmp_path, group, 12345)
    module = load_model(identifier)
    path = tmp_path / (identifier + ".sqlite")
    with ExitStack() as stack:
        for journal, config in original.values():
            with closing(BurstFuturesStore(journal, config)):
                pass
        quiet = {}
        for name, (peer_group, strategy, _) in portfolio_models().items():
            if peer_group != group:
                continue
            model = runtime.incumbent_worker(name, tmp_path / strategy.DATABASE, venue, account,
                                         manage_only=group == "quiet-tail")
            stack.callback(model.store.close)
            quiet[strategy.SYMBOL] = model
            assert model.executor.c["accept_new_entries"] == (group == "quiet-core")
            assert model.executor.c == {**original[strategy.SYMBOL][1],
                                        "accept_new_entries": group == "quiet-core"}
            monkeypatch.setattr(model.executor, "market_settings", lambda: None)
            runtime.bind(model, account, preflight=False, manage_only=True)
            model.store.set_meta("worker_heartbeat_ms", NOW)
            model.store.set_meta("worker_armed", 1)
        rolling = module.create_live_worker(identifier, path, venue, dict(account, peer_journals={}))
        stack.callback(rolling.store.close)
        runtime.bind(rolling, account, preflight=False, manage_only=False)
        peers = rolling.executor.shared_account.journals
        assert set(peers) == set(original) | {"INJUSDT"}
        for model in quiet.values():
            assert model.store.meta("rolling_peer_roster") == roster_hash(peers)
            assert model.executor.shared_account.journals.keys() == peers.keys()
        hype = quiet["HYPEUSDT"]
        # An older worker writes the generic heartbeat only.
        hype.store.db.execute("UPDATE metadata SET value=? WHERE key='worker_heartbeat_ms'", (str(NOW-1),))
        with pytest.raises(ValueError, match="reciprocal peer coordination"):
            rolling.executor.entry_guard(NOW)
        hype.store.set_meta("worker_heartbeat_ms", NOW - 100_000)
        with pytest.raises(ValueError, match="reciprocal peer coordination"):
            rolling.executor.entry_guard(NOW)
        hype.store.set_meta("worker_heartbeat_ms", NOW)
        rolling.put("rolling_window", dict(start=NOW-1000, filled=0, losses=0))
        rolling.executor.offer(dict(direction="long", touch_id=1, entry_id=2, entry_ms=NOW,
                                    entry_price=1000, window_start=NOW-1000, target=1018, stop=980, atr=20), NOW)
        rolling.executor.cycle(NOW)
        assert rolling.store.active()["state"] == "OPEN"
        assert [role for role, _ in venue.posts] == ["ENTRY", "STOP", "TP1"]
        plan = json.loads(rolling.store.active()["plan"])
        for model in quiet.values():
            coordinator = model.executor.shared_account
            with coordinator.admission():
                coordinator.verify_orders(model.executor.symbol)
                assert not model.executor.position()[1]
                assert coordinator._reserved_margin("USDT", include_local=False) == (
                    Decimal(plan["actual_entry_quantity"]) * Decimal(plan["actual_entry_price"]) / 5)
                assert coordinator._reserved_margin("USDC", include_local=False) == 0
        # Missing peer heartbeats pause entries, but must not prevent recovery and exits.
        hype.store.set_meta("worker_heartbeat_ms", NOW - 100_000)
        rolling.store.close()
        resumed = module.create_live_worker(identifier, path, venue, dict(account, peer_journals={}))
        stack.callback(resumed.store.close)
        runtime.bind(resumed, account, preflight=False, manage_only=False)
        venue.clock = plan["force_exit_ms"]
        for _ in range(3):
            resumed.executor.cycle(venue.clock, new_entries_ok=False)
        assert resumed.store.active() is None
        assert venue.stop_at_close == [True]
        assert [role for role, _ in venue.posts] == ["ENTRY", "STOP", "TP1", "CLOSE"]


def test_paused_tail_cannot_reenable_entries(tmp_path):
    account = dict(account_group="quiet-tail", expected_account_uid=12345,
                   rolling_vp_id="mr_rolling_vp_inj_3_injusdt")
    with pytest.raises(ValueError, match="manage-only"):
        runtime.incumbent_worker("quiet_breakout_tail_dependent_position_addition",
                             tmp_path / "quiet_breakout_tail_dependent_position_addition.sqlite",
                             Venue(), account)

@pytest.mark.parametrize("group,identifier", [
    ("quiet-core", "mr_rolling_vp_btc_1_btcusdc"),
    ("burst", "mr_rolling_vp_btc_2_btcusdc"),
])
def test_btc_recognized_by_all_account_peers(tmp_path, monkeypatch, group, identifier):
    from test_burst_zec_live import ZecVenue
    from live_trading.live_model.burst_breakout.zecusdc.strategy import Strategy as Zec
    from live_trading.live_model.mean_reversion_with_rolling_volume_profile.worker import account_journals

    class BitcoinVenue(ZecVenue):
        def convert(self, value):
            if isinstance(value, list):
                return [self.convert(v) for v in value]
            if isinstance(value, dict):
                return {k: self.convert(v) for k, v in value.items()}
            return "BTCUSDC" if value == "ETHUSDC" else value

    venue = BitcoinVenue()
    venue.account_uid = lambda: 12345
    venue.sync_time = lambda: None
    monkeypatch.setattr(runtime.time, "time", lambda: NOW / 1000)
    ids = [identifier]
    if group == "quiet-core":
        ids.append("mr_rolling_vp_inj_2_injusdt")
    account = dict(account_group=group, expected_account_uid=12345, rolling_vp_ids=ids)
    journals = account_journals(tmp_path, account)
    expected = {"HYPEUSDT", "UNIUSDC", "BTCUSDC", "INJUSDT", "ZECUSDC" if group == "burst" else "ETHUSDC"}
    assert set(journals) == expected
    with ExitStack() as stack:
        for symbol, (path, config) in journals.items():
            if symbol == "BTCUSDC":
                continue
            with closing(BurstFuturesStore(path, config)) as store:
                if symbol == "ZECUSDC":
                    store.set_meta("zec_live_bound", "1")
                if config["allocation_id"].startswith("mr_rolling_vp_"):
                    store.set_meta("worker_symbol", symbol)
                    store.set_meta("allocation_id", config["allocation_id"])
        peers = []
        for symbol, (path, config) in journals.items():
            if config["allocation_id"].startswith("mr_rolling_vp_"):
                continue
            settings = dict(account_profile="main", account_group="burst", expected_account_uid=12345,
                            allocation_usdc=100, allow_live_execution=True)
            paused = symbol == "INJUSDT"
            model = runtime.incumbent_worker(config["allocation_id"], path, venue, account,
                                             manage_only=paused, zec_settings=settings)
            stack.callback(model.store.close)
            assert model.executor.c["accept_new_entries"] is not paused
            if symbol == "ZECUSDC":
                assert isinstance(model.executor, Zec.EXECUTOR)
            monkeypatch.setattr(model.executor, "market_settings", lambda: None)
            runtime.bind(model, account, preflight=False, manage_only=True)
            model.store.set_meta("worker_heartbeat_ms", NOW)
            model.store.set_meta("worker_armed", 1)
            peers.append(model)
        module = load_model(identifier)
        model = module.create_live_worker(identifier, journals["BTCUSDC"][0], venue, dict(account, peer_journals={}))
        stack.callback(model.store.close)
        runtime.bind(model, account, preflight=False, manage_only=False)
        model.put("rolling_window", dict(start=NOW-1000, filled=0, losses=0))
        model.executor.offer(dict(direction="long", touch_id=11, entry_id=12, entry_ms=NOW,
                                  entry_price=1000, window_start=NOW-1000, target=1015, stop=980, atr=None), NOW)
        model.executor.cycle(NOW)
        assert model.store.active()["state"] == "OPEN"
        assert [role for role, _ in venue.posts] == ["ENTRY", "STOP", "TP1"]
        for peer in peers:
            coordinator = peer.executor.shared_account
            with coordinator.admission():
                coordinator.verify_orders(peer.executor.symbol)
                assert not peer.executor.position()[1]
                assert coordinator._reserved_margin("USDC", include_local=False) > 0
                assert coordinator._reserved_margin("USDT", include_local=False) == 0
        venue.clock += 1000
        venue.fill(venue.posts[-1][1]["newClientOrderId"], maker=True)
        model.executor.cycle(venue.clock)
        assert model.store.active() is None
        assert model.get("rolling_window")["filled"] == 1


def test_burst_worker_keeps_inj_paused_and_zec_authorization(tmp_path):
    from live_trading.live_model.burst_breakout.zecusdc.strategy import Strategy as Zec
    account = dict(account_group="burst", expected_account_uid=12345,
                   rolling_vp_ids=["mr_rolling_vp_btc_2_btcusdc"])
    with pytest.raises(ValueError, match="manage-only"):
        runtime.incumbent_worker("burst_injusdt_24h_f_p15_initiative", tmp_path / "inj.sqlite", Venue(), account)
    with pytest.raises(ValueError, match="authorization"):
        runtime.incumbent_worker(Zec.ALLOCATION_ID, tmp_path / Zec.DATABASE, Venue(), account)
