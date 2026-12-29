"""ETHUSDC CHECKPOINT-006 policy and native Futures execution binding."""
from __future__ import annotations

from datetime import datetime, time as clock, timedelta
from decimal import Decimal
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from indicator.volume_profile import build_basic_volume_profile
from utils.engine.contracts import canonical_json
from utils.engine.execution.coordinated_account import CoordinatedAccount
from utils.engine.execution.burst_futures import (
    BurstFuturesExecutor, BurstFuturesStore, BurstFuturesOrders,
    EntryAdmissionBusy, RestDeferred, VenueError, execution_diagnostic, background_reads,
    positive, number, derived_positive, rounded, order_id, TERMINAL,
    reconciled_order_fills, plan_entry, nullcontext,
)
from utils.model_registry import verify_model
from utils.engine.execution.futures_preflight import quantity_rules

NY = ZoneInfo("America/New_York")
HOUR = 3_600_000
RISK = Decimal("0.01")
RR = Decimal("1.2")
MODEL_CONFIG_SHA256 = "a7fd5683a870625c7f5095ed76f65f6bd32dc8b5d372b0aa72fbf561a28019b9"
SYMBOL = "ETHUSDC"
ALLOCATION = "mr_volume_profile_ethusdc_checkpoint_006"
DATABASE = ALLOCATION + ".sqlite"
CONTRACT = "MR-VP-ETHUSDC-CP006-RR12-RETRY-1X"


def session_bounds(timestamp_ms):
    now = datetime.fromtimestamp(timestamp_ms / 1000, NY)
    day = now.date() - timedelta(days=now.time() < clock(9, 30))
    return tuple(int(datetime.combine(day+timedelta(days=offset), clock(9, 30), NY).timestamp()*1000)
                 for offset in (-1, 0, 1))


def entry_geometry(entry, target, side, atr):
    entry, target, atr = map(derived_positive, (entry, target, atr))
    distance = side*(target-entry)
    if distance <= 0:
        raise ValueError("invalid_first_touch_geometry")
    if distance / entry < Decimal("0.005") or not Decimal("0.5") <= distance / atr < 3:
        raise ValueError("distance_or_atr_gate_failed")
    stop = entry-side*distance/RR
    if stop <= 0:
        raise ValueError("nonpositive_stop")
    return stop


