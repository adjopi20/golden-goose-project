"""One Rolling VP journal and one consumer per worker."""
from contextlib import closing
from decimal import Decimal
from itertools import groupby
import json
from pathlib import Path

import pandas as pd

from utils.engine.contracts import canonical_json, content_hash
from utils.engine.execution.burst_futures import BurstFuturesStore
from utils.engine.execution.coordinated_account import CoordinatedAccount
from .execution import Executor, execution_config
from .policy import HOUR


def incumbent_journals(directory, group, uid):
    """Reconstruct existing peer identities without changing their frozen configs."""
    if group == "burst":
        from live_trading.burst_main import main_journals
        return main_journals(directory, uid)
    from live_trading.burst_runtime import portfolio_models
    journals = {}
    for name, model, _ in portfolio_models().values():
        if group == name:
            config = model.execution_config(Decimal(100), True)
            config.setdefault("risk_fraction", .01)
            config["portfolio_group"] = group
            journals[model.SYMBOL] = directory / model.DATABASE, config
    return journals


def quiet_journals(directory, group, uid, package):
    """The same manifest drives Quiet and Rolling VP admission on each account."""
    journals = incumbent_journals(directory, group, uid)
    account = dict(account_group=group, expected_account_uid=uid)
    for identifier, variant in package["variants"].items():
        if variant["account_group"] != group:
            continue
        config = execution_config(package, identifier, account, armed=False)
        if config["symbol"] in journals or variant["journal"] in {p.name for p, _ in journals.values()}:
            raise ValueError("Rolling VP duplicate account writer")
        journals[config["symbol"]] = directory / variant["journal"], config
    return journals


def roster_hash(journals):
    return content_hash({symbol: dict(journal=path.name, allocation=config["allocation_id"],
                                     contract=config["contract"])
                         for symbol, (path, config) in journals.items()})


def require_quiet_peers(journals, symbol, now_ms):
    """An armed Rolling VP lane needs live, matching peers on the new roster."""
    expected = roster_hash(journals)
    for peer_symbol, (path, config) in journals.items():
        if peer_symbol == symbol:
            continue
        with closing(BurstFuturesStore(path, config, read_only=True)) as peer:
            heartbeat = peer.meta("worker_heartbeat_ms", "0")
            age = now_ms - int(heartbeat)
            if (peer.meta("rolling_peer_roster") != expected or peer.meta("worker_armed") != "1"
                    or peer.meta("rolling_peer_heartbeat_ms") != heartbeat
                    or peer.meta("worker_symbol") != peer_symbol
                    or not -5000 <= age <= 90_000 or peer.meta("worker_error")):
                raise ValueError("Rolling VP reciprocal peer coordination is pending")


