from copy import deepcopy
import base64
import hmac
from datetime import date, timedelta
from decimal import Decimal as D
import json
import subprocess
import sys
from pathlib import Path
import sqlite3
from urllib.parse import urlencode

import pytest

from utils.engine.adapters.binance_execution import FuturesOrders, PrivateOrderReader, VenueError, safe_venue_reason
from utils.engine.execution.preny_futures import FuturesExecutor, millis, order_id, plan_order
from utils.engine.state.futures import FuturesStore
from model_development.models.trend_following_preny_profile_15m.legacy.pilot_worker import import_proposals, live_proposal, load_policy
from utils.engine.contracts import canonical_json, content_hash, make_intention
from test_futures_preflight import FakeHTTP, credentials, specification

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT/'model_development/models/trend_following_preny_profile_15m/legacy/deploy/pilot.ethusdc.execution.json'
DAY = date(2026, 10, 19)
NOW = millis(DAY, 9, 30)


def policy(enabled=True):
    p = load_policy(POLICY)
    p.update(execution_enabled=enabled, accept_new_entries=enabled)
    return p


def intent(**changes):
    p = dict(venue='binance', product='futures', instrument_id='ETHUSDC', environment='server-live',
             account_id='tf-preny-eth-pilot-v1', allocation_id='tf-preny-eth-pilot-v1',
             model_id='trend_following_preny_profile_15m', model_version='trend_following_preny_profile_15m_v1',
             contract_version='TF-PRENY-ETH-001', config_hash=policy()['source_config_hash'],
             feature_version='phase1-frozen-v1', calibration_id='cal', decision_snapshot_ref='snapshot',
             session_id=str(DAY), direction='long', feature_as_of_ms=NOW, signal_timestamp_ms=NOW,
             eligible_timestamp_ms=NOW, expires_timestamp_ms=NOW+300000,
             force_exit_timestamp_ms=millis(DAY+timedelta(days=1), 8, 59), risk_fraction=.005,
             initial_stop=990., entry_reference=1000., exit_policy='initial_stop_or_time')
    p.update(changes)
    return make_intention(**p)


class Crash(BaseException):
    pass


