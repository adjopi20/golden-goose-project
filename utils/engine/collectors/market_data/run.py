"""Independent Binance/Lighter public collectors; never evaluates or places orders."""
import argparse
import asyncio
from collections import defaultdict, deque
import json
from pathlib import Path
import signal
import time

import requests
from websockets.exceptions import ConnectionClosed

from utils.engine.adapters.binance_public import BinancePublic, UnrecoverableGap
from utils.engine.adapters.binance_rest_budget import RestDeferred
from utils.engine.adapters.lighter_public import LighterPublic, INTERNAL_SYMBOLS
from utils.engine.collectors.market_data.broker import connect, initialize, flush_outbox
from utils.engine.collectors.market_data.collector import Collector
from utils.engine.collectors.market_data.store import DataStore, Backpressure


def read_config(path):
    cfg = json.loads(path.read_text(encoding='utf-8-sig'))
    if cfg.get('schema_version') != 1 or cfg.get('environment') not in ('server-paper','shared-market') or cfg.get('product') != 'futures':
        raise ValueError('Expected production public futures feed config (shared-market or legacy server-paper)')
    if cfg.get('venue') not in ('binance','lighter') or not cfg.get('symbols') or len(set(cfg['symbols'])) != len(cfg['symbols']):
        raise ValueError('Invalid collector subscription registry')
    if cfg['venue']=='lighter' and set(cfg['symbols']) != set(INTERNAL_SYMBOLS):
        raise ValueError('Current Lighter public adapter supports ETH/BNB/HYPE only')
    return cfg


def next_item(iterator):
    try:
        return False,next(iterator)
    except StopIteration:
        return True,None


LIVE_GAP_LIMIT = 5000


def repair_binance_gap(api, symbol, previous, incoming, *, live):
    if live and incoming["agg_trade_id"] - previous["agg_trade_id"] - 1 > LIVE_GAP_LIMIT:
        raise UnrecoverableGap(f"{symbol}: live repair exceeds 5000 aggregate trades")
    return iter(api.repair(symbol, previous, incoming))


def repair_batch(iterator):
    rows=[]
    for _ in range(500):
        try:
            rows.append(next(iterator))
        except StopIteration:
            break
    return rows


def fetch_live_gap(api, symbol, previous, incoming):
    rows = []
    try:
        rows.extend(repair_binance_gap(api, symbol, previous, incoming, live=True))
    except (RestDeferred, requests.RequestException, OSError, ValueError, UnrecoverableGap) as exc:
        # Preserve completed pages if the next request runs out of budget.
        return rows, exc
    return rows, None


