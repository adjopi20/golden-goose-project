from decimal import Decimal
import json

import pytest

from test_bnb_volume_profile_live import bnb, Venue as BnbVenue, offer as offer_bnb
from test_burst_live_execution import portfolio
from test_ltc_volume_profile_live import ltc, Venue as LtcVenue, offer as offer_ltc
from test_futures_execution import NOW
from utils.engine.execution.coordinated_account import CoordinatedAccount


def peer_config(module):
    return dict(module.Strategy.execution_config(armed=True), expected_account_uid="12345")


@pytest.mark.parametrize("first_symbol", ["BNBUSDC", "LTCUSDC"])
def test_two_models_share_collateral_and_keep_independent_equity(tmp_path, monkeypatch, first_symbol):
    monkeypatch.setattr(bnb.time, "time", lambda: NOW / 1000)
    bnb_venue, ltc_venue = BnbVenue(), LtcVenue()
    bnb_venue.wallet = ltc_venue.wallet = Decimal("100")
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
