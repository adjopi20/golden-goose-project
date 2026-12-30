"""Generic parameter/asset batch orchestration with exact cached-path replay."""
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
from itertools import product
import json
from model_development.research_storage import BatchStore, read_batch, checkpoint_records, exclusive_lock, write_json_atomic, physical_path, record_failure, report_secondary
import math
from copy import deepcopy
from pathlib import Path
import sys
import time

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.compute as pc

from model_development.observation_cache import candle_cache, aggregate_candles, RawPrints, source_identity


def run_prepared_batch(args):
    """Use the maintained prepared lifecycle; only sizing and reporting differ from Phase 2."""
    from model_development.phase_1.observe import infer_instrument
    from model_development.phase_2.model import parser as replay_parser
    from model_development.phase_2.batch import run_batch as replay_batch

    if getattr(args, 'segment_source', False):
        raise ValueError('Source segmentation applies to the raw-print batch observer')
    if not args.batch or args.grid_file is None or args.resume_from is not None:
        raise ValueError('Prepared observation requires --batch --grid-file; resume is unsupported')
    if args.instrument is not None or args.baseline_run is not None:
        raise ValueError('Prepared batch uses filename instrument identity and independent observations')
    if (type(args.risk) not in (int, float) or not math.isfinite(args.risk) or args.risk <= 0
            or not math.isfinite(2 * args.risk)):
        raise ValueError('Observation risk must be positive and finite')
    if args.entry_fee_bps != args.exit_fee_bps:
        raise ValueError('Prepared lifecycle currently requires equal entry/exit fee rates')
    if (type(args.train_months) is not int or args.train_months < 1
            or type(args.train_step_months) is not int or args.train_step_months < 1):
        raise ValueError('Train length and step must be positive calendar months')
    start, end = pd.Timestamp(args.start, tz='UTC'), pd.Timestamp(args.end, tz='UTC')
    if start != start.normalize() or end != end.normalize() or end <= start:
        raise ValueError('Expected ordered UTC midnight observation boundaries; end is exclusive')
    base = json.loads(args.model_config)
    if not isinstance(base, dict) or {'start_date', 'end_date'} & base.keys():
        raise ValueError('Model config must be an object; use --start/--end for observation dates')
    base.update(start_date=start.date().isoformat(), end_date=(end - pd.Timedelta(days=1)).date().isoformat())
    grid = json.loads(args.grid_file.read_text(encoding='utf-8-sig'))
    if not isinstance(grid, dict):
        raise ValueError('Prepared grid must be a schema_version=1 object')
    parameters, cases = grid.get('model', {}), grid.get('model_cases', [{}])
    if not isinstance(parameters, dict) or not isinstance(cases, list) or any(not isinstance(c, dict) for c in cases):
        raise ValueError('Prepared grid requires model parameters and object model_cases')
    if any({'start_date', 'end_date'} & c.keys() for c in [parameters, *cases]):
        raise ValueError('Prepared grid dates must come from --start/--end')
    if grid.get('execution'):
        raise ValueError('Prepared observation uses --risk and explicit fees, not an execution equity grid')
    assets = grid.setdefault('assets', {})
    if not isinstance(assets, dict):
        raise ValueError('Grid assets must map instruments to market metadata')
    for path in args.input:
        symbol = infer_instrument([path])
        if symbol not in assets:
            quote = next((q for q in ('USDT', 'USDC') if symbol.endswith(q)), None)
            if quote is None or symbol == quote:
                raise ValueError('Declare explicit grid asset units for this instrument')
            assets[symbol] = dict(venue=args.venue, product='linear_quote_margined',
                                 quantity_unit=symbol[:-len(quote)], pnl_unit=quote)
    argv = ['--batch', '--model', str(args.model), '--input', *map(str, args.input),
            '--grid-file', str(args.grid_file), '--model-config', json.dumps(base),
            '--output', str(args.output), '--shared-core', str(args.shared_core),
            '--fee-bps', str(args.entry_fee_bps), '--id-policy', args.id_policy,
            '--iteration', args.iteration, '--inspection-status', args.inspection_status]
    if args.cache_dir is not None:
        argv += ['--cache-dir', str(args.cache_dir)]
    if args.checkpoint is not None:
        argv += ['--checkpoint', args.checkpoint]
    replay_args = replay_parser().parse_args(argv)
    replay_args.fixed_risk = args.risk
    replay_args.train_months, replay_args.train_step_months = args.train_months, args.train_step_months
    replay_args.prepared_grid = grid
    result = replay_batch(replay_args)
    print(f'Observation complete: {args.output}', flush=True)
    return result