class FakeVenue:
    def __init__(self, armed=True):
        self.armed, self._key, self.offset = armed, 'test-api-key', 0
        self.wallet = D('200')
        self.position = D(0)
        self.entry_price = D(0)
        self.orders, self.fills, self.funding = {}, [], []
        self.posts, self.cancels = [], []
        self.fail = {}
        self.next_id = 100
        self.clock = NOW
        self.spec = specification()
        self.initial_fill = None
        self.close_fraction = D(1)
        self.on_cancel = None
        self.hide_fills = False
        self.available = None
        self.stop_at_close = []
        self.query_failures = set()

    def load_credentials(self):
        pass

    def get(self, path, **kw):
        if path == '/fapi/v1/exchangeInfo': return {'symbols': [self.spec]}
        if path == '/fapi/v1/ticker/bookTicker': return dict(symbol='ETHUSDC', bidPrice='1000', askPrice='1000', time=self.clock)
        raise AssertionError(path)

    def read(self, path, **kw):
        if path == '/fapi/v1/accountConfig': return dict(canTrade=True, dualSidePosition=False, multiAssetsMargin=False)
        if path == '/fapi/v3/positionRisk':
            return [] if not self.position else [dict(symbol='ETHUSDC', positionSide='BOTH', positionAmt=str(self.position))]
        if path == '/fapi/v3/account': return dict(assets=[dict(asset='USDC', walletBalance=str(self.wallet), availableBalance=str(self.available if self.available is not None else self.wallet))])
        if path == '/fapi/v1/openOrders': return [deepcopy(r) for r in self.orders.values() if 'status' in r and r['status'] in ('NEW', 'PARTIALLY_FILLED')]
        if path == '/fapi/v1/openAlgoOrders': return [deepcopy(r) for r in self.orders.values() if r.get('algoStatus') in ('NEW', 'TRIGGERING', 'TRIGGERED')]
        if path == '/fapi/v1/symbolConfig': return [dict(symbol='ETHUSDC', leverage=5, marginType='CROSSED', maxNotionalValue='100000')]
        if path == '/fapi/v1/userTrades': return [] if self.hide_fills else deepcopy([r for r in self.fills if str(r['orderId']) == str(kw['orderId'])])
        if path == '/fapi/v1/income': return deepcopy([r for r in self.funding if kw['startTime'] <= r['time'] <= kw['endTime']])
        if path == '/fapi/v1/order': return deepcopy(next(r for r in self.orders.values() if str(r.get('orderId')) == str(kw['orderId'])))
        raise AssertionError(path)

    def _new_id(self):
        self.next_id += 1
        return self.next_id

    def fill(self, cid, quantity=None, price=None, maker=False, terminal=True):
        r = self.orders[cid]
        qty = D(quantity) if quantity is not None else D(r['origQty'])-D(r['executedQty'])
        price = D(price or (r['price'] if r['type'] == 'LIMIT' else '1000'))
        pnl = D(0)
        delta = qty if r['side'] == 'BUY' else -qty
        if self.position and self.position * delta < 0:
            qty = min(qty, abs(self.position)); delta = qty if delta > 0 else -qty
            pnl = (1 if self.position > 0 else -1) * (price-self.entry_price)*qty
        else:
            self.entry_price = price
        self.position += delta
        before = D(r['executedQty'])
        r['avgPrice'] = str((D(r['avgPrice'])*before+price*qty)/(before+qty))
        r['executedQty'] = str(before+qty)
        r['status'] = ('FILLED' if before+qty == D(r['origQty']) else 'EXPIRED') if terminal else 'PARTIALLY_FILLED'
        fee = D(0) if maker else price*qty*D('.0004')
        self.wallet += pnl-fee
        self.fills.append(dict(symbol='ETHUSDC', id=len(self.fills)+1, orderId=r['orderId'], side=r['side'], positionSide='BOTH',
                               qty=str(qty), price=str(price), realizedPnl=str(pnl), commission=str(fee),
                               commissionAsset='USDC', maker=maker, time=self.clock))

    def submit(self, role, p):
        assert self.armed
        self.posts.append((role, deepcopy(p)))
        failure = self.fail.pop(role, None)
        if failure == 'before_crash': raise Crash()
        if failure == 'rejected': raise VenueError(400, -2021, uncertain=False)
        cid = p.get('clientAlgoId', p.get('newClientOrderId'))
        assert cid not in self.orders, 'duplicate submission'
        r = dict(symbol=p['symbol'], side=p['side'], positionSide='BOTH')
        if role == 'STOP':
            if p.get('closePosition') == 'true' and any(
                order.get('closePosition') and order['side'] == p['side']
                and order.get('algoStatus') in ('NEW', 'TRIGGERING', 'TRIGGERED')
                for order in self.orders.values()
            ):
                raise VenueError(400, -4130, uncertain=False)
            r.update(clientAlgoId=cid, algoId=self._new_id(), orderType='STOP_MARKET', algoStatus='NEW',
                     workingType='CONTRACT_PRICE', closePosition=p.get('closePosition') == 'true',
                     reduceOnly=p.get('reduceOnly') == 'true', quantity=p.get('quantity', '0'),
                     priceProtect=False, triggerPrice=p['triggerPrice'], actualOrderId='')
        else:
            r.update(clientOrderId=cid, orderId=self._new_id(), type=p['type'], origQty=p['quantity'], executedQty='0',
                     avgPrice='0', status='NEW', reduceOnly=p.get('reduceOnly') == 'true', price=p.get('price', '0'), timeInForce=p.get('timeInForce', 'GTC'))
        self.orders[cid] = r
        if role == 'ENTRY':
            self.fill(cid, self.initial_fill or p['quantity'], terminal=self.initial_fill is None)
        if role == 'CLOSE':
            self.stop_at_close.append(any(r.get('algoStatus') == 'NEW' for r in self.orders.values()))
            self.fill(cid, str(D(p['quantity'])*self.close_fraction))
        if failure == 'after_crash': raise Crash()
        if failure == 'timeout': raise VenueError(503, uncertain=True)
        if failure == 'malformed': return {'unexpected':'response'}
        return deepcopy(self.orders[cid])

    def query(self, cid, **kw):
        if cid in self.query_failures: raise VenueError(503)
        return deepcopy(self.orders.get(cid))

    def cancel(self, cid, **kw):
        self.cancels.append(cid)
        if self.on_cancel:
            callback, self.on_cancel = self.on_cancel, None
            callback(cid)
        if cid not in self.orders: raise VenueError(400, -2011)
        r = self.orders[cid]
        key = 'algoStatus' if 'algoStatus' in r else 'status'
        if r[key] not in ('FILLED', 'FINISHED', 'EXPIRED'): r[key] = 'CANCELED'
        return deepcopy(r)

    def stop_out(self, price='990'):
        stop = next(r for r in self.orders.values() if r.get('algoStatus') == 'NEW')
        cid = 'native-stop-child'
        child = dict(symbol='ETHUSDC', side=stop['side'], positionSide='BOTH', clientOrderId=cid,
                     orderId=self._new_id(), type='MARKET',
                     origQty=str(abs(self.position) if stop['closePosition'] else min(abs(self.position), D(stop['quantity']))),
                     executedQty='0',
                     avgPrice='0', status='NEW', reduceOnly=True)
        self.orders[cid] = child
        self.fill(cid, price=price)
        stop.update(algoStatus='FINISHED', actualOrderId=child['orderId'])


@pytest.fixture
def env(tmp_path, monkeypatch):
    clock = [NOW]
    monkeypatch.setattr('utils.engine.execution.preny_futures.time.time', lambda: clock[0]/1000)
    cfg = policy()
    s = FuturesStore(tmp_path/'live.sqlite', cfg); s.acquire_writer()
    v = FakeVenue()
    e = FuturesExecutor(s, v, cfg)
    yield s, v, e, clock
    s.close()


def enter(env):
    s,v,e,clock = env
    assert e.offer(intent(), NOW) == 'PENDING'
    e.cycle(NOW)
    return s,v,e,clock


def test_real_lifecycle_partial_tp_stop_and_equity(env):
    s,v,e,clock = enter(env)
    assert [r for r,_ in v.posts] == ['ENTRY', 'STOP', 'TP1']
    assert v.position == D('.10')
    assert [x['state'] for x in s.db.execute('SELECT state FROM sessions')] == ['OPEN']
    tp = next(cid for cid,r in v.orders.items() if r.get('type') == 'LIMIT')
    v.fill(tp, maker=True)
    e.cycle(NOW+1000)
    assert v.position == D('.09')
    v.stop_out()
    e.cycle(NOW+2000)
    assert s.active() is None and v.position == 0
    assert s.equity('200') == v.wallet
    assert s.db.execute('SELECT COUNT(*) FROM fills').fetchone()[0] == 3
    e.cycle(NOW+3000)
    assert len(v.posts) == 3 and e.offer(intent(), NOW+4000) == 'duplicate'


def test_restart_never_reposts_entry(env):
    s,v,e,clock = env
    e.offer(intent(), NOW)
    v.fail['ENTRY'] = 'after_crash'
    with pytest.raises(Crash): e.cycle(NOW)
    assert s.db.execute("SELECT state FROM orders WHERE role='ENTRY'").fetchone()[0] == 'SENDING'
    cfg,path = e.c,s.path
    s.close()
    s2 = FuturesStore(path,cfg); s2.acquire_writer()
    try:
        e2 = FuturesExecutor(s2,v,cfg); e2.cycle(NOW+1000)
        assert [r for r,_ in v.posts].count('ENTRY') == 1
        assert s2.active()['state'] == 'OPEN'
        assert len([r for r in v.orders.values() if r.get('algoStatus') == 'NEW']) == 1
    finally:s2.close()
    # fixture owns the original handle; close is deliberately idempotent here.
    s.db = __import__('sqlite3').connect(':memory:')


