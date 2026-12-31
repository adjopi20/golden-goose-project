"""Offline Rolling VP parity, native order lifecycle and central notifier tests."""
from contextlib import closing
from decimal import Decimal
import hashlib
import json

import pytest
import yaml

from live_trading.live_model import ROOT, load_model, verify_release
from live_trading.live_model.mean_reversion_with_rolling_volume_profile import execution, worker
from live_trading.live_model.mean_reversion_with_rolling_volume_profile import policy
from live_trading.live_model.mean_reversion_with_rolling_volume_profile.btcusdc import strategy as btc
from live_trading.deploy import rolling_vp_notifier as notify
from live_trading import rolling_vp_runtime
from utils.engine.monitoring import alerts, engine_alerts
from utils.engine.execution.burst_futures import HOLD_MS, BurstFuturesStore
from utils.model_registry import verify_model
from test_inj_volume_profile_live import Venue, NOW

INJ2 = "mr_rolling_vp_inj_2_injusdt"
INJ3 = "mr_rolling_vp_inj_3_injusdt"
BTC1 = "mr_rolling_vp_btc_1_btcusdc"
BTC2 = "mr_rolling_vp_btc_2_btcusdc"
HOUR = policy.HOUR
inj = load_model(INJ3)


@pytest.mark.parametrize("identifier", [INJ2, INJ3, BTC1, BTC2])
def test_exact_selection_and_independent_policy(identifier):
    module = btc if identifier.startswith("mr_rolling_vp_btc") else inj
    package = verify_model(module.__file__)
    variant = package["variants"][identifier]
    grid = json.loads((ROOT / package["research"]["grid"]).read_bytes())
    lane = module.create_model(identifier)
    assert lane.config == grid[variant["grid_position"] - 1]
    assert lane is not module.create_model(identifier)
    assert variant["initial_equity"] == 100
    assert variant["journal"] == identifier + ".sqlite"
    assert (identifier in verify_release()["models"]) == (module is not btc)


def ticks(symbol="INJUSDT", side=1):
    # Discard the initial partial hour. The next 24 closed candles give a
    # volume concentration at 1000 and a range of 991 to 1009.
    base = NOW // HOUR * HOUR
    count = 0
    for hour in range(27):
        prices = [1000, 991, 1009, 1000]
        if hour == 25:
            prices = [981, 979, 1000, 1000]
        if hour == 26:
            prices = [990, 991, 1020]
        for offset, price in enumerate(prices):
            count += 1
            value = 1000 + (price - 1000) * side
            if hour == 25 and price == 1000:
                value = 1000.2
            if hour == 26 and offset == 0 and side == -1:
                value = 1010.4
            yield dict(symbol=symbol, agg_trade_id=count, timestamp_ms=base + hour * HOUR + offset,
                       price=value, quantity=100 if price == 1000 else 1)


@pytest.mark.parametrize("side", [1, -1])
def test_closed_candle_signal_and_filters(side):
    lane = inj.create_model(INJ3)
    events = list(ticks(side=side))
    signals = [s for t in events if (s := lane.ingest(t, allow_entry=True))]
    assert len(signals) == 1
    signal = signals[0]
    assert signal["entry_ms"] == events[-3]["timestamp_ms"]
    assert signal["stop"] == 1000 - 21 * side
    assert signal["direction"] == ("long" if side == 1 else "short")
    assert signal["atr"] == pytest.approx(18 * 13 / 14 + (21.2 if side == 1 else 21) / 14)
    # Price/ATR bands and stop distance reject this setup under INJ-2.
    assert not policy.passes_filters(inj.create_model(INJ2).config,
                                     signal, signal["entry_price"], 5)


def test_bounds_and_quota():
    signal = dict(direction="long", stop=980, target=1010, atr=20)
    assert not policy.passes_filters(btc.create_model(BTC1).config, signal, 1000, 4)
    assert policy.passes_filters(btc.create_model(BTC2).config, signal, 1000, 4)
    signal.update(stop=990, target=1010, atr=20)
    assert not policy.passes_filters(inj.create_model(INJ3).config, signal, 1000, 5)
    signal.update(stop=989, target=1011, atr=22)
    assert policy.passes_filters(inj.create_model(INJ3).config, signal, 1000, 5)
    assert not policy.passes_filters(inj.create_model(INJ2).config, signal, 1000, 5)
    signal.update(atr=5.5)
    assert not policy.passes_filters(inj.create_model(INJ3).config, signal, 1000, 5)


