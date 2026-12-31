"""Independent forward paper accounts for the two paused USDT strategies."""
import argparse
from contextlib import ExitStack
from decimal import Decimal
import os
from pathlib import Path
import time

from live_trading.burst_runtime import HOUR, portfolio_models, run_stream, verify_futures_portfolio
from utils.engine.adapters.binance_public import BinancePublic
from utils.engine.adapters.burst_market import BurstMarketInput, trade_batch
from utils.engine.adapters.paper_futures import PaperFutures
from utils.engine.contracts import make_event
from utils.engine.execution.burst_futures import BurstFuturesOrders, BurstFuturesStore
from utils.engine.execution.futures_preflight import one
from utils.model_registry import verify_model


class PaperVenue(PaperFutures, BurstFuturesOrders):
    """Only public market data crosses the process boundary. Orders stay in SQLite."""

    def __init__(self, path, public, *, symbol, settings):
        self.public = public
        spec = one(public.get("/fapi/v1/exchangeInfo")["symbols"], "symbol", symbol)
        super().__init__(path, symbol=symbol, specification=spec, initial_equity=100,
                         margin_asset="USDT", isolated=True, **settings)

    def sync_time(self):
        # The simulator uses the local clock and validates the source timestamp.
        self.offset = 0

    def event(self, kind, stamp, sequence, payload):
        now = time.time_ns() // 1_000_000
        self.on_event(make_event(venue="binance", product="futures", instrument_id=self.symbol,
                                 source="public_" + kind, source_epoch="paper-" + self.symbol,
                                 event_type=kind, event_timestamp_ms=stamp, available_at_ms=now,
                                 received_timestamp_ms=now, stream_sequence=sequence,
                                 source_sequence=sequence, feature_version="paper-1",
                                 quality="complete", payload=payload))

    def quote(self):
        row = self.public.get("/fapi/v1/ticker/bookTicker", symbol=self.symbol)
        if row["symbol"] != self.symbol or not 0 <= time.time_ns() // 1_000_000 - row["time"] <= 10_000:
            raise ValueError("stale_paper_quote")
        self.event("quote", row["time"], row["lastUpdateId"], row)

    def get(self, path, **params):
        if path == "/fapi/v1/ticker/bookTicker":
            self.quote()
        return super().get(path, **params)

    def read(self, path, **params):
        if path in ("/fapi/v1/order", "/fapi/v1/algoOrder", "/fapi/v3/positionRisk"):
            if any(o.get("type") == "MARKET" and o["status"] == "NEW" for o in self.state["orders"].values()):
                self.quote()
        if path == "/fapi/v1/income":
            self.settle_funding(params["endTime"])
        return super().read(path, **params)

    def settle_funding(self, end):
        fills = self.state["fills"]
        if not fills:
            return
        start = self.state.get("funding_checked_ms", fills[0]["time"])
        if end // HOUR <= start // HOUR:
            return
        rows = self.public.get("/fapi/v1/fundingRate", symbol=self.symbol,
                               startTime=start, endTime=end, limit=1000)
        if not isinstance(rows, list) or len(rows) >= 1000:
            raise ValueError("incomplete_paper_funding")
        for row in rows:
            stamp = row["fundingTime"]
            if row["symbol"] != self.symbol or not start <= stamp <= end:
                raise ValueError("unexpected_paper_funding")
            self.event("funding", stamp, stamp, dict(mark_price=row["markPrice"],
                                                    funding_rate=row["fundingRate"]))
        self.state["funding_checked_ms"] = end
        self._commit()


class PaperMarket(BurstMarketInput):
    def apply(self, broker_identity, sequence, raw):
        venue = self.model.executor.v
        epoch, trades = trade_batch(raw, self.symbol)
        if raw["quality"] != "complete":
            raise ValueError("incomplete_paper_trade_batch")
        source = [broker_identity, epoch]
        if venue.state.get("trade_source") not in (None, source):
            raise ValueError("paper_trade_source_changed")
        last = venue.state["last_trade"]
        fresh = [tick for tick in trades if last is None or tick["agg_trade_id"] > last]
        if fresh:
            venue.event("trade", fresh[-1]["timestamp_ms"], fresh[-1]["agg_trade_id"], dict(trades=fresh))
            if "trade_source" not in venue.state:
                venue.state["trade_source"] = source
                venue._commit()
        yield from super().apply(broker_identity, sequence, raw)


def create_model(account, directory, public, resources):
    descriptor = verify_model(__file__)["accounts"][account]
    portfolio = portfolio_models()
    verify_futures_portfolio(portfolio)
    _, policy, executor = portfolio[descriptor["model"]]
    cfg = policy.execution_config(Decimal(100), True)
    if (cfg["contract"], cfg["symbol"]) != (descriptor["source_contract"], descriptor["symbol"]):
        raise ValueError("paper_strategy_identity_mismatch")
    cfg.update(execution_mode="paper", allocation_id="paper:" + policy.ALLOCATION_ID,
               contract=descriptor["contract"], venue_settings=descriptor["settings"])
    venue = PaperVenue(directory / "venue.sqlite", public, symbol=policy.SYMBOL, settings=descriptor["settings"])
    resources.callback(venue.close)
    store = BurstFuturesStore(directory / "journal.sqlite", cfg)
    resources.callback(store.close)
    store.acquire_writer()
    if store.meta("key_hash") is None and (store.active() or venue.state["orders"]):
        raise ValueError("paper_account_pair_mismatch")
    model = policy(store, executor(store, venue, cfg))
    if not store.active():
        model.executor.entry_guard(time.time_ns() // 1_000_000)
    return model


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", choices=("inj", "quiet-tail"), required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--market-nats-url", required=True)
    parser.add_argument("--duration", type=int)
    args = parser.parse_args(argv)
    if not os.getenv("BINANCE_REST_BUDGET_DB") or os.getenv("BINANCE_PRODUCTION_ACK"):
        parser.error("Paper requires a shared public REST budget and no live arming environment")
    with ExitStack() as resources:
        public = BinancePublic()
        resources.callback(public.http.close)
        model = create_model(args.account, args.directory, public, resources)
        market = PaperMarket(args.market_nats_url, model)
        run_stream({market.symbol: model}, model.executor.v, market, duration=args.duration)
        if args.duration and not model.get("public_cursor"):
            raise ValueError("paper_smoke_no_trades")


if __name__ == "__main__":
    main()
