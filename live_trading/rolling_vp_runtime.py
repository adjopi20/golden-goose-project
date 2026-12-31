"""Opt-in CLI for Rolling VP INJ workers and their incumbent Quiet peers."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import time

from live_trading.burst_runtime import portfolio_models, run_stream, verify_futures_portfolio
from live_trading.live_model import load_model
from live_trading.live_model.mean_reversion_with_rolling_volume_profile.worker import quiet_journals, roster_hash
from live_trading.live_model.quiet_breakout.position_addition import PositionAdditionVenue
from utils.engine.adapters.binance_futures_readonly import background_reads
from utils.engine.adapters.burst_market import BurstMarketInput
from utils.engine.execution.burst_futures import BurstFuturesOrders, BurstFuturesStore
from utils.engine.execution.coordinated_account import CoordinatedAccount
from utils.model_registry import verify_model


class QuietPeerStore(BurstFuturesStore):
    """Tie the roster to each heartbeat so a rollback cannot reuse an old acknowledgment."""
    roster = None

    def set_meta(self, key, value):
        super().set_meta(key, value)
        if key == "worker_heartbeat_ms" and self.roster is not None:
            super().set_meta("rolling_peer_roster", self.roster)
            super().set_meta("rolling_peer_heartbeat_ms", value)


def quiet_worker(identifier, database, venue, account, *, manage_only=False):
    """Preserve the incumbent policy, journal and executor while extending its peer list."""
    portfolio = portfolio_models()
    verify_futures_portfolio(portfolio)
    group, strategy, factory = portfolio[identifier]
    if group not in {"quiet-core", "quiet-tail"} or group != account["account_group"]:
        raise ValueError("Quiet account group mismatch")
    if group == "quiet-tail" and not manage_only:
        raise ValueError("Quiet Tail requires manage-only while its entries are paused")
    if database.name != strategy.DATABASE or not database.is_file():
        raise ValueError("Existing canonical Quiet journal required")
    module = load_model(account["rolling_vp_id"])
    package = verify_model(module.__file__)
    if package["variants"][account["rolling_vp_id"]]["account_group"] != group:
        raise ValueError("Rolling VP account group mismatch")
    journals = quiet_journals(database.parent, group, account["expected_account_uid"], package)
    _, config = journals[strategy.SYMBOL]
    config.update(execution_enabled=venue.armed, accept_new_entries=venue.armed and not manage_only)
    store = QuietPeerStore(database, config)
    try:
        store.acquire_writer()
        executor = factory(store, venue, config)
        CoordinatedAccount(executor, journals, group=group)
        return strategy(store, executor)
    except BaseException:
        store.close()
        raise


def bind(model, account, *, preflight, manage_only):
    executor = model.executor
    venue = executor.v
    venue.sync_time()
    if str(venue.account_uid()) != str(account["expected_account_uid"]):
        raise ValueError("Rolling VP account UID mismatch")
    now = int(time.time() * 1000)
    coordinator = executor.shared_account
    coordinator.bind_portfolio_account(now)
    if model.store.active():
        if preflight:
            raise ValueError("Preflight requires flat journal")
    elif not manage_only:
        with coordinator.admission(), background_reads():
            executor.entry_guard(now)
    if venue.armed and isinstance(model.store, QuietPeerStore):
        model.store.roster = roster_hash(coordinator.journals)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    role = parser.add_mutually_exclusive_group(required=True)
    role.add_argument("--worker")
    role.add_argument("--portfolio-model")
    for key in ("database", "account-settings", "api-key-file", "hmac-secret-file"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--market-nats-url", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--armed", action="store_true")
    parser.add_argument("--manage-only", action="store_true")
    parser.add_argument("--duration", type=int)
    args = parser.parse_args(argv)
    if args.manage_only and not args.armed:
        parser.error("--manage-only requires --armed")
    if args.portfolio_model and not (args.armed or args.preflight):
        parser.error("Quiet journal recovery requires --armed or --preflight")
    account = json.loads(args.account_settings.read_bytes())
    if args.worker and args.worker != account["rolling_vp_id"]:
        raise ValueError("Rolling VP worker settings mismatch")
    if account["account_group"] not in {"quiet-core", "quiet-tail"}:
        raise ValueError("Only the selected Quiet groups are supported")
    if not os.getenv("BINANCE_REST_BUDGET_DB"):
        raise ValueError("Shared REST budget required")
    venue_type = PositionAdditionVenue if args.portfolio_model else BurstFuturesOrders
    with closing(venue_type(execution_enabled=args.armed, acknowledgement=os.getenv("BINANCE_PRODUCTION_ACK", ""),
                            api_key_file=args.api_key_file, hmac_secret_file=args.hmac_secret_file)) as venue:
        if venue.budget.account != account["account_group"] or (args.armed and not venue.armed):
            raise ValueError("Account budget or execution approval mismatch")
        if args.portfolio_model:
            model = quiet_worker(args.portfolio_model, args.database, venue, account, manage_only=args.manage_only)
        else:
            module = load_model(args.worker)
            model = module.create_live_worker(args.worker, args.database, venue, dict(account, peer_journals={}))
            if args.manage_only:
                model.executor.c["accept_new_entries"] = False
        with closing(model.store):
            if args.preflight or args.armed:
                bind(model, account, preflight=args.preflight, manage_only=args.manage_only)
            elif model.store.active():
                raise ValueError("Disarmed worker cannot manage an open position")
            symbol = model.executor.symbol
            print(json.dumps(dict(event="startup", symbol=symbol, contract=model.executor.c["contract"],
                                  armed=venue.armed, group=account["account_group"],
                                  peers=sorted(model.executor.shared_account.journals))), flush=True)
            if not args.preflight:
                run_stream({symbol: model}, venue, BurstMarketInput(args.market_nats_url, model),
                           duration=args.duration)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
