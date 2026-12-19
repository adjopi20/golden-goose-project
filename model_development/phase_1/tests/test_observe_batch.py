from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

CORE=Path(__file__).resolve().parents[3]
MODEL=CORE/'model_development/models/mean_reversion_by_vwap/monthly_sd_reversion.py'
sys.path.insert(0,str(CORE))
from model_development.phase_1 import observe
from model_development.phase_1.observe_batch import Lane,run_batch
from model_development.observation_cache import candle_cache,aggregate_candles,RawPrints


def raw(path,days=1):
    start=int(pd.Timestamp('2025-01-06',tz='UTC').timestamp()*1000)
    ts=start+np.arange(days*1440*2+1,dtype='int64')*30000
    price=100+8*np.sin(np.arange(len(ts))/31)+np.arange(len(ts))*.00001
    table=pa.table(dict(timestamp=ts,price=price,qty=np.ones(len(ts)),
        agg_trade_id=np.arange(len(ts),dtype='int64'),is_buyer_maker=np.arange(len(ts))%2==0))
    pq.write_table(table,path,row_group_size=311)
    return table,start,start+days*86400000


class BatchTests(unittest.TestCase):
    def test_non_monthly_fold_boundaries_do_not_overlap(self):
        start=int(pd.Timestamp('2024-08-31',tz='UTC').timestamp()*1000)
        end=int(pd.Timestamp('2026-08-31',tz='UTC').timestamp()*1000)
        folds=observe.fold_schedule(start,end)
        self.assertTrue(all(a['test_end_ms']==b['test_start_ms'] for a,b in zip(folds,folds[1:])))

    def test_cache_reuse_corruption_and_exact_raw_index(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()/'tmp') as directory:
            base=Path(directory);path=base/'TEST-aggTrades-a.parquet'
            table,start,end=raw(path)
            frame,first=candle_cache([path],base/'cache')
            again,second=candle_cache([path],base/'cache')
            self.assertFalse(first['reused']);self.assertTrue(second['reused'])
            pd.testing.assert_frame_equal(frame,again)
            self.assertAlmostEqual(frame.volume.sum(),table.num_rows)
            self.assertTrue(np.allclose(frame.delta,frame.buy_volume-frame.sell_volume))
            reader=RawPrints([path])
            ref=reader.first(start+310*30000)
            self.assertEqual(reader.tick(ref)['agg_trade_id'],310)
            self.assertEqual(reader.tick(reader.next(ref))['agg_trade_id'],311)
            reader.close()
            (Path(first['path'])/'candles_1m.parquet').write_bytes(b'broken')
            with self.assertRaisesRegex(ValueError,'checksum'):
                candle_cache([path],base/'cache')

    def test_prepared_cache_matches_raw_replay(self):
        for reset_ids in (False,True):
            with tempfile.TemporaryDirectory(dir=Path.cwd()/'tmp') as directory:
                base=Path(directory);path=base/'TEST-aggTrades-a.parquet'
                table,start,end=raw(path)
                if reset_ids:
                    ids=table['agg_trade_id'].to_numpy().copy()+5000
                    ids[len(ids)//2:]-=1000
                    table=table.set_column(table.schema.get_field_index('agg_trade_id'),'agg_trade_id',pa.array(ids))
                    pq.write_table(table,path,row_group_size=311)
                config=dict(anchor_period='week',timeframe='15m',sd_levels=[1,1.5,2,3])
                regular=observe.load_model(MODEL,config)
                rows=table.to_pydict()
                stream=[dict(timestamp_ms=int(t),price=float(p),qty=float(q),agg_trade_id=int(i))
                    for t,p,q,i in zip(rows['timestamp'],rows['price'],rows['qty'],rows['agg_trade_id']) if t<end]
                expected=[]
                baseline=observe.execute(regular,stream,start=start,end=end,risk=10.,entry_bps=4.,exit_bps=4.,
                    identity={'model_id':'test'},folds=[],emit=expected.append)
                minutes,_=candle_cache([path],base/'cache',id_policy='record' if reset_ids else 'error')
                prepared=observe.load_model(MODEL,config)
                bars=aggregate_candles(minutes,'15m',start,end)
                schedule=prepared.prepare_observation(bars,as_of_ms=end)
                actual=[]
                lane=Lane(prepared,RawPrints([path]),dict(model_id='test',instrument='TEST',configuration_id='x'),
                    SimpleNamespace(risk=10.,entry_fee_bps=4.,exit_fee_bps=4.),[],actual.append)
                for opening,closing in schedule:
                    if closing<end:
                        lane.decision(opening,closing)
                lane.advance(lane.reader.first(end))
                self.assertEqual(lane.closed,baseline['closed_trades'])
                self.assertEqual(lane.blocks,baseline['position_blocks'])
                self.assertEqual({str(k):int(p.position is not None) for k,p in lane.portfolios.items()},baseline['omitted_open_positions'])
                def tidy(rows):
                    frame=pd.DataFrame(rows)
                    fields=['record_type','submodel_id','setup_id','direction','feature_as_of_ms','decision_timestamp_ms',
                        'entry_timestamp_ms','exit_timestamp_ms','entry_agg_trade_id','exit_agg_trade_id',
                        'entry_price','exit_price','stop','target','quantity','fees','gross_R','net_R']
                    return frame.reindex(columns=fields).sort_values(['record_type','submodel_id','setup_id']).reset_index(drop=True)
                self.assertGreater(lane.closed,0)
                lane.reader.close()
                pd.testing.assert_frame_equal(tidy(expected),tidy(actual),check_dtype=False,rtol=1e-10,atol=1e-10)

    def test_weekly_reset_prepared_causality_and_decimal_levels(self):
        model=observe.load_model(MODEL,dict(anchor_period='week',timeframe='1d',sd_levels=[1,1.5,2,3]))
        bars=pd.DataFrame(dict(open=[100,120,80,100,130,90,100,200],high=[100,120,80,100,130,90,100,200],
            low=[100,120,80,100,130,90,100,200],close=[100,120,80,100,130,90,100,200],volume=[1.]*8),
            index=pd.date_range('2025-01-06',periods=8,freq='1D',tz='UTC'))
        end=int(pd.Timestamp('2025-01-14',tz='UTC').timestamp()*1000)
        model.prepare_observation(bars,as_of_ms=end)
        self.assertEqual(model._prepared_features.vwap.iloc[-1],200)
        self.assertEqual(model._prepared_features['std'].iloc[-1],0)
        self.assertIn('upper_1.5',model._prepared_features)
        other=observe.load_model(MODEL,dict(anchor_period='week',timeframe='1d',sd_levels=[1,1.5,2,3]))
        changed=bars.copy();changed.iloc[-1]=[999,999,999,999,1]
        other.prepare_observation(changed,as_of_ms=end)
        pd.testing.assert_frame_equal(model._prepared_features.iloc[:-1],other._prepared_features.iloc[:-1])
        with self.assertRaises(Exception):
            model.evaluate_prepared(int(bars.index[0].timestamp()*1000),decision_timestamp_ms=int(bars.index[0].timestamp()*1000)+1)

    def test_multi_asset_grid_one_output_and_cache_reuse(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()/'tmp') as directory:
            base=Path(directory)
            a,b=base/'AAA-aggTrades-a.parquet',base/'BBB-aggTrades-b.parquet'
            raw(a,days=7);raw(b,days=7)
            grid=base/'grid.json'
            grid.write_text(json.dumps(dict(anchor_period=['week'],timeframe=['1h','1d'],sd_levels=[[1,1.5,2,3]])))
            def args(name):
                return observe.parser().parse_args(['--batch','--model',str(MODEL),'--shared-core',str(CORE),
                    '--input',str(a),str(b),'--grid-file',str(grid),'--cache-dir',str(base/'cache'),
                    '--risk','10','--venue','synthetic','--iteration','ITER-005','--inspection-status','development',
                    '--output',str(base/name)])
            metadata=run_batch(args('first'))
            self.assertEqual(metadata['status'],'complete')
            self.assertEqual(len(metadata['jobs']),4)
            self.assertEqual(sum(len(j['configuration']['sd_levels']) for j in metadata['jobs']),16)
            self.assertEqual(sorted(p.name for p in (base/'first').iterdir()),['analysis','analysis.json','checkpoints','plan.json','progress.json','run.json','trades.parquet'])
            analysis=json.loads((base/'first/analysis.json').read_text())
            self.assertEqual(analysis['status'],'complete')
            self.assertEqual(analysis['accounts'],16)
            summary=pq.read_table(Path(analysis['directory'])/'summary.parquet').to_pandas()
            self.assertEqual(int(summary.trade_count.sum()),986)
            result=pq.read_table(base/'first/trades.parquet').to_pandas()
            self.assertEqual(set(result.instrument),{'AAA','BBB'})
            reused=run_batch(args('second'))
            self.assertTrue(all(s['reused'] for s in reused['sources'].values()))
            pd.testing.assert_frame_equal(result.drop(columns='run_id'),pq.read_table(base/'second/trades.parquet').to_pandas().drop(columns='run_id'))


class EventReaderTests(unittest.TestCase):
    @staticmethod
    def events(count=20):
        # Above 2**53, adjacent integers must never pass through binary64.
        offset = 2**53+20
        rows = []
        for i in range(count):
            kind = 'aggTrades' if i < 5 or i >= 15 else 'trades'
            original = offset+i
            rows.append(dict(timestamp=1000+i//3, price=100.+i/10, qty=1.,
                             agg_trade_id=i, event_id=i, source_type=kind,
                             source_agg_trade_id=original if kind=='aggTrades' else None,
                             native_trade_id=original if kind=='trades' else None,
                             first_trade_id=original, last_trade_id=original))
        return pa.Table.from_pylist(rows)

    @staticmethod
    def reference(batch, previous=None, *, native_gaps=None):
        from utils.dataset_store import validate_source_event
        for row in batch.to_pylist():
            if row['agg_trade_id'] != row['event_id'] or row['event_id'] is None:
                raise ValueError('alias')
            if previous is not None and row['event_id'] != previous['event_id']+1:
                raise ValueError('ordinal')
            previous = validate_source_event(dict(row, agg_trade_id=row['source_agg_trade_id']),
                                             previous, native_gaps=native_gaps)
        return previous

    def test_vectorized_matches_scalar_on_domains_gaps_and_boundaries(self):
        from model_development.observation_cache import validate_event_projection as vector
        table = self.events()
        rows = table.to_pylist()
        fixtures = [('valid', rows, None)]
        for index, name, value in [(7,'agg_trade_id',999), (7,'event_id',None),
              (7,'event_id',999), (7,'timestamp',0), (7,'first_trade_id',-1),
              (7,'last_trade_id',0), (7,'native_trade_id',None),
              (7,'source_agg_trade_id',2), (7,'source_type','unknown'),
              (2,'source_agg_trade_id',None), (2,'native_trade_id',9),
              (2,'source_agg_trade_id',33), (2,'first_trade_id',rows[1]['last_trade_id'])]:
            bad = [dict(row) for row in rows]; bad[index][name] = value
            fixtures.append((name+str(value),bad,None))
        sparse = [dict(row) for row in rows]
        for row in sparse[8:]:
            for name in ('first_trade_id','last_trade_id','native_trade_id'):
                if row[name] is not None: row[name] += 2
        pair = (sparse[7]['last_trade_id'], sparse[8]['first_trade_id'])
        fixtures.extend([('unproved',sparse,None),('proved',sparse,{pair:[(1000,2000)]}),
                         ('wrong-scope',sparse,{pair:[(2000,3000)]})])
        for name, values, permissions in fixtures:
            batch = pa.Table.from_pylist(values,schema=table.schema).to_batches()[0]
            for chunk in (len(values),1,5,8):
                with self.subTest(case=name,chunk=chunk):
                    outcomes = []
                    for validator in (self.reference,vector):
                        previous = None
                        try:
                            for part in pa.Table.from_batches([batch]).to_batches(max_chunksize=chunk):
                                previous = validator(part,previous,native_gaps=permissions)
                        except ValueError:
                            outcomes.append('rejected')
                        else:outcomes.append(previous)
                    self.assertEqual(outcomes[0],outcomes[1])
        empty=pa.RecordBatch.from_arrays([pa.array([],type=f.type) for f in table.schema],schema=table.schema)
        previous=self.reference(table.to_batches()[0])
        self.assertIs(vector(empty,previous),previous)
        # All-aggregate chunks may encode the absent native column as Arrow null.
        aggregate=pa.Table.from_pylist(rows[:5]).to_batches()[0]
        self.assertEqual(vector(aggregate),self.reference(aggregate))
        # Consecutive ordinals near the signed boundary cannot wrap around.
        maximum = 2**63-1
        for field in ('event_id','agg_trade_id'):
            table=table.set_column(table.schema.get_field_index(field),field,pa.array(range(maximum-19,maximum+1)))
        self.assertEqual(vector(table.to_batches()[0]),self.reference(table.to_batches()[0]))
        wrapped=table.slice(0,2)
        for name in ('event_id','agg_trade_id'):
            wrapped=wrapped.set_column(wrapped.schema.get_field_index(name),name,pa.array([maximum,-2**63]))
        with self.assertRaisesRegex(ValueError,'not consecutive'):vector(wrapped.to_batches()[0])

    def test_row_group_validation_survives_eviction_but_not_source_mutation(self):
        import os
        from unittest.mock import patch
        from model_development import observation_cache as cache
        from utils.dataset_store import EVENT_KEY
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'events.parquet'
            table=self.events().replace_schema_metadata({EVENT_KEY:b'{"contract":"research_events_v1","repairs":[]}'})
            pq.write_table(table,path,row_group_size=2)
            reader=RawPrints([path])
            try:
                with patch.object(cache,'validate_event_projection',wraps=cache.validate_event_projection) as validate:
                    # Reverse first visits also verify seams with already read neighbors.
                    for group in reversed(range(10)):reader.arrays(group)
                    calls=validate.call_count
                    self.assertNotIn(9,reader.cache)
                    reader.arrays(9)
                    self.assertEqual(validate.call_count,calls)
                    self.assertEqual(reader.tick((4,0))['native_trade_id'],2**53+28)
                    stat=path.stat();os.utime(path,ns=(stat.st_atime_ns,stat.st_mtime_ns+10000000))
                    self.assertNotIn(7,reader.cache)
                    with self.assertRaisesRegex(ValueError,'source changed'):reader.arrays(7)
            finally:reader.close()
            self.assertFalse(reader.validated)
            with patch.object(cache,'validate_event_projection',wraps=cache.validate_event_projection) as validate:
                fresh=RawPrints([path])
                try:fresh.arrays(9)
                finally:fresh.close()
                self.assertEqual(validate.call_count,1)


    def test_row_group_seam_rejects_conflict_in_either_visit_order(self):
        from utils.dataset_store import EVENT_KEY
        rows=self.events().to_pylist();rows[10]['timestamp']=0
        table=pa.Table.from_pylist(rows).replace_schema_metadata({EVENT_KEY:b'{"contract":"research_events_v1","repairs":[]}'})
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'events.parquet';pq.write_table(table,path,row_group_size=10)
            for order in ((0,1),(1,0)):
                with self.subTest(order=order):
                    reader=RawPrints([path])
                    try:
                        reader.arrays(order[0])
                        with self.assertRaisesRegex(ValueError,'backwards'):reader.arrays(order[1])
                    finally:reader.close()


if __name__=='__main__':
    unittest.main()
