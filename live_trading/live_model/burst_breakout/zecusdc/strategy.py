"""Frozen ZECUSDC M1 baseline; prepared offline with production arming blocked."""
from decimal import Decimal
import argparse
import json
import signal
import time
from pathlib import Path

from live_trading.burst_runtime import NativeBurst, DAY, run_stream
from utils.engine.contracts import canonical_json
from utils.engine.execution.burst_futures import BurstFuturesExecutor, BurstFuturesStore, BurstFuturesOrders
from utils.engine.adapters.burst_market import BurstMarketInput
from utils.engine.execution.coordinated_account import CoordinatedAccount
from utils.engine.execution.futures_preflight import positive
from utils.model_registry import verify_model

_CONFIG = json.loads(Path(__file__).with_name("model_config.json").read_text(encoding="utf-8"))


class Executor(BurstFuturesExecutor):
    """Reuse native protection/reconciliation; bind the asset's 24H exit clock."""
    def entry_risk_fraction(self, intention):
        return Decimal("0.01")

    def _bind_deadline(self):
        session = self.s.active()
        if session is None or not session["plan"]:
            return None
        plan = json.loads(session["plan"])
        first = plan.get("first_fill_ms")
        if first is None:
            return None
        if type(first) is not int or first <= 0:
            raise ValueError("zec_invalid_first_fill_clock")
        deadline = first + DAY
        if plan.get("force_exit_ms") != deadline:
            previous = plan.get("force_exit_ms")
            plan["force_exit_ms"] = deadline
            with self.s.transaction():
                self.s.db.execute("UPDATE sessions SET plan=? WHERE session=?", (canonical_json(plan), session["session"]))
                self.s.audit("exit_deadline_bound", dict(setup_id=session["id"], first_fill_ms=first,
                    force_exit_ms=deadline, previous_force_exit_ms=previous, hold_hours=24))
        return deadline

    def _exit(self, session, quantity, reason):
        if reason == "time_exit_48h":
            reason = "time_exit_24h"
        return super()._exit(session, quantity, reason)

    def _cycle(self, now_ms, *, new_entries_ok=True):
        # Rebind before management after restart, and after the first reconciled fill.
        self._bind_deadline()
        super()._cycle(now_ms, new_entries_ok=new_entries_ok)
        deadline = self._bind_deadline()
        session = self.s.active()
        if deadline is not None and now_ms >= deadline and session["state"] != "EXIT_PENDING":
            amount, other = self.position()
            if other:
                self.block("unexpected_other_instrument_position")
                return
            if amount:
                self._exit(session, amount, "time_exit_24h")


class Strategy(NativeBurst):
    SYMBOL = "ZECUSDC"
    MARGIN_ASSET = "USDC"
    CONTRACT = "BURST-ZECUSDC-CP002-B24-5M10M-RME24-BASELINE-001"
    ALLOCATION_ID = "burst_zecusdc_24h_b_5m10m_rm_e24_baseline"
    DATABASE = ALLOCATION_ID + ".sqlite"
    LOOKBACK_HOURS = 24
    FLOW = (5, 10)
    HOLD_HOURS = 24
    RISK_MANAGEMENT = "rm-e"
    BASE_RISK = Decimal("0.01")
    POSITION_SIZING = None
    EXECUTOR = Executor

    def ingest(self, trade, received_ms, *, allow_entry):
        super().ingest(trade, received_ms, allow_entry=allow_entry)
        # Historical/repaired input never fabricates a fresh-feed heartbeat.
        if -1000 <= received_ms - trade["timestamp_ms"] <= 10_000:
            self.store.set_meta("zec_feed_heartbeat_ms", trade["timestamp_ms"])

    @classmethod
    def model_config(cls):
        return dict(_CONFIG)

    @classmethod
    def execution_config(cls, allocation, armed=False):
        contract = verify_model(__file__)
        if armed:
            raise ValueError("zec_prepared_package_not_authorized_for_arming")
        if (contract["symbol"], contract["contract"], contract["allocation_id"], contract["journal"],
                contract["risk_fraction"], contract["model_config"], contract["notional_equity_cap"]) != (
                cls.SYMBOL, cls.CONTRACT, cls.ALLOCATION_ID, cls.DATABASE, .01, cls.model_config(), 5):
            raise ValueError("zec_checkpoint_configuration_mismatch")
        return dict(symbol=cls.SYMBOL, margin_asset=cls.MARGIN_ASSET, contract=cls.CONTRACT,
            allocation_id=cls.ALLOCATION_ID, initial_equity=str(positive(allocation)), risk_fraction=.01,
            execution_mode="live", execution_enabled=False, accept_new_entries=False,
            risk_management="rm-e", model_config=cls.model_config())


