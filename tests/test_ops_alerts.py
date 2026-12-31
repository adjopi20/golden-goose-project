import json
from pathlib import Path
import sqlite3

import pytest
import requests

from utils.engine.monitoring import alerts as a
from utils.engine.monitoring import engine_alerts
from utils.engine.execution.preny_futures import FuturesExecutor
from utils.engine.state.futures import FuturesStore
from test_futures_execution import policy,intent,NOW,FakeVenue

TOKEN='123:'+('S'*24)
CHAT=42


class HTTP:
    def __init__(self,status=200,payload=None,error=None):
        self.status=status;self.payload=payload if payload is not None else {'ok':True,'result':{'message_id':3,'chat':{'id':CHAT}}}
        self.error=error;self.calls=[]
    def post(self,url,**kw):
        self.calls.append((url,kw))
        if self.error:raise self.error
        outer=self
        class Response:
            status_code=outer.status
            def json(self):return outer.payload
        return Response()


@pytest.fixture
def ledger(tmp_path,monkeypatch):
    monkeypatch.setattr('time.time',lambda:NOW/1000)
    s=FuturesStore(tmp_path/'executor.sqlite',policy());v=FakeVenue();e=FuturesExecutor(s,v,policy())
    with s.transaction():
        s.set_meta('worker_heartbeat_ms',NOW);s.set_meta('worker_armed','1');s.set_meta('worker_error','')
    target=dict(id='eth',label='ETH pilot',kind='futures_executor',path=str(s.path),expected_metadata={'owner':'binance_futures_pilot','schema':'1'},heartbeat_key='worker_heartbeat_ms',max_age_seconds=60)
    yield s,v,e,target
    s.close()


@pytest.fixture
def alerts(tmp_path):
    s=a.AlertStore(tmp_path/'alerts.sqlite','test-monitor');s.acquire_writer()
    yield s
    s.close()


def test_healthy_ledger_readonly_no_mutation(ledger):
    s,v,e,target=ledger
    before=dict(s.db.execute('SELECT key,value FROM metadata'))
    assert a.inspect_target(target,NOW)==([],True)
    assert dict(s.db.execute('SELECT key,value FROM metadata'))==before
    assert not v.posts


def test_central_notifier_reads_legacy_burst_cursor_and_order_health(ledger):
    s, v, e, target = ledger
    e.offer(intent(), NOW)
    e.cycle(NOW)
    s.db.execute("DELETE FROM metadata WHERE key='worker_heartbeat_ms'")
    s.set_meta("public_cursor", json.dumps(dict(symbol="HYPEUSDT", timestamp_ms=NOW)))
    s.db.execute("UPDATE orders SET state='UNKNOWN' WHERE role='STOP'")
    target = dict(target, adapter="burst_legacy",
                  expected_metadata=dict(target["expected_metadata"], worker_symbol="HYPEUSDT"))
    before = dict(s.db.execute("SELECT key,value FROM metadata"))
    issues, ok = engine_alerts.inspect_engine(target, NOW + 61_000)
    assert ok and {x["code"] for x in issues} == {
        "HEARTBEAT_STALE", "ORDER_UNRESOLVED", "STOP_UNCONFIRMED"}
    assert dict(s.db.execute("SELECT key,value FROM metadata")) == before


def test_central_notifier_checks_mvrv_delivery_without_copying_error_text(tmp_path):
    path = tmp_path / "signals.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
        db.executemany("INSERT INTO meta VALUES (?,?)", [
            ("monitor_contract", '{"contract":"btc-mvrv-dual-v1"}'),
            ("heartbeat", a.stamp(NOW)),
            ("last_data_date", a.stamp(NOW)[:10]),
        ])
        target = dict(path=str(path), adapter="mvrv", monitor_contract="btc-mvrv-dual-v1", max_age_seconds=300)
    assert engine_alerts.inspect_engine(target, NOW) == ([], True)
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO meta VALUES ('notification_error','private error details')")
    issues, ok = engine_alerts.inspect_engine(target, NOW)
    assert ok and {x["code"] for x in issues} == {"MVRV_DELIVERY_ERROR"}
    assert "private" not in json.dumps(issues)