class Strategy:
    SYMBOL = SYMBOL
    MARGIN_ASSET = "USDC"
    ALLOCATION_ID = ALLOCATION
    DATABASE = DATABASE
    CONTRACT = CONTRACT

    def __init__(self, store, executor):
        self.store, self.executor = store, executor
        store.db.execute("CREATE TABLE IF NOT EXISTS mr_prints(id INTEGER PRIMARY KEY, stamp INTEGER, price REAL, qty REAL)")

    def get(self, key, default=None):
        return json.loads(self.store.meta(key, json.dumps(default)))

    def put(self, key, value):
        self.store.set_meta(key, canonical_json(value))

    @classmethod
    def execution_config(cls, allocation=Decimal(100), armed=False):
        contract = verify_model(__file__)
        if (positive(allocation) != 100 or contract["risk_fraction"] != float(RISK)
                or hashlib.sha256(canonical_json(contract["model_config"]).encode()).hexdigest() != MODEL_CONFIG_SHA256
                or (contract["symbol"], contract["allocation_id"], contract["journal"], contract["contract"])
                   != (SYMBOL, ALLOCATION, DATABASE, CONTRACT)):
            raise ValueError("checkpoint_allocation_mismatch")
        return dict(symbol=SYMBOL, margin_asset="USDC", contract=CONTRACT,
                    allocation_id=ALLOCATION, initial_equity="100", risk_fraction=float(RISK),
                    execution_mode="live", execution_enabled=armed, accept_new_entries=armed,
                    risk_management="rm-d", model_config=contract["model_config"])

    def reset_profile(self, reason):
        with self.store.transaction():
            self.store.db.execute("DELETE FROM mr_prints")
            for key in ("mr_state", "mr_hour", "mr_atr", "public_cursor"):
                self.store.db.execute("DELETE FROM metadata WHERE key=?", (key,))
            self.store.audit("profile_reset", dict(reason=reason))

    def _hour(self, tick):
        stamp, price = tick["timestamp_ms"], tick["price"]
        opening = stamp//HOUR*HOUR
        bar = self.get("mr_hour")
        atr = self.get("mr_atr", dict(seed=[], value=None, previous_close=None, available_ms=None))
        if bar and bar["opening"] != opening:
            complete = (opening == bar["opening"]+HOUR and bar["first"] <= bar["opening"]+60_000
                        and bar["last"] >= opening-60_000 and not bar["gap"])
            if complete:
                previous = atr["previous_close"]
                if previous is not None:
                    tr = max(bar["high"]-bar["low"], abs(bar["high"]-previous), abs(bar["low"]-previous))
                    if atr["value"] is None:
                        atr["seed"].append(tr)
                        if len(atr["seed"]) == 14:
                            atr["value"] = float(np.mean(atr["seed"]))
                    else:
                        atr["value"] = atr["value"]*13/14+tr/14
                atr.update(previous_close=bar["close"], available_ms=opening)
            else:
                atr = dict(seed=[], value=None, previous_close=None, available_ms=None)
            self.put("mr_atr", atr)
            bar = None
        if bar is None:
            bar = dict(opening=opening, first=stamp, last=stamp, high=price, low=price, close=price, gap=False)
        else:
            bar.update(high=max(bar["high"], price), low=min(bar["low"], price), close=price,
                       gap=bar["gap"] or stamp-bar["last"] > 300_000, last=stamp)
        self.put("mr_hour", bar)
        return atr

    def _profile(self, opening, end, first):
        rows = self.store.db.execute("SELECT stamp,price,qty FROM mr_prints WHERE stamp>=? AND stamp<? ORDER BY id",
                                     (first, opening)).fetchall()
        if not rows or rows[0]["stamp"] > first+60_000 or rows[-1]["stamp"] < opening-60_000:
            return None
        frame = pd.DataFrame([dict(row) for row in rows])
        if frame.stamp.diff().max() > 300_000:
            return None
        profile = build_basic_volume_profile(frame, n_bins=50, value_area_pct=.7)
        if not 0 < profile["val"] < profile["poc_price"] < profile["vah"]:
            return None
        return dict(opening=opening, end=end, val=profile["val"], vah=profile["vah"],
                    poc=profile["poc_price"], cooldown_until=opening, rearmed=False, attempted=False, done=False)

    def ingest(self, tick, received_ms, *, allow_entry):
        if (tick.get("symbol") != SYMBOL or type(tick.get("timestamp_ms")) is not int
                or tick["timestamp_ms"] < 0
                or type(tick.get("agg_trade_id")) is not int or tick["agg_trade_id"] < 0
                or any(type(tick.get(key)) not in (int, float) or not math.isfinite(tick[key]) or tick[key] <= 0
                       for key in ("price", "quantity"))):
            raise ValueError("invalid_eth_trade")
        with self.store.transaction():
            previous = self.get("public_cursor")
            if previous and tick["agg_trade_id"] <= previous["agg_trade_id"]:
                if tick["agg_trade_id"] == previous["agg_trade_id"] and tick != previous:
                    raise ValueError("conflicting_eth_trade")
                stored = self.store.db.execute("SELECT stamp,price,qty FROM mr_prints WHERE id=?", (tick["agg_trade_id"],)).fetchone()
                if stored and (stored["stamp"], stored["price"], stored["qty"]) != (tick["timestamp_ms"], tick["price"], tick["quantity"]):
                    raise ValueError("conflicting_eth_trade")
                return
            if previous and (tick["agg_trade_id"] != previous["agg_trade_id"]+1
                             or tick["timestamp_ms"] < previous["timestamp_ms"]
                             or tick["timestamp_ms"]-previous["timestamp_ms"] > 300_000):
                self.reset_profile("source_gap_or_order")
                previous = None
            atr = self._hour(tick)
            first, opening, end = session_bounds(tick["timestamp_ms"])
            state = self.get("mr_state")
            if state is None or state["opening"] != opening:
                state = self._profile(opening, end, first)
                previous = tick
                if state is None:
                    # A missing previous-session profile cannot become complete mid-session.
                    state = dict(opening=opening, end=end, done=True)
                else:
                    price = tick["price"]
                    if tick["timestamp_ms"] > opening+60_000 or state["val"] < price < state["vah"]:
                        state["done"] = True
                    else:
                        state["edge"] = "val" if price < state["poc"] else "vah"
                self.store.db.execute("DELETE FROM mr_prints WHERE stamp<?", (first,))
            self.store.db.execute("INSERT INTO mr_prints VALUES (?,?,?,?)",
                                  (tick["agg_trade_id"], tick["timestamp_ms"], tick["price"], tick["quantity"]))
            if state and not state["done"] and previous:
                self._candidate(state, previous, tick, atr, received_ms, allow_entry)
            self.put("mr_state", state)
            self.put("public_cursor", tick)

    def _candidate(self, state, previous, tick, atr, received_ms, allow_entry):
        price, stamp = tick["price"], tick["timestamp_ms"]
        inside = state["val"] < price < state["vah"]
        previous_inside = state["val"] < previous["price"] < state["vah"]
        if state["attempted"] and inside:
            state["rearmed"] = True
        if stamp < state["cooldown_until"] or (state["attempted"] and not (state["rearmed"] and previous_inside)):
            return
        edge = state["edge"]
        level = state[edge]
        if not (price == level or (previous["price"]-level)*(price-level) < 0):
            return
        side = 1 if edge == "val" else -1
        try:
            if atr["value"] is None or not 0 <= stamp-atr["available_ms"] < HOUR:
                raise ValueError("atr_unready")
            stop = entry_geometry(price, state["poc"], side, atr["value"])
        except ValueError as error:
            if str(error) in {"invalid_first_touch_geometry", "nonpositive_stop"}:
                state["done"] = True
                self.store.audit("candidate_rejected", dict(stamp=stamp, reason=str(error)))
                return
            state.update(attempted=True, rearmed=False, cooldown_until=stamp+HOUR)
            self.store.audit("candidate_rejected", dict(stamp=stamp, reason=str(error), cooldown_until=stamp+HOUR))
            return
        state["done"] = True
        if not allow_entry or not 0 <= received_ms-stamp <= 10_000:
            self.store.audit("entry_skipped", dict(stamp=stamp, reason="stale_or_repaired_first_candidate"))
            return
        self.executor.offer(dict(sample_id=f"{ALLOCATION}-{state['opening']}", direction="long" if side == 1 else "short",
            initial_stop=str(stop), reference_close=str(price), observed_at_ms=received_ms,
            eligible_timestamp_ms=stamp, expires_timestamp_ms=min(stamp+10_000, state["end"]-1),
            ny_session=state["opening"], session_end_ms=state["end"], poc=str(state["poc"]),
            atr=str(atr["value"]), atr_available_ms=atr["available_ms"]), received_ms)


