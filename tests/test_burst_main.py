"""Exercise both sides of the main-account admission lock with real SQLite journals."""
import json
from decimal import Decimal

from live_trading.burst_main import main_journals
from utils.engine.execution.burst_futures import BurstFuturesStore, CoordinatedBurstAccount, BurstFuturesExecutor
from test_burst_zec_live import ZecVenue, NOW


def test_main_workers_accept_owned_zec_stop_and_reserve_only_zec_margin(tmp_path):
    journals = main_journals(tmp_path, 12345)
    venue = ZecVenue()
    venue.account_uid = lambda: 12345
    stores = {}
    try:
        for symbol, (path, config) in journals.items():
            store = stores[symbol] = BurstFuturesStore(path, config)
            executor = BurstFuturesExecutor(store, venue, config)
            coordinator = CoordinatedBurstAccount(executor, journals, group="burst")
            coordinator.bind_portfolio_account(NOW)
        zec = stores["ZECUSDC"]
        plan = dict(entry_leverage=5, actual_entry_price="100", actual_entry_quantity="1", notional="100")
        zec.db.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?)", ("z","z","{}",json.dumps(plan),"OPEN",None))
        zec.db.execute("INSERT INTO orders(client_id,session_id,role,params,state) VALUES (?,?,?,?,?)",
                       ("stop-z","z","STOP","{}","NEW"))
        venue.orders["stop-z"] = dict(symbol="ZECUSDC", algoStatus="NEW", clientAlgoId="stop-z")
        for symbol in ("HYPEUSDT","INJUSDT","UNIUSDC"):
            executor = BurstFuturesExecutor(stores[symbol], venue, journals[symbol][1])
            coordinator = CoordinatedBurstAccount(executor, journals, group="burst")
            with coordinator.admission():
                coordinator.verify_orders(symbol)
                assert coordinator._reserved_margin("USDC", include_local=False) == Decimal(20)
                assert stores[symbol].equity("100") == 100
    finally:
        for store in stores.values():
            store.close()