LEGACY_ORCHESTRATORS = {
    'observe.py': {'3a469c9e076e461c468ccfb27e5f837da4215e9e74fc459a6b27b54d968fb727', 'e192abc87c884a84dd4f47680f5cc68302fedf8855e6fdf38d49e528040badb8'},
    'observe_batch.py': {'bdf499550107cbf7079b2887769325ca23e174b8cb5f401716a7ef7ca90af227', 'affc6feb783f530c567471316f89186ac3b63366fc56ced0b4739ebc1a514fe5', 'e8e6373f02be033898ca4a54cfabc185eec1b627ea44439b5167519e11cfda69'},
    'observation_cache.py': {'315bfa84cec3856c837359199634fb59052fba30204457de36fcdc3905c3d440', 'df01ceda77bccf4a22d3cc3828c1bf3695a1decf9d36a3a55855fc6f151a6686'},
}


def resume_plan(args, grid, base, groups, schema):
    """Carry complete jobs only; parent run stays immutable and partial jobs rerun."""
    from model_development.phase_1 import observe
    if not getattr(args,'resume_from',None):
        return None,pa.Table.from_pylist([],schema=schema),[]
    parent=args.resume_from.resolve()
    if parent==args.output.resolve():
        raise ValueError('Resume into a NEW output directory; preserve the parent run')
    saved=read_batch(parent/'run.json', include_plan=True, verify=True)
    if saved.get('status') not in ('failed','complete'):
        if saved.get('storage_format') != 'research_checkpoints_v1':
            raise ValueError('Parent run must be finalized failed/complete, not possibly still running')
        with exclusive_lock(parent.parent/('.'+parent.name+'.writer.lock')):
            saved['status']='interrupted'
    if saved.get('grid')!=grid or saved.get('base_configuration')!=base:
        raise ValueError('Resume requires the same parameter grid and model configuration')
    for name,value in [('fixed_risk',args.risk),('entry_fee_bps',args.entry_fee_bps),
                       ('exit_fee_bps',args.exit_fee_bps),('iteration_id',args.iteration),('checkpoint_id',args.checkpoint)]:
        if saved.get(name)!=value:
            raise ValueError(f'Resume mismatch: {name}')
    original=observe.parser().parse_args(saved['command'][1:])
    if getattr(original, 'segment_source', False) != getattr(args, 'segment_source', False):
        raise ValueError('Resume source segmentation mismatch')
    if (original.start,original.end,original.venue)!=(args.start,args.end,args.venue):
        raise ValueError('Resume date/venue mismatch')
    if original.model.resolve()!=args.model.resolve() or original.shared_core.resolve()!=args.shared_core.resolve():
        raise ValueError('Resume model/shared-core path mismatch')
    for path,expected in saved['dependencies'].items():
        target=Path(path)
        if not target.exists():
            raise ValueError(f'Missing original dependency: {path}')
        if observe.sha(target)!=expected and expected not in LEGACY_ORCHESTRATORS.get(target.name,set()):
            raise ValueError(f'Changed model/execution dependency prevents safe resume: {path}')
    jobs=deepcopy([job for job in saved['jobs'] if job['status']=='complete'])
    keys={(j['instrument'],j['configuration_id']) for j in jobs}
    if len(keys)!=len(jobs):
        raise ValueError('Duplicate completed jobs in parent')
    for instrument in {j['instrument'] for j in jobs}:
        if instrument not in groups:
            raise ValueError(f'Include the original completed asset {instrument} in --input')
        expected=saved['sources'][instrument]['identity']['sources']
        if source_identity(groups[instrument])!=expected:
            raise ValueError(f'Completed asset source changed: {instrument}')
    table=(pq.read_table(parent/'trades.parquet') if (parent/'trades.parquet').is_file() else
           pa.concat_tables([pq.read_table(path) for _,path in checkpoint_records(parent)])
           if list(checkpoint_records(parent)) else pa.Table.from_pylist([],schema=schema))
    if not table.schema.equals(schema,check_metadata=False):
        raise ValueError('Parent master schema is incompatible')
    names=pc.binary_join_element_wise(table['instrument'],table['configuration_id'],'|')
    keep=pa.array([f'{a}|{b}' for a,b in keys],type=pa.string())
    table=table.filter(pc.is_in(names,value_set=keep))
    # Reconcile counts before carrying data; an incomplete write cannot masquerade as completed work.
    for job in jobs:
        part=table.filter(pc.and_(pc.equal(table['instrument'],job['instrument']),
                                 pc.equal(table['configuration_id'],job['configuration_id'])))
        counts=job['counts']
        for label,field in [('closed_trade','closed_trades'),('position_block','position_blocks')]:
            if pc.sum(pc.cast(pc.equal(part['record_type'],label),pa.int64())).as_py()!=counts[field]:
                # Arrow returns None on an empty array.
                actual=part.filter(pc.equal(part['record_type'],label)).num_rows
                if actual!=counts[field]:
                    raise ValueError(f'Parent master/count mismatch: {job["instrument"]}/{field}')
        job['carried_from_run']=saved['run_id']
    table=table.set_column(table.schema.get_field_index('run_id'),'run_id',pa.array([args.output.name]*len(table),type=pa.string()))
    provenance=dict(parent=str(parent),parent_run_id=saved['run_id'],parent_status=saved['status'],
        parent_master_sha256=observe.sha(parent/'trades.parquet') if (parent/'trades.parquet').is_file() else None,parent_metadata_sha256=observe.sha(parent/'run.json'),
        carried_jobs=len(jobs),carried_rows=len(table),policy='complete matching jobs only; partial jobs discarded and recomputed')
    return dict(saved=saved,provenance=provenance),table,jobs