class LiveRepairs:
    """Keep the shared REST session single-threaded and all collector writes on the feed loop."""

    def __init__(self, api, collector, buffers, flush):
        self.api, self.collector = api, collector
        self.buffers, self.flush = buffers, flush
        self.pending = {}
        self.retry_at = {}
        self.job = None

    def previous(self, symbol):
        if self.buffers[symbol]:
            return self.buffers[symbol][-1]
        return (self.collector.market.state(symbol) or {}).get('cursor')

    async def reset(self, symbol, reason):
        await self.flush()
        self.collector.gap(symbol, int(time.time()*1000), reason)
        self.retry_at.pop(symbol, None)

    async def accept(self, item):
        if item is not None:
            symbol = item['symbol']
            queue = self.pending.get(symbol)
            if queue is not None:
                if len(queue) >= LIVE_GAP_LIMIT:
                    await self.reset(symbol, 'live_repair_queue_overflow')
                    del self.pending[symbol]
                    self.buffers[symbol].append(item)
                else:
                    queue.append(item)
            else:
                prev = self.previous(symbol)
                if prev and item['agg_trade_id'] > prev['agg_trade_id'] + 1:
                    self.pending[symbol] = deque([item])
                else:
                    self.buffers[symbol].append(item)

        # Idle WebSocket ticks also drive completion and delayed retries.
        if self.job:
            symbol, queue, task = self.job
            if not task.done():
                return
            self.job = None
            rows, exc = task.result()
            if self.pending.get(symbol) is queue:
                self.buffers[symbol].extend(rows)
                if isinstance(exc, UnrecoverableGap):
                    await self.reset(symbol, str(exc))
                elif exc is not None:
                    delay = exc.delay if isinstance(exc, RestDeferred) else 5
                    self.retry_at[symbol] = time.monotonic() + max(0.1, delay)
                    print(json.dumps(dict(state='REPAIR_DEFERRED', symbol=symbol,
                        reason=getattr(exc, 'reason', type(exc).__name__), retry_seconds=delay)), flush=True)

        for symbol, queue in list(self.pending.items()):
            if time.monotonic() < self.retry_at.get(symbol, 0):
                continue
            self.retry_at.pop(symbol, None)
            prev = self.previous(symbol)
            while queue and (not prev or queue[0]['agg_trade_id'] <= prev['agg_trade_id'] + 1):
                prev = queue.popleft()
                self.buffers[symbol].append(prev)
            if not queue:
                del self.pending[symbol]
                continue
            task = asyncio.create_task(asyncio.to_thread(fetch_live_gap, self.api, symbol, prev, queue[0]))
            self.job = symbol, queue, task
            break

    async def close(self):
        if self.job:
            await asyncio.gather(self.job[2], return_exceptions=True)


