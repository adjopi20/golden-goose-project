"""Manual live/preflight gates with fake venue only; no actual credentials or orders."""
from argparse import Namespace
from contextlib import nullcontext
from decimal import Decimal
import hashlib,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import requests
from live_trading.live_model.burst_breakout.zecusdc import strategy as zec
from test_burst_zec_live import ZecVenue
from test_futures_execution import NOW


@pytest.fixture
def live(tmp_path,monkeypatch):
    data=dict(account_profile='main',allocation_usdc='100',expected_account_uid='12345',
              account_group='main-test',peer_journals={})
    settings=tmp_path/'account.json';settings.write_text(json.dumps(data))
    args=Namespace(account_settings=settings,database=tmp_path/zec.Strategy.DATABASE,account_secrets=tmp_path/'not-real',
        signing_method='hmac',armed=False,preflight=True,manage_only=False,market_nats_url='nats://broker:4222',duration=1)
    monkeypatch.setenv('BINANCE_REST_BUDGET_DB',str(tmp_path/'synthetic-budget.sqlite'))
    monkeypatch.setenv('BINANCE_PRODUCTION_ACK','I_UNDERSTAND_REAL_MONEY')
    monkeypatch.setattr('utils.engine.execution.preny_futures.time.time',lambda:NOW/1000)
    venue=ZecVenue(armed=False);venue.budget=SimpleNamespace(account='main-test')
    venue.sync_time=lambda:None;venue.account_uid=lambda:12345
    venue.close=lambda:setattr(venue,'closed',True)
    class Coordinator:
        def __init__(self,executor,peers,group):
            self.executor=executor;executor.shared_account=self;assert group=='main-test'
            assert set(peers)=={'ZECUSDC'}
        def admission(self):return nullcontext()
        def bind_portfolio_account(self,now):
            self.executor.s.set_meta('key_hash',hashlib.sha256(venue._key.encode()).hexdigest())
            self.executor.s.set_meta('portfolio_account_uid',hashlib.sha256(b'12345').hexdigest())
        def verify_orders(self,symbol):assert symbol=='ZECUSDC' and not venue.orders
        def balance(self,asset,now):
            assert asset=='USDC'
            return self.executor.s.equity('100'),Decimal('200')
    monkeypatch.setattr(zec,'CoordinatedAccount',Coordinator)
    captured=[]
    def factory(**kwargs):
        captured.append(kwargs)
        venue.armed=kwargs['execution_enabled'] and kwargs['acknowledgement']=='I_UNDERSTAND_REAL_MONEY'
        return venue
    monkeypatch.setattr(zec,'BurstFuturesOrders',factory)
    return args,data,venue,captured


def set_account(args,data):args.account_settings.write_text(json.dumps(data))


@pytest.mark.parametrize('method',['hmac','ed25519'])
def test_preflight_get_only_checks_uid_isolated_and_separate_allocation(live,monkeypatch,method):
    args,data,venue,seen=live;args.signing_method=method
    monkeypatch.setattr(zec,'run_stream',lambda *a,**k:pytest.fail('preflight entered stream'))
    with patch.object(requests.Session,'request',side_effect=AssertionError('HTTP')):
        assert zec.run_live(args)==0
    assert not venue.posts and not venue.cancels and venue.closed
    assert seen[0]['execution_enabled'] is False
    assert ('hmac_secret_file' in seen[0])==(method=='hmac')
    from utils.engine.execution.burst_futures import BurstFuturesStore
    config=zec.Strategy.execution_config(100);config['expected_account_uid']='12345'
    store=BurstFuturesStore(args.database,config)
    try:
        assert store.equity('100')==100 and store.meta('zec_live_bound')=='1'
        assert not store.db.execute('SELECT 1 FROM orders').fetchall()
    finally:store.close()


@pytest.mark.parametrize('change',[{'account_profile':'subaccount'}, {'allocation_usdc':'101'}, {'allocation_usdc':0}])
def test_reject_unapproved_live_basis_before_venue(live,change):
    args,data,venue,seen=live;data.update(change);set_account(args,data)
    with pytest.raises((ValueError,TypeError)):zec.run_live(args)
    assert not seen and not args.database.exists()


def test_armed_requires_both_external_authorization_and_native_ack(live,monkeypatch):
    args,data,venue,seen=live;args.armed=True;args.preflight=False
    with pytest.raises(ValueError,match='external_live_authorization'):zec.run_live(args)
    assert not seen
    data['allow_live_execution']=True;set_account(args,data);monkeypatch.delenv('BINANCE_PRODUCTION_ACK')
    with pytest.raises(ValueError,match='real_money_acknowledgement'):zec.run_live(args)
    assert venue.closed and not args.database.exists() and not venue.posts


def test_wrong_uid_or_budget_group_never_creates_live_journal(live):
    args,data,venue,seen=live;venue.account_uid=lambda:999
    with pytest.raises(ValueError,match='unexpected_zec_account_uid'):zec.run_live(args)
    assert not args.database.exists()
    venue.account_uid=lambda:12345;venue.budget.account='wrong'
    with pytest.raises(ValueError,match='main_account_budget_group'):zec.run_live(args)
    assert not args.database.exists()


def test_cross_margin_refused_without_setting_mutations(live,monkeypatch):
    args,data,venue,seen=live;original=venue.read
    def read(path,**kwargs):
        value=original(path,**kwargs)
        if path=='/fapi/v1/symbolConfig':value[0]['marginType']='CROSSED'
        return value
    venue.read=read
    with pytest.raises(ValueError,match='requires_isolated'):zec.run_live(args)
    assert not venue.posts and not venue.cancels


def test_prepared_state_cannot_be_promoted(live):
    args,data,venue,seen=live
    model=zec.create_model(args.database,venue,allocation=100,expected_account_uid=12345)
    model.store.set_meta('zec_preparation_only','1');model.store.close()
    with pytest.raises(ValueError,match='fresh_live_journal'):zec.run_live(args)
    assert not venue.posts


def test_explicit_fake_live_manage_only_and_shutdown_no_close(live,monkeypatch):
    args,data,venue,seen=live;args.armed=True;args.preflight=False;args.manage_only=True
    data['allow_live_execution']=True;set_account(args,data)
    called=[]
    def stream(models,v,market,**kwargs):
        model=models['ZECUSDC'];called.append(model)
        assert v.armed and model.executor.c['execution_enabled']
        assert not model.executor.c['accept_new_entries']
        assert model.store.equity('100')==100
        raise KeyboardInterrupt
    monkeypatch.setattr(zec,'run_stream',stream)
    assert zec.run_live(args)==0 and len(called)==1 and venue.closed
    assert not venue.posts and not venue.cancels


def test_readonly_preflight_then_explicit_fake_armed_restart_same_journal(live,monkeypatch):
    args,data,venue,seen=live
    assert zec.run_live(args)==0
    data['allow_live_execution']=True;set_account(args,data)
    args.armed=True;args.preflight=False
    called=[]
    def stream(models,v,market,**kwargs):
        model=models['ZECUSDC'];called.append(model)
        assert model.executor.c['execution_enabled'] and model.store.meta('zec_live_bound')=='1'
        assert model.store.equity('100')==100
    monkeypatch.setattr(zec,'run_stream',stream)
    assert zec.run_live(args)==0 and len(called)==1
    assert not venue.posts and not venue.cancels