@pytest.mark.parametrize('role,fallback', [
    ('ENTRY', case) for case in (None, 'wrong_account', 'wrong_uid', 'gap', 'stale', 'backlog', 'overlap',
                                'missing_fill', 'old_revision', 'old_epoch', 'cancel_pending')
] + [('ADD', None), ('ADD', 'gap')])
def test_market_order_stream_uses_confirmed_identity_and_falls_back_to_rest(env, tmp_path, monkeypatch, role, fallback):
    s, v, executor, _ = env
    if role == 'ENTRY':
        v.initial_fill = '0.04'
        enter(env)
        cid = next(p['newClientOrderId'] for _, p in v.posts)
    else:
        from live_trading.live_model.quiet_breakout.hypeusdt.strategy import QuietAdditionExecutor

        enter(env)
        executor = QuietAdditionExecutor(s, v, executor.c)
        with s.transaction():
            s.set_meta('position_addition_plan', canonical_json(dict(expires_ms=NOW+59_999)))
        cid = executor._prepare(s.active()['session'], 'ADD', dict(symbol='ETHUSDC', side='BUY',
                                positionSide='BOTH', type='MARKET', quantity='0.10', newClientOrderId='ggp-test-add',
                                newOrderRespType='RESULT'))
        assert executor.drive(cid)['state'] == 'NEW'
        v.fill(cid, quantity='0.04', terminal=False)
    v.orders[cid]['updateTime'] = NOW + 1_000
    assert executor.drive(cid)['state'] == 'PARTIALLY_FILLED'
    v.clock = NOW + 2_000
    v.fill(cid, price='1001')
    v.orders[cid]['updateTime'] = v.clock
    native = v.orders[cid]
    symbol, oid = native['symbol'], str(native['orderId'])
    path = tmp_path / 'shadow.sqlite'
    now_ms = NOW + 3_000
    monkeypatch.setattr('utils.engine.execution.preny_futures.time.time_ns', lambda: now_ms * 1_000_000)
    metadata = dict(account='burst', uid_hash='expected', generation='same-generation', epoch='epoch-current',
                    connection='up', coverage='snapshot_baseline', last_backlog='0', snapshot_overlap='0',
                    heartbeat_ms=str(now_ms), baseline_through=str(NOW-100))
    corrections = {'wrong_account': ('account', 'quiet-core'), 'wrong_uid': ('uid_hash', 'other'),
                   'gap': ('coverage', 'broker_gap'), 'stale': ('heartbeat_ms', str(now_ms-60_000)),
                   'backlog': ('last_backlog', '1'), 'overlap': ('snapshot_overlap', '1')}
    if fallback in corrections:
        key, value = corrections[fallback]
        metadata[key] = value
    with sqlite3.connect(path) as db:
        db.executescript('''CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE facts(kind TEXT,symbol TEXT,entity TEXT,revision INTEGER,fields TEXT,venue_ms INTEGER,epoch TEXT);
            CREATE TABLE events(kind TEXT,symbol TEXT,fields TEXT,venue_ms INTEGER,epoch TEXT);''')
        db.executemany('INSERT INTO metadata VALUES (?,?)', metadata.items())
        order = dict(symbol=symbol, order_id=oid, client_id=cid, side=native['side'], status='FILLED',
                     filled=native['executedQty'])
        revision = NOW + 999 if fallback == 'old_revision' else v.clock
        epoch = 'epoch-old' if fallback == 'old_epoch' else metadata['epoch']
        db.execute('INSERT INTO facts VALUES (?,?,?,?,?,?,?)', ('order', symbol, oid, revision,
                   canonical_json(order), v.clock, epoch))
        order_fills = [fill for fill in v.fills if str(fill['orderId']) == oid]
        for fill in order_fills[:-1] if fallback == 'missing_fill' else order_fills:
            field = dict(symbol=symbol, order_id=oid, client_id=cid, side=fill['side'],
                         quantity=fill['qty'], price=fill['price'], trade_id=str(fill['id']), trade_ms=fill['time'])
            db.execute('INSERT INTO events VALUES (?,?,?,?,?)', ('fill', symbol, canonical_json(field),
                       fill['time'], metadata['epoch']))
    if fallback == 'cancel_pending':
        with s.transaction():
            s.db.execute('UPDATE orders SET cancel_pending=1 WHERE client_id=?', (cid,))

    rest_queries = []
    original_query = v.query

    def query(client, **kwargs):
        rest_queries.append(client)
        return original_query(client, **kwargs)

    monkeypatch.setattr(v, 'query', query)
    executor.private_order_reader = PrivateOrderReader(path, 'burst', 'expected')
    before = path.read_bytes()
    final = executor.drive(cid)
    assert final['state'] == 'FILLED'
    assert D(json.loads(final['response'])['avgPrice']) == D(native['avgPrice'])
    assert rest_queries == ([cid] if fallback else [])
    events = s.db.execute("SELECT payload FROM audit WHERE kind='order_observed' ORDER BY id DESC")
    assert json.loads(events.fetchone()[0])['observation_source'] == ('query' if fallback else 'private_stream')
    executor.sync_fills(final)  # Fees and P&L still use authoritative REST receipts.
    restarted = type(executor)(s, v, executor.c)
    restarted.private_order_reader = PrivateOrderReader(path, 'burst', 'expected')
    restarted.sync_fills(restarted.drive(cid))
    assert s.db.execute('SELECT count(*) FROM fills WHERE order_id=?', (oid,)).fetchone()[0] == 2
    assert [posted for posted, _ in v.posts].count(role) == 1
    assert path.read_bytes() == before


