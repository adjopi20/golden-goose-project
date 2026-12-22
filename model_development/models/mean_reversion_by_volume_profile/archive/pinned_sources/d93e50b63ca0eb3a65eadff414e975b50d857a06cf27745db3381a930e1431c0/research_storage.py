"""Research-only atomic publication and bounded, recoverable batch checkpoints.

plan.json owns immutable input; checkpoint commit records own completed jobs;
progress.json is a disposable display snapshot; run.json is the final receipt.
"""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import errno
import hashlib
import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
import stat

import pyarrow as pa
import pyarrow.parquet as pq


def write_json_atomic(path, value, *, allow_nan=True):
    """Publish complete JSON, tolerating bounded Windows reader/sync locks."""
    path = Path(path)
    pending = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                prefix=path.name+".", suffix=".tmp", delete=False) as handle:
            pending = Path(handle.name)
            json.dump(value, handle, indent=2, allow_nan=allow_nan)
        replace_file(pending, path)
    finally:
        if pending is not None:
            try:
                pending.unlink(missing_ok=True)
            except OSError:
                pass  # Cleanup must not hide the original write/replace error.

    if path.name == "run.json" and isinstance(value, dict) and value.get("status") == "complete":
        from model_development.research_results import publish_analysis
        publish_analysis(path)


def replace_file(pending, path):
    delays = (.05, .1, .2, .4, .8, 1., 1., 1.)
    for attempt in range(len(delays)+1):
        try:
            Path(pending).replace(path)
            return
        except OSError as error:
            if getattr(error, "winerror", None) not in {5, 32, 33} or attempt == len(delays):
                raise
            sleep(delays[attempt])


def read_json_file(path):
    delays = (.05, .1, .2, .4, .8, 1., 1., 1.)
    for attempt in range(len(delays)+1):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except OSError as error:
            if (getattr(error, "winerror", None) not in {5, 32, 33}
                    and not (os.name == "nt" and error.errno == errno.EACCES)) or attempt == len(delays):
                raise
            sleep(delays[attempt])


def physical_path(path):
    """Reject hidden filesystem redirection before resolving user-selected locations."""
    path = Path(path).absolute()
    for item in (path, *path.parents):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if item.is_symlink() or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
            raise ValueError(f"Physical research path required: {item}")
    return path


class RunBusy(RuntimeError):
    pass


def report_secondary(error, operation):
    """Report a secondary failure without replacing the active exception."""
    logging.getLogger(__name__).error("Secondary failure during %s", operation,
                                     exc_info=(type(error), error, error.__traceback__))


def record_failure(store, error):
    try:
        store.fail(error)
    except BaseException as secondary:
        report_secondary(secondary,"batch failure recording")


@contextmanager
def exclusive_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            lock = lambda: msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            def unlock():
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            lock = lambda: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            unlock = lambda: fcntl.flock(handle, fcntl.LOCK_UN)
        try:
            lock()
        except OSError as error:
            if error.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise RunBusy("Research writer is already active") from error
            raise
        try:
            yield
        finally:
            unlock()


