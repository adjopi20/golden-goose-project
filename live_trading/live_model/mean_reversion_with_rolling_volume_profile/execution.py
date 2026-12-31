"""Rolling VP bindings for the shared Binance Futures lifecycle."""
from decimal import Decimal
import json
import time

from utils.engine.adapters.binance_execution import VenueError
from utils.engine.adapters.binance_futures_readonly import background_reads
from utils.engine.adapters.binance_rest_budget import RestDeferred
from utils.engine.contracts import canonical_json
from utils.engine.execution.burst_futures import (
    BurstFuturesExecutor, EntryAdmissionBusy, HOLD_MS, plan_entry,
)
from utils.engine.execution.futures_preflight import positive
from utils.engine.execution.preny_futures import order_id, rounded
from .policy import DAY, passes_filters


def execution_config(package, identifier, account, *, armed):
    variant = package["variants"][identifier]
    uid = str(account["expected_account_uid"])
    if not uid.isdigit() or not uid.strip("0"):
        raise ValueError("Expected native account UID required")
    if package["status"] != "prepared_offline_not_activated":
        raise ValueError("Rolling VP evidence incomplete")
    if account["account_group"] != variant["account_group"]:
        raise ValueError("Rolling VP allocation account mismatch")
    risk = positive(variant["risk_fraction"])
    leverage = variant["leverage"]
    if risk >= 1 or type(leverage) is not int or leverage < 1:
        raise ValueError("Invalid Rolling VP risk or leverage")
    return dict(symbol=package["symbol"], margin_asset=package["pnl_unit"],
                allocation_id=identifier, contract=variant["contract"],
                configuration_id=variant["configuration_id"], initial_equity=str(variant["initial_equity"]),
                risk_fraction=str(risk), leverage=leverage, fee_bps=package["fee_bps_per_side"],
                model_config=variant["model_config"], portfolio_group=account["account_group"],
                expected_account_uid=uid, execution_mode="live", execution_enabled=armed,
                accept_new_entries=armed)