def test_crash_before_http_remains_unknown_no_blind_retry(env):
    s,v,e,clock = env
    e.offer(intent(), NOW); v.fail['ENTRY']='before_crash'
    with pytest.raises(Crash): e.cycle(NOW)
    e.cycle(NOW+1000); e.cycle(NOW+2000)
    assert len(v.posts) == 1 and v.position == 0
    assert s.active()['state'] == 'ENTRY_PENDING'


def test_timeout_after_acceptance_queries_same_id(env):
    s,v,e,clock = env
    e.offer(intent(), NOW); v.fail['ENTRY']='timeout'
    e.cycle(NOW)
    assert [r for r,_ in v.posts].count('ENTRY') == 1
    assert s.active()['state'] == 'OPEN'


def test_time_exit_keeps_stop_until_flat_and_cancels_tp(env):
    s,v,e,clock = enter(env)
    clock[0] = intent()['force_exit_timestamp_ms']
    e.cycle(clock[0]); e.cycle(clock[0]+1)
    assert v.position == 0 and s.active() is None
    assert [r for r,_ in v.posts] == ['ENTRY','STOP','TP1','CLOSE']
    assert v.posts[-1][1]['reduceOnly'] == 'true'
    assert v.stop_at_close == [True]
    assert all(r.get('algoStatus') != 'NEW' for r in v.orders.values())


def test_tp_cancel_race_uses_remaining_venue_quantity(env):
    s,v,e,clock = enter(env)
    tp = next(cid for cid,r in v.orders.items() if r.get('type') == 'LIMIT')
    v.on_cancel = lambda cid: v.fill(tp, maker=True)
    clock[0] = intent()['force_exit_timestamp_ms']
    e.cycle(clock[0]); e.cycle(clock[0]+1)
    assert D(v.posts[-1][1]['quantity']) == D('.09')
    assert v.position == 0 and s.active() is None


def test_partial_entry_protected_before_final_fill(env):
    s,v,e,clock = env
    v.initial_fill = '.03'
    e.offer(intent(), NOW); e.cycle(NOW)
    assert [r for r,_ in v.posts] == ['ENTRY','STOP']
    entry = next(r for r in v.orders.values() if r.get('type') == 'MARKET')
    entry['status'] = 'EXPIRED'
    e.cycle(NOW+1000)
    assert D(v.posts[-1][1]['quantity']) == D('.003')


def test_funding_and_duplicate_records_not_double_counted(env):
    s,v,e,clock = enter(env)
    v.funding=[dict(symbol='ETHUSDC',asset='USDC',incomeType='FUNDING_FEE',income='-.01',tranId=1,time=NOW+500)]
    v.wallet -= D('.01')
    e.accounting(NOW+1000); e.accounting(NOW+2000)
    assert s.db.execute('SELECT COUNT(*) FROM funding').fetchone()[0] == 1
    assert s.equity('200') == v.wallet


def test_wallet_deposit_does_not_change_allocated_equity(env):
    s,v,e,clock = enter(env)
    old = s.equity('200'); v.wallet += 10
    with pytest.raises(ValueError,match='Wallet'):
        e.accounting(NOW+1000)
    assert s.equity('200') == old


def test_missing_fill_history_does_not_delay_stop_and_prevents_false_close(env):
    s,v,e,clock = env
    v.hide_fills = True
    e.offer(intent(),NOW); e.cycle(NOW)
    assert [r for r,_ in v.posts] == ['ENTRY','STOP','TP1']
    v.stop_out()
    with pytest.raises(ValueError,match='fills not complete'):
        e.cycle(NOW+1000)
    assert s.active() is not None
    v.hide_fills=False
    e.cycle(NOW+2000)
    assert s.active() is None


def test_disarmed_cannot_trade_or_fund_ledger(env):
    s,v,e,clock = env
    v.armed=False
    assert e.offer(intent(),NOW) == 'DISARMED'
    e.cycle(NOW)
    assert not v.posts and s.meta('initial_wallet') is None


def test_paper_intention_wrong_time_and_other_asset_rejected(env):
    s,v,e,clock = env
    for changed in (dict(environment='server-paper'), dict(instrument_id='BNBUSDC'),
                    dict(force_exit_timestamp_ms=millis(DAY+timedelta(days=1),9)), dict(risk_fraction=.01)):
        with pytest.raises(ValueError):e.offer(intent(**changed),NOW)
    assert not s.active() and not v.posts


def test_expiry_before_network_send_and_small_geometry(env):
    s,v,e,clock = env
    e.offer(intent(),NOW)
    clock[0] = NOW+300001
    e.cycle(clock[0])
    assert not v.posts
    with pytest.raises(ValueError,match='budget'):
        plan_order(intent(initial_stop=100.),v.spec,v.get('/fapi/v1/ticker/bookTicker'),equity='200',available='200',leverage=5,max_notional='100000')


def test_source_health_loss_defers_pending_then_expires_without_historical_entry(env):
    s,v,e,clock = env
    e.offer(intent(),NOW)
    e.cycle(NOW,new_entries_ok=False)
    assert not v.posts and s.active()['state'] == 'PENDING'
    clock[0] = intent()['expires_timestamp_ms'] + 1
    e.cycle(clock[0],new_entries_ok=True)
    assert not v.posts and s.active() is None
    assert s.db.execute("SELECT reason FROM sessions").fetchone()[0] == 'entry_expired'


def test_key_rotation_fails_before_any_new_mutation(env):
    s,v,e,clock = enter(env)
    count=len(v.posts);v._key='another-key'
    with pytest.raises(ValueError,match='API key changed'):e.cycle(NOW+1000)
    assert len(v.posts)==count


