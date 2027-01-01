import asyncio
from datetime import date
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from utils.engine.state.base import StateStore
from utils.engine.collectors.market_data.aggregation import MarketData, MINUTE
from utils.engine.adapters.lighter_public import LighterPublic
from utils.engine.collectors.market_data.collector import Collector
from utils.engine.collectors.market_data.store import DataStore, Backpressure
from utils.engine.collectors.market_data.broker import flush_outbox
from utils.engine.collectors.market_data.shadow import ReceiptStore, fetch_batch
from model_development.models.trend_following_preny_profile_15m.legacy.runtime.preparation import make_profile, profile_key, quarter_bars
from utils.market_session import clock_ms


def tick(i,stamp,price=100.,buy=True):
    return dict(symbol='ETHUSDC',agg_trade_id=i,timestamp_ms=stamp,price=price,quantity=.3,buy=buy)


@pytest.mark.parametrize('timeout_kind',['asyncio','nats'])
def test_shadow_empty_pull_resumes_after_timeout(timeout_kind):
    if timeout_kind=='nats':
        pytest.importorskip('nats')
        from nats.errors import TimeoutError as Error
    else:
        Error=asyncio.TimeoutError
    message=object()
    class Subscription:
        calls=0
        async def fetch(self,batch,timeout):
            assert (batch,timeout)==(100,1)
            self.calls+=1
            if self.calls==1: raise Error()
            return [message]
    async def exercise():
        sub=Subscription()
        assert await fetch_batch(sub)==[]
        assert await fetch_batch(sub)==[message]
        assert sub.calls==2
    asyncio.run(exercise())


@pytest.mark.parametrize('error',[OSError('disconnected'),ValueError('invalid subscription')])
def test_shadow_does_not_hide_non_timeout_errors(error):
    class Subscription:
        async def fetch(self,batch,timeout): raise error
    with pytest.raises(type(error),match=str(error)):
        asyncio.run(fetch_batch(Subscription()))


def test_shadow_cancellation_is_not_treated_as_idle():
    class Subscription:
        async def fetch(self,batch,timeout): raise asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(fetch_batch(Subscription()))


@pytest.mark.parametrize('venue,step',[('binance',1),('lighter',7)])
def test_identical_source_exact_candle_delta_profile_parity(tmp_path,venue,step):
    import pandas as pd
    day=date(2026,10,3)
    start=clock_ms(day,1)-MINUTE
    ticks=[tick(1+i*step,start+i*MINUTE,100.+i%11/10,i%3!=0) for i in range(482)]
    legacy=StateStore(tmp_path/'legacy.sqlite',venue)
    old=MarketData(legacy)
    old.consume('ETHUSDC',ticks,profile_key=profile_key,consecutive_ids=venue=='binance')
    store=DataStore(tmp_path/'collector.sqlite',venue)
    collector=Collector(store,{'ETHUSDC':'ETHUSDC' if venue=='binance' else '0'})
    for chunk in (ticks[:250],ticks[250:]):
        collector.consume('ETHUSDC',chunk,ticks[-1]['timestamp_ms']+1)
    assert [tuple(r) for r in store.db.execute('SELECT * FROM minutes ORDER BY timestamp_ms')] == [tuple(r) for r in legacy.db.execute('SELECT * FROM minutes ORDER BY timestamp_ms')]
    prices=dict(legacy.db.execute('SELECT price,quantity FROM profile_prices ORDER BY price'))
    profile=json.loads(store.db.execute('SELECT payload FROM profiles').fetchone()[0])
    assert profile==make_profile(day,prices)
    old_minutes=[json.loads(r[0]) for r in legacy.db.execute('SELECT payload FROM minutes ORDER BY timestamp_ms')]
    new_minutes=[json.loads(r[0]) for r in store.db.execute('SELECT payload FROM minutes ORDER BY timestamp_ms')]
    assert quarter_bars(pd.DataFrame(new_minutes))==quarter_bars(pd.DataFrame(old_minutes))
    assert not store.db.execute("SELECT name FROM sqlite_master WHERE name IN ('accounts','intents','journal')").fetchall()
    store.close(); legacy.close()


def test_atomic_outbox_failure_does_not_advance_state(tmp_path):
    store=DataStore(tmp_path/'c.sqlite','binance',max_outbox_bytes=10)
    c=Collector(store,{'ETHUSDC':'ETHUSDC'})
    with pytest.raises(Backpressure): c.consume('ETHUSDC',[tick(1,1)],10)
    assert c.market.state('ETHUSDC') is None
    assert store.get_meta('stream_sequence')=='0'
    assert not store.pending()
    store.close()