def create_model(database, venue, *, expected_account_uid, peer_journals=None, account_group=None):
    config = Strategy.execution_config(armed=venue.armed)
    if not str(expected_account_uid).isdigit():
        raise ValueError("external_account_uid_required")
    if account_group == "quiet-core":
        raise ValueError("ETHUSDC already has a Quiet Breakout owner on quiet-core")
    registry = Path(database).with_name("portfolio-accounts.sqlite")
    if registry.is_file():
        from contextlib import closing
        with closing(sqlite3.connect(registry.resolve().as_uri()+"?mode=ro", uri=True)) as db:
            exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='account_uids'").fetchone()
            quiet = db.execute("SELECT uid_hash FROM account_uids WHERE name='quiet-core'").fetchone() if exists else None
            if quiet and quiet[0] == hashlib.sha256(str(expected_account_uid).encode()).hexdigest():
                raise ValueError("ETHUSDC already has a Quiet Breakout owner on this account UID")
    config["expected_account_uid"] = str(expected_account_uid)
    store = BurstFuturesStore(Path(database), config)
    try:
        store.acquire_writer()
        executor = Executor(store, venue, config)
        if peer_journals is not None:
            journals = dict(peer_journals)
            if SYMBOL in journals:
                raise ValueError("duplicate_eth_account_symbol_owner")
            journals[SYMBOL] = (Path(database), config)
            CoordinatedAccount(executor, journals, group=account_group)
        return Strategy(store, executor)
    except BaseException:
        store.close()
        raise