def test_store_lock_identity_and_consistent_backup(env,tmp_path):
    s,v,e,clock = env
    other = FuturesStore(s.path,e.c)
    try:
        with pytest.raises(OSError):other.acquire_writer()
    finally:other.close()
    with pytest.raises(ValueError,match='identity'):
        FuturesStore(s.path,dict(e.c,initial_equity='1000'))
    s.backup(tmp_path/'backup.sqlite')
    with pytest.raises(ValueError):s.backup(tmp_path/'backup.sqlite')


def test_adapter_disarmed_and_exact_templates(tmp_path):
    _,api,pem=credentials(tmp_path)
    http=FakeHTTP()
    client=FuturesOrders(api_key_file=api,private_key_file=pem,session=http)
    client.offset=0
    params=dict(symbol='ETHUSDC',side='BUY',positionSide='BOTH',type='MARKET',quantity='.01',
                newClientOrderId='ggp-test-entry',newOrderRespType='RESULT')
    with pytest.raises(ValueError,match='OFF'):client.submit('ENTRY',params)
    with pytest.raises(ValueError):client.submit('ENTRY',dict(params,reduceOnly='false'))
    assert not http.calls


def test_stop_rejection_emergency_flattens_without_new_entry(env):
    s,v,e,clock=env
    v.fail['STOP']='rejected'
    e.offer(intent(),NOW);e.cycle(NOW);e.cycle(NOW+1000)
    assert [r for r,_ in v.posts]==['ENTRY','STOP','CLOSE']
    assert v.position==0 and s.active() is None


def test_unknown_stop_response_flattens_and_cleans_up_original_stop(env):
    s,v,e,clock=env
    v.fail['STOP']='timeout'
    e.offer(intent(),NOW);e.cycle(NOW);e.cycle(NOW+1000)
    assert [r for r,_ in v.posts].count('STOP')==1
    assert v.position==0 and s.active() is None
    assert all(r.get('algoStatus')!='NEW' for r in v.orders.values())


def source_db(path, now=NOW):
    import sqlite3
    db=sqlite3.connect(path)
    db.executescript('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE proposals(intention_id TEXT PRIMARY KEY,payload TEXT); CREATE TABLE evaluations(symbol TEXT,asof INTEGER,payload TEXT);')
    cfg=policy()
    meta=dict(owner='preny_strategy_shadow',schema='3',environment='server-paper',venue='binance',
              config_hash=cfg['source_config_hash'],code_version=cfg['source_code_version'],calibration_hash='cal',source_epoch='epoch',last_poll_ms=str(now))
    db.executemany('INSERT INTO metadata VALUES (?,?)',meta.items());db.commit()
    return db,meta


def source_proposal(day=DAY, direction='long'):
    t=millis(day,9,30)
    snapshot=dict(feature_as_of_ms=t,profile=dict(poc=990),risk_fraction=.005,
                  trend_15m=dict(status='ready',end_ms=t,price_vs_ema200_pct=.6))
    p=intent(environment='server-paper',account_id='tf-preny-eth-v1',allocation_id='tf-preny-eth-v1',
             session_id=str(day),feature_as_of_ms=t,signal_timestamp_ms=t,eligible_timestamp_ms=t,
             expires_timestamp_ms=t+300000,force_exit_timestamp_ms=millis(day+timedelta(days=1),8,59),
             decision_snapshot_ref=content_hash(snapshot),direction=direction)
    return p,dict(state='ENTRY_READY',selected=True,snapshot=snapshot)


def test_bridge_bootstrap_never_backfills_then_imports_new_eth_only(env,tmp_path):
    s,v,e,clock=env;v.armed=False
    path=tmp_path/'strategy.sqlite';db,meta=source_db(path)
    old,ev=source_proposal()
    db.execute('INSERT INTO proposals VALUES (?,?)',(old['intention_id'],canonical_json(old)))
    db.commit()
    assert import_proposals(path,e,NOW)==0
    day=DAY+timedelta(days=1);t=millis(day,9,30);new,ev=source_proposal(day)
    db.execute("UPDATE metadata SET value=? WHERE key='last_poll_ms'",(str(t),))
    db.execute('INSERT INTO proposals VALUES (?,?)',(new['intention_id'],canonical_json(new)))
    db.execute('INSERT INTO evaluations VALUES (?,?,?)',('ETHUSDC',t,canonical_json(ev)));db.commit()
    assert import_proposals(path,e,t)==1
    assert import_proposals(path,e,t)==0
    assert s.db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]==1
    assert s.db.execute('SELECT state FROM sessions').fetchone()[0]=='DISARMED'
    assert not v.posts
    db.close()


def test_bridge_rejects_changed_source_and_missing_trend(env,tmp_path):
    s,v,e,clock=env
    path=tmp_path/'strategy.sqlite';db,meta=source_db(path)
    p,ev=source_proposal()
    live=live_proposal(p,ev,policy(),meta)
    assert live['environment']=='server-live' and live['allocation_id']=='tf-preny-eth-pilot-v1'
    ev['snapshot']['trend_15m']['status']='missing'
    p['decision_snapshot_ref']=content_hash(ev['snapshot'])
    with pytest.raises(ValueError,match='EMA200'):live_proposal(p,ev,policy(),meta)
    db.execute("UPDATE metadata SET value='replacement' WHERE key='code_version'");db.commit()
    with pytest.raises(ValueError,match='identity'):import_proposals(path,e,NOW)
    assert not v.posts
    db.close()


