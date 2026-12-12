"""Synthetic crash/restart, ownership and linear-write contract for research."""
from copy import deepcopy
import json
from pathlib import Path
import threading

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from model_development import research_storage as storage


def plan(count):
    return dict(run_id="synthetic", phase="observation", status="running", source={"sha": "unchanged"},
                jobs=[dict(job_id=f"job-{n}",status="pending",model_config={"n": n}) for n in range(count)])


def complete(store, item, **extra):
    item.update(status="complete", **extra)
    store.add(item,pa.table({"portfolio_id": [item["job_id"]], "net_pnl": [1.]}))


def test_crash_ignores_orphan_and_resumes_without_double_count(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "monotonic", lambda: 0.)
    original=plan(5)
    store=storage.BatchStore(tmp_path,deepcopy(original))
    store.chunk_jobs=2
    for item in store.metadata["jobs"][:3]: complete(store,item)
    assert storage.read_progress(tmp_path)["completed"]==2
    assert len(storage.read_batch(tmp_path/"run.json")["jobs"])==2
    # Crash after a payload write, before its commit record: never a completed job.
    pq.write_table(pa.table({"portfolio_id": ["orphan"], "net_pnl": [999.]}),tmp_path/"checkpoints/00000001.parquet")
    recovered=storage.BatchStore(tmp_path,deepcopy(original),resume=True)
    assert recovered.completed==2
    for item in recovered.metadata["jobs"]:
        if item["status"] != "complete": complete(recovered,item)
    recovered.assemble(); recovered.finish()
    ledger=pq.read_table(tmp_path/"trades.parquet").to_pydict()
    assert ledger["portfolio_id"]==[f"job-{n}" for n in range(5)]
    assert sum(ledger["net_pnl"])==5
    assert storage.read_batch(tmp_path/"run.json")["status"]=="complete"
    with pytest.raises(ValueError,match="already complete"):
        storage.BatchStore(tmp_path,deepcopy(original),resume=True)


def test_lost_commit_ack_is_recovered_from_durable_record(tmp_path,monkeypatch):
    original=plan(2)
    store=storage.BatchStore(tmp_path,deepcopy(original));store.chunk_jobs=1
    write=storage.write_json_atomic
    def lost_ack(path,value,**kwargs):
        write(path,value,**kwargs)
        if path.parent.name=="checkpoints": raise RuntimeError("lost commit acknowledgement")
    monkeypatch.setattr(storage,"write_json_atomic",lost_ack)
    complete(store,store.metadata["jobs"][0])
    assert store.completed==1 and store.sequence==1 and not store.pending and not store.tables
    monkeypatch.setattr(storage,"write_json_atomic",write)
    resumed=storage.BatchStore(tmp_path,deepcopy(original),resume=True)
    assert resumed.completed==1
    complete(resumed,resumed.metadata["jobs"][1]);resumed.assemble();resumed.finish()
    assert pq.read_table(tmp_path/"trades.parquet").num_rows==2


@pytest.mark.parametrize("native",[False,True],ids=["injected-winerror32","windows-handle"])
def test_18_jobs_commit_once_while_staging_cannot_be_deleted(tmp_path,monkeypatch,caplog,native):
    import os
    if native and os.name!="nt":pytest.skip("Requires native Windows handles")
    handles=[]
    unlink=Path.unlink
    held=True
    if native:
        import ctypes
        from ctypes import wintypes
        create=ctypes.WinDLL('kernel32',use_last_error=True).CreateFileW
        create.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,wintypes.LPVOID,
                         wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
        create.restype=wintypes.HANDLE
        close=ctypes.WinDLL('kernel32',use_last_error=True).CloseHandle
        close.argtypes=[wintypes.HANDLE];close.restype=wintypes.BOOL
    else:
        def denied(path,*args,**kwargs):
            if held and path.name.startswith('.pending-'):
                error=PermissionError(13,'synthetic staging reader');error.winerror=32;raise error
            return unlink(path,*args,**kwargs)
        monkeypatch.setattr(Path,'unlink',denied)
    with storage.exclusive_lock(tmp_path/'writer.lock'):
        store=storage.BatchStore(tmp_path,plan(18));store.chunk_jobs=1
        try:
            for n,item in enumerate(store.metadata['jobs']):
                item['status']='complete'
                path=tmp_path/'checkpoints'/f'.pending-{n:08d}.parquet'
                pq.write_table(pa.table({'portfolio_id':[item['job_id']],'net_pnl':[1.]}),path)
                if native:
                    handle=create(str(path),0x80000000,3,None,3,128,None)
                    assert handle not in (None,ctypes.c_void_p(-1).value)
                    handles.append(handle)
                store.add(item,path)
                assert store.completed==n+1 and store.sequence==n+1 and not store.pending
            store.assemble();store.finish()
            records=list(storage.checkpoint_records(tmp_path))
            assert len(records)==18
            assert len({j['job_id'] for r,_ in records for j in r['jobs']})==18
            assert pq.read_table(tmp_path/'trades.parquet')['portfolio_id'].to_pylist()==[f'job-{n}' for n in range(18)]
            assert storage.read_batch(tmp_path/'run.json',verify=True)['status']=='complete'
            assert len(store.cleanup_pending)==18 and 'cleanup deferred' in caplog.text
        finally:
            if native:
                for handle in handles:assert close(handle)
            held=False
            store.cleanup()
        assert not store.cleanup_pending
        assert not list((tmp_path/'checkpoints').glob('.pending-*'))


