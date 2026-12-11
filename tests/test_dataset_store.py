"""Parser regressions and opt-in integration against an isolated pilot database."""
import csv
from decimal import Decimal
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

import pyarrow as pa
import pyarrow.parquet as pq

from utils.dataset_store import (
    DDL, Selection, bounds, connect, coverage, ingest, resolve_version, snapshot, stream, trades,
)
from utils.export_dataset import COLUMNS, SCHEMA

T = 1793491200000


def row(id, timestamp=None, price="0.1"):
    return id, price, "2", id, id, T+id if timestamp is None else timestamp, "true"


def csv_source(parent, name, rows, header=True):
    path = parent / name
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if header:
            w.writerow(COLUMNS)
        w.writerows(rows)
    return path


class NativeRepair(unittest.TestCase):
    identity=('binance','usd-m','SYNTHUSDT')
    source=dict(venue='binance',product='usd-m',symbol='SYNTHUSDT',segment='main')

    def fixture(self,base,*,crossing=False):
        from utils.dataset_store import local_import
        root=base/'datasets'
        rows=[(10,'100','2',100,101,T-10,'false'),(11,'100','2',102,103,T+10,'false'),
              (12,'101','2',104,105,T+20,'true'),(13,'102','2',106,107,T+30,'true')]
        if crossing:rows[0]=(10,'100','2',100,102,T-10,'false')
        agg=csv_source(base,'agg.csv',rows)
        local_import(root,agg,self.identity,'main',Selection('ms'))
        native=self.native(base,[(101,100,T-9,False),(102,100,T+10,False),(103,100,T+10,False),
                                 (104,101,T+20,True),(105,101,T+20,True),(106,102,T+30,True)])
        return root,native

    def native(self,base,rows):
        path=base/'native.csv'
        with path.open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['id','price','qty','quote_qty','time','is_buyer_maker'])
            w.writerows((i,str(p),'1',str(p),t,str(m).lower()) for i,p,t,m in rows)
        return path

    def repair(self,root,path,expected=None):
        from utils.dataset_store import native_repair
        return native_repair(root,[path],self.identity,'main',T,T+25,'ms',expected)

    def automatic_fixture(self,base):
        from utils.dataset_store import local_import
        root=base/'datasets'
        # ID 102 is absent from aggregates, at the same millisecond as aggregate 11.
        rows=[(10,'100','2',100,101,T+1,'false'),(11,'100','2',103,104,T+10,'false'),
              (12,'102','2',105,106,T+21,'true')]
        local_import(root,csv_source(base,'agg.csv',rows),self.identity,'main',Selection('ms'))
        path=self.native(base,[(100,100,T,False),(101,100,T+1,False),(102,100,T+10,False),
                               (103,100,T+10,False),(104,100,T+11,False),
                               (105,102,T+20,True),(106,102,T+21,True)])
        return root,path

    def automatic(self,root,path,expected=None):
        from utils.dataset_store import native_repair
        return native_repair(root,[path],self.identity,'main',None,None,'ms',expected,auto_bounds=True)

    def test_auto_detect_expand_same_ms_and_publish_without_double_volume(self):
        from utils.dataset_store import local_parts,local_snapshot
        from model_development.observation_cache import RawPrints
        with TemporaryDirectory() as folder:
            base=Path(folder);root,path=self.automatic_fixture(base)
            old=local_parts(root,self.source);old_bytes=[(root/p['path']).read_bytes() for p in old]
            preview=self.automatic(root,path)
            self.assertTrue(preview['publishable'],preview['issues'])
            self.assertEqual(preview['detection']['uncovered_native_rows'],1)
            self.assertEqual(preview['detection']['seed_window_ms'],[T+10,T+11])
            self.assertTrue(preview['detection']['expanded_for_aggregate_boundaries'])
            self.assertEqual((preview['start_ms'],preview['end_ms']),(T+10,T+12))
            self.assertEqual(preview['start_utc'],'2026-11-01T00:00:00.010Z')
            self.assertEqual(preview['end_exclusive_utc'],'2026-11-01T00:00:00.012Z')
            self.assertEqual((preview['rows'],preview['removed_rows'],preview['volume'],preview['removed_volume']),(3,1,'3','2'))
            self.assertEqual(local_parts(root,self.source),old)
            result=self.automatic(root,path,preview['preview_sha256'])
            self.assertEqual(result['status'],'committed')
            parts=local_parts(root,self.source)
            snapshot_path=base/'snapshot.parquet'
            local_snapshot(root,parts,T+1,T+22,snapshot_path)
            table=pq.read_table(snapshot_path)
            self.assertEqual(table['source_agg_trade_id'].to_pylist(),[10,None,None,None,12])
            self.assertEqual(table['native_trade_id'].to_pylist(),[None,102,103,104,None])
            self.assertEqual(table['timestamp'].to_pylist(),[T+1,T+10,T+10,T+11,T+21])
            self.assertEqual(sum(table['qty'].to_pylist()),7.)
            reader=RawPrints([snapshot_path])
            try:self.assertEqual(reader.tick(reader.first(T+10))['native_trade_id'],102)
            finally:reader.close()
            self.assertEqual(self.automatic(root,path)['status'],'no_repair_needed')
            self.assertEqual(self.automatic(root,path,preview['preview_sha256'])['status'],'already_committed')
            self.assertEqual(local_parts(root,self.source),parts)
            self.assertEqual([(root/p['path']).read_bytes() for p in old],old_bytes)

    def test_auto_refuses_conflicts_missing_context_and_sparse_native(self):
        from utils.dataset_store import local_parts
        for variant in ('conflict','left_context','native_hole'):
            with self.subTest(variant=variant),TemporaryDirectory() as folder:
                base=Path(folder);root,path=self.automatic_fixture(base)
                lines=path.read_text().splitlines()
                if variant=='conflict':lines=[line.replace('103,100,','103,999,') for line in lines]
                if variant=='left_context':lines=[lines[0],*lines[3:]]
                if variant=='native_hole':lines=[line for line in lines if not line.startswith('103,')]
                path.write_text('\n'.join(lines)+'\n')
                old=local_parts(root,self.source);preview=self.automatic(root,path)
                self.assertFalse(preview['publishable'])
                expected={'conflict':'conflicts','left_context':'left UTC boundary','native_hole':'Native ID continuity incomplete'}[variant]
                self.assertTrue(any(expected in issue for issue in preview['issues']),preview['issues'])
                with self.assertRaisesRegex(ValueError,'cannot publish'):
                    self.automatic(root,path,preview['preview_sha256'])
                self.assertEqual(local_parts(root,self.source),old)

    def test_auto_does_not_infer_missing_trades_from_time_pause(self):
        from utils.dataset_store import local_import,local_parts
        with TemporaryDirectory() as folder:
            base=Path(folder);root=base/'datasets'
            local_import(root,csv_source(base,'agg.csv',[
                (1,'100','2',100,101,T,'false'),(2,'100','2',102,103,T+3600000,'false')]),
                self.identity,'main',Selection('ms'))
            path=self.native(base,[(100,100,T,False),(101,100,T,False),
                                   (102,100,T+3600000,False),(103,100,T+3600000,False)])
            old=local_parts(root,self.source);preview=self.automatic(root,path)
            self.assertEqual(preview['status'],'no_repair_needed')
            self.assertEqual(preview['detection']['uncovered_native_rows'],0)
            self.assertEqual(self.automatic(root,path,preview['preview_sha256'])['status'],'no_repair_needed')
            self.assertEqual(local_parts(root,self.source),old)

    def test_auto_cli_requires_choice_and_preview_token(self):
        import json,subprocess,sys
        with TemporaryDirectory() as folder:
            base=Path(folder);root,path=self.automatic_fixture(base)
            env=dict(os.environ,GG_DATASET_ROOT=str(root))
            args=['--venue','binance','--product','usd-m','--symbol','SYNTHUSDT','--segment','main',
                  '--unit','ms','--input',str(path)]
            def call(action,extra=()):
                return subprocess.run([sys.executable,'-B','-m','utils.dataset_store',action,*args,*extra],
                    cwd=Path(__file__).resolve().parents[1],env=env,capture_output=True,text=True,timeout=30)
            self.assertNotEqual(call('repair-preview').returncode,0)
            self.assertNotEqual(call('repair-preview',['--auto-bounds','--from','2026-11-01T00:00:00Z']).returncode,0)
            response=call('repair-preview',['--auto-bounds'])
            self.assertEqual(response.returncode,0,response.stderr)
            preview=json.loads(response.stdout)
            self.assertTrue(preview['publishable'])
            self.assertNotEqual(call('repair-publish',['--auto-bounds','--expected-preview','wrong']).returncode,0)
            result=call('repair-publish',['--auto-bounds','--expected-preview',preview['preview_sha256']])
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['status'],'committed')

    def test_auto_multiple_gaps_cross_month_and_atomic_retry(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        from utils import dataset_store as store
        for lost_ack in (False,True):
            with self.subTest(lost_ack=lost_ack),TemporaryDirectory() as folder:
                base=Path(folder);root=base/'datasets'
                # Two omissions bracket a retained aggregate across the month boundary.
                rows=[(10,'100','2',100,101,T-10,'false'),(11,'100','2',103,104,T+2,'false'),
                      (12,'102','2',106,107,T+21,'true')]
                store.local_import(root,csv_source(base,'agg.csv',rows),self.identity,'main',Selection('ms'))
                path=self.native(base,[(100,100,T-11,False),(101,100,T-10,False),(102,100,T-2,False),
                    (103,100,T+1,False),(104,100,T+2,False),(105,100,T+10,False),
                    (106,102,T+20,True),(107,102,T+21,True)])
                preview=self.automatic(root,path);old=store.local_parts(root,self.source)
                self.assertTrue(preview['publishable'],preview['issues'])
                self.assertEqual(preview['detection']['uncovered_native_rows'],2)
                self.assertEqual((preview['start_ms'],preview['end_ms']),(T-2,T+11))
                real=store.catalog
                @contextmanager
                def broken(root):
                    with real(root) as db:
                        class Proxy:
                            commits=0
                            def __getattr__(self,name):return getattr(db,name)
                            def commit(self):
                                self.commits+=1
                                if self.commits==2:
                                    if lost_ack:db.commit()
                                    raise OSError('automatic publication interrupted')
                                db.commit()
                        yield Proxy()
                with patch.object(store,'catalog',broken),self.assertRaisesRegex(OSError,'publication interrupted'):
                    self.automatic(root,path,preview['preview_sha256'])
                if not lost_ack:self.assertEqual(store.local_parts(root,self.source),old)
                receipt=self.automatic(root,path,preview['preview_sha256'])
                self.assertEqual(receipt['status'],'already_committed' if lost_ack else 'committed')
                self.assertEqual(receipt['months'],['2026-10','2026-11'])
                parts=store.local_parts(root,self.source)
                self.assertEqual(sum(p['rows'] for p in parts),6)
                self.assertEqual(sum(Decimal(q) for p in parts for q in pq.read_table(root/p['path'])['qty'].to_pylist()),Decimal(8))

    def test_auto_partial_boundary_aggregate_needs_more_source(self):
        from utils.dataset_store import local_import
        with TemporaryDirectory() as folder:
            base=Path(folder);root=base/'datasets'
            rows=[(10,'100','2',100,101,T,'false'),(11,'100','3',103,105,T+10,'false'),
                  (12,'100','1',106,106,T+11,'false')]
            local_import(root,csv_source(base,'agg.csv',rows),self.identity,'main',Selection('ms'))
            path=self.native(base,[(100,100,T,False),(101,100,T,False),(102,100,T+10,False),
                                   (103,100,T+10,False),(104,100,T+10,False)])
            preview=self.automatic(root,path)
            self.assertFalse(preview['publishable'])
            self.assertTrue(any('complete boundary aggregate' in issue for issue in preview['issues']))

    def test_auto_global_order_conflicts_between_files_are_rejected(self):
        from utils.dataset_store import native_repair
        with TemporaryDirectory() as folder:
            base=Path(folder);root,path=self.automatic_fixture(base)
            other=base/'extra';other.mkdir()
            reversed_time=self.native(other,[(99,100,T+50,False)])
            with self.assertRaisesRegex(ValueError,'global native-ID/time order'):
                native_repair(root,[path,reversed_time],self.identity,'main',None,None,'ms',auto_bounds=True)

    def test_auto_conflict_without_omission_is_not_success(self):
        from utils.dataset_store import local_import
        with TemporaryDirectory() as folder:
            base=Path(folder);root=base/'datasets'
            local_import(root,csv_source(base,'agg.csv',[(1,'100','2',100,101,T,'false')]),
                         self.identity,'main',Selection('ms'))
            path=self.native(base,[(100,100,T,False),(101,999,T,False)])
            preview=self.automatic(root,path)
            self.assertEqual(preview['status'],'blocked')
            self.assertFalse(preview['publishable'])
            self.assertEqual(preview['detection']['uncovered_native_rows'],0)

    def test_auto_legacy_binary64_expansion_is_not_a_price_tolerance(self):
        from utils.dataset_store import local_import
        for price in ('80011.1','80011.2','80011.100000000001'):
            with self.subTest(price=price),TemporaryDirectory() as folder:
                base=Path(folder);root=base/'datasets'
                legacy_price=format(Decimal.from_float(80011.1),'f')
                legacy_qty=format(Decimal.from_float(.2),'f')
                local_import(root,csv_source(base,'agg.csv',[(1,legacy_price,legacy_qty,100,101,T,'false')]),
                             self.identity,'main',Selection('ms'))
                path=base/'native.csv'
                path.write_text('id,price,qty,quote_qty,time,is_buyer_maker\n'
                    f'100,{price},0.1,8001.11,{T},false\n101,{price},0.1,8001.11,{T},false\n')
                preview=self.automatic(root,path)
                if price=='80011.1':
                    self.assertTrue(preview['publishable'],preview['issues'])
                    self.assertEqual(preview['detection']['legacy_binary64_comparisons'],3)
                else:
                    self.assertFalse(preview['publishable'])
                    self.assertEqual(preview['detection']['source_conflicts'],1)

    def test_preview_publish_identity_volume_history_and_retry(self):
        from utils.dataset_store import local_parts,local_snapshot,event_contract
        from model_development.observation_cache import candle_cache,RawPrints
        from model_development.phase_1.observe import ticks
        with TemporaryDirectory() as folder:
            base=Path(folder);root,path=self.fixture(base)
            old=local_parts(root,self.source)
            old_bytes=[(root/p['path']).read_bytes() for p in old]
            preview=self.repair(root,path)
            self.assertTrue(preview['publishable'],preview['issues'])
            self.assertEqual((preview['rows'],preview['volume'],preview['removed_rows'],preview['overlap_native_ids']),(4,'4',2,4))
            self.assertEqual(local_parts(root,self.source),old)
            result=self.repair(root,path,preview['preview_sha256'])
            self.assertEqual(result['status'],'committed')
            parts=local_parts(root,self.source)
            self.assertEqual([len(pq.read_table(root/p['path'])) for p in parts],[1,5])
            snapshot_path=base/'SYNTHUSDT-aggTrades-repaired.parquet'
            local_snapshot(root,parts,T-9,T+31,snapshot_path)
            table=pq.read_table(snapshot_path)
            self.assertEqual(table['qty'].to_pylist(),[2.,1.,1.,1.,1.,2.])
            self.assertEqual(table['source_agg_trade_id'].to_pylist(),[10,None,None,None,None,13])
            self.assertEqual(table['native_trade_id'].to_pylist(),[None,102,103,104,105,None])
            self.assertEqual(table['event_id'].to_pylist(),list(range(6)))
            self.assertIn('NOT an exchange',event_contract(table.schema)['agg_trade_id'])
            with self.assertRaisesRegex(ValueError,'explicit research event'):
                event_contract(table.schema.remove_metadata())
            minutes,cache=candle_cache([snapshot_path],base/'cache')
            self.assertEqual(float(minutes.volume.sum()),8.)
            self.assertIn('event_contracts',cache)
            reader=RawPrints([snapshot_path])
            try:
                tick=reader.tick(reader.first(T+10))
                self.assertEqual((tick['native_trade_id'],tick['source_agg_trade_id']),(102,None))
            finally:reader.close()
            manifest=[]
            self.assertEqual(len(list(ticks([snapshot_path],T-9,T+30,manifest))),4)
            self.assertIn('event_contract',manifest[0])
            from model_development.observation_cache import validate_event_projection
            bad=table.set_column(table.schema.get_field_index('event_id'),'event_id',pa.array([99]+list(range(1,6))))
            with self.assertRaisesRegex(ValueError,'alias mismatch'):
                validate_event_projection(bad.to_batches()[0])
            with self.assertRaisesRegex(ValueError,'cannot be imported'):
                list(trades(snapshot_path,Selection('ms')))
            from utils.export_dataset import source_batches
            with self.assertRaisesRegex(ValueError,'cannot be exported'):
                list(source_batches(snapshot_path))
            self.assertEqual(self.repair(root,path,preview['preview_sha256'])['status'],'already_committed')
            self.assertEqual(local_parts(root,self.source),parts)
            self.assertEqual([(root/p['path']).read_bytes() for p in old],old_bytes)
            old_snapshot=base/'old.parquet'
            local_snapshot(root,old,T-9,T+31,old_snapshot)
            self.assertEqual(pq.read_table(old_snapshot).num_rows,4)

    def test_boundary_crossing_and_incomplete_input_fail_closed(self):
        for crossing in (False,True):
            with self.subTest(crossing=crossing),TemporaryDirectory() as folder:
                base=Path(folder);root,path=self.fixture(base,crossing=crossing)
                if not crossing:
                    lines=path.read_text().splitlines();path.write_text('\n'.join(lines[:-1])+'\n')
                preview=self.repair(root,path)
                self.assertFalse(preview['publishable'])
                self.assertTrue(any(('overlaps' if crossing else 'right UTC boundary') in s for s in preview['issues']))
                with self.assertRaisesRegex(ValueError,'cannot publish'):
                    self.repair(root,path,preview['preview_sha256'])

    def test_native_conflict_and_stale_preview_rejected(self):
        with TemporaryDirectory() as folder:
            base=Path(folder);root,path=self.fixture(base)
            preview=self.repair(root,path)
            lines=path.read_text().splitlines();path.write_text('\n'.join(lines).replace('103,100,','103,999,')+'\n')
            with self.assertRaisesRegex(ValueError,'preview changed'):
                self.repair(root,path,preview['preview_sha256'])
            lines=path.read_text().splitlines();lines.insert(3,lines[2].replace(',100,',',999,'))
            path.write_text('\n'.join(lines)+'\n')
            with self.assertRaisesRegex(ValueError,'Conflicting native trade ID'):
                self.repair(root,path)

    def test_native_id_holes_and_exact_duplicates_are_disclosed(self):
        with TemporaryDirectory() as folder:
            base=Path(folder);root,path=self.fixture(base)
            lines=path.read_text().splitlines()
            lines.insert(3,lines[2]);path.write_text('\n'.join(lines)+'\n')
            preview=self.repair(root,path)
            self.assertTrue(preview['publishable'])
            self.assertEqual(preview['exact_native_duplicates'],1)
            lines=path.read_text().splitlines()
            path.write_text('\n'.join(line for line in lines if not line.startswith('104,'))+'\n')
            preview=self.repair(root,path)
            self.assertFalse(preview['publishable'])
            self.assertEqual(preview['native_id_gaps'],[(103,105)])
            self.assertTrue(any('Native ID continuity incomplete' in issue for issue in preview['issues']))

    def test_cli_preview_then_publish_uses_json_token(self):
        import json,subprocess,sys
        with TemporaryDirectory() as folder:
            base=Path(folder);root,path=self.fixture(base)
            env=dict(os.environ,GG_DATASET_ROOT=str(root))
            args=['--venue','binance','--product','usd-m','--symbol','SYNTHUSDT','--segment','main',
                  '--unit','ms','--from','2026-11-01T00:00:00Z','--to','2026-11-01T00:00:00.025Z','--input',str(path)]
            command=[sys.executable,'-B','-m','utils.dataset_store']
            def call(action,extra=()):
                result=subprocess.run([*command,action,*args,*extra],cwd=Path(__file__).resolve().parents[1],
                                      env=env,capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,result.stderr)
                return json.loads(result.stdout)
            preview=call('repair-preview')
            self.assertTrue(preview['publishable'])
            receipt=call('repair-publish',['--expected-preview',preview['preview_sha256']])
            self.assertEqual(receipt['status'],'committed')
            self.assertEqual(receipt['rows'],4)

    def test_same_integer_in_native_and_aggregate_domains_does_not_collide(self):
        from utils.dataset_store import local_import,local_parts,local_snapshot
        with TemporaryDirectory() as folder:
            base=Path(folder);_,path=self.fixture(base)
            root=base/'collision'
            rows=[(100,'100','2',100,101,T-10,'false'),(101,'100','2',102,103,T+10,'false'),
                  (102,'101','2',104,105,T+20,'true'),(103,'102','2',106,107,T+30,'true')]
            local_import(root,csv_source(base,'collision.csv',rows),self.identity,'main',Selection('ms'))
            preview=self.repair(root,path)
            self.assertTrue(preview['publishable'],preview['issues'])
            self.repair(root,path,preview['preview_sha256'])
            output=base/'events.parquet'
            local_snapshot(root,local_parts(root,self.source),T-9,T+31,output)
            table=pq.read_table(output)
            self.assertEqual(table['source_agg_trade_id'].to_pylist(),[100,None,None,None,None,103])
            self.assertEqual(table['native_trade_id'].to_pylist(),[None,102,103,104,105,None])

    def test_two_month_publication_and_rollback(self):
        from unittest.mock import patch
        from utils import dataset_store as store
        for fail in (False,True):
            with self.subTest(fail=fail),TemporaryDirectory() as folder:
                base=Path(folder);root,path=self.fixture(base)
                # Move the complete aggregate/native pair to the last ms of October.
                # Build a fresh source fixture to keep input ordering explicit.
                rows=[(10,'100','2',100,101,T-10,'false'),(11,'100','2',102,103,T-2,'false'),
                      (12,'101','2',104,105,T+20,'true'),(13,'102','2',106,107,T+30,'true')]
                other=base/'other'
                store.local_import(other,csv_source(base,'two.csv',rows),self.identity,'main',Selection('ms'))
                path.write_text(path.read_text().replace(str(T+10),str(T-2)))
                preview=store.native_repair(other,[path],self.identity,'main',T-5,T+25,'ms')
                self.assertTrue(preview['publishable'],preview['issues'])
                initial=store.local_parts(other,self.source)
                factory=pq.ParquetWriter;calls=[]
                def write(*args,**kwargs):
                    calls.append(1)
                    if fail and len(calls)==2:raise OSError('second monthly file failed')
                    return factory(*args,**kwargs)
                with patch.object(pq,'ParquetWriter',write):
                    if fail:
                        with self.assertRaisesRegex(OSError,'second monthly'):
                            store.native_repair(other,[path],self.identity,'main',T-5,T+25,'ms',preview['preview_sha256'])
                        self.assertEqual(store.local_parts(other,self.source),initial)
                    else:
                        receipt=store.native_repair(other,[path],self.identity,'main',T-5,T+25,'ms',preview['preview_sha256'])
                        self.assertEqual(receipt['months'],['2026-10','2026-11'])
                        self.assertEqual(sum(p['rows'] for p in store.local_parts(other,self.source)),6)

    def test_catalog_failure_keeps_old_parts_and_after_commit_retry_is_safe(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        from utils import dataset_store as store
        for lost_ack in (False,True):
            with self.subTest(lost_ack=lost_ack),TemporaryDirectory() as folder:
                base=Path(folder);root,path=self.fixture(base)
                old=store.local_parts(root,self.source);preview=self.repair(root,path)
                real=store.catalog
                @contextmanager
                def broken(root):
                    with real(root) as db:
                        class Proxy:
                            commits=0
                            def __getattr__(self,name):return getattr(db,name)
                            def commit(self):
                                self.commits+=1
                                if self.commits==2:
                                    if lost_ack:db.commit()
                                    raise OSError('injected catalog commit failure')
                                db.commit()
                        yield Proxy()
                with patch.object(store,'catalog',broken),self.assertRaisesRegex(OSError,'injected'):
                    self.repair(root,path,preview['preview_sha256'])
                active=store.local_parts(root,self.source)
                if not lost_ack:self.assertEqual(active,old)
                else:
                    self.assertNotEqual(active,old)
                    self.assertTrue(all((root/p['path']).is_file() for p in active))
                retried=self.repair(root,path,preview['preview_sha256'])
                self.assertEqual(retried['status'],'already_committed' if lost_ack else 'committed')


class Readers(unittest.TestCase):
    def test_large_id_and_converted_timestamp(self):
        with TemporaryDirectory() as folder:
            parent = Path(folder)
            agg = 9007199254740993
            for header in (True, False):
                path = csv_source(parent, f"{header}.csv", [row(agg,T*1000+57,"1.000000000000000001")], header)
                value = list(trades(path, Selection("us")))[0]
                self.assertEqual((value[1], value[2], value[6], value[7]),
                                 (agg, Decimal("1.000000000000000001"), T, 57000))

    def test_parquet_range_projection_and_exact_float(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"example.parquet"
            data = [(n, 0.1, 2., n, n, T+n, True) for n in range(1,7)]
            schema = pa.schema(list(SCHEMA) + [pa.field("other", pa.int32())])
            pq.write_table(pa.Table.from_pylist([dict(zip(COLUMNS, v), other=1) for v in data], schema=schema),
                           path, row_group_size=2)
            result = list(trades(path, Selection("ms", (1,3), 1, 2)))
            self.assertEqual([(r[0],r[1]) for r in result], [(4,4),(5,5)])
            self.assertEqual(result[0][2], Decimal.from_float(0.1))
            self.assertNotEqual(result[0][2], Decimal("0.1"))

    def test_bad_late_row_and_schema_are_loud(self):
        with TemporaryDirectory() as folder:
            parent = Path(folder)
            bad = csv_source(parent, "bad.csv", [row(1), row(2, price="NaN")])
            self.assertEqual(stream(bad, Selection("ms",limit=1))["rows"],1)
            with self.assertRaisesRegex(ValueError, "bad.csv: record 3"):
                stream(bad, Selection("ms"))
            missing = parent/"missing.csv"
            missing.write_text("price,qty,timestamp\n1,2,1793491200000\n")
            with self.assertRaisesRegex(ValueError, "agg_trade_id"):
                stream(missing, Selection("ms"))
            with self.assertRaisesRegex(ValueError, "declared unit"):
                stream(bad, Selection("ns",limit=1))

    def test_slice_hash_stable_and_sensitive_to_order_and_sub_ms(self):
        with TemporaryDirectory() as folder:
            parent = Path(folder)
            variants = [
                [row(1,T*1000), row(2,T*1000+1)],
                [row(2,T*1000+1), row(1,T*1000)],
                [row(1,T*1000), row(2,T*1000+2)],
            ]
            hashes = []
            for i, data in enumerate(variants):
                path = csv_source(parent, f"{i}.csv", data)
                left = stream(path, Selection("us"))
                right = stream(path, Selection("us"))
                self.assertEqual(left,right)
                hashes.append(left["sha256"])
            self.assertEqual(len(set(hashes)),3)


@unittest.skipUnless(os.getenv("GG_PILOT_RUN_SQL_TESTS") == "1", "requires isolated PostgreSQL pilot")
class PostgreSQL(unittest.TestCase):
    def test_merge_replay_gap_repair_conflict_and_rollback(self):
        identity = ("fixture","usd-m","TEST"+uuid4().hex)
        with TemporaryDirectory() as folder, connect() as db:
            p = Path(folder)
            db.execute(DDL)
            a = csv_source(p, "a.csv", [row(1),row(3),row(3)])
            b = csv_source(p, "b.csv", [row(2)])
            first = ingest(db,a,identity,"seg-a",Selection("ms"))
            self.assertEqual((first["inserted"],first["exact_duplicates"],first["dataset_version"]), (2,1,1))
            again = ingest(db,a,identity,"seg-a",Selection("ms"))
            self.assertEqual((again["status"],again["inserted"]),("already_committed",0))
            market, v1 = resolve_version(db,identity,None)
            old = coverage(db,market,v1,"seg-a",T,T+10)
            self.assertEqual(old["transitions"][0]["kind"],"gap_candidate")
            repair = ingest(db,b,identity,"seg-a",Selection("ms"))
            self.assertEqual((repair["inserted"],repair["dataset_version"]),(1,2))
            self.assertEqual(coverage(db,market,2,"seg-a",T,T+10)["transitions"],[])
            self.assertEqual(old,coverage(db,market,1,"seg-a",T,T+10))
            output = p/"repaired.parquet"
            snapshot(db,market,2,"seg-a",T,T+10,output)
            self.assertEqual(pq.read_table(output)["agg_trade_id"].to_pylist(),[1,2,3])
            future = csv_source(p,"conflict.csv",[row(2,T+5000,price="0.100000000000000001")])
            changed = ingest(db,future,identity,"seg-a",Selection("ms"))
            self.assertEqual((changed["inserted"],changed["conflicting_ids"]), (1,1))
            self.assertEqual(coverage(db,market,3,"seg-a",T,T+10)["issues"],{"CONFLICT":1})
            with self.assertRaisesRegex(ValueError, "conflict-free"):
                snapshot(db,market,3,"seg-a",T,T+10,p/"rejected.parquet")

            invalid = csv_source(p, "invalid.csv", [row(4),row(5,price="NaN")])
            from unittest.mock import patch
            with patch("utils.dataset_store.BATCH_SIZE",1), self.assertRaisesRegex(ValueError,"invalid.csv"):
                ingest(db,invalid,identity,"seg-a",Selection("ms"))
            with self.assertRaisesRegex(ValueError,"fingerprint"):
                ingest(db,b,identity,"seg-a",Selection("ms"),expected="different")
            self.assertEqual(resolve_version(db,identity,None)[1],3)
            self.assertEqual(db.execute("SELECT count(*) FROM ingest_run WHERE market_id=%s AND status='FAILED'",
                                        (market,)).fetchone()[0],2)
            distinct_segment = ingest(db,b,identity,"seg-b",Selection("ms"))
            self.assertEqual((distinct_segment["inserted"],distinct_segment["conflicting_ids"]),(1,0))

    def test_parquet_and_csv_share_exact_dedup_and_version_boundary(self):
        identity = ("fixture","usd-m","TEST"+uuid4().hex)
        with TemporaryDirectory() as folder, connect() as db:
            p = Path(folder)
            db.execute(DDL)
            data = [(1,0.5,2.,1,1,T,True),(2,0.1,2.,2,2,T+1,True)]
            parquet = p/"seed.parquet"
            pq.write_table(pa.Table.from_pylist([dict(zip(COLUMNS, v)) for v in data],schema=SCHEMA),parquet)
            ingest(db,parquet,identity,"seg",Selection("ms"))
            delta = csv_source(p,"incoming.csv",[row(1,T,price="0.50"),row(2,T+1,price="0.10"),row(3,T+2)])
            result = ingest(db,delta,identity,"seg",Selection("ms"))
            self.assertEqual((result["inserted"],result["exact_duplicates"],result["conflicting_ids"]), (2,1,1))
            market,v = resolve_version(db,identity,None)
            self.assertEqual(coverage(db,market,v,"seg",T,T+10)["rows"],4)
            self.assertEqual(bounds(db, market, 1, "seg"),
                             {"first": T, "last": T+1, "version": 1, "aggressor_side": True})
            snapshot(db,market,1,"seg",T+1,T+10,p/"old.parquet")
            self.assertEqual(pq.read_table(p/"old.parquet").num_rows, 1)
            snapshot(db,market,1,"seg",T,T+10,p/"full.parquet")
            self.assertTrue(pq.read_table(p/"full.parquet").equals(pq.read_table(parquet)))
            with self.assertRaisesRegex(ValueError, "awal warm-up"):
                snapshot(db,market,1,"seg",T-1,T+10,p/"early.parquet",include_boundaries=True)
            # The last print at or before warm-up stays in the snapshot.
            spaced = csv_source(p,"spaced.csv",[row(20,T),row(21,T+2),row(22,T+4)])
            edge_version = ingest(db,spaced,identity,"warmup",Selection("ms"))["dataset_version"]
            snapshot(db,market,edge_version,"warmup",T+1,T+3,p/"edges.parquet",include_boundaries=True)
            self.assertEqual(pq.read_table(p/"edges.parquet")["timestamp"].to_pylist(), [T,T+2,T+4])

            # A conflict at the largest accepted ID must be reported without bigint overflow.
            max_id = 2**63-1
            edge = csv_source(p,"edge.csv",[row(max_id,T),row(max_id,T+1,price="0.2")])
            added = ingest(db,edge,identity,"bigint-edge",Selection("ms"))
            check = coverage(db,market,added["dataset_version"],"bigint-edge",T,T+10)
            self.assertEqual(check["issues"],{"CONFLICT":1})
            self.assertEqual(check["transitions"][0]["kind"],"identity_or_order")




class MonthlyCatalog(unittest.TestCase):
    def test_incremental_overlap_repair_and_pinned_cross_month_snapshot(self):
        from unittest.mock import patch
        from utils.dataset_store import local_import, local_parts, local_assets, local_snapshot, local_remove
        with TemporaryDirectory() as folder:
            base=Path(folder)
            root=base/"datasets"
            identity=("binance","usd-m","BTCUSDC")
            source=dict(zip(("venue","product","symbol"),identity),segment="continuous")
            october=csv_source(base,"oct.csv",[row(1,T-2),row(2,T-1)])
            november=csv_source(base,"nov.csv",[row(3,T),row(4,T+1)])
            first=local_import(root,october,identity,"continuous",Selection("ms"))
            old_part=local_parts(root,source)[0]
            self.assertTrue(old_part["path"].startswith("assets/BTCUSDC/binance-usd-m/continuous/2026-10--"))
            with patch("utils.dataset_store.part_batches",side_effect=AssertionError("Old month scanned")):
                added=local_import(root,november,identity,"continuous",Selection("ms"))
            self.assertEqual(added["inserted"],2)
            self.assertEqual(local_parts(root,source)[0],old_part)
            self.assertEqual(local_assets(root)[0]["last"],T+1)
            from utils.dataset_store import parser,run
            with patch("utils.dataset_store.local_root",return_value=root):
                listed=run(parser().parse_args(["local-list","--symbol","BTCUSDC"]))
            self.assertEqual(listed[0]["last_month"],"2026-11")
            self.assertEqual(listed[0]["available_months"],["2026-10","2026-11"])
            pinned=local_parts(root,source)
            snapshot_path=base/"old.parquet"
            local_snapshot(root,pinned,T-1,T+1,snapshot_path)
            self.assertEqual(pq.read_table(snapshot_path)["agg_trade_id"].to_pylist(),[2,3,4])
            repeated=local_import(root,november,identity,"continuous",Selection("ms"))
            self.assertEqual(repeated["inserted"],0)
            conflict=csv_source(base,"conflict.csv",[row(3,T,price="999")])
            with self.assertRaisesRegex(ValueError,"Conflicting overlap"):
                local_import(root,conflict,identity,"continuous",Selection("ms"))
            self.assertEqual(local_parts(root,source),pinned)
            fixed=local_import(root,conflict,identity,"continuous",Selection("ms",start_ms=T,end_ms=T+1),
                               replace_range=(T,T+1))
            self.assertEqual(fixed["replaced"],1)
            self.assertEqual(local_parts(root,source)[0],old_part)
            local_snapshot(root,pinned,T-1,T+1,base/"pinned.parquet")
            self.assertEqual(pq.read_table(base/"pinned.parquet"),pq.read_table(snapshot_path))
            local_snapshot(root,local_parts(root,source),T-1,T+1,base/"fixed.parquet")
            self.assertEqual(pq.read_table(base/"fixed.parquet")["price"].to_pylist(),[.1,999.,.1])
            local_remove(root,identity,"continuous","2026-11")
            self.assertEqual(len(local_parts(root,source)),1)
            restored=local_import(root,november,identity,"continuous",Selection("ms"))
            self.assertEqual(restored["inserted"],2)
            local_snapshot(root,pinned,T-1,T+1,base/"retired.parquet")
            self.assertEqual(pq.read_table(base/"retired.parquet"),pq.read_table(snapshot_path))

    def test_long_parquet_bootstrap_uses_month_slices_and_resumes(self):
        from utils.dataset_store import local_import_source,local_parts
        with TemporaryDirectory() as folder:
            base=Path(folder)
            path=base/"BTCUSDC-aggTrades-long.parquet"
            rows=[dict(zip(COLUMNS,(ident,.5,2.,ident,ident,stamp,False)))
                  for ident,stamp in ((1,T-2),(2,T-1),(3,T),(4,T+1))]
            pq.write_table(pa.Table.from_pylist(rows,schema=SCHEMA),path,row_group_size=3)
            root=base/"datasets"
            identity=("binance","usd-m","BTCUSDC")
            source=dict(zip(("venue","product","symbol"),identity),segment="seg")
            result=local_import_source(root,path,identity,"seg",Selection("ms"))
            self.assertEqual((result["read"],result["inserted"]),(4,4))
            original=local_parts(root,source)
            self.assertEqual([(p["month"],p["rows"]) for p in original],[("2026-10",2),("2026-11",2)])
            retry=local_import_source(root,path,identity,"seg",Selection("ms"))
            self.assertEqual(retry["inserted"],0)
            self.assertEqual(local_parts(root,source),original)

    def test_long_parquet_utc_bounds_split_declared_id_reset(self):
        from utils.dataset_store import local_import_source,local_parts
        with TemporaryDirectory() as folder:
            base=Path(folder)
            path=base/"reset.parquet"
            rows=[dict(zip(COLUMNS,(ident,.5,2.,ident,ident,stamp,False)))
                  for ident,stamp in ((100,T-2),(101,T-1),(1,T),(2,T+1))]
            pq.write_table(pa.Table.from_pylist(rows,schema=SCHEMA),path,row_group_size=3)
            root=base/"datasets"
            identity=("binance","usd-m","BTCUSDC")
            old=local_import_source(root,path,identity,"before-reset",Selection("ms",end_ms=T))
            new=local_import_source(root,path,identity,"after-reset",Selection("ms",start_ms=T))
            self.assertEqual((old["inserted"],new["inserted"]),(2,2))
            self.assertEqual(local_parts(root,dict(zip(("venue","product","symbol"),identity),segment="before-reset"))[0]["rows"],2)
            self.assertEqual(local_parts(root,dict(zip(("venue","product","symbol"),identity),segment="after-reset"))[0]["rows"],2)

    def test_atomic_late_failure_exact_precision_and_gaps(self):
        from utils.dataset_store import local_import, local_parts, local_snapshot
        with TemporaryDirectory() as folder:
            base=Path(folder)
            root=base/"datasets"
            identity=("binance","usd-m","BTCUSDC")
            source=dict(zip(("venue","product","symbol"),identity),segment="seg")
            original=csv_source(base,"a.csv",[row(1,T,price="1.000000000000000001"),row(3,T+2)])
            local_import(root,original,identity,"seg",Selection("ms"))
            parts=local_parts(root,source)
            self.assertEqual(pq.read_table(root/parts[0]["path"])["price"][0].as_py(),"1.000000000000000001")
            with self.assertRaisesRegex(ValueError,r"ID 1 at .* -> ID 3 at .*partition 2026-11.*warm-up"):
                local_snapshot(root,parts,T,T+3,base/"gap.parquet")
            patch=csv_source(base,"repair.csv",[row(2,T+1)])
            local_import(root,patch,identity,"seg",Selection("ms"))
            repaired=local_parts(root,source)
            local_snapshot(root,repaired,T,T+3,base/"repaired.parquet")
            bad=csv_source(base,"late.csv",[row(4,T+3),row(5,T+4,price="NaN")])
            with self.assertRaises(ValueError):
                local_import(root,bad,identity,"seg",Selection("ms"))
            self.assertEqual(local_parts(root,source),repaired)
            duplicates=csv_source(base,"dupes.csv",[row(4,T+3),row(4,T+3,price="0.2")])
            with self.assertRaisesRegex(ValueError,"Conflicting source"):
                local_import(root,duplicates,identity,"seg",Selection("ms"))
            self.assertEqual(local_parts(root,source),repaired)


if __name__ == "__main__":
    unittest.main()