@pytest.mark.parametrize('role',['ENTRY','CLOSE'])
def test_prepared_order_recovers_before_http(env,monkeypatch,role):
    s,v,e,clock=env
    if role=='CLOSE':
        enter(env);clock[0]=intent()['force_exit_timestamp_ms']
    else:e.offer(intent(),NOW)
    drive=e.drive
    def interrupted(cid):
        row=s.db.execute('SELECT role,state FROM orders WHERE client_id=?',(cid,)).fetchone()
        if row['role']==role and row['state']=='PREPARED':raise Crash()
        return drive(cid)
    monkeypatch.setattr(e,'drive',interrupted)
    with pytest.raises(Crash):e.cycle(clock[0])
    assert s.db.execute('SELECT state FROM orders WHERE role=?',(role,)).fetchone()[0]=='PREPARED'
    monkeypatch.setattr(e,'drive',drive)
    e.cycle(clock[0]);e.cycle(clock[0]+1)
    assert [r for r,_ in v.posts].count(role)==1
    if role=='CLOSE':assert v.position==0
    else:assert s.active()['state']=='OPEN'


def test_malformed_entry_response_still_protects_using_id_query(env):
    s,v,e,clock=env
    v.fail['ENTRY']='malformed'
    e.offer(intent(),NOW);e.cycle(NOW)
    assert [r for r,_ in v.posts]==['ENTRY','STOP','TP1']


def test_tp_status_endpoint_failure_does_not_block_time_exit(env):
    s,v,e,clock=enter(env)
    tp=next(cid for cid,r in v.orders.items() if r.get('type')=='LIMIT')
    v.query_failures.add(tp)
    clock[0]=intent()['force_exit_timestamp_ms']
    e.cycle(clock[0])
    assert v.position==0
    e.cycle(clock[0]+1)
    assert s.active() is not None  # Do not re-enter while cancellation remains unverified.
    v.query_failures.clear();e.cycle(clock[0]+2)
    assert s.active() is None


def test_partial_close_reconciles_residual_without_reentry(env):
    s,v,e,clock=enter(env)
    v.close_fraction=D('.5');clock[0]=intent()['force_exit_timestamp_ms']
    e.cycle(clock[0]);assert v.position==D('.05')
    v.close_fraction=D(1)
    e.cycle(clock[0]+1);e.cycle(clock[0]+2)
    assert v.position==0 and s.active() is None
    assert [r for r,_ in v.posts].count('ENTRY')==1
    assert [r for r,_ in v.posts].count('CLOSE')==2


def test_too_small_terminal_partial_is_flattened_not_silently_full_runner(env):
    s,v,e,clock=env;v.initial_fill='.005'
    e.offer(intent(),NOW);e.cycle(NOW)
    next(r for r in v.orders.values() if r.get('type')=='MARKET')['status']='EXPIRED'
    e.cycle(NOW+1);e.cycle(NOW+2)
    assert v.position==0 and 'TP1' not in [r for r,_ in v.posts]
    assert s.active() is None


def test_open_time_exit_not_dependent_on_source_health(env):
    s,v,e,clock=enter(env)
    clock[0]=intent()['force_exit_timestamp_ms']
    e.cycle(clock[0],new_entries_ok=False);e.cycle(clock[0]+1,new_entries_ok=False)
    assert v.position==0 and s.active() is None


def test_adapter_signed_post_is_gated_and_never_retried(tmp_path):
    key,api,pem=credentials(tmp_path)
    payload=dict(symbol='ETHUSDC',side='BUY',positionSide='BOTH',type='MARKET',quantity='.01',
                 newClientOrderId='ggp-test-entry',newOrderRespType='RESULT')
    http=FakeHTTP(payload={'orderId':1})
    calls=[]
    def request(method,url,**kw):
        calls.append(method)
        return http.get(url,**kw)
    http.request=request
    client=FuturesOrders(api_key='A'*64,private_key_file=pem,session=http,
                         execution_enabled=True,acknowledgement='I_UNDERSTAND_REAL_MONEY')
    client.offset=0
    client.submit('ENTRY',payload)
    assert calls==['POST'] and len(http.calls)==1
    _,kw=http.calls[0];data=kw['data'].copy();signature=base64.b64decode(data.pop('signature'))
    key.public_key().verify(signature,urlencode(data).encode('ascii'))
    assert kw['allow_redirects'] is False and kw['params'] is None
    http.status=503
    with pytest.raises(VenueError) as exc:client.submit('ENTRY',payload)
    assert exc.value.uncertain and len(calls)==2
    for bad in ('0','-1','NaN'):
        with pytest.raises(ValueError):client.submit('ENTRY',dict(payload,quantity=bad))
    assert len(calls)==2
    with pytest.raises(ValueError):client.cancel('manual-order',symbol='ETHUSDC')


def test_hmac_signs_get_submit_and_cancel_without_leaking_secret(tmp_path):
    from utils.engine.monitoring.binance_audit import BinanceAuditReads

    secret = b'LocalSyntheticHmacSecret1234'
    path = tmp_path / 'hmac-secret'
    path.write_bytes(secret + b'\n')
    http = FakeHTTP(payload={'orderId': 1})
    http.request = lambda method, url, **kw: http.get(url, **kw)
    config = dict(api_key='A'*64, hmac_secret_file=path, session=http)
    client = FuturesOrders(**config, execution_enabled=True, acknowledgement='I_UNDERSTAND_REAL_MONEY')
    audit = BinanceAuditReads(**config)
    client.offset = audit.offset = 0
    audit.get('/fapi/v1/allOrders', symbol='ETHUSDC')
    client.submit('ENTRY', dict(symbol='ETHUSDC', side='BUY', positionSide='BOTH',
                                type='MARKET', quantity='.01', newClientOrderId='ggp-hmac-entry',
                                newOrderRespType='RESULT'))
    client.cancel('ggp-hmac-entry', symbol='ETHUSDC')

    http.payload = {"uid": 123456}
    assert client.account_uid() == 123456
    assert http.calls[-1][0] == 'https://api.binance.com/api/v3/account'
    with pytest.raises(ValueError, match='not allowed'):
        client.get('/api/v3/account')
    http.payload = {"uid": True}
    with pytest.raises(ValueError, match='UID missing or invalid'):
        client.account_uid()

    assert len(http.calls) == 5
    for _, options in http.calls:
        fields = dict(options.get('data') or options['params'])
        signature = fields.pop('signature')
        assert signature == hmac.new(secret, urlencode(fields).encode('ascii'), 'sha256').hexdigest()
        assert options['headers'] == {'X-MBX-APIKEY': 'A'*64}
    http.status = 400
    http.payload = {'code': -1022, 'msg': 'Rejected ' + secret.decode()}
    with pytest.raises(VenueError) as caught:
        client.read('/fapi/v1/openOrders')
    assert caught.value.reason == 'Rejected [redacted]'

    disarmed = FuturesOrders(**config)
    with pytest.raises(ValueError, match='mutation is OFF'):
        disarmed.cancel('ggp-hmac-entry', symbol='ETHUSDC')
    with pytest.raises(ValueError, match='Choose one'):
        FuturesOrders(**config, private_key_file=path)