def test_before_commit_failure_retries_same_sequence(tmp_path,monkeypatch):
    store=storage.BatchStore(tmp_path,plan(2));store.chunk_jobs=1
    write=storage.write_json_atomic
    def before(path,value,**kwargs):
        if path.parent.name=='checkpoints':raise OSError('receipt not published')
        return write(path,value,**kwargs)
    monkeypatch.setattr(storage,'write_json_atomic',before)
    with pytest.raises(OSError,match='not published'):complete(store,store.metadata['jobs'][0])
    assert store.completed==0 and store.sequence==0 and len(store.pending)==1
    assert not list(storage.checkpoint_records(tmp_path))
    monkeypatch.setattr(storage,'write_json_atomic',write)
    store.flush()
    complete(store,store.metadata['jobs'][1]);store.assemble();store.finish()
    assert store.sequence==2 and pq.read_metadata(tmp_path/'trades.parquet').num_rows==2


@pytest.mark.parametrize('field',['jobs','extras','ledger','rows','sha256','context'])
def test_conflicting_receipt_after_lost_ack_is_rejected(tmp_path,monkeypatch,field):
    store=storage.BatchStore(tmp_path,plan(1));store.chunk_jobs=1
    write=storage.write_json_atomic
    def conflict(path,value,**kwargs):
        if path.parent.name=='checkpoints':
            value=deepcopy(value)
            value[field]={'jobs':[], 'extras':[{'different':True}], 'ledger':'other.parquet',
                          'rows':999,'sha256':'wrong','context':{'sources':'wrong'}}[field]
            write(path,value,**kwargs)
            raise OSError('lost acknowledgement')
        return write(path,value,**kwargs)
    monkeypatch.setattr(storage,'write_json_atomic',conflict)
    with pytest.raises(ValueError,match='receipt conflicts'):complete(store,store.metadata['jobs'][0])
    assert store.completed==0 and store.sequence==0 and len(store.pending)==1
    with pytest.raises(ValueError):store.flush()
    assert not (tmp_path/'checkpoints/00000001.json').exists()


def test_failure_status_cannot_mask_original_or_commit_buffered_jobs(tmp_path,monkeypatch,caplog):
    store=storage.BatchStore(tmp_path,plan(2))
    monkeypatch.setattr(storage,'monotonic',lambda:store.last_flush)
    complete(store,store.metadata['jobs'][0])
    assert store.completed==0
    def denied(*args,**kwargs):raise OSError('secondary status publication failure')
    monkeypatch.setattr(storage,'write_json_atomic',denied)
    with pytest.raises(ValueError,match='primary computation failure'):
        try:raise ValueError('primary computation failure')
        except ValueError as error:
            storage.record_failure(store,error)
            raise
    assert store.metadata['error']=='ValueError: primary computation failure'
    assert store.metadata['jobs'][0]['status']=='pending'
    assert storage.read_json_file(tmp_path/'run.json')['status']!='complete'
    assert 'secondary status publication failure' in caplog.text


def test_same_row_count_but_wrong_final_payload_is_rejected(tmp_path):
    store=storage.BatchStore(tmp_path,plan(1));complete(store,store.metadata['jobs'][0]);store.assemble()
    pq.write_table(pa.table({'portfolio_id':['wrong'],'net_pnl':[1.]}),tmp_path/'trades.parquet')
    with pytest.raises(ValueError,match='content mismatch'):store.finish()
    assert storage.read_json_file(tmp_path/'run.json')['status']!='complete'


def test_final_payload_cannot_silently_drop_columns(tmp_path):
    store=storage.BatchStore(tmp_path,plan(1));complete(store,store.metadata['jobs'][0]);store.assemble()
    pq.write_table(pa.table({'net_pnl':[1.]}),tmp_path/'trades.parquet')
    with pytest.raises(ValueError,match='schema mismatch'):store.finish()
    assert storage.read_json_file(tmp_path/'run.json')['status']!='complete'