async def run(cfg, database, action):
    store = DataStore(database,cfg['venue'],environment=cfg['environment'],max_outbox_bytes=cfg['max_outbox_bytes'])
    try:
        if action=='status':
            print(json.dumps(store.status(),indent=2))
            return
        store.acquire_writer()
        api = BinancePublic() if cfg['venue']=='binance' else LighterPublic()
        registry = await asyncio.to_thread(api.validate_markets,cfg['symbols']) if cfg['venue']=='binance' else await asyncio.to_thread(api.validate_markets)
        native = {s:s if cfg['venue']=='binance' else str(registry[s]['market_id']) for s in cfg['symbols']}
        collector = Collector(store,native)
        print(json.dumps(dict(venue=cfg['venue'],markets=registry,mode='collector_shadow',real_orders=False)),flush=True)
        if action=='warmup':
            if cfg['venue']!='binance':
                raise ValueError('Lighter delta warmup cannot use Binance or price-only historical candles')
            end = (await asyncio.to_thread(api.server_time))//60_000*60_000
            for symbol in cfg['symbols']:
                rows = await asyncio.to_thread(lambda:list(api.minute_history(symbol,end-25*86_400_000,end)))
                collector.market.seed_minutes(symbol,rows)
            print('Warmup complete; collection must cover the full native requested profile.',flush=True)
            return
        nc = await connect(cfg['nats_url'])
        try:
            js = nc.jetstream()
            await initialize(js)
            # A restart with a full queue must recover publications BEFORE adding
            # registry events or reopening a feed; otherwise capacity would deadlock.
            while store.pending(1):
                await flush_outbox(store,js)
            collector.received_ms = int(time.time()*1000)
            with store.transaction():
                for symbol, metadata in registry.items():
                    collector.emit(symbol,'instrument',collector.received_ms,metadata,quality='partial')
            stopping = False
            def stop(*args):
                nonlocal stopping
                stopping = True
            for sig in (signal.SIGINT,signal.SIGTERM):
                signal.signal(sig,stop)
            buffers = defaultdict(list)
            last_flush = last_prune = time.monotonic()

            async def publish():
                try:
                    await flush_outbox(store,js)
                except Exception as exc:
                    print(json.dumps(dict(state='BROKER_UNAVAILABLE',error=type(exc).__name__,pending=store.status()['pending_events'])),flush=True)
                    return False
                return True

            async def flush():
                nonlocal last_flush
                for symbol in cfg['symbols']:
                    while buffers[symbol]:
                        batch = buffers[symbol][:500]
                        try:
                            collector.consume(symbol,batch,int(time.time()*1000))
                        except Backpressure:
                            if not await publish():
                                await asyncio.sleep(1)
                            # Preserve buffer; do not advance upstream checkpoint while blocked.
                            if stopping:
                                raise Backpressure('Shutdown with uncommitted buffer; restart will repair')
                            continue
                        except ValueError as exc:
                            # Contain malformed market input; other instruments still flush.
                            collector.gap(symbol,int(time.time()*1000),'invalid_input:'+str(exc))
                            buffers[symbol].clear()
                            print(json.dumps(dict(state='MARKET_INVALID',symbol=symbol,action='reset_coverage')),flush=True)
                            break
                        del buffers[symbol][:len(batch)]
                await publish()
                with store.transaction():
                    store.set_meta('last_loop_ms',int(time.time()*1000))
                last_flush = time.monotonic()

            repairs = None
            if cfg['venue']=='binance' and cfg['environment']=='shared-market':
                repairs = LiveRepairs(api, collector, buffers, flush)
            delay = 1
            while not stopping:
                try:
                    if cfg['venue']=='binance':
                        iterator = api.stream(cfg['symbols'])
                    else:
                        cursors = {s:(collector.market.state(s) or {}).get('cursor',{}).get('agg_trade_id') for s in cfg['symbols']}
                        iterator = api.stream(cursors,heartbeats=True)
                    while not stopping:
                        ended, item = await asyncio.to_thread(next_item,iterator)
                        if ended:
                            raise OSError('Public feed ended')
                        if repairs is not None:
                            await repairs.accept(item)
                        elif cfg['venue']=='binance' and item is not None:
                            symbol = item['symbol']
                            prev = buffers[symbol][-1] if buffers[symbol] else (collector.market.state(symbol) or {}).get('cursor')
                            try:
                                if prev:
                                    repaired_iterator = repair_binance_gap(
                                        api, symbol, prev, item, live=False,
                                    )
                                    while True:
                                        repaired=await asyncio.to_thread(repair_batch,repaired_iterator)
                                        if not repaired:
                                            break
                                        buffers[symbol].extend(repaired)
                                        await flush()
                            except UnrecoverableGap as exc:
                                await flush()
                                collector.gap(symbol,int(time.time()*1000),str(exc))
                            buffers[symbol].append(item)
                        elif cfg['venue']=='lighter' and item is not None:
                            symbol, rows, reset = item
                            if symbol is not None:
                                if reset:
                                    await flush()
                                    collector.gap(symbol,int(time.time()*1000),'venue_history_cannot_bridge_reconnect')
                                for tick in rows:
                                    buffers[symbol].append(tick)
                                    if len(buffers[symbol]) >= 500:
                                        await flush()
                        if time.monotonic()-last_flush >= 1 or sum(map(len,buffers.values())) >= 500:
                            await flush()
                            delay = 1
                        if time.monotonic()-last_prune >= 3600:
                            collector.prune(int(time.time()*1000))
                            last_prune = time.monotonic()
                    iterator.close()
                except (ConnectionClosed,TimeoutError,OSError,requests.RequestException,ValueError,RestDeferred) as exc:
                    await flush()
                    print(json.dumps(dict(state='FEED_DISCONNECTED',venue=cfg['venue'],error=type(exc).__name__,retry_seconds=delay)),flush=True)
                    await asyncio.sleep(delay)
                    delay = min(delay*2,30)
            if repairs is not None:
                await repairs.close()
            await flush()
        finally:
            await nc.close()
    finally:
        store.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',type=Path,required=True)
    p.add_argument('--database',type=Path,required=True)
    p.add_argument('--action',choices=('run','warmup','status'),default='run')
    args = p.parse_args()
    asyncio.run(run(read_config(args.config),args.database,args.action))


if __name__=='__main__':
    main()