def build_worker(tmp_path, venue, identifier=INJ3, uid=12345, group="test-rolling-a", peers=None):
    package = verify_model(inj.__file__)
    variant = package["variants"][identifier]
    variant["account_group"] = group
    account = dict(expected_account_uid=uid, account_group=group, peer_journals=peers or {})
    return worker.create_worker(package, identifier, inj.create_model(identifier),
                                tmp_path / variant["journal"], venue, account)


def test_journal_restore_and_stale_repair(tmp_path):
    venue = Venue()
    venue.armed = False
    events = list(ticks())
    first = build_worker(tmp_path, venue)
    with closing(first.store):
        for tick in events[:-3]:
            first.ingest(tick, tick["timestamp_ms"], allow_entry=False)
    second = build_worker(tmp_path, venue)
    with closing(second.store):
        tick = events[-3]
        second.ingest(tick, tick["timestamp_ms"], allow_entry=True)
        assert second.get("public_cursor") == tick
        assert second.policy.atr == pytest.approx(18 * 13 / 14 + 21.2 / 14)
        assert second.store.active() is None
        second.ingest(events[-1], events[-1]["timestamp_ms"], allow_entry=True)
        assert second.policy.profile is None
        assert not second.policy.hours


def test_exclusive_owner(tmp_path):
    first = build_worker(tmp_path, Venue())
    with closing(first.store):
        first.executor.shared_account.bind_portfolio_account(NOW)
        with pytest.raises(ValueError, match="conflict"):
            build_worker(tmp_path, Venue(), INJ2, peers={"INJUSDT": {}})
        for group in ("burst", "daily-mean-reversion"):
            with pytest.raises(ValueError, match="account group"):
                build_worker(tmp_path, Venue(), INJ2, group=group)
        second = build_worker(tmp_path, Venue(), INJ2, group="test-rolling-b")
        with closing(second.store):
            with pytest.raises(ValueError, match="already_used"):
                second.executor.shared_account.bind_portfolio_account(NOW)


def test_account_rosters_and_authorized_mapping(tmp_path):
    expected = {
        BTC1: ("quiet-core", "BTCUSDC"), BTC2: ("burst", "BTCUSDC"),
        INJ2: ("quiet-core", "INJUSDT"), INJ3: ("quiet-tail", "INJUSDT"),
    }
    seen = set()
    for module in (btc, inj):
        package = verify_model(module.__file__)
        for identifier, variant in package["variants"].items():
            key = variant["account_group"], package["symbol"]
            assert key == expected[identifier] and key not in seen
            seen.add(key)
            assert key[1] not in worker.incumbent_journals(tmp_path, key[0], 12345)
    assert len(seen) == 4
    assert "INJUSDT" in worker.incumbent_journals(tmp_path, "burst", 12345)
    with pytest.raises(ValueError, match="evidence incomplete"):
        btc.create_live_worker(BTC1, tmp_path / (BTC1 + ".sqlite"), Venue(),
                               dict(account_group="quiet-core", expected_account_uid=12345))
    with pytest.raises(ValueError, match="allocation account mismatch"):
        inj.create_live_worker(INJ2, tmp_path / (INJ2 + ".sqlite"), Venue(),
                               dict(account_group="quiet-tail", expected_account_uid=12345))