@pytest.mark.parametrize('corrupt',[False,True])
def test_receipt_rechecked_on_same_sequence_retry(tmp_path,monkeypatch,corrupt):
    store=storage.BatchStore(tmp_path,plan(1));store.chunk_jobs=1
    verify=store._verify_commit
    monkeypatch.setattr(store,'_verify_commit',lambda *args: (_ for _ in ()).throw(OSError('verification interrupted')))
    with pytest.raises(OSError):complete(store,store.metadata['jobs'][0])
    assert store.sequence==0 and store.completed==0
    monkeypatch.setattr(store,'_verify_commit',verify)
    if corrupt:
        ledger=tmp_path/'checkpoints/00000000.parquet'
        pq.write_table(pa.table({'portfolio_id':['wrong'],'net_pnl':[99.]}),ledger)
        record=storage.read_json_file(ledger.with_suffix('.json'));record['sha256']=storage.digest(ledger)
        storage.write_json_atomic(ledger.with_suffix('.json'),record)
        with pytest.raises(ValueError,match='content mismatch'):store.flush()
        assert store.sequence==0
    else:
        store.flush();store.assemble();store.finish()
        assert store.sequence==1 and store.completed==1


def test_changed_source_or_ledger_fails_closed(tmp_path):
    original=plan(1);store=storage.BatchStore(tmp_path,deepcopy(original))
    complete(store,store.metadata["jobs"][0]);store.flush()
    changed=deepcopy(original);changed["source"]["sha"]="different"
    with pytest.raises(ValueError,match="identical plan"):
        storage.BatchStore(tmp_path,changed,resume=True)
    (tmp_path/"checkpoints/00000000.parquet").write_bytes(b"corrupt")
    with pytest.raises(ValueError,match="missing or changed"):
        storage.BatchStore(tmp_path,deepcopy(original),resume=True)


def test_duplicate_job_and_unfinished_finalization_rejected(tmp_path):
    store=storage.BatchStore(tmp_path,plan(2))
    complete(store,store.metadata["jobs"][0])
    with pytest.raises(ValueError,match="Duplicate"):
        complete(store,store.metadata["jobs"][0])
    with pytest.raises(ValueError,match="Unfinished"):
        store.finish()
    assert json.loads((tmp_path/"run.json").read_text())["status"]=="running"


def test_optional_variant_fields_are_null_not_lost(tmp_path):
    store=storage.BatchStore(tmp_path,plan(2))
    for i,item in enumerate(store.metadata["jobs"]):
        item["status"]="complete"
        store.add(item,pa.table({"n":[i],**({"evidence":[12]} if i else {})}))
        store.flush()
    store.assemble();store.finish()
    assert pq.read_table(tmp_path/"trades.parquet").to_pydict()=={"n":[0,1],"evidence":[None,12]}


def test_writes_scale_linearly_and_progress_never_rewrites_plan(tmp_path,monkeypatch):
    monkeypatch.setattr(storage,"monotonic",lambda:0.)
    write=storage.write_json_atomic
    totals=[]
    for count in (64,128):
        calls=[]
        def counted(path,value,**kwargs):
            calls.append((path.name,len(json.dumps(value))))
            return write(path,value,**kwargs)
        monkeypatch.setattr(storage,"write_json_atomic",counted)
        output=tmp_path/str(count);output.mkdir()
        store=storage.BatchStore(output,plan(count))
        for item in store.metadata["jobs"]: complete(store,item)
        store.assemble();store.finish()
        assert sum(name=="plan.json" for name,_ in calls)==1
        assert sum(name=="run.json" for name,_ in calls)==2
        assert len(list((output/"checkpoints").glob("*.json")))==count//32
        totals.append(sum(size for _,size in calls))
    assert 1.8 < totals[1]/totals[0] < 2.2


def test_concurrent_progress_reader_observes_only_complete_json(tmp_path):
    store=storage.BatchStore(tmp_path,plan(1));errors=[];done=threading.Event()
    def reader():
        while not done.is_set():
            try:
                value=storage.read_progress(tmp_path)
                assert value["completed"]==0 and value["total"]==1
            except Exception as error: errors.append(error);return
    thread=threading.Thread(target=reader);thread.start()
    try:
        for _ in range(20):store.progress()
    finally:
        done.set();thread.join(5)
    assert not errors


def test_single_writer_lock(tmp_path):
    with storage.exclusive_lock(tmp_path/"writer.lock"):
        with pytest.raises(storage.RunBusy):
            with storage.exclusive_lock(tmp_path/"writer.lock"):pass


def test_legacy_reader_unchanged(tmp_path):
    value={"status":"complete","jobs":[{"job_id":"old"}]}
    storage.write_json_atomic(tmp_path/"run.json",value)
    assert storage.read_batch(tmp_path/"run.json")==value