def test_collector_cannot_mutate_or_reuse_legacy_ledger(tmp_path):
    path=tmp_path/'old.sqlite'
    old=StateStore(path,'binance'); old.close()
    with pytest.raises(ValueError,match='Not this collector'): DataStore(path,'binance')
    with sqlite3.connect(path) as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='outbox'").fetchone()


def test_stream_specs_use_installed_client_api(monkeypatch):
    pytest.importorskip('nats')
    from utils.engine.collectors.market_data.broker import initialize
    from nats.js.errors import NotFoundError
    configurations=[]
    class JS:
        async def stream_info(self,name): raise NotFoundError()
        async def add_stream(self,config): configurations.append(config)
    asyncio.run(initialize(JS()))
    assert [c.name for c in configurations]==['GG_MARKET_V1','GG_EXEC_V1']
    assert configurations[0].max_age==72*3600
    assert configurations[1].max_age==2*3600


def test_restart_duplicate_conflict_and_sequence(tmp_path):
    path=tmp_path/'c.sqlite'
    s=DataStore(path,'binance'); c=Collector(s,{'ETHUSDC':'ETHUSDC'})
    rows=[tick(1,1),tick(2,MINUTE)]
    c.consume('ETHUSDC',rows,2*MINUTE)
    count=len(s.pending()); sequence=s.get_meta('stream_sequence')
    s.close()
    s=DataStore(path,'binance'); c=Collector(s,{'ETHUSDC':'ETHUSDC'})
    c.consume('ETHUSDC',[rows[-1],rows[-1]],2*MINUTE)
    assert len(s.pending())==count and s.get_meta('stream_sequence')==sequence
    with pytest.raises(ValueError,match='Conflicting'): c.consume('ETHUSDC',[{**rows[-1],'price':99}],2*MINUTE)
    with pytest.raises(ValueError,match='ID gap'): c.consume('ETHUSDC',[tick(4,2*MINUTE)],3*MINUTE)
    c.consume('ETHUSDC',[tick(3,2*MINUTE)],3*MINUTE)
    assert int(s.get_meta('stream_sequence'))>int(sequence)
    s.close()


def test_expand_existing_binance_collector_preserves_epoch_and_checkpoints(tmp_path):
    from utils.engine.collectors.market_data.run import read_config

    config = read_config(Path(__file__).resolve().parents[1] /
                         'utils/engine/deploy/market_feed/burst-binance.json')
    existing = {'ETHUSDC', 'HYPEUSDT', 'INJUSDT', 'UNIUSDC', 'BNBUSDC', 'LTCUSDC', 'ZECUSDC'}
    added = {'SOLUSDC', 'BTCUSDC'}
    assert set(config['symbols']) == existing | added
    path = tmp_path/'binance.sqlite'
    s = DataStore(path, 'binance', environment=config['environment'])
    try:
        c = Collector(s, {symbol: symbol for symbol in existing})
        for symbol in existing:
            c.consume(symbol, [dict(tick(1, MINUTE), symbol=symbol)], MINUTE+1)
        epoch = s.get_meta('source_epoch')
        sequence = int(s.get_meta('stream_sequence'))
        pending = [tuple(row) for row in s.pending()]
        cursors = {symbol: c.market.state(symbol) for symbol in existing}
    finally:
        s.close()
    s = DataStore(path, 'binance', environment=config['environment'])
    try:
        c = Collector(s, {symbol: symbol for symbol in config['symbols']})
        assert s.get_meta('source_epoch') == epoch and int(s.get_meta('stream_sequence')) == sequence
        assert [tuple(row) for row in s.pending()] == pending
        assert {symbol: c.market.state(symbol) for symbol in existing} == cursors
        for symbol in config['symbols']:
            identity = 2 if symbol in existing else 1
            c.consume(symbol, [dict(tick(identity, 2*MINUTE), symbol=symbol)], 2*MINUTE+1)
            state = c.market.state(symbol)
            assert state['cursor']['agg_trade_id'] == identity
            assert state['coverage_start_ms'] == (MINUTE if symbol in existing else 2*MINUTE)
        trades = [json.loads(row['payload']) for row in s.pending() if row['subject'].startswith('exec.')]
        assert {event['instrument_id'] for event in trades} == existing | added
        assert all(event['source_epoch'] == epoch for event in trades)
    finally:
        s.close()


