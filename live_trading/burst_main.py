"""Launch one incumbent Burst worker with ZEC as a coordinated peer."""
import argparse
from decimal import Decimal
import hashlib
import os
from pathlib import Path
import time

from live_trading.burst_runtime import portfolio_models, verify_futures_portfolio, run_stream
from live_trading.live_model.burst_breakout.zecusdc.strategy import Strategy as Zec
from live_trading.live_model.quiet_breakout.position_addition import PositionAdditionVenue
from utils.engine.adapters.binance_futures_readonly import background_reads
from utils.engine.adapters.binance_rest_budget import RestDeferred
from utils.engine.adapters.burst_market import BurstMarketInput
from utils.engine.execution.burst_futures import (
    BurstFuturesStore, CoordinatedBurstAccount, EntryAdmissionBusy,
)


def main_journals(directory, uid):
    portfolio = portfolio_models()
    verify_futures_portfolio(portfolio)
    journals = {}
    for group, model, _ in portfolio.values():
        if group != "burst":
            continue
        config = model.execution_config(Decimal(100), True)
        config.setdefault("risk_fraction", .01)
        config["portfolio_group"] = group
        journals[model.SYMBOL] = (directory / model.DATABASE, config)
    if set(journals) != {"HYPEUSDT", "INJUSDT", "UNIUSDC"}:
        raise ValueError("unexpected_main_portfolio")
    # The separately deployed M1 worker hashes its UID into its own configuration.
    config = Zec.execution_config(Decimal(100))
    config["expected_account_uid"] = str(uid)
    journals[Zec.SYMBOL] = (directory / Zec.DATABASE, config)
    return journals


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    portfolio = {key: value for key, value in portfolio_models().items() if value[0] == "burst"}
    parser.add_argument("--portfolio-model", required=True, choices=portfolio)
    for option in ("database", "api-key-file", "private-key-file", "passphrase-file"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--market-nats-url", required=True)
    parser.add_argument("--armed", action="store_true", required=True)
    args = parser.parse_args(argv)
    group, package, factory = portfolio[args.portfolio_model]
    if args.database.name != package.DATABASE or not args.database.is_file():
        raise ValueError("existing_canonical_journal_required")
    venue = PositionAdditionVenue(execution_enabled=args.armed,
        acknowledgement=os.getenv("BINANCE_PRODUCTION_ACK", ""), api_key_file=args.api_key_file,
        private_key_file=args.private_key_file, passphrase_file=args.passphrase_file)
    store = None
    try:
        if not venue.armed or venue.budget.account != group or not os.getenv("BINANCE_REST_BUDGET_DB"):
            raise ValueError("main_account_execution_settings_required")
        venue.sync_time()
        uid = venue.account_uid()
        journals = main_journals(args.database.parent, uid)
        store = BurstFuturesStore(*journals[package.SYMBOL])
        store.acquire_writer()
        if store.meta("portfolio_account_uid") != hashlib.sha256(str(uid).encode()).hexdigest():
            raise ValueError("main_account_identity_mismatch")
        executor = factory(store, venue, journals[package.SYMBOL][1])
        coordinator = CoordinatedBurstAccount(executor, journals, group=group)
        model = package(store, executor)
        now = int(time.time() * 1000)
        executor.account_mode()
        executor.market_settings()
        coordinator.bind_portfolio_account(now)
        if not store.active():
            try:
                with coordinator.admission(), background_reads():
                    executor.entry_guard(now)
            except (EntryAdmissionBusy, RestDeferred):
                if store.meta("coordinated_account") is None:
                    raise
        print("main peer registry ready", package.SYMBOL, sorted(journals), flush=True)
        run_stream({package.SYMBOL: model}, venue, BurstMarketInput(args.market_nats_url, model))
    finally:
        if store is not None:
            store.close()
        venue.close()


if __name__ == "__main__":
    main()
