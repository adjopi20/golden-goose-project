from decimal import Decimal
from contextlib import ExitStack
import json

import pytest

from live_trading.burst_runtime import run_stream
from test_bnb_volume_profile_live import bnb, Venue as BnbVenue, offer as offer_bnb
from test_burst_live_execution import portfolio
from test_ltc_volume_profile_live import ltc, Venue as LtcVenue, offer as offer_ltc
from test_eth_volume_profile_live import eth, Venue as EthVenue, offer as offer_eth
from test_sol_volume_profile_live import sol, Venue as SolVenue
from test_futures_execution import NOW
from utils.engine.adapters.burst_market import BurstMarketInput
from utils.engine.contracts import make_event
from utils.engine.execution.coordinated_account import CoordinatedAccount


def peer_config(module):
    return dict(module.Strategy.execution_config(armed=True), expected_account_uid="12345")


@pytest.mark.parametrize("module,venue_type", [(bnb, BnbVenue), (ltc, LtcVenue), (eth, EthVenue), (sol, SolVenue)])
def test_disarmed_market_warmup_resumes_the_canonical_journal(tmp_path, monkeypatch, module, venue_type):
    venue = venue_type()
    venue.armed = False
    path = tmp_path / module.DATABASE
    first, opening, _ = module.session_bounds(NOW)
    wall = [first]
    seconds = [0]
    monkeypatch.setattr(module.time, "time", lambda: wall[0]/1000)
    monkeypatch.setattr(module.time, "monotonic", lambda: seconds[0])

    def forbidden(*args, **kwargs):
        pytest.fail("disarmed collection must not access private venue operations")

    for operation in ("read", "get", "sync_time", "submit", "cancel"):
        monkeypatch.setattr(venue, operation, forbidden, raising=False)

    ticks = []
    for identity, stamp in enumerate(range(first, opening+1, 60_000), start=1):
        offset = (identity % 41)-20
        ticks.append(dict(symbol=module.SYMBOL, agg_trade_id=identity, timestamp_ms=stamp,
                          price=100+offset/4, quantity=21-abs(offset), buy=True))

    def collect(model, batches):
        market = BurstMarketInput("nats://offline", model)

        class Public:
            repair = market.repair

            def stream(self, symbols):
                assert symbols == [module.SYMBOL]
                for sequence, trades in batches:
                    stamp = trades[-1]["timestamp_ms"]
                    event = make_event(venue="binance", product="futures", instrument_id=module.SYMBOL,
                        source="native_aggregate_trades", event_type="trade", event_timestamp_ms=stamp,
                        available_at_ms=stamp, received_timestamp_ms=stamp, stream_sequence=sequence,
                        source_sequence=trades[-1]["agg_trade_id"], source_epoch="retained-source",
                        feature_version="market-data-v1", quality="complete",
                        payload=dict(trades=trades, first_source_sequence=trades[0]["agg_trade_id"],
                                     last_source_sequence=trades[-1]["agg_trade_id"]))
                    for trade in market.apply("retained-broker", sequence, event):
                        wall[0] = trade["timestamp_ms"]
                        yield trade
                seconds[0] += 31
                yield None

        run_stream({module.SYMBOL: model}, venue, Public(), duration=30)

    model = module.create_model(path, venue, expected_account_uid=12345)
    try:
        collect(model, [(1, ticks[:500])])
        assert "poc" not in model.get("mr_state")
        assert model.get("public_cursor") == ticks[499]
        assert model.get("burst_broker_sequence") == 1
        assert model.store.meta("worker_armed") == "0"
        config_hash = model.store.meta("config_hash")
        model.store.close()
        model = module.create_model(path, venue, expected_account_uid=12345)
        assert model.store.meta("config_hash") == config_hash
        assert model.get("public_cursor") == ticks[499]
        collect(model, [(1, ticks[:500]), (2, ticks[500:1000]), (3, ticks[1000:])])
        state = model.get("mr_state")
        assert state["opening"] == opening and state["val"] < state["poc"] < state["vah"]
        if module is not ltc:
            atr = model.get("mr_atr")
            assert atr["value"] > 0 and 0 <= opening-atr["available_ms"] < module.HOUR
        assert model.get("burst_broker_sequence") == 3
        assert model.get("public_cursor") == ticks[-1]
        assert model.store.db.execute("SELECT COUNT(*) FROM mr_prints").fetchone()[0] == len(ticks)
        if module is sol:
            model.executor.offer(dict(sample_id="disarmed-probe", direction="long", reference_close="1000",
                poc="1010", atr="15", ny_session=opening, session_end_ms=module.session_bounds(NOW)[2],
                eligible_timestamp_ms=opening, expires_timestamp_ms=opening+10_000), opening)
        else:
            offer = {bnb: offer_bnb, ltc: offer_ltc, eth: offer_eth}[module]
            offer((model, venue, wall), identity="disarmed-probe")
        assert model.store.db.execute("SELECT state FROM sessions WHERE session='disarmed-probe'").fetchone()[0] == "DISARMED"
        assert model.store.equity("100") == Decimal("100")
        assert not model.store.active() and not venue.posts
        assert model.store.db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0
    finally:
        model.store.close()