def test_central_notifier_waits_for_first_heartbeat_then_reports_loss(ledger, alerts):
    s, _, _, target = ledger
    config = dict(monitor_id="test-monitor", reminder_seconds=1800)
    target = dict(target, start_when_present=True)
    s.db.execute("DELETE FROM metadata WHERE key='worker_heartbeat_ms'")
    engine_alerts.poll_target(alerts, target, NOW, config)
    assert not alerts.db.execute("SELECT 1 FROM conditions").fetchall()
    s.set_meta("worker_heartbeat_ms", NOW)
    engine_alerts.poll_target(alerts, target, NOW, config)
    engine_alerts.poll_target(alerts, target, NOW + 61_000, config)
    assert alerts.db.execute("SELECT code FROM conditions WHERE active=1").fetchone()[0] == "HEARTBEAT_STALE"


def test_missing_target_not_created(tmp_path):
    t=dict(path=str(tmp_path/'absent.sqlite'))
    issues,valid=a.inspect_target(t,NOW)
    assert not valid and issues[0]['code']=='DB_UNREADABLE' and not Path(t['path']).exists()


def test_identity_mismatch_and_stale_clock(ledger):
    s,v,e,t=ledger
    wrong=dict(t,expected_metadata={'owner':'other'})
    issues,valid=a.inspect_target(wrong,NOW);assert not valid and issues[0]['code']=='IDENTITY_MISMATCH'
    assert 'HEARTBEAT_STALE' in {x['code'] for x in a.inspect_target(t,NOW+61000)[0]}
    assert 'CLOCK_FUTURE' in {x['code'] for x in a.inspect_target(t,NOW-6000)[0]}


def test_generic_source_heartbeat_has_no_futures_schema_requirement(tmp_path):
    path=tmp_path/'source.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE metadata(key TEXT,value TEXT)')
        db.executemany('INSERT INTO metadata VALUES (?,?)',[('owner','source'),('poll',str(NOW))])
    t=dict(path=str(path),kind='heartbeat',expected_metadata={'owner':'source'},heartbeat_key='poll',max_age_seconds=180)
    assert a.inspect_target(t,NOW)==([],True)


def test_persisted_errors_are_classified_without_secret_text(ledger):
    s,v,e,t=ledger
    s.set_meta('worker_armed','0');s.set_meta('worker_error','secret-api-key-and-signed-url');s.set_meta('entries_blocked','raw-private-details')
    issues,valid=a.inspect_target(t,NOW)
    assert valid and {x['code'] for x in issues}=={'EXECUTOR_DISARMED','WORKER_ERROR','ENTRIES_BLOCKED'}
    assert 'secret-api' not in json.dumps(issues) and 'raw-private' not in json.dumps(issues)


def test_unconfirmed_stop_unknown_order_and_missed_deadline(ledger):
    s,v,e,t=ledger;e.offer(intent(),NOW);e.cycle(NOW)
    s.db.execute("UPDATE orders SET state='UNKNOWN',error='private details' WHERE role='STOP'")
    issues,_=a.inspect_target(t,NOW)
    assert {'STOP_UNCONFIRMED','ORDER_UNRESOLVED'} <= {x['code'] for x in issues}
    plan=json.loads(s.active()['plan']);plan['force_exit_ms']=NOW-15001
    s.db.execute('UPDATE sessions SET plan=?',(json.dumps(plan),))
    assert 'DEADLINE_UNRESOLVED' in {x['code'] for x in a.inspect_target(t,NOW)[0]}


def test_terminal_finished_stop_is_not_misreported_unprotected(ledger):
    s,v,e,t=ledger;e.offer(intent(),NOW);e.cycle(NOW)
    s.db.execute("UPDATE orders SET state='FINISHED' WHERE role='STOP'")
    assert 'STOP_UNCONFIRMED' not in {x['code'] for x in a.inspect_target(t,NOW)[0]}


def observe(s,t,issues,now,valid=True):s.observe(t,issues,valid,now,1800000,'test-monitor')


def test_transient_error_is_debounced_then_deduped_and_reminded(alerts,ledger):
    t=ledger[-1];i=[a.issue('ORDER_UNRESOLVED','Check order',30)]
    observe(alerts,t,i,NOW);observe(alerts,t,i,NOW+29000)
    assert alerts.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0]==0
    observe(alerts,t,i,NOW+30000);observe(alerts,t,i,NOW+40000)
    assert alerts.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0]==1
    observe(alerts,t,i,NOW+1830000)
    assert alerts.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0]==2


