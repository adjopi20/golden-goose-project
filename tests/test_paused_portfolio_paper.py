from contextlib import ExitStack
from decimal import Decimal
import json

import pytest

from paper_trading.models.paused_portfolio.strategy import PaperMarket, create_model
from utils.engine.contracts import make_event
from test_futures_preflight import specification


class Public:
    def __init__(self, symbol, clock):
        self.symbol = symbol
        self.clock = clock
        self.price = "100"

    def get(self, path, **params):
        if path == "/fapi/v1/exchangeInfo":
            spec = dict(specification(), symbol=self.symbol, marginAsset="USDT", quoteAsset="USDT")
            return dict(symbols=[spec])
        assert params["symbol"] == self.symbol
        if path == "/fapi/v1/fundingRate":
            return [dict(symbol=self.symbol, fundingTime=1_800_000_000_000, fundingRate="0.0001", markPrice="100")]
        assert path == "/fapi/v1/ticker/bookTicker"
        self.clock[0] += 1
        return dict(symbol=self.symbol, time=self.clock[0], lastUpdateId=self.clock[0],
                    bidPrice=self.price, askPrice=self.price, bidQty="100", askQty="100")


@pytest.mark.parametrize("account,symbol,risk", [
    ("inj", "INJUSDT", "1.3500"), ("quiet-tail", "HYPEUSDT", "1.500")
])
def test_paper_restart_and_stop(tmp_path, monkeypatch, account, symbol, risk):
    clock = [1_800_000_000_000 - 10_000]
    monkeypatch.setattr("time.time", lambda: clock[0] / 1000)
    monkeypatch.setattr("time.time_ns", lambda: clock[0] * 1_000_000)
    public = Public(symbol, clock)
    with ExitStack() as resources:
        model = create_model(account, tmp_path, public, resources)
        assert model.store.meta("environment") == "server-paper"
        assert model.store.meta("owner") == "binance_futures_paper"
        model.executor.offer(dict(sample_id="example", direction="long", initial_stop=98,
                                  eligible_timestamp_ms=clock[0], expires_timestamp_ms=clock[0]+59_999,
                                  confirmation_mechanisms=["initiative_candidate"]), clock[0])
        model.executor.cycle(clock[0])
        model.executor.cycle(clock[0])
        assert model.store.active()["state"] == "OPEN"
        assert Decimal(json.loads(model.store.active()["plan"])["risk_budget"]) == Decimal(risk)
        assert model.executor.v.state["position"] != "0"
        assert model.store.db.execute("SELECT count(*) FROM orders WHERE role='STOP'").fetchone()[0] == 1
    with ExitStack() as resources:
        model = create_model(account, tmp_path, public, resources)
        clock[0] += 20_000
        market = PaperMarket("nats://test", model)
        public.price = "97.99"
        event = make_event(venue="binance", product="futures", instrument_id=symbol, source_epoch="one",
                           source="native_aggregate_trades", feature_version="test", event_type="trade",
                           event_timestamp_ms=clock[0], available_at_ms=clock[0], received_timestamp_ms=clock[0],
                           quality="complete", stream_sequence=1, source_sequence=1,
                           payload=dict(first_source_sequence=1, last_source_sequence=1,
                                        trades=[dict(symbol=symbol, timestamp_ms=clock[0], agg_trade_id=1,
                                                     price=97.99, quantity=1., buy=False)]))
        for tick in market.apply("broker", 1, event):
            model.ingest(tick, clock[0], allow_entry=True)
        assert list(market.apply("broker", 1, event)) == []
        for _ in range(3):
            model.executor.cycle(clock[0])
        assert model.store.active() is None
        assert model.store.db.execute("SELECT count(*) FROM fills").fetchone()[0] == 2
        closed = json.loads(model.store.db.execute("SELECT payload FROM audit WHERE kind='trade_closed'").fetchone()[0])
        assert closed["pnl_asset"] == "USDT"
        assert Decimal(closed["funding"]) < 0
        assert Decimal(closed["fees"]) > 0
        assert Decimal(closed["final_equity"]) == Decimal(model.executor.v.state["wallet"])