@pytest.mark.parametrize("first_symbol", ["BNBUSDC", "LTCUSDC"])
@pytest.mark.parametrize("wallet", [Decimal("100"), Decimal("102")])
def test_two_models_share_collateral_and_keep_independent_equity(tmp_path, monkeypatch, first_symbol, wallet):
    monkeypatch.setattr(bnb.time, "time", lambda: NOW / 1000)
    bnb_venue, ltc_venue = BnbVenue(), LtcVenue()
    bnb_venue.wallet = ltc_venue.wallet = wallet
    bnb_path, ltc_path = tmp_path / bnb.DATABASE, tmp_path / ltc.DATABASE
    first = bnb.create_model(bnb_path, bnb_venue, expected_account_uid=12345,
                             peer_journals={ltc.SYMBOL: (ltc_path, peer_config(ltc))},
                             account_group="volume-profile")
    try:
        second = ltc.create_model(ltc_path, ltc_venue, expected_account_uid=12345,
                                  peer_journals={bnb.SYMBOL: (bnb_path, peer_config(bnb))},
                                  account_group="volume-profile")
        try:
            for model in (first, second):
                assert isinstance(model.executor.shared_account, CoordinatedAccount)
                model.executor.shared_account.bind_portfolio_account(NOW)
                assert model.store.equity("100") == Decimal("100")
                with model.executor.shared_account.admission():
                    assert model.executor.shared_account.balance("USDC", NOW) == (Decimal("100"), wallet)
            opening = (first, bnb_venue, offer_bnb)
            following = (second, ltc_venue, offer_ltc)
            if first_symbol == "LTCUSDC":
                opening, following = following, opening
            first_model, first_venue, first_offer = opening
            next_model, next_venue, next_offer = following
            first_offer((first_model, first_venue, [NOW]))
            plan = json.loads(first_model.store.active()["plan"])
            assert Decimal(plan["risk_budget"]) == Decimal("1.2")
            margin = Decimal(plan["notional"]) / Decimal(plan["entry_leverage"])
            next_venue.wallet = first_venue.wallet
            next_venue.available = next_venue.wallet - margin
            with next_model.executor.shared_account.admission():
                equity, available = next_model.executor.shared_account.balance("USDC", NOW)
                assert equity == Decimal("100")
                assert available == next_venue.available
            next_offer((next_model, next_venue, [NOW]))
            plan = json.loads(next_model.store.active()["plan"])
            assert Decimal(plan["risk_budget"]) == Decimal("1.2")
            assert first.store.active()["state"] == second.store.active()["state"] == "OPEN"
            assert first.store.equity("100") < Decimal("100")
            assert second.store.equity("100") < Decimal("100")
            assert margin + Decimal(plan["notional"]) / Decimal(plan["entry_leverage"]) < Decimal("100")
            next_equity = next_model.store.equity("100")
            first_venue.wallet = next_venue.wallet
            target = next(cid for cid, order in first_venue.orders.items() if order.get("type") == "LIMIT")
            first_venue.fill(target)
            first_model.executor.cycle(NOW)
            assert first_model.store.active() is None
            assert first_model.store.equity("100") > Decimal("100")
            assert next_model.store.equity("100") == next_equity
        finally:
            second.store.close()
    finally:
        first.store.close()


def test_four_daily_mr_workers_share_only_collateral(tmp_path, monkeypatch):
    monkeypatch.setattr(bnb.time, "time", lambda: NOW / 1000)
    modules = {bnb: BnbVenue, ltc: LtcVenue, eth: EthVenue, sol: SolVenue}
    roster = {m.SYMBOL: (tmp_path / m.DATABASE, peer_config(m)) for m in modules}
    with ExitStack() as cleanup:
        workers = {}
        for m, venue_type in modules.items():
            venue = venue_type()
            venue.wallet = Decimal("103")
            peers = {symbol: value for symbol, value in roster.items() if symbol != m.SYMBOL}
            worker = m.create_model(tmp_path / m.DATABASE, venue, expected_account_uid=12345,
                                    peer_journals=peers, account_group="daily-mean-reversion")
            cleanup.callback(worker.store.close)
            worker.executor.shared_account.bind_portfolio_account(NOW)
            workers[m] = worker
        for m, worker in workers.items():
            account = worker.executor.shared_account
            with account.admission():
                assert set(account.executors) == set(roster)
                assert account.balance("USDC", NOW) == (Decimal("100"), Decimal("103"))
                assert worker.executor.entry_risk_fraction({}) == Decimal("0.012" if m in (bnb, ltc) else "0.01")
        first = workers[eth]
        offer_eth((first, first.executor.v, [NOW]))
        plan = json.loads(first.store.active()["plan"])
        margin = Decimal(plan["notional"]) / Decimal(plan["entry_leverage"])
        for m in (bnb, ltc, sol):
            account = workers[m].executor.shared_account
            with account.admission():
                assert account.balance("USDC", NOW) == (Decimal("100"), Decimal("103")-margin)


def test_named_group_cannot_reuse_another_groups_uid(tmp_path):
    venue = BnbVenue()
    first = bnb.create_model(tmp_path / bnb.DATABASE, venue, expected_account_uid=12345,
                             peer_journals={}, account_group="strategy-one")
    try:
        first.executor.shared_account.bind_portfolio_account(NOW)
        second = ltc.create_model(tmp_path / ltc.DATABASE, LtcVenue(), expected_account_uid=12345,
                                  peer_journals={}, account_group="strategy-two")
        try:
            with pytest.raises(ValueError, match="portfolio_account_already_used_or_changed"):
                second.executor.shared_account.bind_portfolio_account(NOW)
        finally:
            second.store.close()
    finally:
        first.store.close()


def test_account_coordinator_accepts_other_execution_models(portfolio, monkeypatch):
    _, models, venue, _ = portfolio
    monkeypatch.setattr(venue, "account_uid", lambda: 67890, raising=False)
    journals = {symbol: (executor.s.path, executor.c) for symbol, executor in models.items()}
    for executor in models.values():
        account = CoordinatedAccount(executor, journals, group="another-model-family")
        account.bind_portfolio_account(NOW)
        with account.admission():
            equity, available = account.balance(executor.s.asset, NOW)
        assert equity == Decimal("100")
        assert available == Decimal("200")