def test_handled_transient_is_quiet(alerts,ledger):
    t=ledger[-1];observe(alerts,t,[a.issue('WORKER_ERROR','temporary',60)],NOW)
    observe(alerts,t,[],NOW+30000)
    assert alerts.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0]==0


def test_failed_read_never_clears_prior_unresolved_condition(alerts,ledger):
    t=ledger[-1];observe(alerts,t,[a.issue('ENTRIES_BLOCKED','blocked')],NOW)
    observe(alerts,t,[a.issue('DB_UNREADABLE','unreadable',30)],NOW+10000,False)
    assert alerts.db.execute("SELECT active FROM conditions WHERE code='ENTRIES_BLOCKED'").fetchone()[0]==1
    assert not alerts.db.execute("SELECT 1 FROM outbox WHERE kind='RECOVERY'").fetchone()


def test_recovery_sent_once_and_supersedes_undelivered_alarm(alerts,ledger):
    t=ledger[-1];observe(alerts,t,[a.issue('ENTRIES_BLOCKED','blocked')],NOW)
    observe(alerts,t,[],NOW+1000);observe(alerts,t,[],NOW+2000)
    http=HTTP();assert alerts.deliver_one(http,TOKEN,CHAT,NOW+2000)
    assert len(http.calls)==1 and 'RECOVERY' in http.calls[0][1]['json']['text']
    assert alerts.db.execute("SELECT status FROM outbox WHERE kind='OPEN'").fetchone()[0]=='SUPERSEDED'
    assert not alerts.deliver_one(http,TOKEN,CHAT,NOW+3000)


def test_outbox_failure_retained_rate_limit_global_and_success_recovers(alerts,ledger):
    t=ledger[-1];observe(alerts,t,[a.issue('A','first'),a.issue('B','second')],NOW)
    bad=HTTP(status=429,payload={'ok':False,'description':TOKEN,'parameters':{'retry_after':120}})
    assert not alerts.deliver_one(bad,TOKEN,CHAT,NOW)
    assert not alerts.deliver_one(bad,TOKEN,CHAT,NOW+119000) and len(bad.calls)==1
    assert alerts.db.execute("SELECT COUNT(*) FROM outbox WHERE status='PENDING'").fetchone()[0]==2
    good=HTTP();assert alerts.deliver_one(good,TOKEN,CHAT,NOW+120000)
    assert dict(alerts.db.execute('SELECT key,value FROM metadata'))['delivery_error']==''


def test_pending_outbox_survives_restart_and_has_single_writer(alerts,ledger):
    t=ledger[-1];observe(alerts,t,[a.issue('ENTRIES_BLOCKED','blocked')],NOW)
    path=alerts.path
    second=a.AlertStore(path,'test-monitor')
    with pytest.raises((OSError,IOError)):second.acquire_writer()
    second.close()
    alerts.writer_lock.close();alerts.writer_lock=None
    other=a.AlertStore(path,'test-monitor');other.acquire_writer()
    try:
        assert other.deliver_one(HTTP(),TOKEN,CHAT,NOW+1)
        assert not other.deliver_one(HTTP(),TOKEN,CHAT,NOW+2)
    finally:other.close()


def test_cannot_use_trading_db_for_alert_state(ledger):
    s,v,e,t=ledger
    with pytest.raises(ValueError,match='identity'):a.AlertStore(s.path,'test-monitor')
    assert dict(s.db.execute('SELECT key,value FROM metadata'))['owner']=='binance_futures_pilot'


@pytest.mark.parametrize('status,payload',[(401,{'ok':False,'description':TOKEN}),(200,{'ok':False}),
    (200,{'ok':True,'result':{'message_id':4,'chat':{'id':99}}}),(302,{}),(200,[])])
def test_telegram_rejection_and_wrong_recipient_redacted(status,payload):
    with pytest.raises(a.DeliveryError) as e:a.send_telegram(HTTP(status,payload),TOKEN,CHAT,'Test')
    assert TOKEN not in str(e.value) and 'https:' not in str(e.value)


def test_telegram_network_exception_redacted_and_no_automatic_retry():
    http=HTTP(error=requests.Timeout('https://api.telegram.org/bot'+TOKEN))
    with pytest.raises(a.DeliveryError) as e:a.send_telegram(http,TOKEN,CHAT,'Test')
    assert TOKEN not in str(e.value) and len(http.calls)==1