def create_model(database, venue, *, allocation, expected_account_uid, peer_journals=None, account_group=None):
    """Explicit offline construction; account/allocation come from external settings."""
    database = Path(database)
    if database.name != Strategy.DATABASE:
        raise ValueError("zec_canonical_journal_required")
    if not str(expected_account_uid).isdigit():
        raise ValueError("external_account_uid_required")
    config = Strategy.execution_config(allocation, armed=venue.armed)
    config["expected_account_uid"] = str(expected_account_uid)
    store = BurstFuturesStore(database, config)
    try:
        store.acquire_writer()
        executor = Executor(store, venue, config)
        if peer_journals is not None:
            peers = dict(peer_journals)
            if Strategy.SYMBOL in peers:
                raise ValueError("duplicate_zec_account_symbol_owner")
            peers[Strategy.SYMBOL] = (database, config)
            CoordinatedAccount(executor, peers, group=account_group)
        return Strategy(store, executor)
    except BaseException:
        store.close()
        raise


def run_worker(args):
    """Credential-free preparation worker; the live arming gate remains closed."""
    account = json.loads(args.account_settings.read_text(encoding="utf-8"))
    if (not isinstance(account, dict) or not {"allocation_usdc", "expected_account_uid"} <= account.keys()
            or set(account) - {"allocation_usdc", "expected_account_uid"}):
        raise ValueError("zec_prepared_settings_require_allocation_and_uid_only")
    if not args.market_nats_url.startswith("nats://"):
        raise ValueError("zec_prepared_worker_requires_market_broker")
    venue = BurstFuturesOrders(execution_enabled=False)
    model = None
    previous = None
    def stop(*_):
        raise KeyboardInterrupt
    try:
        model = create_model(args.database, venue, allocation=account["allocation_usdc"],
                             expected_account_uid=account["expected_account_uid"])
        # Never attach a public-only worker to a journal with real exposure/history.
        if model.store.active() or any(model.store.db.execute("SELECT 1 FROM " + table + " LIMIT 1").fetchone()
                                       for table in ("orders", "fills", "funding")):
            raise ValueError("zec_preparation_requires_nonexecuted_journal")
        model.store.set_meta("worker_heartbeat_ms", int(time.time()*1000))
        model.store.set_meta("worker_armed", 0)
        model.store.set_meta("worker_symbol", Strategy.SYMBOL)
        model.store.set_meta("strategy_contract", Strategy.CONTRACT)
        previous = signal.signal(signal.SIGTERM, stop)
        market = BurstMarketInput(args.market_nats_url, model)
        print(json.dumps(dict(event="prepared_worker_start", symbol=Strategy.SYMBOL,
                              contract=Strategy.CONTRACT, armed=False)), flush=True)
        run_stream({Strategy.SYMBOL: model}, venue, market, duration=args.duration)
    except KeyboardInterrupt:
        # Shutdown leaves journal/native orders untouched; it never issues CLOSE.
        return 0
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)
        if model is not None:
            model.store.close()
        venue.close()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--describe", action="store_true", help="Verify/describe without network or database")
    mode.add_argument("--worker", action="store_true", help="Run credential-free disarmed feed preparation")
    parser.add_argument("--database", type=Path)
    parser.add_argument("--account-settings", type=Path)
    parser.add_argument("--market-nats-url")
    parser.add_argument("--duration", type=int)
    args = parser.parse_args(argv)
    contract = verify_model(__file__)
    if args.worker:
        if not all((args.database, args.account_settings, args.market_nats_url)):
            parser.error("--worker requires --database, --account-settings and --market-nats-url")
        if args.duration is not None and args.duration <= 0:
            parser.error("--duration must be positive")
        return run_worker(args)
    if any((args.database, args.account_settings, args.market_nats_url, args.duration is not None)):
        parser.error("Worker options require --worker")
    print(json.dumps(dict(status=contract["status"], symbol=Strategy.SYMBOL, allocation_id=Strategy.ALLOCATION_ID,
        checkpoint=contract["checkpoint"]["id"], model_config=Strategy.model_config(), risk_fraction=.01,
        arming_allowed=False, engine_release=contract["engine_release"]), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
