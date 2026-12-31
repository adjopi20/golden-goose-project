"""Run one Telegram outbox across the active engine journals."""

import argparse
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import signal
import sqlite3
import threading
import time

from utils.engine.monitoring.alerts import AlertStore, credentials, inspect_target, issue, load_config


def heartbeat_issues(heartbeat_ms, target, now):
    age = now - heartbeat_ms
    if age < -5000:
        return [issue("CLOCK_FUTURE", "Timestamp heartbeat di masa depan; periksa waktu server.")]
    if age > target["max_age_seconds"] * 1000:
        return [issue("HEARTBEAT_STALE", "Worker/sumber berhenti memperbarui heartbeat; periksa container dan koneksi.")]
    return []


def inspect_burst_legacy(db, metadata, target, now):
    expected = {key: value for key, value in target["expected_metadata"].items() if key != "worker_symbol"}
    cursor = json.loads(metadata["public_cursor"])
    if any(metadata.get(key) != value for key, value in expected.items()) or (
        cursor.get("symbol") != target["expected_metadata"]["worker_symbol"]
    ):
        return [issue("IDENTITY_MISMATCH", "Identitas jurnal Burst berbeda dari target monitor.")], False
    issues = heartbeat_issues(int(cursor["timestamp_ms"]), target, now)
    if metadata.get("entries_blocked"):
        issues.append(issue("ENTRIES_BLOCKED", "Entry diblokir; cek jurnal Burst sebelum melanjutkan."))
    sessions = db.execute("""SELECT session,plan FROM sessions
                            WHERE state NOT IN ('CLOSED','SKIPPED','DISARMED')""").fetchall()
    if len(sessions) > 1:
        issues.append(issue("MULTIPLE_ACTIVE", "Lebih dari satu lifecycle aktif pada satu allocation."))
    for session, plan in sessions:
        orders = db.execute("""SELECT role,state,response,cancel_pending,error FROM orders
                               WHERE session_id=?""", (session,)).fetchall()
        if any(state in {"SENDING", "UNKNOWN"} or cancel or error for _, state, _, cancel, error in orders):
            issues.append(issue("ORDER_UNRESOLVED", "Status order belum pasti; cek Binance dan jurnal Burst.", 30))
        entered = any(role == "ENTRY" and response and float(json.loads(response).get("executedQty", "0")) > 0
                      for role, _, response, _, _ in orders)
        protected = any(role == "STOP" and state in {"NEW", "TRIGGERING", "TRIGGERED", "FINISHED"}
                        for role, state, _, _, _ in orders)
        if entered and not protected:
            issues.append(issue("STOP_UNCONFIRMED", "Entry terisi tetapi stop belum terkonfirmasi; cek Binance.", 10))
        deadline = json.loads(plan).get("force_exit_ms") if plan else None
        if deadline is not None and now > int(deadline) + 15000:
            issues.append(issue("DEADLINE_UNRESOLVED", "Jadwal exit terlewati; periksa posisi dan order Binance."))
    return issues, True


def inspect_mvrv(db, target, now):
    metadata = dict(db.execute("SELECT key,value FROM meta"))
    contract = json.loads(metadata.get("monitor_contract", "null"))
    if not isinstance(contract, dict) or contract.get("contract") != target["monitor_contract"]:
        return [issue("IDENTITY_MISMATCH", "Jurnal BTC MVRV tidak memiliki kontrak monitor yang valid.")], False
    timestamp = datetime.fromisoformat(metadata["heartbeat"])
    if timestamp.tzinfo is None:
        raise ValueError("Naive MVRV heartbeat")
    issues = heartbeat_issues(int(timestamp.timestamp() * 1000), target, now)
    age_days = (datetime.fromtimestamp(now / 1000, timezone.utc).date()
                - date.fromisoformat(metadata["last_data_date"])).days
    if not 0 <= age_days <= 2 or metadata.get("error"):
        issues.append(issue("MVRV_DATA_ERROR", "Data/status BTC MVRV perlu diperiksa.", 60, "WARNING"))
    if metadata.get("notification_error"):
        issues.append(issue("MVRV_DELIVERY_ERROR", "Pengiriman sinyal BTC MVRV tertunda; periksa outbox.", 60))
    return issues, True


def inspect_native_executor(target, now):
    issues, valid = inspect_target(target, now)
    if valid:
        uri = Path(target["path"]).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
            latest = db.execute("""
                SELECT o.state FROM orders o JOIN sessions s ON s.session=o.session_id
                WHERE s.state='OPEN' AND o.role='STOP'
                AND (o.client_id LIKE '%-guard-%' OR o.client_id LIKE '%-sl-v2-%')
                AND o.state!='CANCELED' ORDER BY o.rowid DESC LIMIT 1
            """).fetchone()
        if latest and latest[0] == "REJECTED":
            issues.append(issue("STOP_REPLACEMENT_REJECTED",
                                "Binance menolak perpindahan stop. Cek level stop aktif dan jurnal.", 30, "WARNING"))
    return issues, valid