@pytest.mark.parametrize('message', [None, {'msg':'bad'}, 'x'*1025,
    'https://fapi.binance.com/fapi/v1/order?signature=private',
    'X-MBX-APIKEY: private', '-----BEGIN PRIVATE KEY-----', 'x'*64])
def test_venue_reason_omits_sensitive_or_malformed_content(message):
    reason=safe_venue_reason(message)
    assert reason in (None,'[sensitive venue message redacted]')


def test_adapter_keeps_safe_reason_without_changing_uncertainty_or_retry(tmp_path):
    key,api,pem=credentials(tmp_path)
    http=FakeHTTP(status=400,payload={'code':-4509,'msg':'GTE can only be used with open positions'})
    http.request=lambda method,url,**kw:http.get(url,**kw)
    client=FuturesOrders(api_key_file=api,private_key_file=pem,session=http,
                        execution_enabled=True,acknowledgement='I_UNDERSTAND_REAL_MONEY')
    client.offset=0
    with pytest.raises(VenueError) as exc:client._request('POST','/fapi/v1/algoOrder',{})
    assert exc.value.reason=='GTE can only be used with open positions'
    assert exc.value.code==-4509 and exc.value.uncertain and len(http.calls)==1
    assert exc.value.reason in str(exc.value)
    http.payload['msg']='Rejected '+client._key
    with pytest.raises(VenueError) as exc:client.read('/fapi/v1/openOrders')
    assert exc.value.reason=='Rejected [redacted]' and client._key not in str(exc.value)
    signature=http.calls[-1][1]['params']['signature']
    http.payload['msg']='Rejected '+signature
    with pytest.raises(VenueError) as exc:client.read('/fapi/v1/openOrders')
    assert signature not in str(exc.value) and 'redacted' in str(exc.value)


def test_safe_venue_reason_normalizes_controls_and_limits_length():
    assert safe_venue_reason('Order\nwould\x1b immediately trigger.')=='Order would immediately trigger.'
    assert len(safe_venue_reason('word '*100))==300
    assert safe_venue_reason('Rejected token',('token',))=='Rejected [redacted]'


def test_rejection_code_is_preserved_without_free_text(env):
    s,v,e,clock=env
    def reject(role,params):
        raise VenueError(400,-2021,reason='Order would immediately trigger.')
    v.submit=reject
    e.offer(intent(),NOW);e.cycle(NOW)
    event=json.loads(s.db.execute("SELECT payload FROM audit WHERE kind='order_submit_error'").fetchone()[0])
    assert 'venue_reason' not in event
    assert (event['operation'], event['phase'], event['outcome'], event['retryability']) == ('submit', 'ENTRY', 'rejected', False)
    assert event['uncertain'] is False
    assert event['error_code'] == -2021
    assert s.db.execute('SELECT error FROM orders').fetchone()[0] == 'venue_submission_failed'


def test_default_release_has_no_credentials_and_two_off_switches():
    cfg=load_policy(POLICY)
    assert cfg['execution_enabled'] is False and cfg['accept_new_entries'] is False
    compose=(ROOT/'model_development/models/trend_following_preny_profile_15m/legacy/deploy/pilot.executor.yaml').read_text()
    assert 'BINANCE_API_KEY' not in compose and 'BINANCE_PRIVATE_KEY_HOST_PATH' not in compose
    assert '--acknowledge-real-money' not in compose
    assert compose.count('/data/execution-200.sqlite')==2  # Worker and healthcheck must inspect the same new journal.


def test_cli_validate_and_online_backup_do_not_create_orders(env,tmp_path):
    s,v,e,clock=env
    base=[sys.executable,'-B','-m','model_development.models.trend_following_preny_profile_15m.legacy.pilot_worker','--config',str(POLICY)]
    r=subprocess.run(base+['--action','validate'],cwd=ROOT,text=True,capture_output=True,check=True,timeout=15)
    assert json.loads(r.stdout)['orders_submitted']==0
    dest=tmp_path/'online.sqlite'
    subprocess.run(base+['--database',str(s.path),'--action','backup','--backup-to',str(dest)],cwd=ROOT,check=True,capture_output=True,timeout=15)
    assert dest.exists() and not v.posts


def test_short_lifecycle_uses_buy_exits_and_lower_tp(env):
    s,v,e,clock=env
    e.offer(intent(direction='short',initial_stop=1010.),NOW);e.cycle(NOW)
    assert v.posts[0][1]['side']=='SELL'
    assert v.posts[1][1]['side']=='BUY' and v.posts[1][1]['triggerPrice']=='1010.0'
    assert D(v.posts[2][1]['price'])==990 and v.posts[2][1]['side']=='BUY'
    tp=next(cid for cid,r in v.orders.items() if r.get('type')=='LIMIT')
    v.fill(tp,maker=True);v.stop_out('1010');e.cycle(NOW+1000)
    assert v.position==0 and s.active() is None
    assert s.equity('200')==v.wallet


