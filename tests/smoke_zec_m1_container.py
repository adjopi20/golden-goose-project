"""Explicit local Docker smoke for a published, disarmed ZEC image. No broker keys."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import time
import uuid

DB = "burst_zecusdc_24h_b_5m10m_rm_e24_baseline.sqlite"
PUBLISH = """
import asyncio,json,time
from pathlib import Path
from utils.engine.collectors.market_data.store import DataStore
from utils.engine.collectors.market_data.collector import Collector
from utils.engine.collectors.market_data.broker import connect,initialize,flush_outbox
async def main():
    nc=await connect('nats://broker:4222')
    store=DataStore(Path('/data/synthetic-collector.sqlite'),'binance',environment='local-dev')
    try:
        await initialize(nc.jetstream())
        collector=Collector(store,{'ZECUSDC':'ZECUSDC'})
        state=collector.market.state('ZECUSDC')
        previous=state['cursor']['agg_trade_id'] if state else 0
        now=int(time.time()*1000)
        collector.consume('ZECUSDC',[dict(symbol='ZECUSDC',timestamp_ms=now,agg_trade_id=previous+1,price=1000.,quantity=1.,buy=True)],now)
        await flush_outbox(store,nc.jetstream())
        print(json.dumps(dict(published_id=previous+1)))
    finally:store.close();await nc.close()
