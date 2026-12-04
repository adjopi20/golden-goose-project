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
    with pytest.raises(RuntimeError,match="lost commit"):
        complete(store,store.metadata["jobs"][0])
    monkeypatch.setattr(storage,"write_json_atomic",write)
    resumed=storage.BatchStore(tmp_path,deepcopy(original),resume=True)
    assert resumed.completed==1
    complete(resumed,resumed.metadata["jobs"][1]);resumed.assemble();resumed.finish()
    assert pq.read_table(tmp_path/"trades.parquet").num_rows==2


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