class Worker:
    def __init__(self, executor):
        self.executor = executor
        self.store = executor.s
        self.policy = executor.policy
        self.store.db.execute("""CREATE TABLE IF NOT EXISTS rolling_prints(
            id INTEGER PRIMARY KEY, hour INTEGER NOT NULL, price REAL NOT NULL, qty REAL NOT NULL)""")
        self.restore()

    def get(self, key, default=None):
        return json.loads(self.store.meta(key, canonical_json(default)))

    def put(self, key, value):
        self.store.set_meta(key, canonical_json(value))

    def restore(self):
        policy = self.policy
        policy.reset_profile()
        policy.window = self.get("rolling_window")
        cursor = self.get("public_cursor")
        if cursor is None:
            return
        policy.cursor = cursor["timestamp_ms"], cursor["agg_trade_id"], cursor["price"]
        state = self.get("rolling_state")
        policy.candidate = state["candidate"]
        policy.crossed = state["crossed"]
        policy.warming_up = state["warming_up"]
        policy.atr = state["atr"]
        policy.candles.extend(state["candles"])
        rows = self.store.db.execute("SELECT hour,price,qty FROM rolling_prints ORDER BY id")
        for hour, prices in groupby(rows, key=lambda row: row[0]):
            prints = [(row[1], row[2]) for row in prices]
            if hour == cursor["timestamp_ms"] // HOUR:
                policy.current = prints
            else:
                policy.hours.append(pd.DataFrame(prints, columns=["price", "qty"]))
        if policy.current:
            policy.rebuild_profile()

    def reset_profile(self, reason):
        with self.store.transaction():
            self.store.db.execute("DELETE FROM rolling_prints")
            self.store.db.execute("DELETE FROM metadata WHERE key IN ('public_cursor','rolling_state')")
            self.store.audit("rolling_reset", dict(reason=reason))
        self.policy.reset_profile()

    def ingest(self, tick, received_ms, *, allow_entry):
        if tick["symbol"] != self.executor.symbol:
            raise ValueError("Wrong Rolling VP symbol")
        previous = self.get("public_cursor")
        if previous and tick["agg_trade_id"] <= previous["agg_trade_id"]:
            if tick["agg_trade_id"] == previous["agg_trade_id"] and previous != tick:
                raise ValueError("Conflicting Rolling VP print")
            return
        stamp = tick["timestamp_ms"]
        hour = stamp // HOUR
        if previous and (tick["agg_trade_id"] != previous["agg_trade_id"] + 1
                         or hour > previous["timestamp_ms"] // HOUR + 1):
            self.reset_profile("missing_prints_or_hour")
            allow_entry = False
        policy = self.policy
        try:
            with self.store.transaction():
                self.executor._record_closures()
                policy.window = self.get("rolling_window")
                signal = policy.ingest(tick, allow_entry=allow_entry and 0 <= received_ms - stamp <= 10_000)
                if policy.current:
                    if len(policy.current) == 1:
                        self.store.db.execute("DELETE FROM rolling_prints WHERE hour<?", (hour - policy.hours.maxlen,))
                    self.store.db.execute("INSERT INTO rolling_prints VALUES (?,?,?,?)",
                                          (tick["agg_trade_id"], hour, tick["price"], tick["quantity"]))
                self.put("rolling_window", policy.window)
                self.put("rolling_state", dict(candidate=policy.candidate, crossed=policy.crossed,
                                               warming_up=policy.warming_up, atr=policy.atr,
                                               candles=list(policy.candles)))
                self.put("public_cursor", tick)
                if signal:
                    self.executor.offer(signal, received_ms)
        except BaseException:
            self.restore()
            raise


def create_worker(package, identifier, policy, database, venue, account):
    """Require a single named group, explicit peer roster and a distinct journal."""
    variant = package["variants"][identifier]
    path = Path(database)
    config = execution_config(package, identifier, account, armed=venue.armed)
    group = config["portfolio_group"]
    if path.name != variant["journal"] or (package["symbol"] == "INJUSDT"
                                          and group in {"burst", "daily-mean-reversion"}):
        raise ValueError("Invalid Rolling VP journal or existing account group")
    if getattr(venue, "budget", None) and venue.budget.account != group:
        raise ValueError("REST budget must match the account group")
    peers = account["peer_journals"]
    quiet = group in {"quiet-core", "quiet-tail"}
    if quiet:
        if peers:
            raise ValueError("Quiet peers must use the pinned roster")
        journals = quiet_journals(path.parent, group, config["expected_account_uid"], package)
        if journals.pop(package["symbol"])[0] != path:
            raise ValueError("Rolling VP journal mismatch")
    else:
        journals = incumbent_journals(path.parent, group, config["expected_account_uid"])
    if package["symbol"] in journals or journals.keys() & peers.keys():
        raise ValueError("Rolling VP incumbent symbol conflict")
    if any(not peer.is_file() for peer, _ in journals.values()):
        raise ValueError("Rolling VP requires existing peer journals")
    if group == "burst" and venue.armed:
        raise ValueError("Burst reciprocal peer coordination is pending")
    if package["symbol"] in peers or any(
        data["config"]["symbol"] != symbol or data["config"]["portfolio_group"] != group
        or str(data["config"].get("expected_account_uid", config["expected_account_uid"])) != config["expected_account_uid"]
        or Path(data["database"]).resolve() == path.resolve() for symbol, data in peers.items()
    ):
        raise ValueError("Rolling VP account/symbol or journal conflict")
    journals.update({symbol: (Path(data["database"]), data["config"]) for symbol, data in peers.items()})
    journals[package["symbol"]] = path, config
    store = BurstFuturesStore(path, config)
    try:
        store.acquire_writer()
        executor = Executor(store, venue, config, policy, peer_check=require_quiet_peers if quiet else None)
        CoordinatedAccount(executor, journals, group=group)
        with store.transaction():
            for key in ("allocation_id", "configuration_id"):
                store.set_meta(key, config[key])
            store.set_meta("worker_symbol", config["symbol"])
            store.set_meta("strategy_contract", config["contract"])
        return Worker(executor)
    except BaseException:
        store.close()
        raise