def test_quiet_core_peers_and_reserved_margin(tmp_path):
    venue = Venue()
    group = "quiet-core"
    peers = worker.incumbent_journals(tmp_path, group, 12345)
    assert set(peers) == {"HYPEUSDT", "ETHUSDC", "UNIUSDC"}
    account = dict(expected_account_uid=12345, account_group=group, peer_journals={})
    path = tmp_path / (INJ2 + ".sqlite")
    with pytest.raises(ValueError, match="existing peer journals"):
        inj.create_live_worker(INJ2, path, venue, account)
    for symbol, (journal, config) in peers.items():
        with closing(BurstFuturesStore(journal, config)) as store:
            store.set_meta("worker_symbol", symbol)
            store.set_meta("key_hash", hashlib.sha256(venue._key.encode()).hexdigest())
            if symbol == "HYPEUSDT":
                plan = dict(entry_leverage=5, actual_entry_price="100", actual_entry_quantity="1", notional="100")
                store.db.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?)",
                                 ("hype", "hype", "{}", json.dumps(plan), "OPEN", None))
    model = inj.create_live_worker(INJ2, path, venue, account)
    with closing(model.store):
        coordinator = model.executor.shared_account
        coordinator.bind_portfolio_account(NOW)
        with pytest.raises(ValueError, match="reciprocal peer coordination"):
            model.executor.entry_guard(NOW)
        with coordinator.admission():
            assert coordinator._reserved_margin("USDT", include_local=False) == Decimal(20)
            assert coordinator._reserved_margin("USDC", include_local=False) == 0
            assert coordinator.balance("USDT", NOW) == (Decimal(100), Decimal(180))
        assert model.store.meta("allocation_id") == INJ2
        assert model.store.meta("strategy_contract") == "MR-ROLLING-VP_INJ-2-INJUSDT"


def offer(model, stamp, side=1, entry_id=2):
    window = model.get("rolling_window")
    if not window:
        window = dict(start=stamp - 1000, filled=0, losses=0)
        model.put("rolling_window", window)
    model.executor.offer(dict(direction="long" if side == 1 else "short", touch_id=1, entry_id=entry_id,
                              entry_ms=stamp, entry_price=1000, window_start=window["start"],
                              target=1000 + 18 * side, stop=1000 - 20 * side, atr=20), stamp)


@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("lost", [None, "ENTRY", "STOP", "TP1"])
def test_native_bracket_deadline_and_restart(tmp_path, monkeypatch, side, lost):
    venue = Venue()
    monkeypatch.setattr(execution.time, "time", lambda: venue.clock / 1000)
    model = build_worker(tmp_path, venue)
    with closing(model.store):
        model.executor.shared_account.bind_portfolio_account(NOW)
        if lost:
            venue.fail[lost] = "timeout"
        offer(model, NOW, side)
        for _ in range(3):
            model.executor.cycle(NOW)
        plan = json.loads(model.store.active()["plan"])
        assert plan["force_exit_ms"] == NOW + HOLD_MS
        assert Decimal(plan["risk_budget"]) == Decimal("1")
        assert [role for role, _ in venue.posts] == ["ENTRY", "STOP", "TP1"]
        assert Decimal(venue.posts[1][1]["triggerPrice"]) == 1000 - 20 * side
        assert Decimal(venue.posts[2][1]["price"]) == 1000 + 18 * side
        assert venue.posts[2][1]["quantity"] == plan["actual_entry_quantity"]
    model = build_worker(tmp_path, venue)
    with closing(model.store):
        venue.clock = NOW + HOLD_MS
        for _ in range(3):
            model.executor.cycle(venue.clock, new_entries_ok=False)
        assert model.store.active() is None
        assert venue.stop_at_close == [True]
        assert model.get("rolling_window")["filled"] == 1
        assert model.store.db.execute("SELECT count(*) FROM audit WHERE kind='trade_closed'").fetchone()[0] == 1


def test_quote_rejection_does_not_consume_quota(tmp_path, monkeypatch):
    venue = Venue()
    monkeypatch.setattr(execution.time, "time", lambda: NOW / 1000)
    model = build_worker(tmp_path, venue)
    with closing(model.store):
        model.executor.shared_account.bind_portfolio_account(NOW)
        offer(model, NOW)
        monkeypatch.setattr(model.executor, "quote", lambda now: dict(askPrice="1017", bidPrice="1016"))
        model.executor.cycle(NOW)
        assert not venue.posts
        assert model.get("rolling_window")["filled"] == 0
        assert model.store.active() is None