def test_dynamic_half_risk_and_rounding_never_exceed_budget(env):
    s,v,e,clock=env
    e.offer(intent(risk_fraction=.0025,initial_stop=989.995),NOW);e.cycle(NOW)
    plan=json.loads(s.active()['plan'])
    assert D(plan['stop'])==D('989.99')
    assert D(plan['actual_initial_price_risk'])<=D('.5')
    assert D(plan['tp1_quantity'])==D(plan['quantity'])/10


def test_taker_tp_commission_uses_fill_not_zero_maker_assumption(env):
    s,v,e,clock=enter(env)
    tp=next(cid for cid,r in v.orders.items() if r.get('type')=='LIMIT')
    v.fill(tp,maker=False);v.stop_out();e.cycle(NOW+1000)
    assert s.equity('200')==v.wallet
    assert all(D(r[0])>0 for r in s.db.execute('SELECT commission FROM fills'))


def test_rejected_entry_never_fabricates_a_trade(env):
    s,v,e,clock=env
    v.fail['ENTRY']='rejected'
    e.offer(intent(),NOW);e.cycle(NOW)
    assert v.position==0 and s.active() is None
    assert s.db.execute('SELECT state FROM sessions').fetchone()[0]=='SKIPPED'
    assert s.db.execute('SELECT COUNT(*) FROM fills').fetchone()[0]==0


def test_cancel_prepared_never_submits_http(env):
    s,v,e,clock=env
    e.offer(intent(),NOW)
    session=s.active()
    cid=e._market(session,'ENTRY',D('.01'))
    row=s.db.execute('SELECT * FROM orders WHERE client_id=?',(cid,)).fetchone()
    assert e.cancel(row)
    assert not v.posts and not v.cancels
    assert s.db.execute('SELECT state FROM orders WHERE client_id=?',(cid,)).fetchone()[0]=='CANCELED'


def test_missing_native_stop_is_unknown_and_emergency_flattens(env):
    s,v,e,clock=enter(env)
    stop=next(cid for cid,r in v.orders.items() if 'algoStatus' in r)
    del v.orders[stop]
    e.cycle(NOW+1000)
    assert v.position==0
    assert [r for r,_ in v.posts].count('STOP')==1
    assert s.active() is not None  # Unknown protection is not silently finalized.


def test_unknown_unfilled_entry_is_cancelled_after_deadline_not_reposted(env):
    s,v,e,clock=env
    e.offer(intent(),NOW);v.fail['ENTRY']='before_crash'
    with pytest.raises(Crash):e.cycle(NOW)
    e.cycle(NOW+300001)
    assert v.cancels and len(v.posts)==1 and v.position==0


def test_200_allocation_budget_is_one_or_half_usdc_and_never_forces_minimum(env):
    s,v,e,clock=env
    assert e.c['initial_equity']=='200'
    for tier,budget in ((.005,'1'),(.0025,'.5')):
        p=plan_order(intent(risk_fraction=tier),v.spec,v.get('/fapi/v1/ticker/bookTicker'),
                     equity='200',available='202',leverage=5,max_notional='100000')
        assert D(p['risk_budget'])==D(budget)
        assert D(p['planned_price_risk'])<=D(budget)
    v.available=D('199.99')
    e.offer(intent(),NOW)
    with pytest.raises(ValueError,match='Insufficient USDC'):e.cycle(NOW)
    assert not v.posts


def test_existing_145_journal_cannot_be_silently_reallocated(tmp_path):
    old=FuturesStore(tmp_path/'previous.sqlite',dict(policy(),initial_equity='145'))
    old.close()
    with pytest.raises(ValueError,match='identity'):
        FuturesStore(tmp_path/'previous.sqlite',policy())


def test_diagnostics_capture_timing_quote_and_fills_without_poll_duplication(env,monkeypatch):
    ticks=iter(range(0,1000000000,1000000))
    monkeypatch.setattr('utils.engine.execution.preny_futures.time.perf_counter_ns',lambda:next(ticks))
    s,v,e,clock=enter(env)
    events=[(r['kind'],json.loads(r['payload'])) for r in s.db.execute('SELECT * FROM audit ORDER BY id')]
    received=next(p for k,p in events if k=='intention_received')
    assert received['signal_timestamp_ms']==NOW and received['local_recorded_at_ms']==NOW
    entry=next(p for k,p in events if k=='order_observed' and p['role']=='ENTRY')
    assert entry['observation_source']=='submit' and entry['request_duration_ms']==1.0
    assert entry['server_offset_ms']==0
    assert any(k=='order_send_started' and p['role']=='STOP' for k,p in events)
    fill=next(p for k,p in events if k=='fill_first_observed')
    assert fill['native_fill_time_ms']==NOW
    plan=json.loads(s.active()['plan'])
    assert plan['entry_quote']['ask']=='1000' and plan['entry_quote']['native_time_ms']==NOW
    before=len(events)
    e.cycle(NOW+1000)
    assert s.db.execute('SELECT COUNT(*) FROM audit').fetchone()[0]==before
    assert v._key not in ''.join(r[0] for r in s.db.execute('SELECT payload FROM audit'))


def test_submit_error_has_duration_not_raw_request_or_credentials(env):
    s,v,e,clock=env;v.fail['ENTRY']='rejected'
    e.offer(intent(),NOW);e.cycle(NOW)
    event=json.loads(s.db.execute("SELECT payload FROM audit WHERE kind='order_submit_error'").fetchone()[0])
    assert event['http_status']==400 and event['venue_code']==-2021
    assert event['request_duration_ms']>=0 and event['uncertain'] is False
    assert v._key not in canonical_json(event)