class Executor(BurstFuturesExecutor):
    def entry_risk_fraction(self, intention):
        return RISK

    def entry_guard(self, now_ms):
        if str(self.v.account_uid()) != str(self.c["expected_account_uid"]):
            raise ValueError("unexpected_eth_account_uid")
        spec, available, settings, _ = super().entry_guard(now_ms)
        if settings["leverage"] > 5:
            raise ValueError("eth_leverage_above_five")
        identity = hashlib.sha256(str(self.c["expected_account_uid"]).encode()).hexdigest()
        if self.s.meta("portfolio_account_uid", identity) != identity:
            raise ValueError("eth_journal_account_changed")
        with self.s.transaction():
            self.s.set_meta("portfolio_account_uid", identity)
        return spec, available, settings, positive(self.s.equity(100))

    def _session_used(self, opening):
        return self.s.meta("last_entry_ny_session") == str(opening)

    def quote(self, now_ms):
        quote = super().quote(now_ms)
        session = self.s.active()
        signal = json.loads(session["intention"])
        if int(time.time()*1000) > signal["expires_timestamp_ms"]:
            raise ValueError("stale_eth_signal")
        side = 1 if signal["direction"] == "long" else -1
        entry = positive(quote["askPrice"] if side == 1 else quote["bidPrice"])
        entry_geometry(entry, signal["poc"], side, signal["atr"])
        return quote

    def _record_stop_lock(self, session, plan, desired, replacement):
        pass  # Fixed bracket; the inherited guarded replacement owns order verification.

    def _exit(self, session, quantity, reason):
        stop = self.s.db.execute("SELECT 1 FROM orders WHERE session_id=? AND role='STOP'", (session["session"],)).fetchone()
        if stop is None and session["plan"]:
            super()._trail_stop(session, json.loads(session["plan"]), None)
        return super()._exit(session, quantity, reason)

    def _trail_stop(self, session, plan, price):
        entry = self.s.db.execute("SELECT * FROM orders WHERE session_id=? AND role='ENTRY'", (session["session"],)).fetchone()
        signal = json.loads(session["intention"])
        if entry is not None and entry["state"] in TERMINAL:
            self.sync_fills(entry)
            summary = reconciled_order_fills(self.s, entry)
            if summary is not None:
                quantity, fill, _ = summary
                side = 1 if plan["direction"] == "long" else -1
                try:
                    desired = rounded(entry_geometry(fill, signal["poc"], side, signal["atr"]),
                                      positive(plan["tick_size"]), up=side < 0)
                except ValueError:
                    return "unprotected"
                plan["stop"] = str(desired)
                if "actual_entry_price" in plan:
                    plan["actual_initial_price_risk"] = str(quantity*abs(fill-desired))
                with self.s.transaction():
                    self.s.db.execute("UPDATE sessions SET plan=? WHERE session=?", (canonical_json(plan), session["session"]))
                stops = self.s.db.execute("SELECT * FROM orders WHERE session_id=? AND role='STOP' ORDER BY rowid", (session["session"],)).fetchall()
                guards = [r for r in stops if "-guard-" in r["client_id"] and r["state"] not in TERMINAL]
                native = [r for r in stops if "-guard-" not in r["client_id"] and r["state"] == "NEW"]
                if native and not guards and number(json.loads(native[-1]["params"])["triggerPrice"]) != desired:
                    amount, _ = self.position()
                    if side*amount <= 0:
                        return "uncertain"
                    cid = order_id(session["id"], f"guard-{len(stops)}")
                    params = dict(self._stop_params(cid, side, desired), quantity=str(abs(amount)), reduceOnly="true")
                    self.drive(self._prepare(session["session"], "STOP", params))
        protection = super()._trail_stop(session, plan, None)
        if protection == "protected":
            confirmed = self.s.db.execute("SELECT * FROM orders WHERE session_id=? AND role='STOP' AND state='NEW' ORDER BY rowid",
                                           (session["session"],)).fetchall()
            native = [r for r in confirmed if "-guard-" not in r["client_id"]]
            if native and number(json.loads(native[-1]["params"])["triggerPrice"]) != number(plan["stop"]):
                self.block("fixed_stop_replacement_rejected")
                return "unprotected"
        return protection

    def _partial(self, session, plan):
        signal = json.loads(session["intention"])
        side = 1 if plan["direction"] == "long" else -1
        target = rounded(positive(signal["poc"]), positive(plan["tick_size"]), up=side > 0)
        cid = order_id(session["id"], "tp-full")
        row = self.s.db.execute("SELECT * FROM orders WHERE client_id=?", (cid,)).fetchone()
        if row is None:
            params = dict(symbol=SYMBOL, side="SELL" if side == 1 else "BUY", positionSide="BOTH",
                type="LIMIT", quantity=plan["actual_entry_quantity"], price=str(target), timeInForce="GTC",
                reduceOnly="true", newClientOrderId=cid)
            cid = self._prepare(session["session"], "TP1", params)
        row = self.drive(cid)
        if row["state"] == "REJECTED":
            self.block("full_tp_rejected")
            amount, _ = self.position()
            if amount:
                self._exit(session, amount, "full_tp_rejected")

    def offer(self, signal, now_ms):
        if signal["direction"] not in ("long", "short") or not isinstance(signal["sample_id"], str):
            raise ValueError("invalid_burst_intention")
        _, opening, end_ms = session_bounds(signal["eligible_timestamp_ms"])
        if (signal["ny_session"] != opening or signal["session_end_ms"] != end_ms
                or signal["expires_timestamp_ms"] >= end_ms):
            raise ValueError("invalid_eth_session")
        entry_geometry(signal["reference_close"], signal["poc"],
                       1 if signal["direction"] == "long" else -1, signal["atr"])
        identity = signal["sample_id"]
        start = signal["eligible_timestamp_ms"]
        end = signal["expires_timestamp_ms"]
        if not start <= end <= start + 60_000:
            raise ValueError("invalid_entry_validity_window")
        with self.s.transaction():
            if self.s.db.execute("SELECT 1 FROM sessions WHERE session=?", (identity,)).fetchone():
                return
            if not self.v.armed:
                state, reason = "DISARMED", "execution_disabled"
            elif not self.c["accept_new_entries"] or self.s.meta("entries_blocked"):
                state, reason = "SKIPPED", "entries_paused"
            elif not start <= now_ms <= end:
                state, reason = "SKIPPED", "stale_intention"
            elif self.s.active():
                state, reason = "SKIPPED", "position_or_entry_pending"
            elif self._session_used(signal["ny_session"]):
                state, reason = "SKIPPED", "one_entry_per_ny_session"
            else:
                state, reason = "PENDING", "first_touch"
            self.s.db.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?)",
                              (identity, identity, canonical_json(signal), None, state,
                               None if state == "PENDING" else reason))
            self.s.audit("entry_decision", dict(setup_id=identity, state=state, reason=reason, signal=signal))

    def _cycle(self, now_ms, *, new_entries_ok=True):
        session = self.s.active()
        if session is None:
            self._record_closures()
            return
        if not self.v.armed:
            raise ValueError("active_position_requires_armed_venue")
        p = json.loads(session["intention"])
        if session["state"] == "PENDING":
            if now_ms < p["eligible_timestamp_ms"]:
                return
            if now_ms > p["expires_timestamp_ms"]:
                return self._skip(session, "entry_expired")
            if self.s.meta("entries_blocked"):
                return self._skip(session, "entries_review_blocked")
            if not new_entries_ok:
                return
            if self._session_used(p["ny_session"]):
                return self._skip(session, "one_entry_per_ny_session")
            coordinated = isinstance(self.shared_account, CoordinatedAccount)
            try:
                with (self.shared_account.admission() if coordinated else nullcontext()), background_reads():
                    spec, available, settings, equity = self.entry_guard(now_ms)
                    quote = self.quote(now_ms)
                    side = 1 if p["direction"] == "long" else -1
                    executable = positive(quote["askPrice"] if side == 1 else quote["bidPrice"])
                    p["initial_stop"] = str(rounded(entry_geometry(executable, p["poc"], side, p["atr"]),
                                                  quantity_rules(spec)["tick_size"], up=side < 0))
                    plan = plan_entry(p, spec, quote, equity, available, settings,
                                      partial=False,
                                      risk_fraction=self.entry_risk_fraction(p))
                    if coordinated:
                        if int(time.time() * 1000) > p["expires_timestamp_ms"]:
                            raise ValueError("stale_after_collateral_admission")
                        plan["entry_leverage"] = settings["leverage"]
                    # The committed ENTRY_PENDING state reserves the pool's entry slot before HTTP.
                    plan["force_exit_ms"] = p["session_end_ms"]
                    with self.s.transaction():
                        self.s.db.execute("UPDATE sessions SET plan=?,state='ENTRY_PENDING' WHERE session=?",
                                          (canonical_json(plan), session["session"]))
                        cid = self._market(session, "ENTRY", positive(plan["quantity"]))
                        self.s.audit("entry_sized", dict(setup_id=session["id"], **plan))
            except EntryAdmissionBusy as error:
                with self.s.transaction():
                    self.s.audit("entry_deferred", dict(setup_id=session["id"], reason=error.code,
                                 operation="read", phase="entry_admission", error_code=error.code,
                                 error_class="peer_admission_busy", retryability=True, outcome="deferred"))
                return
            except RestDeferred as error:
                if error.reason != "coordinator_settings_mismatch":
                    raise
                with self.s.transaction():
                    self.s.audit("entry_admission_error", execution_diagnostic(
                        error, operation="read", phase="entry_admission", outcome="skipped"))
                return self._skip(session, "coordinator_settings_mismatch")
            except VenueError as error:
                detail = execution_diagnostic(error, operation="read", phase="entry_admission", outcome="pending")
                if detail["retryability"]:
                    with self.s.transaction():
                        self.s.audit("entry_admission_error", detail)
                    raise RestDeferred("venue_read_unavailable", 1) from None
                with self.s.transaction():
                    self.s.audit("entry_admission_error", {**detail, "outcome": "skipped"})
                return self._skip(session, "venue_admission_rejected")
            except ValueError as error:
                with self.s.transaction():
                    self.s.audit("entry_admission_error", execution_diagnostic(
                        error, operation="read", phase="entry_admission", outcome="skipped"))
                reason = error.args[0] if error.args == ("executable_quote_exceeds_stop_distance_p85",) else "entry_admission_validation_failed"
                return self._skip(session, reason)
            except sqlite3.Error as error:
                if (getattr(error, "sqlite_errorcode", 0) & 0xff) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise RestDeferred("coordinator_unavailable", 1) from None
                return self._skip(session, "collateral_journal_unavailable")
            self.drive(cid)
            session = self.s.active()
        plan = json.loads(session["plan"])
        orders = self.s.db.execute("SELECT * FROM orders WHERE session_id=?", (session["session"],)).fetchall()
        if any(row["state"] == "PREPARED" and row["role"] == "CLOSE" for row in orders):
            amount, _ = self.position()
            if not amount:
                self._cleanup(session, now_ms)
                self._record_closures()
                return
        for row in orders:
            if row["state"] in TERMINAL:
                if row["role"] == "STOP":
                    self.cancel(row)
                continue
            if row["role"] == "ENTRY" and row["state"] == "PREPARED":
                with self.s.transaction():
                    self.s.db.execute("DELETE FROM orders WHERE client_id=?", (row["client_id"],))
                    self.s.db.execute("UPDATE sessions SET plan=NULL,state='PENDING' WHERE session=?", (row["session_id"],))
                return  # Revalidate a prepared entry left by restart before any submit.
            elif row["state"] != "PREPARED" or row["role"] in {"ENTRY", "CLOSE"}:
                self.drive(row["client_id"])
        entry = self.s.db.execute("SELECT * FROM orders WHERE session_id=? AND role='ENTRY'", (session["session"],)).fetchone()
        amount, other = self.position()
        sign = 1 if plan["direction"] == "long" else -1
        if other:
            self.block("unexpected_other_instrument_position")
        if amount and (amount * sign < 0 or abs(amount) > positive(plan["quantity"])):
            self.block("unexpected_position_direction_or_size")
            return
        if not amount:
            if entry["state"] not in TERMINAL and now_ms > p["expires_timestamp_ms"]:
                self.cancel(entry)
                entry = self.s.db.execute("SELECT * FROM orders WHERE client_id=?", (entry["client_id"],)).fetchone()
            if entry["state"] in TERMINAL:
                target = self.s.db.execute("SELECT state FROM orders WHERE session_id=? AND role='TP1'", (session["session"],)).fetchone()
                if target and target["state"] == "FILLED":
                    with self.s.transaction():
                        self.s.session_state(session["session"], "EXIT_PENDING", "poc_target")
                    session = self.s.active()
                if not session["reason"]:
                    stop = self.s.db.execute("""
                        SELECT client_id FROM orders WHERE session_id=? AND role='STOP'
                        AND CAST(json_extract(response, '$.actualOrderId') AS INTEGER)>0 ORDER BY rowid DESC LIMIT 1
                    """, (session["session"],)).fetchone()
                    if stop is not None:
                        reason = "initial_stop" if stop["client_id"].endswith("-initial") else "trailing_stop"
                        with self.s.transaction():
                            self.s.session_state(session["session"], "EXIT_PENDING", reason)
                        session = self.s.active()
                self._cleanup(session, now_ms)
                self._record_closures()
            return
        if session["state"] == "EXIT_PENDING":
            return self._exit(session, amount, session["reason"])
        if "force_exit_ms" in plan and now_ms >= plan["force_exit_ms"]:
            return self._exit(session, amount, "next_ny_open")
        protection = self._trail_stop(session, plan, None)
        if protection == "unprotected":
            return self._exit(session, amount, "protective_stop_not_confirmed")
        if protection == "trigger_finished":
            return self._exit(session, amount, "stop_left_unclosed_quantity")
        if protection in {"triggering", "uncertain"}:
            return
        if entry["state"] not in TERMINAL:
            if now_ms > p["expires_timestamp_ms"]:
                self.cancel(entry)
            return
        self.sync_fills(entry)
        summary = reconciled_order_fills(self.s, entry)
        if summary is None:
            return
        qty, price, first = summary
        if "actual_entry_price" not in plan:
            risk = qty * abs(price - positive(plan["stop"]))
            plan.update(actual_entry_price=str(price), actual_entry_quantity=str(qty), first_fill_ms=first,
                        force_exit_ms=p["session_end_ms"], actual_initial_price_risk=str(risk),
                        entry_slippage_bps=str(sign*(price/positive(plan["entry_reference"])-1)*10_000))
            with self.s.transaction():
                self.s.db.execute("UPDATE sessions SET plan=? WHERE session=?", (canonical_json(plan), session["session"]))
                self.s.session_state(session["session"], "OPEN")
                self.s.set_meta("last_entry_ny_session", p["ny_session"])
                self.s.audit("position_open", dict(setup_id=session["id"], **plan))
        price = derived_positive(plan["actual_entry_price"])
        if (sign * (price - positive(plan["stop"])) <= 0
                or derived_positive(plan["actual_initial_price_risk"]) > derived_positive(plan["risk_budget"])
                or qty * price > derived_positive(plan["notional_cap"])):
            return self._exit(session, amount, "actual_fill_exceeds_initial_stop_risk")
        if now_ms >= plan["force_exit_ms"]:
            return self._exit(session, amount, "next_ny_open")
        if self.c.get("risk_management") in ("rm-d", "rm-e"):
            self._partial(session, plan)
        trade = json.loads(self.s.meta("live_excursion", "null"))
        if trade and trade["setup_id"] == session["id"] and trade["timestamp_ms"] >= plan["first_fill_ms"]:
            protection = self._trail_stop(session, plan, trade["price"])
            if protection == "unprotected":
                self._exit(session, amount, "protective_stop_not_confirmed")
            elif protection == "trigger_finished":
                self._exit(session, amount, "stop_left_unclosed_quantity")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--account-settings", type=Path, required=True,
                        help="External JSON with expected_account_uid, optional account_group and peer_journals")
    parser.add_argument("--api-key-file", type=Path)
    parser.add_argument("--private-key-file", type=Path)
    parser.add_argument("--passphrase-file", type=Path)
    parser.add_argument("--hmac-secret-file", type=Path)
    parser.add_argument("--market-nats-url")
    parser.add_argument("--duration", type=float)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--armed", action="store_true")
    mode.add_argument("--preflight", action="store_true")
    args = parser.parse_args(argv)
    if args.database.name != DATABASE:
        parser.error("Use the checkpoint's canonical journal filename")
    account = json.loads(args.account_settings.read_text(encoding="utf-8"))
    peers = account.get("peer_journals")
    if peers is not None:
        peers = {symbol: (Path(value["database"]), value["config"]) for symbol, value in peers.items()}
    venue = BurstFuturesOrders(execution_enabled=args.armed,
        acknowledgement=os.getenv("BINANCE_PRODUCTION_ACK", ""), api_key_file=args.api_key_file,
        private_key_file=args.private_key_file, passphrase_file=args.passphrase_file,
        hmac_secret_file=args.hmac_secret_file)
    model = public = None
    try:
        if args.armed and not venue.armed:
            raise ValueError("Real-money acknowledgement required")
        model = create_model(args.database, venue, expected_account_uid=account["expected_account_uid"],
                             peer_journals=peers, account_group=account.get("account_group"))
        if peers is not None and (not account.get("account_group") or venue.budget.account != account["account_group"]):
            raise ValueError("Shared collateral requires the existing account REST-budget group")
        if args.preflight or args.armed:
            venue.sync_time()
            if str(venue.account_uid()) != str(account["expected_account_uid"]):
                raise ValueError("unexpected_eth_account_uid")
            if model.executor.shared_account is not None:
                model.executor.shared_account.bind_portfolio_account(int(time.time()*1000))
            if args.preflight and model.store.active():
                raise ValueError("Preflight requires flat journal")
            if not model.store.active():
                model.executor.entry_guard(int(time.time()*1000))
        if not args.preflight:
            from utils.engine.adapters.binance_public import BinancePublic
            from live_trading.burst_runtime import run_stream
            public = BinancePublic()
            if args.market_nats_url:
                from utils.engine.adapters.burst_market import BurstMarketInput
                market = BurstMarketInput(args.market_nats_url, model)
            else:
                market = public
            run_stream({SYMBOL: model}, venue, market, duration=args.duration)
    finally:
        if model is not None:
            model.store.close()
        if public is not None:
            public.http.close()
        venue.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