class Executor(BurstFuturesExecutor):
    """Fixed structural bracket with one position and Rolling VP window admission."""

    def __init__(self, store, venue, config, policy, *, peer_check=None):
        super().__init__(store, venue, config)
        self.policy = policy
        self.peer_check = peer_check

    def entry_guard(self, now_ms):
        if self.peer_check is not None:
            self.peer_check(self.shared_account.journals, self.symbol, now_ms)
        if str(self.v.account_uid()) != self.c["expected_account_uid"]:
            raise ValueError("Rolling VP account UID mismatch")
        if self.s.meta("portfolio_account_uid") is None:
            raise ValueError("Rolling VP account binding required")
        spec, available, settings, equity = super().entry_guard(now_ms)
        if settings["leverage"] != self.c["leverage"]:
            raise ValueError("Rolling VP leverage mismatch")
        return spec, available, settings, equity

    def _trail_stop(self, session, plan, price):
        return super()._trail_stop(session, plan, None)

    def _exit(self, session, quantity, reason):
        if not self.s.db.execute("SELECT 1 FROM orders WHERE session_id=? AND role='STOP'",
                                 (session["session"],)).fetchone():
            self._trail_stop(session, json.loads(session["plan"]), None)
        return super()._exit(session, quantity, reason)

    def _record_closed(self, session):
        with self.s.transaction():
            super()._record_closed(session)
            trade = json.loads(self.s.db.execute(
                "SELECT payload FROM audit WHERE kind='trade_closed' AND json_extract(payload,'$.setup_id')=?",
                (session["id"],)).fetchone()[0])
            exit_ms = self.s.db.execute(
                "SELECT max(json_extract(payload,'$.time')) FROM fills WHERE session_id=?",
                (session["session"],)).fetchone()[0]
            window = json.loads(self.s.meta("rolling_window", "null"))
            if window and window["start"] == json.loads(session["intention"])["window_start"]:
                window["filled"] += 1
                if exit_ms < window["start"] + DAY:
                    window["losses"] = window["losses"] + 1 if Decimal(trade["net_pnl"]) < 0 else 0
                self.s.set_meta("rolling_window", canonical_json(window))

    def offer(self, signal, now_ms):
        start = signal["entry_ms"]
        identity = f'{self.c["allocation_id"]}:{signal["touch_id"]}:{signal["entry_id"]}'
        intent = dict(signal, sample_id=identity, initial_stop=str(signal["stop"]),
                      eligible_timestamp_ms=start, expires_timestamp_ms=start + 10_000)
        with self.s.transaction():
            self._record_closures()
            window = json.loads(self.s.meta("rolling_window", "null"))
            if (not self.v.armed or not self.c["accept_new_entries"] or self.s.meta("entries_blocked")
                    or self.s.active() or not start <= now_ms <= start + 10_000
                    or not window or signal["window_start"] != window["start"]
                    or start >= window["start"] + DAY or window["filled"] >= 4 or window["losses"] >= 2):
                return
            if self.s.db.execute("SELECT 1 FROM sessions WHERE session=?", (identity,)).fetchone():
                return
            self.s.db.execute("INSERT INTO sessions VALUES (?,?,?,NULL,'PENDING',NULL)",
                              (identity, identity, canonical_json(intent)))
            self.s.audit("entry_decision", dict(setup_id=identity, state="PENDING", signal=intent))

    def _admit(self, session, now_ms):
        signal = json.loads(session["intention"])
        if now_ms > signal["expires_timestamp_ms"] or self.s.meta("entries_blocked"):
            return self._skip(session, "expired_or_blocked")
        try:
            with self.shared_account.admission(), background_reads():
                spec, available, settings, equity = self.entry_guard(now_ms)
                quote = self.quote(now_ms)
                long = signal["direction"] == "long"
                entry = float(positive(quote["askPrice" if long else "bidPrice"]))
                if not passes_filters(self.policy.config, signal, entry, self.c["fee_bps"]):
                    return self._skip(session, "quote_filter_failed")
                plan = plan_entry(signal, spec, quote, equity, available, settings,
                                  risk_fraction=positive(self.c["risk_fraction"]))
                plan["entry_leverage"] = settings["leverage"]
                plan["target"] = str(rounded(positive(signal["target"]), positive(plan["tick_size"]), up=long))
                plan["force_exit_ms"] = signal["expires_timestamp_ms"] + HOLD_MS
                if int(time.time() * 1000) > signal["expires_timestamp_ms"]:
                    return self._skip(session, "expired_after_admission")
                with self.s.transaction():
                    self.s.db.execute("UPDATE sessions SET plan=?,state='ENTRY_PENDING' WHERE session=?",
                                      (canonical_json(plan), session["session"]))
                    cid = self._market(session, "ENTRY", positive(plan["quantity"]))
                    self.s.audit("entry_sized", dict(setup_id=session["id"], **plan))
        except (EntryAdmissionBusy, RestDeferred):
            return
        except VenueError as error:
            if error.uncertain:
                return
            return self._skip(session, "venue_admission_rejected")
        except ValueError:
            return self._skip(session, "entry_admission_validation_failed")
        self.drive(cid)

    def _cycle(self, now_ms, *, new_entries_ok=True):
        session = self.s.active()
        if session and session["state"] == "PENDING":
            if not self.v.armed:
                raise ValueError("Rolling VP entry disabled")
            if not self.c["accept_new_entries"]:
                return self._skip(session, "entries_paused")
            if now_ms > json.loads(session["intention"])["expires_timestamp_ms"]:
                return self._skip(session, "entry_expired")
            if not new_entries_ok:
                return
            self._admit(session, now_ms)
            session = self.s.active()
            if session and session["state"] == "PENDING":
                return
        super()._cycle(now_ms, new_entries_ok=new_entries_ok)
        session = self.s.active()
        if not session or session["state"] != "OPEN":
            return
        plan = json.loads(session["plan"])
        cid = order_id(session["id"], "tp-full")
        row = self.s.db.execute("SELECT * FROM orders WHERE client_id=?", (cid,)).fetchone()
        if not row:
            if self._trail_stop(session, plan, None) != "protected":
                return
            params = dict(symbol=self.symbol, side="SELL" if plan["direction"] == "long" else "BUY",
                          positionSide="BOTH", type="LIMIT", quantity=plan["actual_entry_quantity"],
                          price=plan["target"], timeInForce="GTC", reduceOnly="true", newClientOrderId=cid)
            self._prepare(session["session"], "TP1", params)
            row = self.s.db.execute("SELECT * FROM orders WHERE client_id=?", (cid,)).fetchone()
        if row["state"] == "PREPARED":
            row = self.drive(cid)
        if row["state"] == "REJECTED":
            self.block("full_tp_rejected")
            self._exit(session, self.position()[0], "full_tp_rejected")