def test_telegram_request_is_plain_and_disallows_redirects():
    http=HTTP();assert a.send_telegram(http,TOKEN,CHAT,'TEST no orders')==3
    _,kw=http.calls[0]
    assert kw['allow_redirects'] is False and 'parse_mode' not in kw['json'] and kw['json']['chat_id']==CHAT


def test_test_action_sends_only_test_without_ledger_access(monkeypatch,capsys):
    monkeypatch.setenv('TELEGRAM_ENABLED','true');monkeypatch.setenv('TELEGRAM_BOT_TOKEN',TOKEN);monkeypatch.setenv('TELEGRAM_CHAT_ID',str(CHAT))
    http=HTTP();http.close=lambda:None
    monkeypatch.setattr(requests,'Session',lambda:http)
    monkeypatch.setattr(a,'AlertStore',lambda *args:pytest.fail('No state DB for TEST'))
    monkeypatch.setattr(a,'load_config',lambda *args:pytest.fail('No target config read for TEST'))
    monkeypatch.setattr('sys.argv',['alerts','--config','unused','--action','test'])
    assert a.main()==0
    assert json.loads(capsys.readouterr().out)['telegram_api_accepted'] and 'TEST' in http.calls[0][1]['json']['text']


def test_alert_health_freshness_and_delivery_error(alerts):
    alerts.set_meta('heartbeat_ms',NOW)
    assert a.health(alerts.path,NOW)
    assert not a.health(alerts.path,NOW+90000)
    alerts.set_meta('delivery_error','telegram_transport_or_json')
    assert not a.health(alerts.path,NOW)


def test_deploy_is_readonly_observer_no_order_keys_or_socket():
    root=Path(__file__).resolve().parents[1]
    config=a.load_config(root/'model_development/models/trend_following_preny_profile_15m/legacy/deploy/pilot.alerts.json')
    assert len(config['targets'])==2
    compose=(root/'model_development/models/trend_following_preny_profile_15m/legacy/deploy/pilot.alerts.yaml').read_text()
    assert '/observed/executor:ro' in compose and '/observed/strategy:ro' in compose
    assert 'BINANCE_API_KEY' not in compose and 'docker.sock' not in compose and 'key.pem' not in compose
    assert 'timeout: 15s' in compose and 'cpus: 0.1' in compose
    context=(root/'utils/engine/deploy/Dockerfile.alerts.dockerignore').read_text()
    assert 'adapters' not in context and 'bitcoin_onchain' not in context


def test_discover_private_chats_without_consuming_or_printing_messages():
    http=HTTP();payloads=iter([{'is_bot':True},{'url':''},[
        {'message':{'text':'PRIVATE MESSAGE','chat':{'id':42,'type':'private'}}},
        {'message':{'chat':{'id':99,'type':'group'}}}]])
    post=http.post
    def next_response(url,**kw):
        http.payload={'ok':True,'result':next(payloads)}
        return post(url,**kw)
    http.post=next_response
    result=a.discover(http,TOKEN)
    assert result['private_chat_ids']==[42] and result['updates_acknowledged'] is False
    assert 'PRIVATE MESSAGE' not in json.dumps(result)
    assert all('offset' not in kw['json'] for _,kw in http.calls)


def test_discover_does_not_remove_existing_webhook():
    http=HTTP();responses=iter([{'is_bot':True},{'url':'https://private.example'}]);post=http.post
    def next_response(url,**kw):
        http.payload={'ok':True,'result':next(responses)};return post(url,**kw)
    http.post=next_response
    with pytest.raises(ValueError,match='NOT removed'):a.discover(http,TOKEN)
    assert len(http.calls)==2


def test_missing_credentials_do_not_read_secret_files(monkeypatch):
    monkeypatch.setenv('TELEGRAM_ENABLED','true');monkeypatch.delenv('TELEGRAM_BOT_TOKEN',raising=False)
    with pytest.raises(ValueError,match='token'):a.credentials()


