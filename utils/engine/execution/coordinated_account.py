"""Coordinate independent strategy ledgers sharing a named collateral account."""

from contextlib import closing
import hashlib
import os
from pathlib import Path
import re
import sqlite3

from utils.engine.adapters.binance_execution import PrivateOrderReader
from utils.engine.execution.burst_futures import CoordinatedBurstAccount


class CoordinatedAccount(CoordinatedBurstAccount):
    """Use explicit account groups with the existing admission and margin engine."""

    def __init__(self, executor, journals, *, group):
        if not isinstance(group, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", group):
            raise ValueError("invalid_coordinated_account_group")
        directory = executor.s.path.resolve().parent
        if any(Path(path).resolve().parent != directory for path, _ in journals.values()):
            raise ValueError("coordinated_journals_require_shared_directory")
        super().__init__(executor, journals, group=group)

    def bind_portfolio_account(self, now_ms):
        """Bind a named group to a native account UID, including fresh groups."""
        identity = hashlib.sha256(str(self.venue.account_uid()).encode()).hexdigest()
        key = hashlib.sha256(self.venue._key.encode()).hexdigest()
        store = self.local.s
        stored_key = store.meta("key_hash")
        if stored_key not in (None, key) or store.meta("portfolio_account_uid", identity) != identity:
            raise ValueError("portfolio_journal_account_changed")
        index = store.path.with_name("portfolio-accounts.sqlite")
        with closing(sqlite3.connect(index, timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS account_uids (name TEXT PRIMARY KEY, uid_hash TEXT UNIQUE NOT NULL)")
            pinned = db.execute("SELECT uid_hash FROM account_uids WHERE name=?", (self.group,)).fetchone()
            if pinned is None:
                legacy_index = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='accounts'").fetchone()
                if legacy_index:
                    # An unmigrated legacy account must be bound before an unrelated
                    # group can claim a UID that may belong to it.
                    unresolved = db.execute("""SELECT name FROM accounts
                        WHERE name NOT IN (SELECT name FROM account_uids) AND name != ?""",
                        (self.group,)).fetchone()
                    if unresolved:
                        raise ValueError("portfolio_legacy_uid_migration_required")
                    if stored_key is None and db.execute("SELECT 1 FROM accounts WHERE name=?", (self.group,)).fetchone():
                        raise ValueError("portfolio_uid_migration_requires_bound_journal")
                db.execute("INSERT OR IGNORE INTO account_uids VALUES (?,?)", (self.group, identity))
                pinned = db.execute("SELECT uid_hash FROM account_uids WHERE name=?", (self.group,)).fetchone()
            if pinned is None or pinned[0] != identity:
                raise ValueError("portfolio_account_already_used_or_changed")
        with store.transaction():
            store.set_meta("key_hash", key)
            store.set_meta("worker_symbol", self.local.symbol)
            store.set_meta("portfolio_account_uid", identity)
            store.set_meta("coordinated_account", "1")
            if store.meta("funding_start_ms") is None:
                store.set_meta("funding_start_ms", now_ms)
        shadow_db = os.getenv("BINANCE_PRIVATE_SHADOW_DB")
        if shadow_db:
            self.local.private_order_reader = PrivateOrderReader(shadow_db, self.group, identity)