@pytest.mark.parametrize("wins,limit", [(False, 2), (True, 4)])
def test_window_quota_after_reconciled_closures(tmp_path, monkeypatch, wins, limit):
    venue = Venue()
    monkeypatch.setattr(execution.time, "time", lambda: venue.clock / 1000)
    model = build_worker(tmp_path, venue)
    with closing(model.store):
        model.executor.shared_account.bind_portfolio_account(NOW)
        for entry in range(limit):
            offer(model, venue.clock, entry_id=entry+2)
            model.executor.cycle(venue.clock)
            assert model.store.active()["state"] == "OPEN"
            venue.clock += 1000
            if wins:
                venue.fill(venue.posts[-1][1]["newClientOrderId"], maker=True)
            else:
                venue.stop_out(price="980")
            model.executor.cycle(venue.clock)
            assert model.store.active() is None
            assert model.get("rolling_window")["filled"] == entry+1
        offer(model, venue.clock, entry_id=limit+2)
        assert model.store.active() is None
        assert sum(role == "ENTRY" for role, _ in venue.posts) == limit


def test_collector_candidate_preserves_existing_symbols():
    base = notify.read_config(ROOT / "utils/engine/deploy/market_feed/burst-binance.json")
    candidate = notify.collector_config()
    assert candidate["symbols"] == base["symbols"] + ["BTCUSDC"]
    assert candidate["symbols"].count("INJUSDT") == 1


@pytest.mark.parametrize("number,identifier,group", [(2, INJ2, "quiet-core"), (3, INJ3, "quiet-tail")])
def test_disarmed_compose_worker(tmp_path, monkeypatch, number, identifier, group):
    base = yaml.safe_load((notify.DEPLOY / "hype-burst.compose.yaml").read_text())["services"]
    overlay = yaml.safe_load((notify.DEPLOY / "rolling-vp-inj.compose.yaml").read_text())["services"]
    service = overlay[f"rolling-vp-inj-{number}"]
    assert service["environment"]["BINANCE_REST_ACCOUNT"] == group
    assert "--armed" not in service["command"]
    assert "env_file" not in service and service["read_only"]
    assert service["volumes"][0]["target"] == "/data"
    assert service["volumes"][2]["read_only"]
    assert "--manage-only" in overlay["hype-quiet-tail"]["entrypoint"]
    assert all(set(overlay[name]) == {"entrypoint"} for name in overlay.keys() & base.keys())
    assert set(overlay) - set(base) == {"rolling-vp-inj-2", "rolling-vp-inj-3"}
    account = dict(expected_account_uid=12345, account_group=group, rolling_vp_id=identifier)
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps(account))
    for path, config in worker.incumbent_journals(tmp_path, group, 12345).values():
        with closing(BurstFuturesStore(path, config)):
            pass
    monkeypatch.setenv("BINANCE_REST_ACCOUNT", group)
    monkeypatch.setenv("BINANCE_REST_BUDGET_DB", str(tmp_path / "budget.sqlite"))

    def stream(models, venue, market, **kwargs):
        model = models["INJUSDT"]
        assert not venue.armed and not model.executor.c["accept_new_entries"]
        assert model.store.meta("allocation_id") == identifier
        assert market.model is model
        for tick in ticks():
            model.ingest(tick, tick["timestamp_ms"], allow_entry=True)
        assert model.store.active() is None
        assert model.policy.profile is not None

    monkeypatch.setattr(rolling_vp_runtime, "run_stream", stream)
    args = list(service["command"])
    args[args.index("--database") + 1] = str(tmp_path / (identifier + ".sqlite"))
    args[args.index("--account-settings") + 1] = str(settings)
    assert rolling_vp_runtime.main(args) == 0