asyncio.run(main())
"""
SNAPSHOT = """
import json,sqlite3
from contextlib import closing
from pathlib import Path
with closing(sqlite3.connect(Path('/data/"""+DB+"""').as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
    meta=dict(db.execute('SELECT key,value FROM metadata'))
    counts={t:db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ['orders','fills','funding','sessions']}
    print(json.dumps(dict(meta={k:meta.get(k) for k in ['worker_heartbeat_ms','worker_armed','worker_symbol','strategy_contract','worker_error','zec_feed_heartbeat_ms','public_cursor','burst_consumer_id','complete_from_ms']},counts=counts)))
"""


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image',required=True)
    parser.add_argument('--commit',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(argv)
    if not re.fullmatch('[0-9a-f]{40}',args.commit):parser.error('Full published SHA required')
    root=Path(__file__).resolve().parents[1]
    out=args.output.resolve()
    if not out.is_relative_to((root/'model_development/models/burst_breakout/runs').resolve()):
        parser.error('Output must stay under the Burst model runs directory')
    out.mkdir(parents=True,exist_ok=False)
    run='gg-zm1-'+uuid.uuid4().hex[:10]
    broker,worker,publisher,probe=[run+'-'+x for x in ['broker','worker','publisher','probe']]
    network=run+'-net';volumes=[run+'-broker-data',run+'-state']
    result=dict(test='local_synthetic_only',run_id=run,commit=args.commit,image=args.image,
                started_utc=datetime.now(timezone.utc).isoformat(),checks=[],status='RUNNING',harness_sha256=__import__('hashlib').sha256(Path(__file__).read_bytes()).hexdigest())
    log=(out/'commands.log').open('w',encoding='utf-8')

    def command(parts,*,check=True,record=True,timeout=90):
        r=subprocess.run(['docker',*map(str,parts)],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
        if record:
            log.write(json.dumps(dict(command=list(map(str,parts)),exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr))+'\n');log.flush()
        if check and r.returncode:raise RuntimeError('Docker command failed: '+str(parts[:3])+'; '+r.stderr[-600:])
        return r

    def mark(name,data=True):
        result['checks'].append(dict(name=name,result=data));print(name,flush=True)
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')

    def one_shot(code,*,network_name='none',name=probe,read_only_volume=False):
        return command(['run','--rm','--name',name,'--network',network_name,'--read-only','--tmpfs','/tmp:rw,nosuid,size=32m,mode=1777','--cap-drop','ALL','--security-opt','no-new-privileges:true','--mount','type=volume,source='+volumes[1]+',target=/data'+(',readonly' if read_only_volume else ''), '--entrypoint','python',args.image,'-B','-c',code],timeout=40)

    def snapshot():
        return json.loads(command(['exec',worker,'python','-B','-c',SNAPSHOT],timeout=10).stdout)

    def wait_for(fn,seconds=40):
        end=time.monotonic()+seconds;last=None
        while time.monotonic()<end:
            try:
                last=fn()
                if last:return last
            except (RuntimeError,json.JSONDecodeError):pass
            time.sleep(1)
        raise RuntimeError('Smoke wait expired; inspect scoped container logs')

    def publish():
        return json.loads(one_shot(PUBLISH,network_name=network,name=publisher).stdout)['published_id']

    def captured(state):
        return json.loads(state['meta']['public_cursor'] or '{}').get('agg_trade_id',0)

    try:
        image=json.loads(command(['image','inspect',args.image],record=False).stdout)[0]
        assert image['Config']['Labels']['org.opencontainers.image.revision']==args.commit
        result['image_id']=image['Id'];result['repo_digests']=image.get('RepoDigests',[])
        command(['network','create','--internal','--label','golden-goose.test='+run,network])
        for volume in volumes:command(['volume','create','--label','golden-goose.test='+run,volume])
        # Initializing these empty test volumes from /data preserves the image UID1000 owner.
        for volume in volumes:
            command(['run','--rm','--network','none','--mount','type=volume,source='+volume+',target=/data','--entrypoint','python',args.image,'-B','-c','from pathlib import Path; import os; assert os.getuid()==1000; Path("/data/probe").write_text("synthetic"); Path("/data/probe").unlink()'])
        check=one_shot("from pathlib import Path; from live_trading.live_model import verify_release; from live_trading.live_model.burst_breakout.zecusdc.strategy import Strategy; assert Path('/conformance-passed').is_file(); assert len(verify_release()['models'])>=12; assert Strategy.model_config()['position_sizing'] is None; assert not Strategy.execution_config(100)['execution_enabled']; print('verified')")
        assert 'verified' in check.stdout;mark('image_revision_nonroot_pins_and_conformance_stamp')
        denied=command(['run','--rm','--network','none','--entrypoint','python',args.image,'-B','-m','live_trading.live_model.burst_breakout.zecusdc.strategy','--armed'],check=False)
        assert denied.returncode!=0;mark('arming_rejected')
        root=Path(__file__).resolve().parents[1]
        config=(root/'utils/engine/deploy/market_feed/compose.yaml').read_text()
        nats_image=re.search(r'image:\s*(nats:\S+)',config).group(1)
        command(['pull',nats_image],timeout=180)
        command(['run','-d','--name',broker,'--network',network,'--network-alias','broker','--user','1000:1000','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--mount','type=volume,source='+volumes[0]+',target=/data',nats_image,'-js','-sd','/data','-m','8222'])
        wait_for(lambda:command(['exec',broker,'wget','-q','-O','/dev/null','http://127.0.0.1:8222/healthz'],check=False).returncode==0)
        publish()
        settings=out/'account.synthetic.json';settings.write_text(json.dumps(dict(allocation_usdc='100',expected_account_uid='12345'))+'\n')
        command(['run','-d','--name',worker,'--network',network,'--read-only','--tmpfs','/tmp:rw,nosuid,size=32m,mode=1777','--cap-drop','ALL','--security-opt','no-new-privileges:true','--stop-timeout','10','--mount','type=volume,source='+volumes[1]+',target=/data','--mount','type=bind,source='+str(settings)+',target=/run/settings/account.json,readonly','--entrypoint','python',args.image,'-B','-m','live_trading.live_model.burst_breakout.zecusdc.strategy','--worker','--database','/data/'+DB,'--account-settings','/run/settings/account.json','--market-nats-url','nats://broker:4222','--duration','240'])
        wait_for(lambda:snapshot()['meta']['worker_heartbeat_ms'])
        target=publish()
        first=wait_for(lambda:s if captured(s:=snapshot())>=target and s['meta']['zec_feed_heartbeat_ms'] else None)
        assert first['meta']['worker_armed']=='0' and all(v==0 for v in first['counts'].values())
        mark('collector_native_batch_to_jetstream_to_disarmed_worker',first)
        # Explicitly capture the expected lease refusal rather than treating it as a command failure.
        refusal=command(['run','--rm','--name',probe,'--network','none','--mount','type=volume,source='+volumes[1]+',target=/data','--entrypoint','python',args.image,'-B','-c',"from pathlib import Path; from live_trading.live_model.burst_breakout.zecusdc.strategy import create_model,Strategy; from utils.engine.execution.burst_futures import BurstFuturesOrders; create_model(Path('/data/'+Strategy.DATABASE),BurstFuturesOrders(execution_enabled=False),allocation=100,expected_account_uid=12345)"],check=False)
        assert refusal.returncode!=0 and any(x in (refusal.stderr+refusal.stdout).lower() for x in ['writer','lock'])
        mark('second_writer_refused')
        command(['stop','--time','10',worker]);state=json.loads(command(['inspect',worker],record=False).stdout)[0]['State'];assert state['ExitCode']==0
        command(['start',worker]);target=publish()
        restarted=wait_for(lambda:s if captured(s:=snapshot())>=target else None)
        assert restarted['meta']['burst_consumer_id']==first['meta']['burst_consumer_id']
        assert restarted['meta']['complete_from_ms']==first['meta']['complete_from_ms']
        mark('sigterm_graceful_restart_cursor_and_writer_lease_retained')
        heartbeat=int(restarted['meta']['worker_heartbeat_ms']);command(['stop','--time','10',broker])
        time.sleep(35)
        outage=snapshot();assert int(outage['meta']['worker_heartbeat_ms'])>heartbeat
        assert outage['meta']['zec_feed_heartbeat_ms']==restarted['meta']['zec_feed_heartbeat_ms']
        mark('worker_heartbeat_continues_through_real_broker_outage',outage)
        command(['start',broker]);wait_for(lambda:command(['exec',broker,'wget','-q','-O','/dev/null','http://127.0.0.1:8222/healthz'],check=False).returncode==0)
        target=publish();recovered=wait_for(lambda:s if captured(s:=snapshot())>=target else None)
        assert all(v==0 for v in recovered['counts'].values());mark('broker_recovery_no_orders_fills_or_funding',recovered)
        command(['exec',worker,'python','-B','-c',"import sqlite3; from contextlib import closing; from pathlib import Path;\nwith closing(sqlite3.connect(Path('/data/"+DB+"').as_uri()+'?mode=ro',uri=True)) as source, closing(sqlite3.connect('/tmp/synthetic-evidence.sqlite')) as target: source.backup(target)"])
        # Docker archive/cp may not expose tmpfs; exec streams the synthetic backup bytes.
        with (out/'synthetic-evidence.sqlite').open('wb') as handle:
            exported=subprocess.run(['docker','exec',worker,'cat','/tmp/synthetic-evidence.sqlite'],stdout=handle,stderr=subprocess.PIPE,timeout=15)
        assert exported.returncode==0 and (out/'synthetic-evidence.sqlite').read_bytes().startswith(b'SQLite format 3')
        config=json.loads((root/'live_trading/deploy/zecusdc-m1-alerts.json').read_bytes())
        targets=[dict(t,path='/data/'+DB) for t in config['targets'][-2:]]
        watcher_code="""
import json,time
from utils.engine.monitoring import alerts,engine_alerts
now=int(time.time()*1000)
targets=json.loads(TARGETS_JSON)
watcher=alerts.AlertStore('/tmp/watch.sqlite','synthetic-zec-monitor')
try:
    for t in targets:
        assert engine_alerts.inspect_engine(t,now)==([],True)
        engine_alerts.poll_target(watcher,t,now,dict(monitor_id='synthetic-zec-monitor',reminder_seconds=1800))
        engine_alerts.poll_target(watcher,t,now+91_000,dict(monitor_id='synthetic-zec-monitor',reminder_seconds=1800))
    assert watcher.db.execute("SELECT COUNT(*) FROM conditions WHERE active=1 AND code='HEARTBEAT_STALE'").fetchone()[0]==2
    print('readonly_monitor_and_durable_outbox_verified_no_delivery')
finally:watcher.close()
""".replace('TARGETS_JSON',repr(json.dumps(targets)))
        assert 'verified_no_delivery' in one_shot(watcher_code,read_only_volume=True).stdout
        mark('readonly_notifier_process_feed_conditions_and_outbox_no_telegram')
        command(['stop','--time','10',worker]);raw=json.loads(command(['inspect',worker],record=False).stdout)[0]
        assert raw['State']['ExitCode']==0 and raw['HostConfig']['ReadonlyRootfs'] and raw['Config']['User']=='burst'
        assert not raw['HostConfig']['PortBindings'];assert all('/account-secrets' not in m['Destination'] for m in raw['Mounts'])
        mark('runtime_hardening_and_final_graceful_stop',dict(exit_code=raw['State']['ExitCode'],user=raw['Config']['User'],read_only=raw['HostConfig']['ReadonlyRootfs'],published_ports=False))
        result['status']='PASS'
    except BaseException as error:
        result['status']='FAIL';result['error']=str(error)
        raise
    finally:
        for name in [worker,broker]:
            r=command(['logs','--tail','120',name],check=False)
            (out/(name+'.log')).write_text(r.stdout+r.stderr,encoding='utf-8')
        for name in [worker,broker,publisher,probe]:
            assert name.startswith(run+'-');command(['rm','-f',name],check=False)
        for name in volumes:
            assert name.startswith(run+'-');command(['volume','rm',name],check=False)
        command(['network','rm',network],check=False)
        result['finished_utc']=datetime.now(timezone.utc).isoformat()
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');log.close()
    print('Synthetic Docker smoke:',result['status'],flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())