def test_no_synthetic_minute_and_gap_resets_profile_coverage(tmp_path):
    s=DataStore(tmp_path/'c.sqlite','lighter'); c=Collector(s,{'ETHUSDC':'0'})
    start=clock_ms(date(2026,10,3),1)
    c.consume('ETHUSDC',[tick(1,start),tick(9,start+MINUTE),tick(20,start+4*MINUTE)],start+5*MINUTE)
    assert s.db.execute('SELECT COUNT(*) FROM minutes').fetchone()[0]==1
    c.gap('ETHUSDC',start+6*MINUTE,'history_unavailable')
    assert c.market.state('ETHUSDC') is None
    assert s.db.execute('SELECT COUNT(*) FROM profile_prices').fetchone()[0]==0
    c.consume('ETHUSDC',[tick(100,start+7*MINUTE),tick(110,clock_ms(date(2026,10,3),9))],clock_ms(date(2026,10,3),9)+1)
    assert not s.db.execute('SELECT * FROM profiles').fetchall()
    events=[json.loads(r['payload']) for r in s.pending()]
    assert any(e['quality']=='gap' for e in events)
    assert any(e['quality']=='partial' and e['event_type']=='coverage' for e in events)
    s.close()


def test_publication_ack_loss_redelivers_identical_payload(tmp_path):
    s=DataStore(tmp_path/'c.sqlite','binance'); c=Collector(s,{'ETHUSDC':'ETHUSDC'})
    c.consume('ETHUSDC',[tick(1,1)],2)
    calls=[]
    class Broker:
        async def publish(self,subject,payload,**kw):
            calls.append((subject,payload,kw))
            if len(calls)==1: raise OSError('ack lost')
    with pytest.raises(OSError): asyncio.run(flush_outbox(s,Broker()))
    assert len(s.pending())==1
    asyncio.run(flush_outbox(s,Broker()))
    assert calls[0]==calls[1] and not s.pending()
    s.close()


def test_receipts_idempotent_commit_conflict_and_retention(tmp_path):
    s=DataStore(tmp_path/'c.sqlite','binance'); c=Collector(s,{'ETHUSDC':'ETHUSDC'})
    c.consume('ETHUSDC',[tick(1,1)],2)
    e=json.loads(s.pending()[0]['payload'])
    receipts=ReceiptStore(tmp_path/'r.sqlite')
    receipts.apply('GG_EXEC_V1',1,e,3)
    receipts.apply('GG_EXEC_V1',1,e,4)
    assert receipts.status()['receipts']==1
    with pytest.raises(ValueError,match='conflicting'): receipts.apply('GG_EXEC_V1',2,{**e,'payload':{'different':True}},5)
    receipts.check_retention('GG_EXEC_V1',10,6)
    assert receipts.status()['warnings']==1
    receipts.db.close(); s.close()

def test_receipt_health_requires_both_pumps_and_maintenance_without_new_events(tmp_path):
    from utils.engine.monitoring.service_health import check
    path=tmp_path/'r.sqlite';store=ReceiptStore(path)
    keys=['last_poll:GG_EXEC_V1','last_poll:GG_MARKET_V1','last_maintenance_ms']
    assert not check(path,keys,now_ms=1000)
    for key in keys:store.heartbeat(key,1000)
    assert check(path,keys,now_ms=1001)
    assert store.status()['receipts']==0  # An idle upstream is not a dead consumer.
    store.heartbeat(keys[0],200000);store.heartbeat(keys[2],200000)
    assert not check(path,keys,now_ms=200001)
    assert not check(path,keys,now_ms=999)
    store.db.close()


def test_collector_import_closure_has_no_evaluator_or_execution():
    root=Path(__file__).resolve().parents[1]
    code='import utils.engine.collectors.market_data.run,sys,json; print(json.dumps(sorted(sys.modules)))'
    modules=json.loads(subprocess.check_output([sys.executable,'-B','-c',code],cwd=root,text=True))
    assert not any(m.startswith(('model_development.models.','backtest_engine','pandas','numpy')) or m=='utils.engine.execution.paper_manager' for m in modules)


def test_lighter_conflicting_snapshot_duplicate_rejected():
    r=dict(market_id=0,trade_id=1,timestamp=1,price='100',size='1',type='trade',is_maker_ask=True)
    with pytest.raises(ValueError,match='Conflicting'): LighterPublic._normalize_rows('ETHUSDC',[r,{**r,'price':'101'}])


def test_repair_is_batched_not_full_history_materialization():
    from utils.engine.collectors.market_data.run import repair_batch
    rows=iter(range(1200))
    assert len(repair_batch(rows))==500
    assert len(repair_batch(rows))==500
    assert len(repair_batch(rows))==200
    assert repair_batch(rows)==[]


