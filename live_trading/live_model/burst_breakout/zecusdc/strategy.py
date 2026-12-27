"""Frozen ZECUSDC M1 baseline; prepared offline with production arming blocked."""
from decimal import Decimal
import argparse
import json
from pathlib import Path

from live_trading.burst_runtime import NativeBurst, DAY
from utils.engine.contracts import canonical_json
from utils.engine.execution.burst_futures import BurstFuturesExecutor, BurstFuturesStore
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--describe", action="store_true", help="Verify and describe the disarmed package without network or database")
    parser.parse_args(argv)
    contract = verify_model(__file__)
    print(json.dumps(dict(status=contract["status"], symbol=Strategy.SYMBOL, allocation_id=Strategy.ALLOCATION_ID,
        checkpoint=contract["checkpoint"]["id"], model_config=Strategy.model_config(), risk_fraction=.01,
        arming_allowed=False, engine_release=contract["engine_release"]), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