def test_new_partial_history_exposes_only_committed_ledger(tmp_path):
    from model_development import research_results
    metadata=plan(2)
    for item in metadata["jobs"]:item.update(instrument="SYNTHUSDT",pnl_unit="USDT")
    store=storage.BatchStore(tmp_path,metadata)
    item=metadata["jobs"][0]
    item["metadata"]={"accounts":[{"portfolio_id":item["job_id"],"metrics":{"trade_count":1}}]}
    complete(store,item);store.flush();store.progress()
    receipt=storage.read_batch(tmp_path/"run.json")
    assert len(receipt["jobs"])==1 and receipt["status"]=="running"
    ledger=research_results.read_ledger(dict(path=str(tmp_path/"run.json"),job="job-0",portfolio="job-0"))
    assert len(ledger)==1 and ledger.net_pnl.sum()==1.


def test_read_permission_errors_retry_but_do_not_disappear(tmp_path,monkeypatch):
    path=tmp_path/"progress.json";path.write_text("{}")
    read=Path.read_text;attempts=[];delays=[]
    def denied(self,*args,**kwargs):
        attempts.append(1)
        if len(attempts)<3: raise PermissionError(13,"synthetic CRT reader lock")
        return read(self,*args,**kwargs)
    monkeypatch.setattr(Path,"read_text",denied)
    monkeypatch.setattr(storage,"sleep",delays.append)
    assert storage.read_json_file(path)=={}
    assert delays==[.05,.1]
    attempts.clear()
    def permanent(*args,**kwargs):
        attempts.append(1);raise PermissionError(13,"synthetic permanent denial")
    monkeypatch.setattr(Path,"read_text",permanent)
    with pytest.raises(PermissionError):storage.read_json_file(path)
    assert len(attempts)==9


def test_progress_cannot_promote_missing_final_receipt(tmp_path):
    store=storage.BatchStore(tmp_path,plan(1))
    store.progress(status="complete")
    assert storage.read_batch(tmp_path/"run.json")["status"]=="running"


def test_physical_paths_reject_native_windows_junction(tmp_path):
    import os,subprocess
    if os.name!="nt":pytest.skip("Windows junction contract")
    target=tmp_path/"target";target.mkdir();link=tmp_path/"link"
    result=subprocess.run(["cmd","/c","mklink","/J",str(link),str(target)],capture_output=True)
    assert result.returncode==0,result.stderr
    try:
        assert link.is_junction()
        with pytest.raises(ValueError,match="Physical research path"):
            storage.physical_path(link/"future-output")
    finally:
        link.rmdir()
    assert target.is_dir()


def test_partial_resume_reads_immutable_grid_without_progress_polling_it(tmp_path):
    metadata=plan(2);metadata["grid"]={"setting":[1,2]}
    store=storage.BatchStore(tmp_path,metadata)
    complete(store,metadata["jobs"][0]);store.flush();store.progress()
    assert "grid" not in storage.read_batch(tmp_path/"run.json")
    recovered=storage.read_batch(tmp_path/"run.json",include_plan=True)
    assert recovered["grid"]=={"setting":[1,2]} and len(recovered["jobs"])==1


def test_legacy_resume_rejection_preserves_original_request(tmp_path,monkeypatch):
    from model_development import research_run
    jobs=tmp_path/"jobs";directory=jobs/"gui_legacy";directory.mkdir(parents=True)
    original={"id":"gui_legacy","status":"failed","error":"original evidence",
              "settings":{"strategy":research_run.VOLUME_PROFILE,"mode":"Observe"}}
    storage.write_json_atomic(directory/"job.json",original)
    before=(directory/"job.json").read_bytes()
    monkeypatch.setattr(research_run,"JOBS",jobs)
    monkeypatch.setattr(research_run,"VP_RUNS",tmp_path/"results")
    with pytest.raises(ValueError,match="Legacy attempt"):
        research_run.worker("gui_legacy",resume=True)
    assert (directory/"job.json").read_bytes()==before


def test_preparation_stages_do_not_commit_jobs(tmp_path):
    store=storage.BatchStore(tmp_path,plan(1))
    store.progress(stage='candles')
    first=storage.read_progress(tmp_path)
    assert first['completed']==0 and first['active'] is None
    assert first['stage']['name']=='candles'
    store.progress(stage='setups')
    setup=storage.read_progress(tmp_path)['stage']
    store.progress()
    assert storage.read_progress(tmp_path)['stage']==setup
    item=store.metadata['jobs'][0];item['status']='running'
    store.progress(item,stage='replay')
    assert storage.read_progress(tmp_path)['active']['number']==1
    assert storage.read_progress(tmp_path)['completed']==0
    complete(store,item);store.assemble();store.finish()
    final=storage.read_progress(tmp_path)
    assert final['completed']==1 and final['stage'] is None