def digest(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def align_table(table, schema):
    # Different variants may add optional evidence columns; omitted fields stay null.
    return pa.Table.from_arrays([table[field.name].cast(field.type) if field.name in table.column_names
                                 else pa.nulls(len(table), type=field.type) for field in schema], schema=schema)


def checkpoint_records(output, *, verify=True):
    """Only commit records count; orphaned payloads from a crash are ignored."""
    seen = set()
    for index, path in enumerate(sorted((Path(output)/"checkpoints").glob("*.json"))):
        if path.name != f"{index:08d}.json":
            raise ValueError("Missing or unexpected checkpoint sequence")
        record = read_json_file(path)
        name = record["ledger"]
        if name != f"{index:08d}.parquet":
            raise ValueError("Invalid checkpoint ledger identity")
        ledger = path.with_name(name)
        if not ledger.is_file() or (verify and digest(ledger) != record["sha256"]):
            raise ValueError("Checkpoint ledger missing or changed")
        if pq.read_metadata(ledger).num_rows != record["rows"]:
            raise ValueError("Checkpoint row count mismatch")
        for job in record["jobs"]:
            key = job.get("job_id") or (job["instrument"], job["configuration_id"])
            if key in seen or job.get("status") != "complete":
                raise ValueError("Duplicate or unfinished checkpoint job")
            seen.add(key)
        yield record, ledger


def read_batch(path, *, include_plan=False, verify=False):
    """Legacy/final receipts remain unchanged; partial runs expose durable jobs only."""
    path = Path(path)
    record = read_json_file(path)
    if record.get("storage_format") != "research_checkpoints_v1" or record.get("status") in ("complete", "failed"):
        if verify and record.get("storage_format") == "research_checkpoints_v1":
            list(checkpoint_records(path.parent))
        return record
    if include_plan:
        record = {**read_json_file(path.parent/"plan.json"), **record}
    jobs = []
    for chunk, _ in checkpoint_records(path.parent, verify=verify):
        jobs.extend(chunk["jobs"])
        record.update(chunk.get("context", {}))
    progress = read_json_file(path.parent/"progress.json")
    return {**record, "jobs": jobs, "status": "running" if progress["status"] == "complete" else progress["status"],
            "finished_at": progress.get("finished_at"), "error": progress.get("error")}


def read_progress(output):
    path = Path(output)/"progress.json"
    if not path.exists():
        return None
    return read_json_file(path)


class BatchStore:
    """Single writer (owned by runner); at most 32 jobs per atomic commit.

    Commit ordering: closed Parquet -> immutable JSON record -> progress snapshot.
    A killed process loses only the uncommitted chunk; resume verifies all hashes.
    """
    chunk_jobs = 32

    def __init__(self, output, metadata, *, resume=False):
        self.output = physical_path(output)
        self.metadata = metadata
        self.pending = []
        self.tables = []
        self.seen = set()
        self.committed = set()
        self.cleanup_pending = set()
        self.completed = self.sequence = 0
        self.last_flush = monotonic()
        self.recent = []
        self.stage = None
        self.metadata["storage_format"] = "research_checkpoints_v1"
        header = {k: v for k, v in metadata.items() if k not in ("jobs", "grid")}
        if resume:
            previous = read_json_file(self.output/"plan.json")
            ignored = {"created_at", "command", "status", "finished_at", "error"}
            identity = lambda value: {k: v for k, v in value.items() if k not in ignored}
            if identity(previous) != identity(metadata):
                raise ValueError("Resume requires identical plan, sources, code and configuration")
            saved = read_batch(self.output/"run.json", verify=True)
            if saved["status"] == "complete":
                raise ValueError("Run is already complete")
            completed = {}
            for chunk, _ in checkpoint_records(self.output):
                self.sequence += 1
                for job in chunk["jobs"]:
                    self.seen.add(job["job_id"])
                    completed[job["job_id"]] = job
            self.completed = len(self.seen)
            self.committed = self.seen.copy()
            for job in metadata["jobs"]:
                if job["job_id"] in completed:
                    job.update(completed[job["job_id"]])
        else:
            (self.output/"checkpoints").mkdir(exist_ok=False)
            write_json_atomic(self.output/"plan.json", metadata, allow_nan=False)
            write_json_atomic(self.output/"run.json", {**header, "status": "running", "jobs": []}, allow_nan=False)
        self.progress()

    def progress(self, current=None, *, status="running", error=None, stage=None):
        if stage is not None and (self.stage is None or self.stage["name"] != stage):
            self.stage = dict(name=stage, started_at=datetime.now(timezone.utc).isoformat())
        active = None
        if current is not None and current.get("status") == "running":
            active = dict(number=self.completed+len(self.pending)+1,
                          started_at=current.get("started_at"),
                          config=current.get("model_config") or current.get("configuration"))
        value = dict(schema_version=1, status=status, completed=self.completed,
                     buffered=len(self.pending), total=self.metadata.get("planned_jobs", len(self.metadata["jobs"])), active=active, recent=self.recent[-5:],
                     updated_at=datetime.now(timezone.utc).isoformat())
        value["stage"] = self.stage if status == "running" else None
        if status != "running":
            value.update(finished_at=value["updated_at"], error=error)
        write_json_atomic(self.output/"progress.json", value, allow_nan=False)

    def add(self, job, table, *, extras=None):
        key = job.get("job_id") or (job["instrument"], job["configuration_id"])
        if key in self.seen or job.get("status") != "complete":
            raise ValueError("Duplicate or unfinished job cannot commit")
        self.seen.add(key)
        if job.get("started_at") and job.get("finished_at"):
            self.recent.append((datetime.fromisoformat(job["finished_at"])-datetime.fromisoformat(job["started_at"])).total_seconds())
            self.recent = self.recent[-5:]
        self.pending.append(dict(job=deepcopy(job), extras=extras))
        self.tables.append(table)
        if len(self.pending) >= self.chunk_jobs or monotonic()-self.last_flush >= 2:
            self.flush()
        self.progress()

    def flush(self):
        if not self.pending:
            return
        base = self.output/"checkpoints"/f"{self.sequence:08d}"
        commit = base.with_suffix(".json")
        if not commit.is_file():
            schemas = [self._schema(t) for t in self.tables]
            schema = pa.unify_schemas(schemas, promote_options="permissive")
            rows = 0
            # An orphan ledger can be replaced on retry; only its JSON commit grants visibility.
            with pq.ParquetWriter(base.with_suffix(".parquet"), schema, compression="zstd") as writer:
                for table in self.tables:
                    if isinstance(table, Path):
                        with pq.ParquetFile(table) as source:
                            for batch in source.iter_batches(batch_size=4096):
                                writer.write_table(align_table(pa.Table.from_batches([batch]), schema))
                                rows += len(batch)
                    else:
                        writer.write_table(align_table(table, schema)); rows += len(table)
            record = dict(jobs=[p["job"] for p in self.pending], extras=[p["extras"] for p in self.pending],
                          ledger=base.with_suffix(".parquet").name, rows=rows,
                          context={k: self.metadata[k] for k in ("sources",) if k in self.metadata},
                          sha256=digest(base.with_suffix(".parquet")))
            try:
                write_json_atomic(commit, record, allow_nan=False)
            except BaseException:
                if not commit.is_file():
                    raise
                # Publication may have succeeded before the caller lost its ACK.
                self._verify_commit(base, record)
        else:
            # A retry at the same sequence must prove both the expected metadata
            # and the payload, not merely accept a self-consistent receipt.
            record = self._expected_record(base)
        self._verify_commit(base, record)
        committed_tables = self.tables
        self.committed.update(self._key(p["job"]) for p in self.pending)
        self.completed = len(self.committed)
        self.sequence += 1
        self.pending = []
        self.tables = []
        self.last_flush = monotonic()
        for table in committed_tables:
            if isinstance(table, Path) and table.parent == self.output/"checkpoints" and table.name.startswith(".pending-"):
                self.cleanup_pending.add(table)
        self.cleanup()

    @staticmethod
    def _key(job):
        return job.get("job_id") or (job["instrument"], job["configuration_id"])

    @staticmethod
    def _schema(table):
        if isinstance(table,Path):
            with pq.ParquetFile(table) as source:
                return source.schema_arrow
        return table.schema

    def _expected_record(self, base):
        # Called on an existing receipt: reconstruct the intended payload from
        # still-buffered tables, checking its content without replacing evidence.
        ledger = base.with_suffix(".parquet")
        record = dict(jobs=[p["job"] for p in self.pending], extras=[p["extras"] for p in self.pending],
                      ledger=ledger.name, rows=sum(pq.read_metadata(t).num_rows if isinstance(t,Path)
                                                 else len(t) for t in self.tables),
                      context={k:self.metadata[k] for k in ("sources",) if k in self.metadata},
                      sha256=digest(ledger))
        self._verify_tables(ledger, self.tables)
        return record

    def _verify_commit(self, base, expected):
        saved = read_json_file(base.with_suffix(".json"))
        if saved != json.loads(json.dumps(expected, allow_nan=False)):
            raise ValueError("Checkpoint receipt conflicts with pending results")
        ledger = base.with_suffix(".parquet")
        if (saved["ledger"] != ledger.name or pq.read_metadata(ledger).num_rows != saved["rows"]
                or digest(ledger) != saved["sha256"]):
            raise ValueError("Checkpoint ledger conflicts with pending results")

    def cleanup(self):
        # The runner holds its writer lock. Only acknowledged staging paths,
        # never globbed files or uncommitted buffers, are eligible for retry.
        for path in tuple(self.cleanup_pending):
            try:
                path.unlink(missing_ok=True)
            except OSError as error:
                logging.getLogger(__name__).warning("Committed staging cleanup deferred: %s: %s",path,error)
            else:
                self.cleanup_pending.remove(path)

    @staticmethod
    def _verify_tables(ledger, tables):
        """Compare logical rows with bounded memory, regardless of shard boundaries."""
        with pq.ParquetFile(ledger) as master:
            schemas = [BatchStore._schema(table) for table in tables]
            if schemas and not pa.unify_schemas(schemas,promote_options="permissive").equals(
                    master.schema_arrow,check_metadata=False):
                raise ValueError("Master/checkpoint schema mismatch")
            stream = iter(master.iter_batches(batch_size=4096))
            current = None
            for table in tables:
                if isinstance(table,Path):
                    with pq.ParquetFile(table) as source:
                        for batch in source.iter_batches(batch_size=4096):
                            current = BatchStore._compare_batch(pa.Table.from_batches([batch]),master.schema_arrow,stream,current)
                else:
                    for batch in table.to_batches(max_chunksize=4096):
                        current = BatchStore._compare_batch(pa.Table.from_batches([batch]),master.schema_arrow,stream,current)
            if (current is not None and len(current)) or next(stream,None) is not None:
                raise ValueError("Master/checkpoint content mismatch")

    @staticmethod
    def _compare_batch(expected, schema, stream, current):
        expected = align_table(expected,schema)
        while len(expected):
            if current is None or not len(current):
                batch = next(stream,None)
                if batch is None:
                    raise ValueError("Master/checkpoint content mismatch")
                current = pa.Table.from_batches([batch])
            size = min(len(expected),len(current))
            if not expected.slice(0,size).equals(current.slice(0,size),check_metadata=False):
                raise ValueError("Master/checkpoint content mismatch")
            expected,current = expected.slice(size),current.slice(size)
        return current

    def assemble(self, empty_schema=None):
        self.flush()
        records = list(checkpoint_records(self.output))
        schemas = [self._schema(path) for _, path in records]
        schema = pa.unify_schemas(schemas, promote_options="permissive") if schemas else empty_schema
        if schema is None:
            raise ValueError("No durable ledger schema")
        pending = self.output/"trades.parquet.pending"
        with pq.ParquetWriter(pending, schema, compression="zstd") as writer:
            for _, path in records:
                with pq.ParquetFile(path) as source:
                    for batch in source.iter_batches(batch_size=4096):
                        writer.write_table(align_table(pa.Table.from_batches([batch]), schema))
        replace_file(pending, self.output/"trades.parquet")
        return records

    def finish(self):
        if self.completed != self.metadata.get("planned_jobs", len(self.metadata["jobs"])):
            raise ValueError("Unfinished jobs cannot produce a complete receipt")
        if not (self.output/"trades.parquet").is_file():
            raise ValueError("No published master ledger")
        records = list(checkpoint_records(self.output))
        jobs = [job for record,_ in records for job in record["jobs"]]
        expected = {self._key(job):job for job in self.metadata["jobs"]}
        actual = {self._key(job):job for job in jobs}
        if (len(actual) != self.metadata.get("planned_jobs",len(self.metadata["jobs"]))
                or len(expected) != len(self.metadata["jobs"])
                or json.loads(json.dumps(list(expected.values()),sort_keys=True)) !=
                   json.loads(json.dumps([actual[key] for key in expected if key in actual],sort_keys=True))
                or set(expected) != set(actual)):
            raise ValueError("Final receipt jobs do not match verified checkpoints")
        if pq.read_metadata(self.output/"trades.parquet").num_rows != sum(r["rows"] for r,_ in records):
            raise ValueError("Master/checkpoint row count mismatch")
        self._verify_tables(self.output/"trades.parquet",[path for _,path in records])
        self.metadata.update(status="complete", finished_at=datetime.now(timezone.utc).isoformat())
        write_json_atomic(self.output/"run.json", self.metadata, allow_nan=False)
        try:
            self.progress(status="complete")
        except Exception as error:
            report_secondary(error,"final progress display")
        self.cleanup()

    def fail(self, error):
        # Best effort evidence publication must never replace the runner's cause.
        for operation, action in (("failure checkpoint flush",self.flush),
                                  ("failure master assembly",lambda:self.assemble() if self.sequence else None)):
            try:
                action()
            except BaseException as secondary:
                report_secondary(secondary,operation)
        for job in self.metadata["jobs"]:
            key = job.get("job_id") or (job["instrument"], job["configuration_id"])
            if job.get("status") == "complete" and key not in self.committed:
                job["status"] = "pending"
        self.metadata.update(status="failed", finished_at=datetime.now(timezone.utc).isoformat(),
                             error=f"{type(error).__name__}: {error}")
        for operation, action in (("failure receipt",lambda:write_json_atomic(self.output/"run.json",self.metadata,allow_nan=False)),
                                  ("failure progress display",lambda:self.progress(status="failed",error=self.metadata["error"]))):
            try:
                action()
            except BaseException as secondary:
                report_secondary(secondary,operation)