def test_generated_notifier_matches_verified_ledgers():
    config, profiles = notify.prepare([INJ2, INJ3])
    previous = alerts.load_config(notify.DEPLOY / "daily-mr-alerts.live.json")
    assert config["targets"][:-2] == previous["targets"]
    assert config == alerts.load_config(notify.DEPLOY / "rolling-vp-alerts.live.json")
    assert profiles == json.loads((notify.DEPLOY / "rolling-vp-performance.json").read_bytes())
    assert {t["performance_contract"] for t in config["targets"] if "performance_contract" in t} == set(
        profiles["profiles"])
    for target, count in zip(config["targets"][-2:], [100, 124]):
        profile = profiles["profiles"][target["performance_contract"]]
        assert profile["source_closed_trades"] == count
        assert profile["risk_fraction"] == 0.01
        assert profile["minimum_closed_trades"] == 20
        assert (profile["simulations"], profile["seed"]) == (500, 20260927)
        for key, values in profile["p99"].items():
            assert len(values) == count
            assert all(limit >= pair[1] for limit, pair in zip(values, profile["bands"][key]))


@pytest.mark.parametrize("identifier,name", [
    (INJ2, "MR-ROLLING-VP_INJ-2-INJUSDT"), (INJ3, "MR-ROLLING-VP_INJ-3-INJUSDT"),
    (BTC1, "MR-ROLLING-VP_BTC-1-BTCUSDC"), (BTC2, "MR-ROLLING-VP_BTC-2-BTCUSDC"),
])
def test_single_central_warning_reminder_recovery(tmp_path, identifier, name):
    module = btc if identifier in (BTC1, BTC2) else inj
    package = verify_model(module.__file__)
    variant = package["variants"][identifier]
    target = notify.target(package, variant)
    assert target["label"] == target["performance_contract"] == name
    target["path"] = str(tmp_path / variant["journal"])
    config = alerts.load_config(notify.DEPLOY / "rolling-vp-alerts.live.json")
    profiles = json.loads((notify.DEPLOY / "rolling-vp-performance.json").read_bytes())["profiles"]
    if module is btc:
        profiles[name] = notify.performance([1.0, -1.0] * 20, variant["risk_fraction"])
    store = BurstFuturesStore(target["path"], {})
    outbox = tmp_path / "alerts.sqlite"
    day = 86_400_000
    with closing(store), closing(alerts.AlertStore(outbox, config["monitor_id"])) as watcher:
        for key, value in target["expected_metadata"].items():
            store.set_meta(key, value)
        store.set_meta("worker_armed", 1)

        def poll(now):
            store.set_meta("worker_heartbeat_ms", now)
            engine_alerts.poll_target(watcher, target, now, config, profiles)
            return watcher.db.execute("SELECT kind,text FROM outbox ORDER BY id").fetchall()

        for _ in range(19):
            store.audit("trade_closed", dict(plan=dict(equity_before_entry="100"), net_pnl="-2"))
        assert not poll(NOW)
        store.audit("trade_closed", dict(plan=dict(equity_before_entry="100"), net_pnl="-2"))
        warning, = poll(NOW)
        assert warning[0] == "OPEN" and name in warning[1] and warning[1].count("· P99") == 2
        watcher.db.execute("UPDATE outbox SET status='SENT',delivered_ms=?", (NOW+1000,))
        assert len(poll(NOW+day)) == 1
        rows = poll(NOW+day+1000)
        assert len(rows) == 2 and rows[-1][0] == "OPEN" and name in rows[-1][1]
        watcher.db.execute("UPDATE outbox SET status='SENT',delivered_ms=?", (NOW+day+1000,))
        store.audit("trade_closed", dict(plan=dict(equity_before_entry="100"), net_pnl="1"))
        assert len(poll(NOW+day+2000)) == 2
        store.audit("trade_closed", dict(plan=dict(equity_before_entry="100"), net_pnl="100"))
        rows = poll(NOW+day+3000)
        assert len(rows) == 3 and rows[-1][0] == "RECOVERY" and name in rows[-1][1]
        assert len(poll(NOW+day+4000)) == 3
        store.set_meta("configuration_id", "foreign")
        assert engine_alerts.inspect_engine(target, NOW+day+4000)[1] is False
        with pytest.raises(ValueError, match="contract_mismatch"):
            engine_alerts.performance_alerts(target, profiles[name])