def inspect_engine(target, now):
    adapter = target.get("adapter")
    try:
        if not adapter:
            if target["kind"] == "futures_executor":
                return inspect_native_executor(target, now)
            return inspect_target(target, now)
        uri = Path(target["path"]).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            if adapter == "mvrv":
                return inspect_mvrv(db, target, now)
            if adapter != "burst_legacy":
                raise ValueError("Unknown engine adapter")
            metadata = dict(db.execute("SELECT key,value FROM metadata"))
            if target["heartbeat_key"] not in metadata:
                return inspect_burst_legacy(db, metadata, target, now)
        return inspect_native_executor(target, now)
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, OverflowError, AttributeError):
        return [issue("DB_UNREADABLE", "Jurnal/status tidak dapat dibaca; periksa mount, disk dan proses.", 30)], False


PERFORMANCE = "𝗠𝗢𝗗𝗘𝗟 𝗣𝗘𝗥𝗙𝗢𝗥𝗠𝗔𝗡𝗖𝗘"


def performance_alerts(target, profile):
    with closing(sqlite3.connect(Path(target["path"]).resolve().as_uri() + "?mode=ro", uri=True,
                                  timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        meta = dict(db.execute("SELECT key,value FROM metadata"))
        if meta.get("strategy_contract") != target["performance_contract"] or any(
            meta.get(k) != v for k, v in target["expected_metadata"].items()
        ):
            raise ValueError("performance_journal_contract_mismatch")
        # A policy change keeps the original journal for position recovery. Count
        # only trades admitted by the new rule, even if an older position closes later.
        initiative = profile.get("initiative_only")
        if initiative and db.execute("""SELECT 1 FROM audit WHERE kind='confirmation_filters'
                AND json_extract(payload,'$.require_initiative')=1 LIMIT 1""").fetchone():
            profile = initiative
            horizon = len(profile["p99"]["drawdown"])
            records = db.execute("""SELECT closed.payload FROM audit AS closed
                WHERE closed.kind='trade_closed' AND EXISTS (
                    SELECT 1 FROM audit AS confirmation
                    WHERE confirmation.kind='confirmation_filters'
                    AND json_extract(confirmation.payload,'$.require_initiative')=1
                    AND json_extract(confirmation.payload,'$.passed')=1
                    AND json_extract(confirmation.payload,'$.setup_id')=json_extract(closed.payload,'$.setup_id'))
                ORDER BY closed.id DESC LIMIT ?""", (horizon,)).fetchall()
        else:
            horizon = len(profile["p99"]["drawdown"])
            records = db.execute("""SELECT payload FROM audit WHERE kind='trade_closed'
                                    ORDER BY id DESC LIMIT ?""", (horizon,)).fetchall()
    count = len(records)
    if count < profile["minimum_closed_trades"]:
        return []
    wealth = peak = Decimal(1)
    streak = 0
    for row in reversed(records):
        trade = json.loads(row[0])
        equity = Decimal(trade["plan"]["equity_before_entry"])
        pnl = Decimal(trade["net_pnl"])
        if not equity.is_finite() or equity <= 0 or not pnl.is_finite():
            raise ValueError("invalid_closed_trade_performance")
        wealth *= max(Decimal(0), 1 + pnl / equity)
        peak = max(peak, wealth)
        streak = streak + 1 if pnl < 0 else 0

    metrics = (
        ("drawdown", "Drawdown saat ini equity tertutup", 1 - wealth / peak, True),
        ("loss_streak", "Rangkaian rugi aktif", streak, False),
    )
    exceeded = []
    for key, label, value, as_percent in metrics:
        limit = Decimal(str(profile["p99"][key][count - 1]))
        if not limit.is_finite() or limit < 0:
            raise ValueError("invalid_monte_carlo_baseline")
        if value > limit:
            fmt = ".2%" if as_percent else ".2f"
            exceeded.append(f"{label} {value:{fmt}} · P99 {limit:{fmt}}")
    if not exceeded:
        return []
    detail = "\n".join(exceeded + [f"{count} trade tertutup · {profile['simulations']} shuffle"])
    return [issue("UNDERPERFORMANCE_P99", detail, severity=PERFORMANCE)]


def observe_p99(store, target, alert, now, monitor_id):
    """Group breaches, remind at most every 24 hours, and recover once cleared."""
    code = "UNDERPERFORMANCE_P99"
    cid = target["id"] + ":" + code
    legacy = target["id"].removesuffix("-p99") + "-performance"
    legacy_cids = [legacy + ":" + name for name in ("NET_LOSS", "DRAWDOWN", "LOSS_STREAK")]
    with store.transaction():
        # A policy replacement is not a recovery of three old mean-based alerts.
        for legacy_cid in legacy_cids:
            store.db.execute("UPDATE conditions SET active=0 WHERE id=?", (legacy_cid,))
            store.db.execute("UPDATE outbox SET status='SUPERSEDED' WHERE condition_id=? AND status='PENDING'",
                             (legacy_cid,))
        old = store.db.execute("SELECT * FROM conditions WHERE id=?", (cid,)).fetchone()
        if not alert:
            if old and old["active"]:
                store.db.execute("UPDATE conditions SET active=0 WHERE id=?", (cid,))
                store.db.execute("UPDATE outbox SET status='SUPERSEDED' WHERE condition_id=? AND kind='OPEN' AND status='PENDING'",
                                 (cid,))
                if old["last_queued_ms"] is not None:
                    text = (f"RECOVERY | {monitor_id}\n{target['label']} | {code}\n"
                            "Semua metrik performa kembali dalam batas P99.")
                    store.queue(cid, "RECOVERY", text, now, old["first_ms"])
            return
        if old is None or not old["active"]:
            store.db.execute("INSERT OR REPLACE INTO conditions VALUES (?,?,?,?,1,NULL,?,?)",
                             (cid, target["id"], code, now, alert["detail"], PERFORMANCE))
            old = store.db.execute("SELECT * FROM conditions WHERE id=?", (cid,)).fetchone()
        else:
            store.db.execute("UPDATE conditions SET detail=? WHERE id=?", (alert["detail"], cid))
        text = f"{PERFORMANCE} | {monitor_id}\n{target['label']} | {code}\n{alert['detail']}"
        pending = store.db.execute(
            "SELECT id,event_id FROM outbox WHERE condition_id=? AND generation_ms=? AND kind='OPEN' AND status='PENDING'",
            (cid, old["first_ms"])
        ).fetchone()
        if pending:
            # An outage must not accumulate daily messages or deliver stale metrics.
            store.db.execute("UPDATE outbox SET text=? WHERE id=?",
                             (text + "\nEvent " + pending["event_id"], pending["id"]))
            return
        last = store.db.execute(
            "SELECT max(coalesce(delivered_ms,created_ms)) FROM outbox "
            "WHERE condition_id IN (?,?,?,?) AND kind='OPEN' AND status!='SUPERSEDED'",
            (cid, *legacy_cids)
        ).fetchone()[0]
        if last is not None and now - last < 86_400_000:
            return
        store.queue(cid, "OPEN", text, now, old["first_ms"])
        store.db.execute("UPDATE conditions SET last_queued_ms=? WHERE id=?", (now, cid))


def poll_target(store, target, now, config, profiles=None):
    if target.get("start_when_present"):
        key = "observed:" + target["id"]
        if not store.db.execute("SELECT 1 FROM metadata WHERE key=?", (key,)).fetchone():
            uri = Path(target["path"]).resolve().as_uri() + "?mode=ro"
            try:
                with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
                    if not db.execute("SELECT 1 FROM metadata WHERE key=?", (target["heartbeat_key"],)).fetchone():
                        return
            except sqlite3.Error:
                return
            store.set_meta(key, "1")
    issues, valid = inspect_engine(target, now)
    if valid and target.get("allow_initial_warmup"):
        key = "armed:" + target["id"]
        if not store.db.execute("SELECT 1 FROM metadata WHERE key=?", (key,)).fetchone():
            if any(item["code"] == "EXECUTOR_DISARMED" for item in issues):
                issues = [item for item in issues if item["code"] != "EXECUTOR_DISARMED"]
            else:
                store.set_meta(key, "1")
    store.observe(target, issues, valid, now, config["reminder_seconds"] * 1000, config["monitor_id"])
    contract = target.get("performance_contract")
    if not contract or not profiles or contract not in profiles or not valid:
        return
    try:
        performance = performance_alerts(target, profiles[contract])
    except (OSError, sqlite3.Error, ValueError, ArithmeticError, KeyError, TypeError, IndexError):
        performance = [issue("PERFORMANCE_DATA_UNAVAILABLE", "Data atau baseline performa belum dapat dibaca.", 60, "WARNING")]
        valid = False
    if valid:
        observe_p99(store, dict(target, id=target["id"] + "-p99"),
                    performance[0] if performance else None, now, config["monitor_id"])
        performance = []
    store.observe(dict(target, id=target["id"] + "-performance"), performance,
                  valid, now, 86_400_000, config["monitor_id"])


def main():
    import requests

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--database", default="/data/alerts.sqlite")
    parser.add_argument("--performance", type=Path)
    args = parser.parse_args()
    config = load_config(args.config)
    profiles = {}
    if args.performance:
        doc = json.loads(args.performance.read_text(encoding="utf-8"))
        required = {target["performance_contract"] for target in config["targets"] if "performance_contract" in target}
        if (doc["schema"] != "closed_trade_shuffle_v1" or not required <= doc["profiles"].keys()
                or any("p99" not in doc["profiles"][key] for key in required)):
            raise ValueError("missing_or_invalid_performance_profiles")
        profiles = doc["profiles"]
    token, chat = credentials()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    with requests.Session() as http, closing(AlertStore(args.database, config["monitor_id"])) as store:
        http.trust_env = False
        store.acquire_writer()
        while not stop.is_set():
            now = int(time.time() * 1000)
            for target in config["targets"]:
                poll_target(store, target, now, config, profiles)
            store.deliver_one(http, token, chat, now)
            store.set_meta("heartbeat_ms", int(time.time() * 1000))
            stop.wait(config["poll_seconds"])


if __name__ == "__main__":
    main()