def test_binance_worker_run_startup_regression(tmp_path,monkeypatch):
    # This exercises the CLI run branch that an import-only smoke test missed.
    from model_development.models.trend_following_preny_profile_15m.legacy import paper_worker as worker
    import time
    class API:
        def validate_markets(self,symbols): return {}
        def server_time(self): return int(time.time()*1000)
        def stream(self,symbols):
            raise KeyboardInterrupt()
            yield None
    monkeypatch.setattr(worker,'BinancePublic',API)
    monkeypatch.setattr(sys,'argv',['paper_worker','--database',str(tmp_path/'legacy.sqlite'),'--action','run'])
    worker.main()


def test_live_collector_records_large_gap_instead_of_blocking_combined_stream():
    from utils.engine.adapters.binance_public import UnrecoverableGap
    from utils.engine.collectors.market_data.run import repair_binance_gap

    class Rest:
        calls = []
        def repair(self, symbol, previous, incoming):
            self.calls.append(symbol)
            return ()

    api = Rest()
    previous, incoming = {"agg_trade_id": 10}, {"agg_trade_id": 5012}
    with pytest.raises(UnrecoverableGap, match="exceeds 5000"):
        repair_binance_gap(api, "HYPEUSDT", previous, incoming, live=True)
    assert api.calls == []
    assert list(repair_binance_gap(api, "UNIUSDC", previous, {"agg_trade_id": 12}, live=True)) == []
    assert list(repair_binance_gap(api, "HYPEUSDT", previous, incoming, live=False)) == []
    assert api.calls == ["UNIUSDC", "HYPEUSDT"]


def test_shared_feed_defers_only_gapped_symbol_and_resumes_on_idle(tmp_path):
    from collections import defaultdict
    from utils.engine.adapters.binance_public import BinancePublic
    from utils.engine.adapters.binance_rest_budget import RestDeferred
    from utils.engine.collectors.market_data.run import LiveRepairs

    def trade(i, symbol='BTCUSDC'):
        return dict(tick(i, 1700000000000 + i), symbol=symbol)

    async def scenario():
        store = DataStore(tmp_path/'collector.sqlite', 'binance', environment='shared-market')
        collector = Collector(store, {s:s for s in ('BTCUSDC', 'ETHUSDC')})
        buffers = defaultdict(list)
        published = defaultdict(list)

        async def flush():
            for symbol, rows in buffers.items():
                collector.consume(symbol, rows, 1700000010000)
                rows.clear()
            for row in store.pending():
                event = json.loads(row['payload'])
                if event['event_type'] == 'trade':
                    published[event['instrument_id']].extend(
                        trade['agg_trade_id'] for trade in event['payload']['trades'])
                store.published(row['sequence'])

        starts = []

        class Rest:
            repair = BinancePublic.repair

            def get(self, path, *, symbol, fromId, limit):
                assert path == '/fapi/v1/aggTrades' and symbol == 'BTCUSDC' and limit == 1000
                starts.append(fromId)
                if len(starts) == 2:
                    raise RestDeferred('weight_budget', 60)
                if len(starts) == 3:
                    raise RestDeferred('coordinator_unavailable', 60)
                return [dict(a=fromId, T=1700000000000 + fromId, p='100', q='0.3', m=False)]

        repairs = LiveRepairs(Rest(), collector, buffers, flush)
        try:
            await repairs.accept(trade(1))
            await repairs.accept(trade(4))
            await repairs.accept(trade(5))
            for i in (1, 2):
                await repairs.job[2]
                await repairs.accept(trade(i, 'ETHUSDC'))
                await flush()
                assert published['ETHUSDC'] == list(range(1, i+1))
                assert published['BTCUSDC'] == [1, 2]
                await repairs.accept(None)
                assert repairs.job is None
                repairs.retry_at['BTCUSDC'] = 0
                await repairs.accept(None)
            await repairs.job[2]
            await repairs.accept(None)
            await flush()
            assert starts == [2, 3, 3, 3]
            assert published['BTCUSDC'] == [1, 2, 3, 4, 5]
            assert collector.market.state('BTCUSDC')['cursor']['agg_trade_id'] == 5

            await repairs.accept(trade(5007))
            await repairs.job[2]
            await repairs.accept(None)
            await flush()
            assert published['BTCUSDC'][-1] == 5007
            assert collector.market.state('ETHUSDC')['cursor']['agg_trade_id'] == 2
            assert starts == [2, 3, 3, 3]
        finally:
            await repairs.close()
            store.close()

    asyncio.run(scenario())