def test_recurrence_does_not_deliver_old_recovery_or_old_alarm(alerts,ledger):
    t=ledger[-1];bad=[a.issue('ENTRIES_BLOCKED','blocked')]
    observe(alerts,t,bad,NOW);observe(alerts,t,[],NOW+1000)
    observe(alerts,t,bad,NOW+2000)
    http=HTTP();assert alerts.deliver_one(http,TOKEN,CHAT,NOW+3000)
    text=http.calls[0][1]['json']['text']
    assert 'CRITICAL' in text and a.stamp(NOW+2000) in text
    assert alerts.db.execute("SELECT COUNT(*) FROM outbox WHERE status='SUPERSEDED'").fetchone()[0]==2
    assert not alerts.deliver_one(http,TOKEN,CHAT,NOW+4000)


@pytest.mark.parametrize('action',['health','status'])
def test_health_status_do_not_import_http_stack(alerts,action):
    import subprocess
    import sys
    import time
    alerts.set_meta('heartbeat_ms',int(time.time()*1000))
    script='''
import importlib.abc,runpy,sys
class NoHTTP(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in ('requests','urllib3'):
            raise AssertionError('Health/status must not import HTTP stack')
sys.meta_path.insert(0,NoHTTP())
database,action=sys.argv[1:]
sys.argv=['ops_alerts','--config','unused','--database',database,'--action',action]
runpy.run_module('utils.engine.monitoring.alerts',run_name='__main__')
'''
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run([sys.executable,'-B','-c',script,str(alerts.path),action],cwd=root,
                          capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stderr


def test_status_before_first_start_is_explicit_and_does_not_create_db(tmp_path,monkeypatch,capsys):
    path=tmp_path/'not-created-yet.sqlite'
    monkeypatch.setattr('sys.argv',['alerts','--config','unused','--database',str(path),'--action','status'])
    assert a.main()==0
    assert json.loads(capsys.readouterr().out)['status']=='starting'
    assert not path.exists() and not a.health(path,NOW)

def test_performance_alerts_use_closed_horizon_and_distinct_heading(ledger, alerts):
    s, _, _, target = ledger
    target = dict(target, performance_contract="test-burst")
    s.set_meta("strategy_contract", "test-burst")
    profiles = {"test-burst": dict(minimum_closed_trades=2, simulations=500, p99={
        "drawdown": [.02, .07],
        "loss_streak": [1, 1],
    })}
    config = dict(monitor_id="test-monitor", reminder_seconds=1800)
    s.audit("trade_closed", dict(net_pnl="-5", plan=dict(equity_before_entry="100")))
    engine_alerts.poll_target(alerts, target, NOW, config, profiles)
    assert not alerts.db.execute("SELECT 1 FROM outbox").fetchall()
    s.audit("trade_closed", dict(net_pnl="-4.75", plan=dict(equity_before_entry="95")))
    engine_alerts.poll_target(alerts, target, NOW, config, profiles)
    rows = alerts.db.execute("SELECT text FROM outbox ORDER BY id").fetchall()
    assert len(rows) == 1 and rows[0][0].startswith(engine_alerts.PERFORMANCE)
    assert "9.75%" in rows[0][0] and rows[0][0].count("· P99") == 2
    assert "Kerugian net kumulatif" not in rows[0][0]


def performance_target(ledger, horizon=20, minimum=2, **limits):
    s, _, _, target = ledger
    s.set_meta("strategy_contract", "test-burst")
    target = dict(target, performance_contract="test-burst")
    profile = dict(minimum_closed_trades=minimum, simulations=500, p99={
        key: [limits.get(key, default)] * horizon for key, default in
        (("drawdown", .5), ("loss_streak", 10))
    })
    return target, profile


def closed_return(store, pnl, equity=100):
    store.audit("trade_closed", dict(net_pnl=str(pnl), plan=dict(equity_before_entry=str(equity))))


def test_initiative_profile_excludes_prechange_positions(ledger):
    store = ledger[0]
    target, profile = performance_target(ledger, drawdown=.08)
    profile["initiative_only"] = dict(profile)
    closed_return(store, -10)
    closed_return(store, -10)
    assert engine_alerts.performance_alerts(target, profile)
    for setup in ("one", "two"):
        store.audit("confirmation_filters", dict(setup_id=setup, require_initiative=True, passed=True))
        store.audit("trade_closed", dict(setup_id=setup, net_pnl="-5", plan=dict(equity_before_entry="100")))
        if setup == "one":
            closed_return(store, -10)
            assert engine_alerts.performance_alerts(target, profile) == []
    alert, = engine_alerts.performance_alerts(target, profile)
    assert "9.75%" in alert["detail"]


def test_current_drawdown_recovers_even_though_historical_max_stays_high(ledger):
    s = ledger[0]
    target, profile = performance_target(ledger, drawdown=.08)
    closed_return(s, 20)
    closed_return(s, -10)
    alert, = engine_alerts.performance_alerts(target, profile)
    assert alert["detail"].count("· P99") == 1 and "Drawdown saat ini" in alert["detail"]
    # 1 -> 1.2 -> 1.08 -> 1.134; current DD 5.5%, historical max DD 10%.
    closed_return(s, 5)
    assert engine_alerts.performance_alerts(target, profile) == []


def test_active_losing_streak_recovers_after_a_win(ledger):
    s = ledger[0]
    target, profile = performance_target(ledger, loss_streak=2)
    for _ in range(3):
        closed_return(s, -1)
    alert, = engine_alerts.performance_alerts(target, profile)
    assert alert["detail"].count("· P99") == 1 and "Rangkaian rugi aktif 3.00" in alert["detail"]
    closed_return(s, 1)
    assert engine_alerts.performance_alerts(target, profile) == []


def test_partial_recovery_keeps_only_metrics_still_above_p99(ledger):
    s = ledger[0]
    target, profile = performance_target(ledger, drawdown=.05, loss_streak=1)
    closed_return(s, -10)
    closed_return(s, -10)
    alert, = engine_alerts.performance_alerts(target, profile)
    assert alert["detail"].count("· P99") == 2
    closed_return(s, 1)
    alert, = engine_alerts.performance_alerts(target, profile)
    assert alert["detail"].count("· P99") == 1 and "Rangkaian rugi" not in alert["detail"]
    closed_return(s, 30)
    assert engine_alerts.performance_alerts(target, profile) == []


def test_performance_equality_and_recent_source_length_window(ledger):
    s = ledger[0]
    target, profile = performance_target(ledger, horizon=2, drawdown=.1, loss_streak=1)
    closed_return(s, -90)
    closed_return(s, 0)
    closed_return(s, -10)
    # The first loss is outside the two-trade horizon; equality never alerts.
    assert engine_alerts.performance_alerts(target, profile) == []


def test_p99_has_no_mean_fallback_and_failed_reads_do_not_recover(ledger, alerts):
    s = ledger[0]
    target, profile = performance_target(ledger, drawdown=.01)
    config = dict(monitor_id="test-monitor", reminder_seconds=1800)
    closed_return(s, -2)
    closed_return(s, -2)
    engine_alerts.poll_target(alerts, target, NOW, config, {"test-burst": profile})
    del profile["p99"]
    profile["bands"] = {"drawdown": [[0, 0]] * 20}
    engine_alerts.poll_target(alerts, target, NOW+1000, config, {"test-burst": profile})
    assert alerts.db.execute("SELECT active FROM conditions WHERE code='UNDERPERFORMANCE_P99'").fetchone()[0] == 1
    assert not alerts.db.execute("SELECT 1 FROM outbox WHERE kind='RECOVERY'").fetchone()


def test_grouped_p99_reminder_uses_delivery_time_and_current_detail(ledger, alerts):
    target = dict(ledger[-1], id="eth-p99")
    day = 86_400_000
    def observe(detail, now):
        engine_alerts.observe_p99(alerts, target, a.issue("UNDERPERFORMANCE_P99", detail), now, "test-monitor")
    observe("streak 11", NOW)
    assert alerts.deliver_one(HTTP(), TOKEN, CHAT, NOW+1000)
    observe("streak 12", NOW+day)
    assert alerts.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 1
    observe("streak 12", NOW+day+1000)
    rows = alerts.db.execute("SELECT text FROM outbox ORDER BY id").fetchall()
    assert len(rows) == 2 and "streak 12" in rows[-1][0]
    assert alerts.deliver_one(HTTP(), TOKEN, CHAT, NOW+day+1000)
    engine_alerts.observe_p99(alerts, target, None, NOW+day+2000, "test-monitor")
    assert alerts.deliver_one(HTTP(), TOKEN, CHAT, NOW+day+2000)
    engine_alerts.observe_p99(alerts, target, None, NOW+day+3000, "test-monitor")
    observe("streak 11", NOW+day+4000)
    # Recovery is not rate limited, but a new breach cannot bypass the warning cooldown.
    assert alerts.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 3
    observe("streak 13", NOW+2*day+1000)
    assert alerts.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 4


def test_net_loss_no_longer_triggers_or_prevents_recovery(ledger, alerts):
    s = ledger[0]
    target, profile = performance_target(ledger, drawdown=.1)
    # A retained historical net-loss band must have no effect on the notifier.
    profile["p99"]["net_loss"] = [0] * 20
    config = dict(monitor_id="test-monitor", reminder_seconds=1800)
    closed_return(s, -10)
    closed_return(s, -10)
    engine_alerts.poll_target(alerts, target, NOW, config, {"test-burst": profile})
    closed_return(s, 20)
    # Equity is still below its start (0.972), but current DD is within P99.
    engine_alerts.poll_target(alerts, target, NOW+1000, config, {"test-burst": profile})
    engine_alerts.poll_target(alerts, target, NOW+2000, config, {"test-burst": profile})
    rows = alerts.db.execute("SELECT kind,text FROM outbox ORDER BY id").fetchall()
    assert [row["kind"] for row in rows] == ["OPEN", "RECOVERY"]
    assert "Kerugian net kumulatif" not in rows[0]["text"]
    assert engine_alerts.performance_alerts(target, profile) == []


def test_p99_delivery_outage_keeps_one_pending_warning_with_fresh_metrics(ledger, alerts):
    target = dict(ledger[-1], id="eth-p99")
    for offset, detail in [(0, "both metrics"), (86_400_000, "only drawdown"), (172_800_000, "only drawdown")]:
        engine_alerts.observe_p99(alerts, target, a.issue("UNDERPERFORMANCE_P99", detail), NOW+offset, "test-monitor")
    rows = alerts.db.execute("SELECT text FROM outbox").fetchall()
    assert len(rows) == 1 and "only drawdown" in rows[0][0] and "both metrics" not in rows[0][0]


def test_p99_migration_retires_legacy_metric_alerts_without_false_recovery(ledger, alerts):
    target = dict(ledger[-1], id="eth-performance")
    alerts.observe(target, [a.issue(code, "old mean breach") for code in
                           ("NET_LOSS", "DRAWDOWN", "LOSS_STREAK")], True, NOW, 86_400_000, "test-monitor")
    # A delivered legacy warning counts toward the same model's daily limit.
    assert alerts.deliver_one(HTTP(), TOKEN, CHAT, NOW)
    target = dict(target, id="eth-p99")
    engine_alerts.observe_p99(alerts, target, a.issue("UNDERPERFORMANCE_P99", "new policy"), NOW+1000, "test-monitor")
    assert not alerts.db.execute("SELECT 1 FROM outbox WHERE kind='RECOVERY'").fetchone()
    assert not alerts.db.execute("SELECT 1 FROM outbox WHERE status='PENDING'").fetchone()
    assert alerts.db.execute("SELECT COUNT(*) FROM conditions WHERE active=1").fetchone()[0] == 1
    engine_alerts.observe_p99(alerts, target, a.issue("UNDERPERFORMANCE_P99", "new policy"), NOW+86_400_000, "test-monitor")
    assert alerts.db.execute("SELECT COUNT(*) FROM outbox WHERE status='PENDING'").fetchone()[0] == 1


def test_broker_archive_links_fills_and_does_not_adopt_external_orders(ledger, tmp_path):
    from contextlib import closing
    from utils.engine.monitoring.binance_audit import capture, compare_journals

    s, venue, engine, _ = ledger
    engine.offer(intent(), NOW)
    engine.cycle(NOW)
    fill, = venue.fills
    external = dict(fill, id=9999, orderId=9999, commission=".00001")
    changed = dict(fill, commission=".50")

    class ReadOnly:
        _key = venue._key
        def load_credentials(self):
            pass
        def get(self, path, **_params):
            return [changed, external] if path.endswith("userTrades") else []

    with closing(sqlite3.connect(tmp_path / "broker.sqlite")) as db:
        db.executescript("""CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE events(kind TEXT,symbol TEXT,native_id TEXT,payload TEXT,observed_ms INTEGER,
            PRIMARY KEY(kind,symbol,native_id,payload))""")
        capture(db, ReadOnly(), ["ETHUSDC"], NOW - 1000, NOW)
        capture(db, ReadOnly(), ["ETHUSDC"], NOW - 1000, NOW + 1)
        report = {r["status"]: r for r in compare_journals(db, [s.path])}
        assert report["fill_mismatch"]["differences"] == ["commission"]
        assert report["unattributed"]["linked_order"] is None
        assert db.execute("SELECT COUNT(*) FROM events WHERE kind='trade'").fetchone()[0] == 2
        assert s.db.execute("SELECT COUNT(*) FROM fills").fetchone()[0] == 1


def test_audit_heartbeat_alive_with_stale_capture_and_gap_recovery(tmp_path):
    from contextlib import closing
    from utils.engine.adapters.binance_rest_budget import RestDeferred
    from utils.engine.monitoring.alerts import inspect_target
    from utils.engine.monitoring.binance_audit import DAY, capture

    path = tmp_path / "audit.sqlite"
    since = NOW - 7 * DAY
    bounds = []

    class ReadOnly:
        _key = "test-only"
        fail = False

        def load_credentials(self):
            pass

        def get(self, endpoint, **params):
            if "startTime" in params:
                bounds.append(params["startTime"])
            if self.fail and endpoint.endswith("openAlgoOrders"):
                raise RestDeferred("weight_budget", 1)
            return []

    client = ReadOnly()
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE events(kind TEXT,symbol TEXT,native_id TEXT,payload TEXT,observed_ms INTEGER,
            PRIMARY KEY(kind,symbol,native_id,payload));""")
        capture(db, client, ["ETHUSDC"], since, NOW)
        bounds.clear()
        now = NOW + 9 * 60_000
        with db:
            db.execute("INSERT INTO metadata VALUES ('process_heartbeat_ms',?)", (now,))
        client.fail = True
        with pytest.raises(RestDeferred):
            capture(db, client, ["ETHUSDC"], since, now)
        assert min(bounds) == NOW - 10 * 60_000
        assert int(dict(db.execute("SELECT * FROM metadata"))["coverage_through_ms"]) == NOW
        target = dict(path=path, kind="heartbeat", expected_metadata={"owner": "binance_broker_audit"},
                      heartbeat_key="process_heartbeat_ms", max_age_seconds=90,
                      freshness_key="coverage_through_ms", freshness_max_age_seconds=300)
        issues, readable = inspect_target(target, now)
        assert readable and [i["code"] for i in issues] == ["CAPTURE_STALE"]
        client.fail = False
        bounds.clear()
        capture(db, client, ["ETHUSDC"], since, NOW + DAY)
        assert min(bounds) == NOW - 3 * DAY
        assert int(dict(db.execute("SELECT * FROM metadata"))["coverage_through_ms"]) == NOW + DAY


def test_flat_reconciliation_pending_alert_requires_fresh_same_session_evidence(ledger):
    s,v,e,t=ledger
    e.offer(intent(),NOW)
    e.cycle(NOW)
    s.db.execute("UPDATE orders SET state='EXPIRED' WHERE role='STOP'")
    plan=json.loads(s.active()['plan'])
    plan['force_exit_ms']=NOW-15001
    s.db.execute('UPDATE sessions SET plan=?',(json.dumps(plan),))
    s.set_meta('external_reconciliation_pending','external_history_missing_known_fills')
    key=s.active()['session']
    for session, observed, expected_flat in [(key,NOW,True),(key,NOW-31000,False),('other',NOW,False)]:
        s.set_meta('reconciliation_flat',json.dumps(dict(session_id=session,observed_ms=observed)))
        issues,valid=a.inspect_target(t,NOW)
        assert valid
        by_code={row['code']:row for row in issues}
        assert 'RECONCILIATION_PENDING' in by_code
        assert ('STOP_UNCONFIRMED' not in by_code)==expected_flat
        assert ('exchange flat' in by_code['DEADLINE_UNRESOLVED']['detail'])==expected_flat
    s.db.execute("UPDATE sessions SET state='CLOSED'")
    s.db.execute("DELETE FROM metadata WHERE key IN ('external_reconciliation_pending','reconciliation_flat')")
    assert not a.inspect_target(t,NOW)[0]