def continuous_source_intervals(cache, start, end, duration):
    """Keep complete evaluation buckets wholly inside each measured ID segment."""
    cursor = start
    intervals = []
    for event in cache.get("discontinuities", []):
        before, after = event["before"]["timestamp"], event["after"]["timestamp"]
        if after < start or before >= end:
            continue
        stop = max(start, before // duration * duration)
        resume = min(end, (after + duration - 1) // duration * duration)
        if stop > cursor:
            intervals.append((cursor, stop))
        cursor = max(cursor, resume)
    if cursor < end:
        intervals.append((cursor, end))
    return intervals


class Lane:
    """Same shared next-print engine, advancing directly to relevant raw events."""
    def __init__(self, model, reader, identity, args, folds, emit):
        from utils.engine.adapters.paper_execution import Portfolio
        self.model,self.reader,self.identity,self.args,self.folds,self.emit = model,reader,identity,args,folds,emit
        configure = getattr(model, "configure_execution", None)
        if configure is not None:
            configure(entry_fee_bps=args.entry_fee_bps, exit_fee_bps=args.exit_fee_bps)
        self.portfolios = {k:Portfolio(str(k),[],1000.) for k in model.submodels}
        self.pending_fills = {}
        self.record_trade_outcome = getattr(model, "record_trade_outcome", None)
        self.record_observation_exit = getattr(model, "record_observation_exit", None)
        self.decision_exit_reason = getattr(model, "decision_exit_reason", None)
        self.cursor = None
        self.closed = self.blocks = 0

    def common(self,key,signal):
        names=('setup_id','direction','feature_as_of_ms','feature_available_at_ms',
               'decision_timestamp_ms','entry_eligible_timestamp_ms')
        return dict(self.identity,submodel_id=str(key),**{n:signal.get(n) for n in names})

    def exit(self,key,tick):
        portfolio=self.portfolios[key]
        trade=portfolio.trades.pop()
        signal=self.model.positions[key]
        row=self.common(key,signal)
        row.update(record_type='closed_trade',trade_id=f"{self.identity['instrument']}:{self.identity['configuration_id']}:{signal['setup_id']}",
            entry_price=trade['entry_price'],exit_price=trade['exit_price'],
            entry_timestamp_ms=trade['entry_timestamp_ms'],exit_timestamp_ms=tick['timestamp_ms'],
            entry_agg_trade_id=trade['entry_agg_trade_id'],exit_agg_trade_id=tick['agg_trade_id'],
            stop=trade['stop'],target=trade['target_price'],quantity=trade['quantity'],
            initial_risk=self.args.risk,gross_pnl=trade['gross_pnl_before_costs'],
            entry_fee=trade['entry_fee'],exit_fee=trade['exit_fee'],fees=trade['fees'],
            net_pnl=trade['pnl'],gross_R=trade['gross_pnl_before_costs']/self.args.risk,
            net_R=trade['pnl']/self.args.risk,exit_reason=trade['exit_reason'])
        row['test_fold']=next((f['fold'] for f in self.folds if f['complete'] and
            f['test_start_ms']<=row['entry_timestamp_ms']<f['test_end_ms']),None)
        self.emit(row)
        if self.record_observation_exit is not None:
            self.record_observation_exit(row)
        self.model.record_exit(key,price=tick['price'],timestamp_ms=tick['timestamp_ms'],reason=trade['exit_reason'])
        if self.record_trade_outcome is not None:
            self.record_trade_outcome(key, timestamp_ms=tick["timestamp_ms"], net_pnl=trade["pnl"])
        self.model.records[key].clear()
        portfolio.equity=1000.
        portfolio.orders.clear(); portfolio.equity_curve.clear()
        self.pending_fills.pop(key,None)
        self.closed+=1

    def on_print(self,key,ref):
        from utils.engine.adapters.paper_execution import Config,on_tick
        portfolio=self.portfolios[key]
        tick=self.reader.tick(ref)
        on_tick(portfolio,tick,Config(fee_bps=self.args.exit_fee_bps))
        if portfolio.position is None:
            self.exit(key,tick)
        elif portfolio.stop_trigger or portfolio.target_trigger:
            self.pending_fills[key]=self.reader.next(ref)

    def advance(self,limit):
        if self.cursor is None:
            return
        for key,portfolio in self.portfolios.items():
            if portfolio.position is None:
                continue
            if key in self.pending_fills:
                fill=self.pending_fills[key]
                if fill<limit:
                    self.on_print(key,fill)
                continue
            position=portfolio.position
            sign=1 if position['direction']=='long' else -1
            trigger=self.reader.crossing(self.reader.next(self.cursor),limit,position['stop'],
                position['target_price'],sign,position.get('force_exit_timestamp_ms'))
            if trigger is not None:
                self.on_print(key,trigger)
                fill=self.pending_fills.get(key)
                if fill is not None and fill<limit:
                    self.on_print(key,fill)

    def decision(self,opening_ms,end_ms):
        ref=self.reader.first(end_ms)
        resolve = getattr(self.model, "prepared_print_id", None)
        print_id = resolve(opening_ms) if resolve is not None else None
        if print_id is not None:
            while ref[0] < len(self.reader.groups) and self.reader.tick(ref)["agg_trade_id"] < print_id:
                ref = self.reader.next(ref)
            if ref[0] >= len(self.reader.groups) or self.reader.tick(ref)["agg_trade_id"] != print_id:
                raise ValueError("Prepared entry aggTrade is missing")
        tick=self.reader.tick(ref)
        self.advance(ref)
        self.model.evaluate_prepared(opening_ms,decision_timestamp_ms=tick['timestamp_ms'])
        for event in self.model.position_blocks:
            row=self.common(event['submodel_key'],event)
            row.update(record_type='position_block',blocking_setup_id=event['blocking_setup_id'],
                       blocking_entry_timestamp_ms=event['blocking_entry_timestamp_ms'])
            self.emit(row); self.blocks+=1
        self.model.position_blocks.clear()
        for key,portfolio in self.portfolios.items():
            if portfolio.position is not None:
                # A pending crossing already owns this print. Otherwise a newly
                # closed candle may request an exit before processing this print.
                if self.decision_exit_reason is not None and key not in self.pending_fills:
                    reason = self.decision_exit_reason(key)
                    if reason:
                        from utils.engine.adapters.paper_execution import Config, close_position
                        close_position(portfolio, tick, reason, Config(fee_bps=self.args.exit_fee_bps))
                        self.exit(key, tick)
                        continue
                self.on_print(key,ref)
                continue
            if key not in self.model.pending:
                continue
            position=self.model.accept_fill(key,price=tick['price'],timestamp_ms=tick['timestamp_ms'])
            if position is None:
                continue
            distance=abs(tick['price']-position['stop'])
            quantity=self.args.risk/distance
            if not math.isfinite(quantity) or quantity<=0:
                raise ValueError('Invalid fixed-risk quantity')
            portfolio.position=dict(sample_id=position['setup_id'],session_day=str(pd.to_datetime(tick['timestamp_ms'],unit='ms',utc=True).date()),
                strategy=self.identity['model_id'],route=str(key),direction=position['direction'],
                entry_timestamp_ms=tick['timestamp_ms'],entry_agg_trade_id=tick['agg_trade_id'],entry_price=tick['price'],
                entry_reference=tick['price'],entry_reference_deviation_bps=0.,quantity=quantity,
                entry_fee=quantity*tick['price']*self.args.entry_fee_bps/10000,actual_initial_risk=self.args.risk,
                equity_before_entry=1000.,leverage_at_entry=quantity*tick['price']/1000.,stop_risk_pct=distance/tick['price'],
                stop=position['stop'],target_price=position['target'],
                force_exit_timestamp_ms=position.get('force_exit_timestamp_ms',sys.maxsize))
        self.cursor=ref


def run_batch(args):
    with exclusive_lock(args.output.parent/('.'+args.output.name+'.writer.lock')):
        return _run_batch(args)


def _run_batch(args):
    from model_development.phase_1 import observe
    if args.cache_dir is None or args.grid_file is None:
        raise ValueError('Batch requires --cache-dir and --grid-file')
    if args.instrument:
        raise ValueError('Batch infers each instrument from its own input filenames')
    segmented = getattr(args, 'segment_source', False)
    if segmented and getattr(args, 'id_policy', 'error') != 'record':
        raise ValueError('--segment-source requires --id-policy record')
    if args.risk<=0 or not math.isfinite(args.risk):
        raise ValueError('Risk must be positive and finite')
    if any(not math.isfinite(v) or not 0<=v<10000 for v in (args.entry_fee_bps,args.exit_fee_bps)):
        raise ValueError('Invalid fee')
    sys.path.insert(0,str(args.shared_core.resolve()))
    from model_development.research_dependencies import bind_clock
    bind_clock(args.shared_core)
    grid=json.loads(args.grid_file.read_text(encoding='utf-8-sig'))
    if isinstance(grid, list):
        if not grid or any(not isinstance(case, dict) or not case for case in grid):
            raise ValueError('Explicit grid cases must be nonempty configuration objects')
        configurations = grid
    else:
        if not isinstance(grid,dict) or not grid or any(not isinstance(v,list) or not v for v in grid.values()):
            raise ValueError('Grid must map parameter names to nonempty lists')
        keys=list(grid)
        configurations=[dict(zip(keys,values)) for values in product(*(grid[k] for k in keys))]
    encoded=[json.dumps(c,sort_keys=True) for c in configurations]
    if len(set(encoded))!=len(encoded):
        raise ValueError('Duplicate grid configurations')
    base=json.loads(args.model_config)
    if not isinstance(base,dict):
        raise ValueError('model-config must be an object')
    groups={}
    for path in args.input:
        physical_path(path)
        instrument=observe.infer_instrument([path])
        groups.setdefault(instrument,[]).append(path)
    factory=observe.load_model(args.model,dict(base,**configurations[0]))
    if not all(hasattr(factory,name) for name in ('prepare_observation_window','prepare_observation','evaluate_prepared')):
        raise ValueError('Selected model must implement cached observation/window interface')
    schema=observe.SCHEMA
    for name in ('instrument','venue','timeframe','anchor_period'):
        schema=schema.append(pa.field(name,pa.string()))
    resumed,carried,completed_jobs=resume_plan(args,grid,base,groups,schema)
    args.output.mkdir(parents=True,exist_ok=False)
    metadata=dict(run_id=args.output.name,status='running',schema_version=3,protocol='global_observe_v3',
        planned_jobs=len(configurations)*len(groups),
        created_at=datetime.now(timezone.utc).isoformat(),command=sys.argv,grid=grid,base_configuration=base,
        iteration_id=args.iteration,checkpoint_id=args.checkpoint,prior_test_inspection=args.inspection_status,
        fixed_risk=args.risk,entry_fee_bps=args.entry_fee_bps,exit_fee_bps=args.exit_fee_bps,
        sizing='fixed initial money risk; independent asset/variant/SD experiments; no combined account',
        product='linear',units='base_quantity_quote_pnl',open_trade_policy='omit open outcomes; counts only; no terminal close',
        selection='full predeclared grid; no test-driven winner selection; repeated inspected tests are development history',
        train_membership='train_start <= entry < test_start and exit < test_start; otherwise purge outcome',
        execution='shared next-print engine; raw first crossing then actual next print; decisions before same-boundary print',
        cache_directory=str(args.cache_dir.resolve()),id_policy=getattr(args,'id_policy','error'),sources={},jobs=completed_jobs,
        source_gap_policy='independent_segments_with_censored_gap_positions' if segmented else 'error',
        dependencies=observe.dependency_fingerprints(args.shared_core,args.model))
    metadata['dependencies'].update({str(Path(__file__).resolve().parents[1]/'research_storage.py'):observe.sha(Path(__file__).resolve().parents[1]/'research_storage.py'),
        str(Path(__file__).resolve()):observe.sha(Path(__file__)),
        str((Path(__file__).resolve().parents[2]/'model_development/observation_cache.py').resolve()):observe.sha((Path(__file__).resolve().parents[2]/'model_development/observation_cache.py'))})
    if resumed:
        metadata['resume']=resumed['provenance']
        metadata['sources']=deepcopy(resumed['saved']['sources'])
    buffer=[]
    writer=None
    store=BatchStore(args.output,metadata)
    def save():
        store.progress(metadata["jobs"][-1] if metadata["jobs"] else None)
    def flush():
        if buffer:
            writer.write_table(pa.Table.from_pylist(buffer,schema=schema)); buffer.clear()
    def emit(row):
        buffer.append(row)
        if len(buffer)>=4096:
            flush()
    save()
    try:
        for carried_job in completed_jobs:
            part=carried.filter(pc.and_(pc.equal(carried['instrument'],carried_job['instrument']),
                                       pc.equal(carried['configuration_id'],carried_job['configuration_id'])))
            store.add(carried_job,part)
        completed_keys={(j['instrument'],j['configuration_id']) for j in completed_jobs}
        for instrument,paths in groups.items():
            if sum(j['instrument']==instrument for j in completed_jobs)==len(configurations):
                print(f'Resume: {instrument} already complete; carrying existing results without replay',flush=True)
                continue
            metadata['active_asset']=instrument;store.progress(stage='candles')
            print(f'Asset {instrument}: prepare/reuse candle cache',flush=True)
            minutes,cache=candle_cache(paths,args.cache_dir/instrument,id_policy=getattr(args,'id_policy','error'))
            print(f"Candle cache {'reused' if cache['reused'] else 'built'}: {cache['path']}", flush=True)
            metadata['sources'][instrument]=cache
            reader=RawPrints(paths)
            for parameters in configurations:
                store.progress(stage='setups')
                model=observe.load_model(args.model,dict(base,**parameters))
                window=model.prepare_observation_window(args.start,args.end,cache['source_start_ms'],cache['source_end_ms'])
                start=int(pd.Timestamp(window['effective_start_utc']).timestamp()*1000)
                end=int(pd.Timestamp(window['effective_end_exclusive_utc']).timestamp()*1000)
                intervals = [(start, end)]
                if segmented:
                    from utils.closed_candle_context import timeframe_ms
                    if not getattr(model, "needs_observation_prints", False):
                        raise ValueError("Selected model does not support segmented raw-print preparation")
                    intervals = continuous_source_intervals(cache, start, end,
                                                           timeframe_ms(model.config.base_timeframe))
                elif getattr(model, "needs_observation_prints", False):
                    if cache.get("discontinuities"):
                        raise ValueError("Raw-print observation requires a contiguous source; select --id-policy record --segment-source")
                    prepare_cached = getattr(model, "prepare_observation_cached", None)
                    if prepare_cached is None:
                        schedule=model.prepare_observation_from_cache(minutes,start_ms=start,as_of_ms=end,prints=reader)
                    else:
                        schedule = prepare_cached(minutes, start_ms=start, as_of_ms=end, prints=reader,
                            directory=args.cache_dir/instrument/"prepared",
                            identity=dict(source=cache["identity"], pyarrow=pa.__version__))
                else:
                    bars=aggregate_candles(minutes,model.config.base_timeframe,start,end)
                    schedule=model.prepare_observation(bars,as_of_ms=end)
                configuration=asdict(model.config)
                if segmented:
                    configuration["source_gap_policy"] = "independent_segments"
                config_id=hashlib.sha256(json.dumps(configuration,sort_keys=True).encode()).hexdigest()
                if (instrument,config_id) in completed_keys:
                    print(f'Resume: {instrument} {parameters} already complete; skipping',flush=True)
                    continue
                folds=observe.fold_schedule(start,end)
                identity=dict(run_id=args.output.name,model_id=args.model.parent.name,model_version=observe.sha(args.model),
                    configuration_id=config_id,iteration_id=args.iteration,checkpoint_id=args.checkpoint,instrument=instrument,
                    venue=args.venue,timeframe=model.config.evaluation_timeframe,anchor_period=configuration.get('anchor_period'))
                job=dict(instrument=instrument,configuration_id=config_id,configuration=configuration,window=window,
                    status='running',started_at=datetime.now(timezone.utc).isoformat(),source_continuity=cache.get('source_continuity','contiguous_ids_observed'),
                    folds=folds,fold_counts={str(f['fold']):dict(closed_train=0,purged_train=0,closed_test=0) for f in folds})
                if hasattr(model, 'observation_diagnostics'):
                    job['diagnostics'] = model.observation_diagnostics
                metadata['jobs'].append(job); store.progress(job, stage='replay')
                job_path=args.output/'checkpoints'/f'.pending-{len(metadata["jobs"]):08d}.parquet'
                writer=pq.ParquetWriter(job_path,schema,compression='zstd')
                def emit_job(row):
                    if row['record_type']=='closed_trade':
                        for fold in folds:
                            c=job['fold_counts'][str(fold['fold'])]
                            if fold['train_start_ms']<=row['entry_timestamp_ms']<fold['test_start_ms']:
                                c['closed_train' if row['exit_timestamp_ms']<fold['test_start_ms'] else 'purged_train']+=1
                            if fold['complete'] and fold['test_start_ms']<=row['entry_timestamp_ms']<fold['test_end_ms']:
                                c['closed_test']+=1
                    emit(row)
                closed = blocks = 0
                omitted = {str(k): 0 for k in model.submodels}
                censored = dict(omitted)
                if segmented:
                    job["segments"] = []
                for segment_start, segment_end in intervals:
                    if segmented:
                        store.progress(job, stage='setups')
                        model = observe.load_model(args.model, dict(base, **parameters))
                        model.prepare_observation_window(args.start, args.end,
                                                         cache["source_start_ms"], cache["source_end_ms"])
                        schedule = model.prepare_observation_from_cache(
                            minutes, start_ms=segment_start, as_of_ms=segment_end, prints=reader)
                        receipt = dict(start_ms=segment_start, end_exclusive_ms=segment_end,
                                       diagnostics=getattr(model, "observation_diagnostics", {}))
                        job["segments"].append(receipt)
                        save()
                    store.progress(job, stage='replay')
                    lane=Lane(model,reader,identity,args,folds,emit_job)
                    last_progress=time.monotonic()
                    for opening,closing in schedule:
                        ref=reader.first(closing)
                        if ref[0] >= len(reader.groups) or reader.tick(ref)['timestamp_ms']>=segment_end:
                            break
                        lane.decision(opening,closing)
                        if time.monotonic()-last_progress>=20:
                            print(f"{instrument} {parameters}: through {pd.to_datetime(closing,unit='ms',utc=True)}, closed={closed + lane.closed}",flush=True)
                            last_progress=time.monotonic()
                    lane.advance(reader.first(segment_end))
                    finish_observation = getattr(model, "finish_observation", None)
                    if finish_observation is not None:
                        finish_observation()
                    opened = {str(k): int(p.position is not None) for k,p in lane.portfolios.items()}
                    closed += lane.closed
                    blocks += lane.blocks
                    if segment_end < end:
                        for key, value in opened.items():
                            censored[key] += value
                    else:
                        omitted = opened
                    if segmented:
                        receipt.update(closed_trades=lane.closed, position_blocks=lane.blocks,
                                       censored_at_gap=opened if segment_end < end else {},
                                       omitted_at_terminal=opened if segment_end == end else {})
                counts = dict(closed_trades=closed, position_blocks=blocks, omitted_open_positions=omitted)
                if segmented:
                    counts["censored_positions_at_gaps"] = censored
                job.update(status='complete', counts=counts, finished_at=datetime.now(timezone.utc).isoformat())
                if source_identity(paths)!=cache['identity']['sources']:
                    raise ValueError('Raw source changed during observation')
                flush(); writer.close(); writer=None
                store.add(job,job_path)
                print(f"Complete {instrument} {parameters}: {closed} closed trades",flush=True)
            reader.close()
        store.progress(stage='finalizing')
        store.assemble(schema); store.finish()
    except BaseException as error:
        for resource in (writer, locals().get('reader')):
            if resource is not None:
                try:
                    resource.close()
                except BaseException as secondary:
                    report_secondary(secondary,'Observe handle close')
        metadata.update(status='failed',error=f'{type(error).__name__}: {error}')
        if 'job' in locals() and job.get('status')=='running':
            job['status']='failed'
        record_failure(store,error)
        raise
    print(f'Batch complete: {args.output}',flush=True)
    return metadata
