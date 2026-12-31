"""Opt-in CLI for Rolling VP workers and their incumbent account peers."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import time

from live_trading.burst_runtime import portfolio_models, run_stream, verify_futures_portfolio
from live_trading.live_model import load_model
from live_trading.live_model.mean_reversion_with_rolling_volume_profile.worker import account_journals, roster_hash
from live_trading.live_model.burst_breakout.zecusdc.strategy import Strategy as Zec
from live_trading.live_model.quiet_breakout.position_addition import PositionAdditionVenue
from utils.engine.adapters.binance_futures_readonly import background_reads
from utils.engine.adapters.burst_market import BurstMarketInput
from utils.engine.execution.burst_futures import BurstFuturesOrders, BurstFuturesStore
from utils.engine.execution.coordinated_account import CoordinatedAccount
from utils.engine.execution.futures_preflight import positive


class PeerStore(BurstFuturesStore):
    """Tie the roster to each heartbeat so a rollback cannot reuse an old acknowledgment."""
    roster = None

    def set_meta(self, key, value):
        super().set_meta(key, value)
        if key == "worker_heartbeat_ms" and self.roster is not None:
            super().set_meta("rolling_peer_roster", self.roster)
            super().set_meta("rolling_peer_heartbeat_ms", value)


def incumbent_worker(identifier, database, venue, account, *, manage_only=False, zec_settings=None):
    """Keep each incumbent's original journal, policy and native executor."""
    portfolio = portfolio_models()
    verify_futures_portfolio(portfolio)
    if identifier == Zec.ALLOCATION_ID:
        group, strategy, factory = "burst", Zec, Zec.EXECUTOR
        if (not zec_settings or zec_settings.get("account_profile") != "main"
                or positive(zec_settings["allocation_usdc"]) != 100
                or str(zec_settings["expected_account_uid"]) != str(account["expected_account_uid"])
                or zec_settings["account_group"] != group
                or (venue.armed and zec_settings.get("allow_live_execution") is not True)):
            raise ValueError("ZEC main-account authorization required")
    else:
        group, strategy, factory = portfolio[identifier]
    if group != account["account_group"]:
        raise ValueError("Incumbent account group mismatch")
    if not manage_only and (group == "quiet-tail" or (group == "burst" and strategy.SYMBOL == "INJUSDT")):
        raise ValueError("Paused incumbent requires manage-only")
    if database.name != strategy.DATABASE or not database.is_file():
        raise ValueError("Existing canonical incumbent journal required")
    journals = account_journals(database.parent, account)
    _, config = journals[strategy.SYMBOL]
    config.update(execution_enabled=venue.armed, accept_new_entries=venue.armed and not manage_only)
    store = PeerStore(database, config)
    try:
        store.acquire_writer()
        if strategy is Zec and (store.meta("zec_preparation_only") or not store.meta("zec_live_bound")):
            raise ValueError("Existing live ZEC binding required")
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
    if isinstance(model.store, PeerStore):
        executor.account_mode()
        executor.market_settings()
    coordinator.bind_portfolio_account(now)
    if model.store.active():
        if preflight:
            raise ValueError("Preflight requires flat journal")
    elif not manage_only:
        with coordinator.admission(), background_reads():
            executor.entry_guard(now)
    if venue.armed and isinstance(model.store, PeerStore):
        model.store.roster = roster_hash(coordinator.journals)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    role = parser.add_mutually_exclusive_group(required=True)
    role.add_argument("--worker")
    role.add_argument("--portfolio-model")
    for key in ("database", "account-settings", "api-key-file"):
        parser.add_argument("--" + key, type=Path, required=True)
    signing = parser.add_mutually_exclusive_group(required=True)
    signing.add_argument("--hmac-secret-file", type=Path)
    signing.add_argument("--private-key-file", type=Path)
    parser.add_argument("--passphrase-file", type=Path)
    parser.add_argument("--zec-settings", type=Path)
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
        parser.error("Incumbent journal recovery requires --armed or --preflight")
    account = json.loads(args.account_settings.read_bytes())
    ids = account.get("rolling_vp_ids") or [account["rolling_vp_id"]]
    if args.worker and args.worker not in ids:
        raise ValueError("Rolling VP worker settings mismatch")
    if account["account_group"] not in {"quiet-core", "quiet-tail", "burst"}:
        raise ValueError("Unsupported Rolling VP group")
    if args.private_key_file and not args.passphrase_file:
        parser.error("Private key requires a passphrase file")
    if not os.getenv("BINANCE_REST_BUDGET_DB"):
        raise ValueError("Shared REST budget required")
    venue_type = PositionAdditionVenue if args.portfolio_model else BurstFuturesOrders
    with closing(venue_type(execution_enabled=args.armed, acknowledgement=os.getenv("BINANCE_PRODUCTION_ACK", ""),
                            api_key_file=args.api_key_file, hmac_secret_file=args.hmac_secret_file,
                            private_key_file=args.private_key_file, passphrase_file=args.passphrase_file)) as venue:
        if venue.budget.account != account["account_group"] or (args.armed and not venue.armed):
            raise ValueError("Account budget or execution approval mismatch")
        if args.portfolio_model:
            zec_settings = json.loads(args.zec_settings.read_bytes()) if args.zec_settings else None
            model = incumbent_worker(args.portfolio_model, args.database, venue, account,
                                     manage_only=args.manage_only, zec_settings=zec_settings)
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
