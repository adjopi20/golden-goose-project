"""Local research pilot for incremental, versioned aggTrades ingestion."""
from __future__ import annotations

import argparse
import csv
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, Context, ROUND_DOWN
from hashlib import sha256, file_digest
from io import StringIO
from itertools import chain, islice
import json
import os
from pathlib import Path
import re
import sys
from time import monotonic

import pyarrow as pa
import pyarrow.parquet as pq

from model_development.research_storage import physical_path
from utils.export_dataset import ALIASES, COLUMNS, column_indices, integer, number

BATCH_SIZE = 50_000
DECODER = "aggtrades-pilot-v1"
FACTORS = {"s": 1_000_000_000, "ms": 1_000_000, "us": 1000, "ns": 1}
MAKER = {"true": True, "false": False, "1": True, "0": False, "t": True, "f": False}


@dataclass(frozen=True)
class Selection:
    unit: str
    row_groups: tuple[int, int] | None = None  # half-open
    skip: int = 0
    limit: int | None = None
    start_ms: int | None = None
    end_ms: int | None = None

    def __post_init__(self):
        if self.unit not in FACTORS or self.skip < 0 or (self.limit is not None and self.limit < 1):
            raise ValueError("Invalid source unit, skip or row limit")
        if self.row_groups and not 0 <= self.row_groups[0] < self.row_groups[1]:
            raise ValueError("Row groups require a nonnegative half-open range")
        if self.start_ms is not None and self.end_ms is not None and self.start_ms >= self.end_ms:
            raise ValueError("Expected an increasing UTC time range")


def csv_rows(path, selection):
    if selection.row_groups:
        raise ValueError("Row-group selection only applies to Parquet")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        first = next(reader, None)
        if not first:
            raise ValueError("CSV is empty or has an empty first record")
        aliases = {alias for names in ALIASES.values() for alias in names}
        header = sum(cell.strip().lower() in aliases for cell in first) >= 2
        if not header and len(first) not in (7, 8):
            raise ValueError("Headerless CSV requires seven or eight fields")
        indexes = column_indices(first) if header else list(range(7))
        records = reader if header else chain((first,), reader)
        for ordinal, raw in islice(enumerate(records, 2 if header else 1), selection.skip, None):
            if len(raw) != len(first):
                raise ValueError(f"CSV record {ordinal}: wrong field count")
            yield ordinal, tuple(raw[i] for i in indexes)


def parquet_rows(path, selection):
    with pq.ParquetFile(path) as file:
        schema = file.schema_arrow
        if (REPAIR_KEY in (schema.metadata or {}) or EVENT_KEY in (schema.metadata or {})
                or {'event_id','source_agg_trade_id','native_trade_id'} & set(schema.names)):
            raise ValueError('Typed native repair data cannot be imported as ordinary aggTrades')
        names = [schema.names[i] for i in column_indices(schema.names)]
        for index in (0, 3, 4):
            if not pa.types.is_integer(schema.field(names[index]).type):
                raise ValueError(f"Parquet {names[index]} must have an integer type")
        stamp = schema.field(names[5]).type
        if pa.types.is_timestamp(stamp):
            if stamp.unit != selection.unit:
                raise ValueError("Parquet timestamp type and declared unit disagree")
        elif not pa.types.is_integer(stamp):
            raise ValueError("Parquet timestamp must have an integer or timestamp type")
        start, stop = selection.row_groups or (0, file.num_row_groups)
        if stop > file.num_row_groups:
            raise ValueError("Row-group selection exceeds source metadata")
        offset = sum(file.metadata.row_group(i).num_rows for i in range(start))
        remaining_skip = selection.skip
        for batch in file.iter_batches(batch_size=BATCH_SIZE, row_groups=list(range(start, stop)), columns=names,
                                        use_threads=False):
            skip = min(remaining_skip, len(batch))
            remaining_skip -= skip
            offset += len(batch)
            if skip == len(batch):
                continue
            batch = batch.slice(skip)
            columns = [batch[i].cast(pa.int64()).to_pylist() if i == 5 and pa.types.is_timestamp(stamp)
                       else batch[i].to_pylist() for i in range(7)]
            yield from enumerate(zip(*columns), offset-len(batch)+1)


def exact_integer(value, field):
    if type(value) is int:
        if -(2**63) <= value < 2**63:
            return value
        raise ValueError(f"{field} is outside int64 range")
    return integer(value, field)


def source_decimal(value, field):
    if type(value) is float:
        result = Decimal.from_float(value)
    else:
        result = number(value, field)
    if not result.is_finite() or result <= 0 or not -1000 <= result.adjusted() <= 1000:
        raise ValueError(f"{field} must be a finite positive number within the pilot range")
    return result


def trades(path, selection):
    reader = {".csv": csv_rows, ".parquet": parquet_rows}.get(path.suffix.lower())
    if reader is None:
        raise ValueError(f"{path}: input must be .csv or .parquet")
    records = reader(path, selection)
    selected = 0
    try:
        for ordinal, raw in records:
            try:
                stamp = exact_integer(raw[5], "timestamp")
                ms, sub_ms = divmod(stamp*FACTORS[selection.unit], 1_000_000)
                if not 100_000_000_000 <= ms <= 99_999_999_999_999:
                    raise ValueError("timestamp is outside the supported epoch range for its declared unit")
                if selection.start_ms is not None and ms < selection.start_ms:
                    continue
                if selection.end_ms is not None and ms >= selection.end_ms:
                    continue
                agg, first, last = (exact_integer(raw[i], COLUMNS[i]) for i in (0, 3, 4))
                if min(agg, first) < 0 or last < first:
                    raise ValueError("invalid trade ID or underlying ID range")
                flag = str(raw[6]).strip().lower()
                if flag not in MAKER:
                    raise ValueError("invalid is_buyer_maker")
                yield (ordinal, agg, source_decimal(raw[1], "price"), source_decimal(raw[2], "qty"),
                       first, last, ms, sub_ms, MAKER[flag])
                selected += 1
                if selected == selection.limit:
                    break
            except ValueError as error:
                raise ValueError(f"record {ordinal}: {error}") from error
    except (ValueError, csv.Error, UnicodeError) as error:
        raise ValueError(f"{path}: {error}") from error
    finally:
        records.close()
    if selected == 0:
        raise ValueError(f"{path}: no trades in the selected slice")


def file_identity(path):
    data = path.stat()
    return {"path": str(path), "size": data.st_size, "mtime_ns": data.st_mtime_ns}


def stream(path, selection, destination=None, *, progress=False):
    """Feed ordered blocks to COPY and fingerprint exactly the interpreted selection."""
    identity = file_identity(path)
    fingerprint = sha256()
    count = 0
    first = last = None
    started = last_update = monotonic()
    with StringIO() as buffer:
        writer = csv.writer(buffer, lineterminator="\n")
        for trade in trades(path, selection):
            bounds = {"row": trade[0], "id": trade[1], "timestamp_ms": trade[6], "sub_ms_ns": trade[7]}
            if first is None:
                first = bounds
            last = bounds
            writer.writerow(trade)
            count += 1
            if count % BATCH_SIZE == 0:
                block = buffer.getvalue().encode("ascii")
                fingerprint.update(block)
                if destination is not None:
                    destination.write(block)
                buffer.seek(0)
                buffer.truncate()
                now = monotonic()
                if progress and now-last_update >= 2:
                    print(f"COPY {count:,} rows in {now-started:.1f}s", file=sys.stderr, flush=True)
                    last_update = now
        if buffer.tell():
            block = buffer.getvalue().encode("ascii")
            fingerprint.update(block)
            if destination is not None:
                destination.write(block)
    if file_identity(path) != identity:
        raise ValueError(f"{path}: source changed while reading")
    return {**identity, "rows": count, "first": first, "last": last, "sha256": fingerprint.hexdigest(),
            "fingerprint_kind": "ordered canonical COPY records with source ordinals", "selection": asdict(selection),
            "decoder": DECODER}


DDL = """
CREATE TABLE IF NOT EXISTS market (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    venue text NOT NULL, product text NOT NULL, symbol text NOT NULL,
    UNIQUE (venue, product, symbol)
);
CREATE TABLE IF NOT EXISTS ingest_run (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    market_id integer NOT NULL REFERENCES market,
    segment text NOT NULL, decoder text NOT NULL,
    source jsonb NOT NULL, status text NOT NULL CHECK (status IN ('RUNNING','FAILED','COMMITTED')),
    manifest jsonb, summary jsonb, error text, started_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ingest_run_market_status ON ingest_run (market_id,status);
CREATE UNIQUE INDEX IF NOT EXISTS ingest_run_committed_identity
    ON ingest_run (market_id,segment,decoder,(manifest->>'sha256'))
    WHERE status = 'COMMITTED';
CREATE TABLE IF NOT EXISTS dataset_version (
    market_id integer NOT NULL REFERENCES market, version bigint NOT NULL,
    import_id bigint NOT NULL REFERENCES ingest_run, created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (market_id,version)
);
CREATE TABLE IF NOT EXISTS trade_claim (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    market_id integer NOT NULL, version bigint NOT NULL, segment text NOT NULL,
    import_id bigint NOT NULL REFERENCES ingest_run,
    ordinal bigint NOT NULL, agg_id bigint NOT NULL, first_id bigint NOT NULL, last_id bigint NOT NULL,
    price numeric NOT NULL, qty numeric NOT NULL,
    ts_ms bigint NOT NULL, sub_ns integer NOT NULL CHECK (sub_ns BETWEEN 0 AND 999999),
    maker boolean NOT NULL,
    FOREIGN KEY (market_id,version) REFERENCES dataset_version
);
CREATE INDEX IF NOT EXISTS trade_claim_identity ON trade_claim (market_id,segment,agg_id);
CREATE INDEX IF NOT EXISTS trade_claim_clock ON trade_claim (market_id,segment,ts_ms);
CREATE TABLE IF NOT EXISTS data_issue (
    market_id integer NOT NULL, version bigint NOT NULL, segment text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('CONFLICT','ORDER')),
    agg_id bigint NOT NULL, ts_ms bigint NOT NULL, end_ms bigint NOT NULL,
    FOREIGN KEY (market_id,version) REFERENCES dataset_version
);
CREATE INDEX IF NOT EXISTS data_issue_clock ON data_issue (market_id,segment,ts_ms);
"""
STAGE = """
CREATE TEMP TABLE incoming (
    ordinal bigint NOT NULL, agg_id bigint NOT NULL, price numeric NOT NULL, qty numeric NOT NULL,
    first_id bigint NOT NULL, last_id bigint NOT NULL, ts_ms bigint NOT NULL, sub_ns integer NOT NULL,
    maker boolean NOT NULL
) ON COMMIT DROP
"""
# OFFSET 0 preserves the correlated probe for an indexed lookup per staged ID.
UNSEEN = """
CREATE TEMP TABLE unseen ON COMMIT DROP AS
SELECT s.* FROM (
    SELECT min(ordinal) AS ordinal, agg_id, price, qty, first_id, last_id, ts_ms, sub_ns, maker
    FROM incoming GROUP BY agg_id, price, qty, first_id, last_id, ts_ms, sub_ns, maker
) s
LEFT JOIN LATERAL (
    SELECT c.id FROM trade_claim c
    WHERE c.market_id=%s AND c.segment=%s AND c.agg_id=s.agg_id
      AND (c.price,c.qty,c.first_id,c.last_id,c.ts_ms,c.sub_ns,c.maker)
         =(s.price,s.qty,s.first_id,s.last_id,s.ts_ms,s.sub_ns,s.maker)
    LIMIT 1 OFFSET 0
) same ON true
WHERE same.id IS NULL
"""
CONFLICTS = """
CREATE TEMP TABLE conflicting ON COMMIT DROP AS
SELECT u.agg_id, least(u.ts_ms, coalesce(other.ts_ms, u.ts_ms)) AS ts_ms,
       greatest(u.last_ms, coalesce(other.last_ms, u.last_ms)) AS last_ms
FROM (SELECT agg_id, min(ts_ms) ts_ms, max(ts_ms) last_ms, count(*) n
      FROM unseen GROUP BY agg_id) u
LEFT JOIN LATERAL (
    SELECT min(ts_ms) ts_ms, max(ts_ms) last_ms FROM trade_claim c
    WHERE c.market_id=%s AND c.segment=%s AND c.agg_id=u.agg_id OFFSET 0
) other ON true
WHERE u.n > 1 OR other.ts_ms IS NOT NULL
"""


def connect():
    import psycopg

    if not os.environ.get("GG_RESEARCH_PILOT_DSN"):
        raise ValueError("Set GG_RESEARCH_PILOT_DSN for the isolated research pilot")
    return psycopg.connect(os.environ["GG_RESEARCH_PILOT_DSN"], autocommit=True, connect_timeout=5)


def current_version(db, market):
    return db.execute("SELECT coalesce(max(version),0) FROM dataset_version WHERE market_id=%s",
                      (market,)).fetchone()[0]


def ingest(db, path, identity, segment, selection, *, expected=None, progress=False):
    from psycopg.types.json import Jsonb

    market = db.execute("""
        INSERT INTO market(venue,product,symbol) VALUES (%s,%s,%s)
        ON CONFLICT (venue,product,symbol) DO UPDATE SET symbol=excluded.symbol RETURNING id
        """, identity).fetchone()[0]
    # The session lock spans the durable receipt and its separate data transaction.
    if not db.execute("SELECT pg_try_advisory_lock(527345, %s)", (market,)).fetchone()[0]:
        raise ValueError("Another import owns this market")
    try:
        with db.transaction():
            db.execute("UPDATE ingest_run SET status='FAILED',error='Previous session interrupted' "
                       "WHERE market_id=%s AND status='RUNNING'", (market,))
            run = db.execute("""
                INSERT INTO ingest_run(market_id,segment,decoder,source,status)
                VALUES (%s,%s,%s,%s,'RUNNING') RETURNING id
                """, (market, segment, DECODER, Jsonb({**file_identity(path), "selection": asdict(selection),
                                                      "market_identity": "operator_declared"}))).fetchone()[0]
        try:
            with db.transaction():
                db.execute("SET LOCAL work_mem = '32MB'")
                db.execute(STAGE)
                copy_started = monotonic()
                with db.cursor().copy("COPY incoming FROM STDIN WITH (FORMAT CSV)") as copy:
                    manifest = stream(path, selection, copy, progress=progress)
                staged = monotonic()
                if expected is not None and manifest["sha256"] != expected:
                    raise ValueError("Selected input fingerprint does not match the approved slice")
                prior = db.execute("""
                    SELECT id,summary FROM ingest_run WHERE market_id=%s AND segment=%s
                      AND decoder=%s AND manifest->>'sha256'=%s AND status='COMMITTED'
                    """, (market, segment, DECODER, manifest["sha256"])).fetchone()
                if prior is not None:
                    db.execute("DELETE FROM ingest_run WHERE id=%s AND status='RUNNING'", (run,))
                    return {**prior[1], "status": "already_committed", "inserted": 0,
                            "exact_duplicates": manifest["rows"], "replayed_import_id": prior[0]}
                summary = merge(db, market, segment, run, manifest["rows"])
                summary.update(import_id=run, status="committed", read=manifest["rows"], manifest=manifest,
                               parse_copy_seconds=round(staged-copy_started, 4),
                               merge_seconds=round(monotonic()-staged, 4))
                db.execute("UPDATE ingest_run SET status='COMMITTED',manifest=%s,summary=%s WHERE id=%s",
                           (Jsonb(manifest), Jsonb(summary), run))
            summary["total_seconds"] = round(monotonic()-copy_started, 4)
            return summary
        except BaseException as error:
            if not db.closed:
                db.execute("UPDATE ingest_run SET status='FAILED',error=%s WHERE id=%s AND status='RUNNING'",
                           (str(error)[:1500] if isinstance(error, ValueError) else type(error).__name__, run))
            raise
    finally:
        if not db.closed:
            db.execute("SELECT pg_advisory_unlock(527345, %s)", (market,))


def merge(db, market, segment, run, read):
    db.execute(UNSEEN, (market, segment))
    inserted = db.execute("SELECT count(*) FROM unseen").fetchone()[0]
    version = current_version(db, market)
    if not 0 <= inserted <= read:
        raise ValueError("Import count reconciliation failed")
    if inserted == 0:
        return {"dataset_version": version, "inserted": 0, "exact_duplicates": read, "conflicting_ids": 0}
    db.execute(CONFLICTS, (market, segment))
    conflicts = db.execute("SELECT count(*) FROM conflicting").fetchone()[0]
    version += 1
    db.execute("INSERT INTO dataset_version (market_id,version,import_id) VALUES (%s,%s,%s)", (market, version, run))
    db.execute("""
        INSERT INTO data_issue
        SELECT %s,%s,%s,'CONFLICT',agg_id,ts_ms,last_ms FROM conflicting
        """, (market, version, segment))
    db.execute("""
        INSERT INTO data_issue
        SELECT %s,%s,%s,'ORDER',agg_id,least(ts_ms,previous_ms),greatest(ts_ms,previous_ms) FROM (
            SELECT agg_id,ts_ms,sub_ns,
                   lag(agg_id) OVER w previous_id,lag(ts_ms) OVER w previous_ms,lag(sub_ns) OVER w previous_ns
            FROM incoming WINDOW w AS (ORDER BY ordinal)
        ) check_order
        WHERE (ts_ms,sub_ns) < (previous_ms,previous_ns) OR agg_id < previous_id
        """, (market, version, segment))
    written = db.execute("""
        INSERT INTO trade_claim (market_id,version,segment,import_id,ordinal,agg_id,first_id,last_id,
                                 price,qty,ts_ms,sub_ns,maker)
        SELECT %s,%s,%s,%s,ordinal,agg_id,first_id,last_id,price,qty,ts_ms,sub_ns,maker FROM unseen
        """, (market, version, segment, run)).rowcount
    if written != inserted:
        raise ValueError("Published claims do not reconcile with staging")
    return {"dataset_version": version, "inserted": inserted, "exact_duplicates": read-inserted,
            "conflicting_ids": conflicts}


def resolve_version(db, identity, version):
    found = db.execute("SELECT id FROM market WHERE (venue,product,symbol)=(%s,%s,%s)", identity).fetchone()
    if not found:
        raise ValueError("Market has no imports")
    market = found[0]
    if version is None:
        version = current_version(db, market)
    if version < 1 or not db.execute("SELECT 1 FROM dataset_version WHERE market_id=%s AND version=%s",
                                    (market, version)).fetchone():
        raise ValueError("Dataset version does not exist")
    return market, version


def bounds(db, market, version, segment):
    keys = (market, segment, version)
    first, last = db.execute("""
        SELECT
          (SELECT ts_ms FROM trade_claim WHERE (market_id,segment)=(%s,%s) AND version<=%s
           ORDER BY ts_ms LIMIT 1),
          (SELECT ts_ms FROM trade_claim WHERE (market_id,segment)=(%s,%s) AND version<=%s
           ORDER BY ts_ms DESC LIMIT 1)
        """, (*keys, *keys)).fetchone()
    if first is None:
        raise ValueError("No trades for the requested market, version and segment")
    return {"first": first, "last": last, "version": version, "aggressor_side": True}


def coverage(db, market, version, segment, start, end):
    # Include boundary neighbors, without walking unrelated date ranges.
    keys = (market, segment, version)
    result = db.execute("""
        WITH window_ids AS (
            SELECT agg_id,ts_ms,sub_ns FROM trade_claim
            WHERE (market_id,segment)=(%s,%s) AND version<=%s AND ts_ms >=%s AND ts_ms <%s
            UNION ALL
            (SELECT agg_id,ts_ms,sub_ns FROM trade_claim WHERE (market_id,segment)=(%s,%s)
             AND version<=%s AND ts_ms<%s ORDER BY ts_ms DESC,sub_ns DESC,agg_id DESC LIMIT 1)
            UNION ALL
            (SELECT agg_id,ts_ms,sub_ns FROM trade_claim WHERE (market_id,segment)=(%s,%s)
             AND version<=%s AND ts_ms>=%s ORDER BY ts_ms,sub_ns,agg_id LIMIT 1)
        ), edges AS (
            SELECT agg_id,ts_ms,lag(agg_id) OVER w previous_id,lag(ts_ms) OVER w previous_ms
            FROM window_ids WINDOW w AS (ORDER BY ts_ms,sub_ns,agg_id)
        )
        SELECT previous_id,agg_id,previous_ms,ts_ms FROM edges
        WHERE agg_id<>previous_id::numeric+1
        ORDER BY ts_ms,agg_id LIMIT 101
        """, (*keys, start, end, *keys, start, *keys, end)).fetchall()
    issues = db.execute("""
        SELECT kind,count(*) FROM data_issue WHERE (market_id,segment)=(%s,%s)
          AND version<=%s AND ts_ms<%s AND end_ms>=%s GROUP BY kind
        """, (*keys, end, start)).fetchall()
    rows, first, last = db.execute("""
        SELECT count(*),min(ts_ms),max(ts_ms) FROM trade_claim WHERE (market_id,segment)=(%s,%s)
          AND version<=%s AND ts_ms>=%s AND ts_ms<%s
        """, (*keys, start, end)).fetchone()
    return {"dataset_version": version, "segment": segment, "rows": rows, "first_ms": first,
            "last_ms": last, "issues": dict(issues), "truncated": len(result)>100,
            "transitions": [
                {"kind": "gap_candidate" if following>previous+1 else "identity_or_order",
                 "before_id": previous, "after_id": following, "before_ms": left, "after_ms": right}
                for previous, following, left, right in result[:100]
            ], "basis": "Observed ID sequence within the selected segment and neighbors"}


def snapshot(db, market, version, segment, start, end, output, *, include_boundaries=False):
    from tempfile import TemporaryDirectory
    from model_development.research_storage import replace_file
    from utils.export_dataset import SCHEMA

    # Validate the requested interval and its neighbors before exporting the boundary prints.
    check = coverage(db, market, version, segment, start, end)
    if not check["rows"]:
        raise ValueError("Snapshot needs a nonempty interval with a continuous, conflict-free observed sequence")
    if check["issues"] or any(item["kind"] == "identity_or_order" for item in check["transitions"]):
        raise ValueError("Snapshot needs a conflict-free interval with consistent trade ID and timestamp order")
    if check["transitions"]:
        raise ValueError("Snapshot rejected: gap kandidat pada ID transaksi di sekitar rentang yang diminta")
    expected_rows = check["rows"]
    if include_boundaries:
        keys = (market, segment, version)
        previous_ms, following_ms = db.execute("""
            SELECT
              (SELECT ts_ms FROM trade_claim WHERE (market_id,segment)=(%s,%s) AND version<=%s AND ts_ms<=%s
               ORDER BY ts_ms DESC LIMIT 1),
              (SELECT ts_ms FROM trade_claim WHERE (market_id,segment)=(%s,%s) AND version<=%s AND ts_ms>=%s
               ORDER BY ts_ms LIMIT 1)
            """, (*keys, start, *keys, end)).fetchone()
        if previous_ms is None:
            raise ValueError("Data belum mencapai awal warm-up yang diperlukan.")
        # The first print past the end preserves the runner's replay cutoff on the source archive.
        start = previous_ms
        end = following_ms + 1 if following_ms is not None else end
        expected_rows = db.execute("""
            SELECT count(*) FROM trade_claim WHERE (market_id,segment)=(%s,%s)
            AND version<=%s AND ts_ms>=%s AND ts_ms<%s
            """, (*keys, start, end)).fetchone()[0]
    output = physical_path(output)
    if output.suffix.lower() != ".parquet" or output.exists():
        raise ValueError("Snapshot requires a new .parquet output path")
    with TemporaryDirectory(prefix=".dataset-snapshot-", dir=output.parent) as working:
        pending = Path(working)/"snapshot.parquet"
        count = 0
        previous = None
        with db.transaction():
            with db.cursor(name="research_snapshot") as cursor:
                cursor.execute("""
                    SELECT agg_id,price,qty,first_id,last_id,ts_ms,maker FROM trade_claim
                    WHERE (market_id,segment)=(%s,%s) AND version<=%s AND ts_ms>=%s AND ts_ms<%s
                    ORDER BY ts_ms,sub_ns,agg_id
                    """, (market, segment, version, start, end))
                with pq.ParquetWriter(pending, SCHEMA) as writer:
                    while rows := cursor.fetchmany(BATCH_SIZE):
                        normalized = []
                        for agg, price, qty, first, last, ms, maker in rows:
                            if previous is not None and agg != previous+1:
                                raise ValueError("Snapshot order changed within the selected version")
                            previous = agg
                            numeric = (float(price), float(qty))
                            if not all(0 < n < float("inf") for n in numeric):
                                raise ValueError("Selected value cannot be exported to the research float64 schema")
                            normalized.append(dict(zip(COLUMNS, (agg, *numeric, first, last, ms, maker))))
                        writer.write_table(pa.Table.from_pylist(normalized, schema=SCHEMA))
                        count += len(rows)
        if count != expected_rows or pq.read_metadata(pending).num_rows != count:
            raise ValueError("Snapshot row count mismatch")
        replace_file(pending, output)
    return {"output": str(output), "rows": count, "dataset_version": version, "segment": segment}



# Only the catalog is persistent SQL. Trade indexes below exist in temporary staging.
LOCAL_DDL = """
CREATE TABLE IF NOT EXISTS imports (
 id INTEGER PRIMARY KEY, market TEXT NOT NULL, source TEXT NOT NULL,
 fingerprint TEXT, status TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS partitions (
 market TEXT NOT NULL, month TEXT NOT NULL, path TEXT NOT NULL UNIQUE,
 sha256 TEXT NOT NULL, first_ms INTEGER NOT NULL, last_ms INTEGER NOT NULL,
 rows INTEGER NOT NULL, import_id INTEGER NOT NULL REFERENCES imports,
 PRIMARY KEY(market,month)
);
"""
LOCAL_SCHEMA = pa.schema([(name, pa.string() if name in ("price", "qty") else
                           pa.bool_() if name == "is_buyer_maker" else pa.int64()) for name in COLUMNS])
NATIVE_SCHEMA = LOCAL_SCHEMA.append(pa.field("native_trade_id",pa.int64())).append(pa.field("source_type",pa.string()))
REPAIR_KEY = b"gg_native_repair_v1"
EVENT_KEY = b"gg_research_events_v1"
EVIDENCE_FIELDS = ('open','high','low','close','volume','quote_volume','count','taker_buy_volume','taker_buy_quote_volume')


def _proof_hash(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _binance_bytes(url, limit=8_000_000):
    from urllib.request import urlopen
    with urlopen(url,timeout=30) as response:
        data=response.read(limit+1)
    if len(data)>limit:raise ValueError('Official evidence response exceeds size bound')
    return data


def _minute_add(minutes, stamp, ident, price, qty, maker, *, count=1):
    arithmetic=Context(prec=4096);key=stamp//60000*60000;order=(stamp,ident)
    b=minutes.setdefault(key,dict(open=price,high=price,low=price,close=price,
        volume=Decimal(0),quote_volume=Decimal(0),count=0,taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),first=order,last=order))
    quote=arithmetic.multiply(price,qty)
    b['high']=max(b['high'],price);b['low']=min(b['low'],price)
    if order<b['first']:b['first']=order;b['open']=price
    if order>=b['last']:b['last']=order;b['close']=price
    b['count']+=count;b['volume']=arithmetic.add(b['volume'],qty);b['quote_volume']=arithmetic.add(b['quote_volume'],quote)
    if not maker:
        b['taker_buy_volume']=arithmetic.add(b['taker_buy_volume'],qty)
        b['taker_buy_quote_volume']=arithmetic.add(b['taker_buy_quote_volume'],quote)


def _native_source_evidence(stage, sources, archives, identity, duplicates):
    """Recompute evidence from exact native ZIPs and checksum-verified official 1m ZIPs."""
    import zipfile
    from urllib.error import HTTPError
    from io import BytesIO,TextIOWrapper
    from model_development.research_storage import digest
    if duplicates:raise ValueError('Source evidence requires unique native trades, including across input files')
    if any(p['unit']!='ms' for p in sources):raise ValueError('Official USD-M native evidence requires millisecond input')
    by_name={Path(p).name:physical_path(p) for p in archives}
    if len(by_name)!=len(archives) or len(archives)!=len(sources):raise ValueError('Supply one distinct daily native ZIP per CSV')
    if stage.execute('SELECT 1 FROM (SELECT ts,lag(ts) OVER (ORDER BY id) prior FROM native) WHERE ts<prior LIMIT 1').fetchone():
        raise ValueError('Native evidence IDs/time are not globally ordered')
    native_archives=[];kline_archives=[];verified={};minute_hash=sha256();total_rows=0
    def expected_hash(url, name):
        fields=_binance_bytes(url+'.CHECKSUM',4096).decode('ascii').split()
        if len(fields)!=2 or not re.fullmatch('[0-9a-fA-F]{64}',fields[0]) or fields[1].lstrip('*')!=name:
            raise ValueError('Invalid official archive CHECKSUM identity')
        return fields[0].lower()
    for source in sources:
        csv_path=Path(source['path']);name=csv_path.stem+'.zip'
        match=re.fullmatch(re.escape(identity[2])+r'-trades-(\d{4}-\d{2}-\d{2})\.zip',name)
        if not match or name not in by_name:raise ValueError('Source evidence requires matching SYMBOL-trades-YYYY-MM-DD.zip and CSV')
        day=datetime.strptime(match[1],'%Y-%m-%d').replace(tzinfo=timezone.utc)
        start=int(day.timestamp())*1000;end=start+86400000;archive=by_name[name]
        url='https://data.binance.vision/data/futures/um/daily/trades/'+identity[2]+'/'+name
        checksum=expected_hash(url,name)
        if digest(archive)!=checksum:raise ValueError('Native ZIP does not match official Binance checksum')
        with zipfile.ZipFile(archive) as zipped:
            if zipped.namelist()!=[csv_path.name]:raise ValueError('Native ZIP member identity does not match CSV')
            with zipped.open(csv_path.name) as member:
                if file_digest(member,'sha256').hexdigest()!=source['sha256']:raise ValueError('Native CSV does not match verified ZIP member')
        native_archives.append(dict(**file_identity(archive),sha256=checksum,url=url,csv_sha256=source['sha256']))
        minutes={}
        with closing(stage.execute('SELECT id,price,qty,ts,maker FROM native WHERE ts>=? AND ts<? ORDER BY ts,id',(start,end))) as rows:
            for ident,p,q,t,m in rows:
                _minute_add(minutes,t,ident,Decimal(p),Decimal(q),m);total_rows+=1
        kname=identity[2]+'-1m-'+match[1]+'.zip'
        kurl='https://data.binance.vision/data/futures/um/daily/klines/'+identity[2]+'/1m/'+kname
        try:
            kchecksum=expected_hash(kurl,kname);data=_binance_bytes(kurl)
        except HTTPError as error:
            if error.code!=404:raise
            kname=identity[2]+'-1m-'+match[1][:7]+'.zip'
            kurl='https://data.binance.vision/data/futures/um/monthly/klines/'+identity[2]+'/1m/'+kname
            kchecksum=expected_hash(kurl,kname);data=_binance_bytes(kurl)
        if sha256(data).hexdigest()!=kchecksum:raise ValueError('Kline ZIP does not match official Binance checksum')
        kline_archives.append(dict(url=kurl,sha256=kchecksum))
        with zipfile.ZipFile(BytesIO(data)) as zipped:
            if zipped.namelist()!=[kname[:-4]+'.csv']:raise ValueError('Invalid 1m kline ZIP member identity')
            with zipped.open(kname[:-4]+'.csv') as member, TextIOWrapper(member,encoding='utf-8-sig',newline='') as text:
                expected=['open_time','open','high','low','close','volume','close_time','quote_volume','count','taker_buy_volume','taker_buy_quote_volume','ignore']
                reader=csv.reader(text)
                first_row=next(reader,None)
                if first_row is None:raise ValueError('Official 1m kline schema mismatch')
                rows=reader if first_row==expected else chain([first_row],reader)
                n=0
                for fields in rows:
                    if len(fields)!=len(expected):raise ValueError('Official 1m kline schema mismatch')
                    row=dict(zip(expected,fields))
                    stamp=exact_integer(row['open_time'],'kline open time')
                    if not start<=stamp<end:continue
                    if stamp!=start+n*60000 or exact_integer(row['close_time'],'kline close time')!=stamp+59999:
                        raise ValueError('Kline evidence needs ordered complete UTC minutes')
                    reference={key:(exact_integer(row[key],key) if key=='count' else Decimal(row[key])) for key in EVIDENCE_FIELDS}
                    if any(not Decimal(v).is_finite() or v<0 for v in reference.values()):raise ValueError('Invalid kline evidence value')
                    observed=minutes.get(stamp)
                    if observed is None and reference['count']==0 and all(reference[k]==0 for k in EVIDENCE_FIELDS[4:]) and len({reference[k] for k in EVIDENCE_FIELDS[:4]})==1:
                        observed=reference  # Certify an empty bin; do not synthesize an event.
                    if observed is None or any(observed[key]!=reference[key] for key in EVIDENCE_FIELDS):
                        raise ValueError(f'Native evidence does not reconcile to official 1m candle at {stamp}')
                    verified[stamp]=reference;minute_hash.update(json.dumps([stamp,*[str(reference[k]) for k in EVIDENCE_FIELDS]]).encode()+b'\n');n+=1
                if n!=1440:raise ValueError('Official evidence needs all 1440 minutes of each native source day')
        print(f'Native source evidence verified: {match[1]} / 1440 minutes',file=sys.stderr,flush=True)
    if total_rows!=stage.execute('SELECT count(*) FROM native').fetchone()[0]:raise ValueError('Native timestamps fall outside declared archive UTC days')
    return dict(contract='binance_usdm_native_evidence_v1',coverage='reconciled_to_official_1m',market=list(identity),
                sources=[dict(sha256=p['sha256'],unit=p['unit']) for p in sources],native_archives=native_archives,
                kline_archives=kline_archives,minutes_verified=len(verified),native_rows=total_rows,
                checked_fields=list(EVIDENCE_FIELDS),minute_sha256=minute_hash.hexdigest()),verified


def native_gap_permissions(repairs):
    """Check receipt integrity/bindings once; the trusted publisher computes evidence."""
    allowed={}
    for note in repairs:
        if not isinstance(note,dict):raise ValueError('Invalid native repair metadata')
        proof=note.get('source_proof')
        if proof is None:
            if note.get('native_id_gaps'):raise ValueError('Sparse native repair has no source evidence')
            continue
        if (not isinstance(proof,dict) or not {'market','segment','start_ms','end_ms','sources','native_id_gaps','rows'}<=note.keys()
            or not isinstance(note['sources'],list) or any(not isinstance(s,dict) or not {'sha256','unit'}<=s.keys() for s in note['sources'])
            or not isinstance(note['native_id_gaps'],(list,tuple))
            or any(not isinstance(pair,(list,tuple)) or len(pair)!=2 for pair in note['native_id_gaps'])):
            raise ValueError('Native source proof metadata is incomplete')
        body={k:v for k,v in proof.items() if k!='proof_sha256'}
        if proof.get('proof_sha256')!=_proof_hash(body):raise ValueError('Native source proof checksum mismatch')
        if (proof.get('contract')!='binance_usdm_native_evidence_v1' or proof.get('coverage')!='reconciled_to_official_1m'
            or proof.get('market')!=note['market'] or proof.get('segment')!=note['segment']
            or proof.get('start_ms')!=note['start_ms'] or proof.get('end_ms')!=note['end_ms']
            or proof.get('sources')!=[dict(sha256=p['sha256'],unit=p['unit']) for p in note['sources']]
            or proof.get('checked_fields')!=list(EVIDENCE_FIELDS) or not proof.get('minutes_verified')
            or not proof.get('mixed_minutes_verified') or proof.get('mixed_status')!='matched'
            or proof.get('allowed_gap_pairs')!=[list(pair) for pair in note['native_id_gaps']]):
            raise ValueError('Native source proof identity/coverage mismatch')
        artifacts=proof.get('native_archives',[]);klines=proof.get('kline_archives',[])
        if (not artifacts or len(artifacts)!=len(proof['sources']) or len(klines)!=len(artifacts)
            or proof['market'][:2]!=['binance','usd-m'] or proof['minutes_verified']!=1440*len(artifacts)
            or proof.get('mixed_minutes_verified')!=((proof['end_ms']+59999)//60000-proof['start_ms']//60000)
            or proof.get('native_rows',0)<note['rows'] or not proof['start_ms']<proof['end_ms']):
            raise ValueError('Native source proof archive/interval evidence incomplete')
        days=set()
        for source,archive,kline in zip(proof['sources'],artifacts,klines):
            match=re.fullmatch(re.escape(proof['market'][2])+r'-trades-(\d{4}-\d{2}-\d{2})\.zip',Path(archive.get('path','')).name)
            if not match:raise ValueError('Native source proof archive identity mismatch')
            symbol=proof['market'][2];prefix='https://data.binance.vision/data/futures/um/daily/'
            day_kline=prefix+'klines/'+symbol+'/1m/'+symbol+'-1m-'+match[1]+'.zip'
            month_kline='https://data.binance.vision/data/futures/um/monthly/klines/'+symbol+'/1m/'+symbol+'-1m-'+match[1][:7]+'.zip'
            if (archive.get('url')!=prefix+'trades/'+symbol+'/'+Path(archive['path']).name
                or kline.get('url') not in (day_kline,month_kline)
                or source.get('unit')!='ms' or archive.get('csv_sha256')!=source['sha256']
                or any(not isinstance(v,str) or not re.fullmatch('[0-9a-f]{64}',v)
                       for v in (archive.get('sha256'),kline.get('sha256'),source['sha256'],proof.get('minute_sha256'),proof.get('mixed_minute_sha256')))):
                raise ValueError('Native source proof archive/hash binding mismatch')
            days.add(int(datetime.strptime(match[1],'%Y-%m-%d').replace(tzinfo=timezone.utc).timestamp())*1000)
        if any(t//86400000*86400000 not in days for t in range(proof['start_ms']//60000*60000,proof['end_ms'],60000)):
            raise ValueError('Native source proof does not cover replacement UTC days')
        for a,b in proof['allowed_gap_pairs']:
            if type(a) is not int or type(b) is not int or not 0<=a<b-1:raise ValueError('Invalid native gap evidence pair')
            allowed.setdefault((a,b),[]).append((proof['start_ms'],proof['end_ms']))
    return allowed


def repair_metadata(schema):
    return json.loads((schema.metadata or {}).get(REPAIR_KEY,b'[]'))


def event_contract(schema):
    value=(schema.metadata or {}).get(EVENT_KEY)
    if not value:
        if REPAIR_KEY in (schema.metadata or {}) or {'event_id','source_agg_trade_id','native_trade_id'} & set(schema.names):
            raise ValueError('Native identities require an explicit research event snapshot contract')
        return None
    contract=json.loads(value)
    if not isinstance(contract,dict) or contract.get('contract')!='research_events_v1':
        raise ValueError('Unsupported research event identity contract')
    return contract


def local_root():
    return physical_path(os.environ.get("GG_DATASET_ROOT",
        Path(__file__).resolve().parents[1] / "storage" / "datasets"))


@contextmanager
def catalog(root):
    import sqlite3
    root = physical_path(root)
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "catalog.sqlite", timeout=20)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript(LOCAL_DDL)
    try:
        with db:
            yield db
    finally:
        db.close()


def market_key(identity, segment):
    if any(not isinstance(v, str) or not v.strip() for v in (*identity, segment)):
        raise ValueError("Declare venue, product, symbol and source ID segment")
    return json.dumps([*identity, segment], separators=(",", ":"))


def local_part_name(identity, segment, month, token):
    """Human-readable market/month prefix with an immutable revision suffix."""
    venue, product, symbol = identity
    if not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", value)
               for value in (venue, product, symbol, segment)):
        raise ValueError("Market and segment names must be safe path components")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise ValueError("Invalid partition month")
    return f"assets/{symbol}/{venue}-{product}/{segment}/{month}--{token}.parquet"


def local_remove(root, identity, segment, month):
    from model_development.research_storage import exclusive_lock
    key=market_key(identity,segment)
    with exclusive_lock(physical_path(root)/"writer.lock"), catalog(root) as db:
        removed=db.execute("DELETE FROM partitions WHERE market=? AND month=?",(key,month)).rowcount
    return {"removed_partitions":removed,"month":month}


def local_assets(root):
    with catalog(root) as db:
        rows = db.execute("SELECT market,min(first_ms),max(last_ms) FROM partitions GROUP BY market").fetchall()
    return [dict(zip(("venue", "product", "symbol", "segment"), json.loads(key)),
                 backend="monthly", first=first, last=last, aggressor_side=True) for key, first, last in rows]


def local_parts(root, source):
    key = market_key((source["venue"],source["product"],source["symbol"]), source["segment"])
    with catalog(root) as db:
        rows = db.execute("SELECT month,path,sha256,first_ms,last_ms,rows FROM partitions "
                          "WHERE market=? ORDER BY month", (key,)).fetchall()
    return [dict(zip(("month","path","sha256","first","last","rows"), row)) for row in rows]


def part_batches(root, part, start=None, end=None, *, native_bounds=None):
    path = physical_path(Path(root) / part["path"])
    if not path.is_relative_to(physical_path(root)):
        raise ValueError("Invalid catalog data path")
    with pq.ParquetFile(path) as file:
        column = file.schema_arrow.get_field_index("timestamp")
        groups = []
        for n in range(file.num_row_groups):
            stats = file.metadata.row_group(n).column(column).statistics
            if stats is None or not stats.has_min_max:
                raise ValueError("Monthly part needs timestamp statistics")
            matches_time=(start is None or stats.max >= start) and (end is None or stats.min < end)
            matches_ids=False
            if native_bounds is not None:
                first=file.metadata.row_group(n).column(file.schema_arrow.get_field_index('first_trade_id')).statistics
                last=file.metadata.row_group(n).column(file.schema_arrow.get_field_index('last_trade_id')).statistics
                matches_ids=(first is None or last is None or not first.has_min_max or not last.has_min_max
                             or first.min<=native_bounds[1] and last.max>=native_bounds[0])
            if matches_time or matches_ids:
                groups.append(n)
        yield from file.iter_batches(batch_size=BATCH_SIZE, row_groups=groups, use_threads=False)


def local_import(root, path, identity, segment, selection, *, replace_range=None):
    import sqlite3
    from tempfile import TemporaryDirectory
    from uuid import uuid4
    from model_development.research_storage import exclusive_lock

    root, path = physical_path(root), physical_path(path)
    key = market_key(identity, segment)
    if replace_range and (replace_range[0] >= replace_range[1] or
                          selection.start_ms != replace_range[0] or selection.end_ms != replace_range[1]):
        raise ValueError("Replacement requires matching explicit --from/--to bounds")
    root.mkdir(parents=True, exist_ok=True)
    initial = file_identity(path)
    generated = []
    with exclusive_lock(root/"writer.lock"), catalog(root) as db, TemporaryDirectory(dir=root, prefix=".import-") as tmp:
        db.execute("UPDATE imports SET status='FAILED' WHERE status='RUNNING'")
        run = db.execute("INSERT INTO imports(market,source,status) VALUES (?,?,'RUNNING')",
                         (key,json.dumps({**initial,"selection":asdict(selection),"replace":replace_range}))).lastrowid
        db.commit()
        try:
            with closing(sqlite3.connect(Path(tmp)/"stage.sqlite")) as stage:
                stage.execute("PRAGMA temp_store=FILE")
                stage.execute("PRAGMA cache_size=-8192")
                stage.execute("CREATE TABLE incoming(month TEXT,agg INTEGER,price TEXT,qty TEXT,"
                              "first INTEGER,last INTEGER,ts INTEGER,maker INTEGER)")
                stage.execute("CREATE TABLE merged(agg INTEGER PRIMARY KEY,price TEXT,qty TEXT,"
                              "first INTEGER,last INTEGER,ts INTEGER,maker INTEGER)")
                fingerprint = sha256()
                read = duplicates = 0
                previous = None
                pending = []
                for _, agg, price, qty, first, last, stamp, sub, maker in trades(path,selection):
                    if sub:
                        raise ValueError("Monthly research storage requires millisecond timestamps")
                    if previous is not None and (stamp < previous[0] or agg < previous[1]):
                        raise ValueError("Input trade order is not chronological within its declared ID segment")
                    previous = stamp, agg
                    # Decimal text preserves source precision with no numeric metadata per trade.
                    values = [format(value, "f") for value in (price,qty)]
                    values = [v.rstrip("0").rstrip(".") if "." in v else v for v in values]
                    month = datetime.fromtimestamp(stamp//1000,timezone.utc).strftime("%Y-%m")
                    row = (month,agg,*values,first,last,stamp,int(maker))
                    fingerprint.update((json.dumps(row,separators=(",",":"))+"\n").encode())
                    pending.append(row)
                    read += 1
                    if len(pending) >= BATCH_SIZE:
                        stage.executemany("INSERT OR IGNORE INTO incoming VALUES (?,?,?,?,?,?,?,?)",pending)
                        pending.clear()
                        print(f"Read {read:,} records",file=sys.stderr,flush=True)
                stage.executemany("INSERT OR IGNORE INTO incoming VALUES (?,?,?,?,?,?,?,?)",pending)
                stage.execute("CREATE TABLE distinct_incoming AS SELECT DISTINCT * FROM incoming")
                if stage.execute("SELECT agg FROM distinct_incoming GROUP BY agg HAVING count(*)>1 LIMIT 1").fetchone():
                    raise ValueError("Conflicting source values for the same trade ID")
                stage.execute("DROP TABLE incoming")
                stage.execute("ALTER TABLE distinct_incoming RENAME TO incoming")
                stage.execute("CREATE UNIQUE INDEX incoming_id ON incoming(agg)")
                if file_identity(path) != initial:
                    raise ValueError("Source changed during import")
                digest = fingerprint.hexdigest()
                prior = db.execute("SELECT id,summary FROM imports WHERE market=? AND fingerprint=? AND status='COMMITTED' ORDER BY id DESC LIMIT 1",
                                   (key,digest+json.dumps(replace_range))).fetchone()
                if prior:
                    summary=json.loads(prior[1])
                    active=dict(db.execute("SELECT month,import_id FROM partitions WHERE market=?",(key,)))
                    if summary["months"] and all(active.get(month)==prior[0] for month in summary["months"]):
                        db.execute("DELETE FROM imports WHERE id=?",(run,))
                        db.commit()
                        return {**summary,"status":"already_committed","inserted":0}
                incoming = stage.execute("SELECT count(*) FROM incoming").fetchone()[0]
                duplicates = read-incoming
                months = [r[0] for r in stage.execute("SELECT DISTINCT month FROM incoming ORDER BY month")]
                changed = []
                inserted = gaps = removed = 0
                source = dict(zip(("venue","product","symbol"),identity),segment=segment)
                parts = local_parts(root,source)
                for month in months:
                    stage.execute("DELETE FROM merged")
                    old = next((p for p in parts if p["month"]==month),None)
                    if old:
                        with pq.ParquetFile(root/old['path']) as existing:
                            if repair_metadata(existing.schema_arrow):
                                raise ValueError('This month contains native repairs; ordinary aggTrades import would discard source identities')
                        for batch in part_batches(root,old):
                            values = batch.to_pydict()
                            records = zip(*(values[n] for n in COLUMNS))
                            for chunk in iter(lambda:list(islice(records,BATCH_SIZE)),[]):
                                keep = []
                                for agg,price,qty,first,last,stamp,maker in chunk:
                                    if replace_range and replace_range[0] <= stamp < replace_range[1]:
                                        removed += 1
                                    else:
                                        keep.append((agg,price,qty,first,last,stamp,int(maker)))
                                stage.executemany("INSERT INTO merged VALUES (?,?,?,?,?,?,?)",keep)
                    before = stage.total_changes
                    stage.execute("INSERT OR IGNORE INTO merged SELECT agg,price,qty,first,last,ts,maker FROM incoming WHERE month=?",(month,))
                    added = stage.total_changes-before
                    conflict = stage.execute("""
                        SELECT 1 FROM incoming i JOIN merged m ON i.agg=m.agg WHERE i.month=?
                        AND (i.price,i.qty,i.first,i.last,i.ts,i.maker) != (m.price,m.qty,m.first,m.last,m.ts,m.maker) LIMIT 1
                        """,(month,)).fetchone()
                    if conflict:
                        raise ValueError("Conflicting overlap. Use explicit replacement bounds after reviewing the source")
                    month_rows = stage.execute("SELECT count(*) FROM incoming WHERE month=?",(month,)).fetchone()[0]
                    duplicates += month_rows-added
                    inserted += added
                    if not added and not replace_range:
                        continue
                    ordered = stage.execute("SELECT agg,price,qty,first,last,ts,maker FROM merged ORDER BY ts,agg")
                    filename = local_part_name(identity,segment,month,uuid4().hex)
                    target = root/filename
                    target.parent.mkdir(parents=True,exist_ok=True)
                    count = 0
                    first_ms = last_ms = previous_id = None
                    generated.append(target)
                    with pq.ParquetWriter(target,LOCAL_SCHEMA,compression="zstd") as writer:
                        while rows := ordered.fetchmany(BATCH_SIZE):
                            for row in rows:
                                if previous_id is not None and row[0] <= previous_id:
                                    raise ValueError("Trade IDs or timestamps overlap existing data in another order")
                                gaps += int(previous_id is not None and row[0] != previous_id+1)
                                previous_id = row[0]
                            first_ms = rows[0][5] if first_ms is None else first_ms
                            last_ms = rows[-1][5]
                            writer.write_table(pa.Table.from_pylist([dict(zip(COLUMNS,(*r[:6],bool(r[6])))) for r in rows],schema=LOCAL_SCHEMA))
                            count += len(rows)
                    # Check the neighboring monthly files without scanning their payload.
                    earlier=[p for p in parts if p["month"]<month]
                    later=[p for p in parts if p["month"]>month]
                    for neighbor,before in ((earlier[-1] if earlier else None,True),
                                            (later[0] if later else None,False)):
                        if neighbor:
                            with pq.ParquetFile(root/neighbor["path"]) as nf:
                                group=nf.num_row_groups-1 if before else 0
                                edge=nf.read_row_group(group,columns=["agg_trade_id","timestamp","first_trade_id","last_trade_id"]).to_pydict()
                            boundary=edge["agg_trade_id"][-1 if before else 0]
                            column='agg'
                            if boundary is None:
                                boundary=edge['last_trade_id' if before else 'first_trade_id'][-1 if before else 0]
                                column='first' if before else 'last'
                            current=stage.execute(f"SELECT {column} FROM merged ORDER BY ts,agg "+("ASC" if before else "DESC")+" LIMIT 1").fetchone()[0]
                            if (before and boundary>=current) or (not before and boundary<=current):
                                raise ValueError("Trade ID overlap across months. Review declared source segment")
                            gaps+=int(abs(boundary-current)!=1)
                    with target.open("r+b") as handle:
                        part_digest = sha256()
                        while block := handle.read(1024*1024):
                            part_digest.update(block)
                        os.fsync(handle.fileno())
                    if pq.read_metadata(target).num_rows != count:
                        raise ValueError("Monthly part row count mismatch")
                    changed.append((key,month,filename,part_digest.hexdigest(),first_ms,last_ms,count,run))
                # All file publication precedes a single catalog commit.
                summary = dict(status="committed",read=read,inserted=inserted,exact_duplicates=duplicates,
                               replaced=removed,months=[row[1] for row in changed],gap_candidates=gaps)
                for row in changed:
                    db.execute("INSERT OR REPLACE INTO partitions VALUES (?,?,?,?,?,?,?,?)",row)
                db.execute("UPDATE imports SET status='COMMITTED',fingerprint=?,summary=? WHERE id=?",
                           (digest+json.dumps(replace_range),json.dumps(summary),run))
                db.commit()
                return summary
        except BaseException as error:
            db.rollback()
            db.execute("UPDATE imports SET status='FAILED',summary=? WHERE id=?",
                       (json.dumps({"error":type(error).__name__}),run))
            db.commit()
            for target in generated:
                target.unlink(missing_ok=True)
            raise


def local_import_source(root, path, identity, segment, selection, *, replace_range=None):
    """Bootstrap large Parquet archives one calendar month at a time."""
    if (path.suffix.lower() != ".parquet" or selection.row_groups is not None
            or selection.skip or selection.limit or replace_range is not None):
        return local_import(root,path,identity,segment,selection,replace_range=replace_range)
    initial=file_identity(path)
    with pq.ParquetFile(path) as file:
        columns=[file.schema_arrow.names[n] for n in column_indices(file.schema_arrow.names)]
        index=file.schema_arrow.get_field_index(columns[5])
        groups=[]
        for n in range(file.num_row_groups):
            stats=file.metadata.row_group(n).column(index).statistics
            if stats is None or not stats.has_min_max:
                raise ValueError("Long Parquet migration requires timestamp row-group statistics")
            if not isinstance(stats.min,int) or not isinstance(stats.max,int):
                raise ValueError("Long Parquet migration requires integer source timestamps")
            groups.append((n,stats.min*FACTORS[selection.unit]//1_000_000,
                           stats.max*FACTORS[selection.unit]//1_000_000))
    if not groups:
        raise ValueError("Parquet source has no row groups")
    first_ms=max(min(g[1] for g in groups),selection.start_ms or 0)
    last=min(max(g[2] for g in groups),
             selection.end_ms-1 if selection.end_ms is not None else max(g[2] for g in groups))
    if first_ms>last:
        raise ValueError("Parquet source has no trades in the selected UTC range")
    first=datetime.fromtimestamp(first_ms/1000,timezone.utc)
    start=datetime(first.year,first.month,1,tzinfo=timezone.utc)
    results=[]
    while int(start.timestamp()*1000)<=last:
        end=datetime(start.year+(start.month==12),start.month%12+1,1,tzinfo=timezone.utc)
        lower=max(int(start.timestamp()*1000),first_ms)
        upper=min(int(end.timestamp()*1000),last+1)
        relevant=[n for n,left,right in groups if right>=lower and left<upper]
        if relevant:
            if file_identity(path)!=initial:
                raise ValueError("Archive changed during monthly migration")
            print(f"Import month {start:%Y-%m}",file=sys.stderr,flush=True)
            chosen=Selection(selection.unit,(min(relevant),max(relevant)+1),start_ms=lower,end_ms=upper)
            results.append(local_import(root,path,identity,segment,chosen))
        start=end
    if file_identity(path)!=initial:
        raise ValueError("Archive changed during monthly migration")
    return {"status":"completed_months","read":sum(r["read"] for r in results),
            "inserted":sum(r["inserted"] for r in results),"months":results}


def automatic_repair_bounds(root, parts, stage):
    """Find source-backed omissions, then close one explicit envelope over whole events."""
    from model_development.research_storage import digest
    count,first_id,last_id,first_ms,last_ms=stage.execute(
        'SELECT count(*),min(id),max(id),min(ts),max(ts) FROM native').fetchone()
    if not count:raise ValueError('Native CSV has no trades')
    if stage.execute('SELECT 1 FROM (SELECT ts,lag(ts) OVER (ORDER BY id) AS prior FROM native) WHERE ts<prior LIMIT 1').fetchone():
        raise ValueError('Native CSVs disagree on global native-ID/time order')
    stage.execute('CREATE INDEX native_time ON native(ts,id)')
    stage.execute('CREATE TABLE coverage(a INTEGER PRIMARY KEY,b INTEGER,ts INTEGER,price TEXT,qty TEXT,maker INTEGER,kind TEXT)')
    parents=[]; previous=None
    left=datetime.fromtimestamp(first_ms/1000,timezone.utc).strftime('%Y-%m')
    right=datetime.fromtimestamp(last_ms/1000,timezone.utc).strftime('%Y-%m')
    for part in parts:
        if not left<=part['month']<=right:continue
        print(f'Detect native coverage: {part["month"]}',file=sys.stderr,flush=True)
        if digest(root/part['path'])!=part['sha256']:raise ValueError('Catalog partition checksum mismatch')
        parents.append(part)
        with closing(part_batches(root,part,first_ms,last_ms+1,native_bounds=(first_id,last_id))) as batches:
            for batch in batches:
                selected=[]
                for row in batch.to_pylist():
                    a,b,t=row['first_trade_id'],row['last_trade_id'],row['timestamp']
                    if a<0 or b<a or (previous and (a<=previous[1] or t<previous[2])):
                        raise ValueError('Automatic repair requires ordered, non-overlapping source native-ID ranges')
                    previous=(a,b,t)
                    if a<=last_id and b>=first_id or first_ms<=t<=last_ms:
                        selected.append((a,b,t,row['price'],row['qty'],int(row['is_buyer_maker']),row.get('source_type','aggTrades')))
                stage.executemany('INSERT INTO coverage VALUES (?,?,?,?,?,?,?)',selected)
    # Merge in native-ID order: an elapsed-time pause alone is not evidence of loss.
    issues=[]; missing=0; seed_start=seed_end=None; examples=[]; arithmetic=Context(prec=4096)
    conflicts=legacy_comparisons=0
    def same_decimal(native,stored):
        nonlocal legacy_comparisons
        value=Decimal(stored)
        if native==value:return True
        # Old Parquet imports preserve binary64 expansions; accept only that float's
        # exact shortest decimal representative, never a numeric tolerance.
        legacy=float(value)
        if native==Decimal(str(legacy)) and value==Decimal.from_float(legacy):
            legacy_comparisons+=1
            return True
        return False
    with closing(stage.execute('SELECT id,price,qty,ts,maker FROM native ORDER BY id')) as native, \
         closing(stage.execute('SELECT * FROM coverage ORDER BY a')) as existing:
        row=next(native,None)
        def uncovered(value):
            nonlocal missing,seed_start,seed_end
            missing+=1; t=value[3]
            seed_start=t if seed_start is None else min(seed_start,t)
            seed_end=t+1 if seed_end is None else max(seed_end,t+1)
            if len(examples)<10:examples.append(dict(native_trade_id=value[0],timestamp=t))
        for a,b,t,p,q,m,kind in existing:
            while row is not None and row[0]<a:
                uncovered(row);row=next(native,None)
            volume=Decimal(0); observed=0; mismatch=False
            while row is not None and row[0]<=b:
                observed+=1; volume=arithmetic.add(volume,Decimal(row[2]))
                mismatch |= not same_decimal(Decimal(row[1]),p) or row[4]!=m or (kind=='trades' and row[3]!=t)
                row=next(native,None)
            if mismatch or (first_id<=a<=b<=last_id and (not observed or not same_decimal(volume,q))):
                conflicts+=1
                if conflicts<=10:issues.append(f'Native CSV conflicts with existing {kind} range {a}..{b}; automatic repair will not overwrite conflicts')
        while row is not None:
            uncovered(row);row=next(native,None)
    detection=dict(mode='automatic',source_window_ms=[first_ms,last_ms+1],
                   uncovered_native_rows=missing,uncovered_examples=examples,
                   source_conflicts=conflicts,legacy_binary64_comparisons=legacy_comparisons,
                   policy='One replacement envelope over source-backed omissions, closed over whole aggregates and same-ms events')
    if conflicts:issues.append(f'Native CSV conflicts with {conflicts} existing source ranges')
    if seed_start is None:return None,None,detection,issues,parents
    start,end=seed_start,seed_end
    # Time selection must include all IDs of every removed aggregate, and vice versa.
    while True:
        a,b=stage.execute('SELECT min(id),max(id) FROM native WHERE ts>=? AND ts<?',(start,end)).fetchone()
        lo,hi,old_start,old_end=stage.execute(
            'SELECT min(a),max(b),min(ts),max(ts) FROM coverage WHERE (ts>=? AND ts<?) OR (a<=? AND b>=?)',
            (start,end,b,a)).fetchone()
        if lo is None:break
        native_start,native_end=stage.execute('SELECT min(ts),max(ts) FROM native WHERE id BETWEEN ? AND ?',(lo,hi)).fetchone()
        if lo<first_id or hi>last_id:
            issues.append('Native CSV does not cover the complete boundary aggregate; supply adjacent native CSVs')
        new_start=min(start,old_start,native_start if native_start is not None else start)
        new_end=max(end,old_end+1,native_end+1 if native_end is not None else end)
        if (new_start,new_end)==(start,end):break
        start,end=new_start,new_end
    detection.update(seed_window_ms=[seed_start,seed_end],replacement_window_ms=[start,end],
                     expanded_for_aggregate_boundaries=(start,end)!=(seed_start,seed_end))
    return start,end,detection,issues,parents


@contextmanager
def native_repair_plan(root, paths, identity, segment, start, end, unit, *, auto_bounds=False, native_archives=()):
    """Read-only source/catalog preview. Scratch indexes never become catalog data."""
    import sqlite3
    from tempfile import TemporaryDirectory
    from model_development.research_storage import digest
    if auto_bounds and (start is not None or end is not None):
        raise ValueError('--auto-bounds cannot be combined with --from/--to')
    if identity[:2] != ('binance','usd-m') or (not auto_bounds and (start is None or end is None or start>=end)):
        raise ValueError('Native repair requires Binance USD-M and increasing UTC bounds')
    root=physical_path(root)
    with closing(sqlite3.connect((root/'catalog.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
        records=db.execute('SELECT month,path,sha256,first_ms,last_ms,rows FROM partitions WHERE market=? ORDER BY month',
                           (market_key(identity,segment),)).fetchall()
    parts=[dict(zip(('month','path','sha256','first','last','rows'),r)) for r in records]
    provenance=[]; before=after=None; read=duplicates=0;retain_all=auto_bounds or bool(native_archives)
    with TemporaryDirectory(prefix='gg-native-repair-') as folder, closing(sqlite3.connect(Path(folder)/'native.sqlite')) as stage:
        stage.execute('CREATE TABLE native(id INTEGER PRIMARY KEY,price TEXT,qty TEXT,ts INTEGER,maker INTEGER)')
        for path in paths:
            path=physical_path(path); initial=file_identity(path); previous=None
            print(f'Preview native CSV: {path.name}',file=sys.stderr,flush=True)
            with path.open(encoding='utf-8-sig',newline='') as handle:
                columns=['id','price','qty','quote_qty','time','is_buyer_maker']
                reader=csv.reader(handle);first_row=next(reader,None)
                if first_row is None:raise ValueError('Native CSV is empty')
                headerless=first_row!=columns
                rows=chain([first_row],reader) if headerless else reader
                for number,fields in enumerate(rows,1 if headerless else 2):
                    if len(fields)!=len(columns):raise ValueError(f'Native CSV row {number}: invalid column count')
                    row=dict(zip(columns,fields))
                    if None in row or any(value is None for value in row.values()):
                        raise ValueError(f'Native CSV row {number}: wrong field count')
                    ident=exact_integer(row['id'],'native trade id')
                    ms,sub=divmod(exact_integer(row['time'],'time')*FACTORS[unit],1_000_000)
                    if ident<0 or sub or not 100_000_000_000<=ms<=99_999_999_999_999:
                        raise ValueError(f'Native CSV row {number}: invalid ID or non-millisecond timestamp')
                    price=source_decimal(row['price'],'price');qty=source_decimal(row['qty'],'qty')
                    if native_archives:
                        quote=source_decimal(row['quote_qty'],'quote quantity');product=Context(prec=4096).multiply(price,qty)
                        product=product.quantize(Decimal(1).scaleb(quote.as_tuple().exponent),rounding=ROUND_DOWN,context=Context(prec=4096))
                        if quote!=product:raise ValueError(f'Native CSV row {number}: quote quantity does not equal price times quantity')
                    flag=row['is_buyer_maker'].strip().lower()
                    if flag not in MAKER:raise ValueError(f'Native CSV row {number}: invalid maker flag')
                    if previous and (ms<previous[0] or ident<previous[1]):
                        raise ValueError(f'Native CSV row {number}: native IDs/time are out of order')
                    previous=(ms,ident);read+=1
                    if not retain_all and ms<start:
                        if before is None or (ms,ident)>before:before=(ms,ident)
                    elif not retain_all and ms>=end:
                        if after is None or (ms,ident)<after:after=(ms,ident)
                    else:
                        item=(ident,format(price,'f'),format(qty,'f'),ms,int(MAKER[flag]))
                        saved=stage.execute('SELECT id,price,qty,ts,maker FROM native WHERE id=?',(ident,)).fetchone()
                        if saved:
                            if (saved[0],Decimal(saved[1]),Decimal(saved[2]),*saved[3:]) != (ident,price,qty,ms,item[4]):
                                raise ValueError(f'Conflicting native trade ID {ident}')
                            duplicates+=1
                        else:stage.execute('INSERT INTO native VALUES (?,?,?,?,?)',item)
            checksum=digest(path)
            if file_identity(path)!=initial:raise ValueError('Native CSV changed during preview')
            provenance.append(dict(**initial,sha256=checksum,source_type='binance_usdm_trades',unit=unit))
        source_evidence,verified_minutes=_native_source_evidence(stage,provenance,native_archives,identity,duplicates) if native_archives else (None,{})
        detection=None; discovery_issues=[]; discovery_parents=[]
        if auto_bounds:
            start,end,detection,discovery_issues,discovery_parents=automatic_repair_bounds(root,parts,stage)
            if start is None:
                summary=dict(contract='native_repair_v1',market=list(identity),segment=segment,
                             status='blocked' if discovery_issues else 'no_repair_needed',sources=provenance,parents=discovery_parents,
                             detection=detection,rows=0,source_rows=read,issues=sorted(set(discovery_issues)),
                             publishable=not discovery_issues,unverified_coverage='Only supplied native rows were compared; absent rows and coverage outside the CSV are not certified.')
                if source_evidence is not None:summary['source_verification']=source_evidence
                summary['preview_sha256']=sha256(json.dumps(summary,sort_keys=True).encode()).hexdigest()
                yield summary,stage,[]
                return
        if retain_all:
            before=stage.execute('SELECT ts,id FROM native WHERE ts<? ORDER BY ts DESC,id DESC LIMIT 1',(start,)).fetchone()
            after=stage.execute('SELECT ts,id FROM native WHERE ts>=? ORDER BY ts,id LIMIT 1',(end,)).fetchone()
            stage.execute('DELETE FROM native WHERE ts<? OR ts>=?',(start,end))
        left=datetime.fromtimestamp(start/1000,timezone.utc).strftime('%Y-%m')
        right=datetime.fromtimestamp((end-1)/1000,timezone.utc).strftime('%Y-%m')
        affected=[p for p in parts if left<=p['month']<=right]
        if not affected:raise ValueError('No existing monthly partitions cover the repair period')
        selected=stage.execute('SELECT count(*),min(id),max(id),min(ts),max(ts) FROM native').fetchone()
        count,first_id,last_id,first_ms,last_ms=selected
        if not count:raise ValueError('No native trades in the replacement interval')
        issues=list(discovery_issues); gaps=[]; previous=None; volume=Decimal(0); arithmetic=Context(prec=4096)
        for ident,qty,stamp in stage.execute('SELECT id,qty,ts FROM native ORDER BY ts,id'):
            if previous is not None and ident!=previous+1:gaps.append((previous,ident))
            previous=ident;volume=arithmetic.add(volume,Decimal(qty))
        if gaps and source_evidence is None:issues.append(f'Native ID continuity incomplete: {gaps[:5]}')
        if before is None or before[1]+1!=first_id:
            issues.append('Native CSV does not prove the left UTC boundary: supply the preceding native trade')
        if after is None or after[1]!=last_id+1:
            issues.append('Native CSV does not prove the right UTC boundary: supply the following native trade')
        removed=overlap=conflicts=0;old_volume=Decimal(0);edge_before=edge_after=None
        parents=list(discovery_parents);mixed={};enclosing_start=start//60000*60000;enclosing_end=(end+59999)//60000*60000
        def legacy_decimal(text):
            value=Decimal(text);binary=float(value)
            return Decimal(str(binary)) if value==Decimal.from_float(binary) else value
        for part in parts:
            if part in affected:
                print(f'Validate repair partition: {part["month"]}',file=sys.stderr,flush=True)
                if digest(root/part['path'])!=part['sha256']:raise ValueError('Catalog partition checksum mismatch')
                batches=part_batches(root,part)
                if part not in parents:parents.append(part)
            elif part['last']<start and part==next((p for p in reversed(parts) if p['last']<start),None):
                with pq.ParquetFile(root/part['path']) as file:
                    edge=file.read_row_group(file.num_row_groups-1)
                    batches=[edge.slice(len(edge)-1,1).to_batches()[0]]
            elif part['first']>=end and part==next((p for p in parts if p['first']>=end),None):
                with pq.ParquetFile(root/part['path']) as file:
                    batches=[file.read_row_group(0).slice(0,1).to_batches()[0]]
            else:continue
            if part not in parents:
                if digest(root/part['path'])!=part['sha256']:raise ValueError('Repair boundary partition checksum mismatch')
                parents.append(part)
            for batch in batches:
                for row in batch.to_pylist():
                    a,b,stamp=row['first_trade_id'],row['last_trade_id'],row['timestamp']
                    if start<=stamp<end:
                        removed+=1;old_volume=arithmetic.add(old_volume,Decimal(row['qty']))
                        overlap+=stage.execute('SELECT count(*) FROM native WHERE id BETWEEN ? AND ?',(a,b)).fetchone()[0]
                        if a<first_id or b>last_id:
                            conflicts+=1;issues.append(f'Aggregate/native range {a}..{b} crosses replacement bounds; expand UTC interval')
                    else:
                        if source_evidence is not None and enclosing_start<=stamp<enclosing_end:
                            _minute_add(mixed,stamp,a,legacy_decimal(row['price']),legacy_decimal(row['qty']),row['is_buyer_maker'])
                        if a<=last_id and b>=first_id:
                            conflicts+=1;issues.append(f'Retained aggregate/native range {a}..{b} overlaps replacement IDs; expand UTC interval')
                        edge=(stamp,a,b)
                        if stamp<start and (edge_before is None or stamp>=edge_before[0]):edge_before=edge
                        if stamp>=end and (edge_after is None or stamp<edge_after[0]):edge_after=edge
        if edge_before is None or edge_before[2]+1!=first_id:
            issues.append('Existing left native-ID coverage does not join replacement; expand repair UTC bounds')
        if edge_after is None or edge_after[1]!=last_id+1:
            issues.append('Existing right native-ID coverage does not join replacement; expand repair UTC bounds')
        months=[r[0] for r in stage.execute("SELECT DISTINCT strftime('%Y-%m',ts/1000,'unixepoch') FROM native ORDER BY 1")]
        if months!=[p['month'] for p in affected]:issues.append('Replacement needs existing partitions and native rows in every affected month')
        source_proof=None
        if source_evidence is not None:
            for i,p,q,t,m in stage.execute('SELECT id,price,qty,ts,maker FROM native ORDER BY ts,id'):
                _minute_add(mixed,t,i,Decimal(p),Decimal(q),m)
            mixed_hash=sha256();mixed_failures=[]
            for stamp in range(enclosing_start,enclosing_end,60000):
                reference=verified_minutes.get(stamp);observed=mixed.get(stamp)
                if reference is not None and reference['count']==0 and observed is None:observed=reference
                if reference is None or observed is None or any(observed[k]!=reference[k] for k in EVIDENCE_FIELDS if k!='count'):
                    mixed_failures.append(stamp)
                else:mixed_hash.update(json.dumps([stamp,*[str(observed[k]) for k in EVIDENCE_FIELDS if k!='count']]).encode()+b'\n')
            if mixed_failures:issues.append(f'Mixed repair does not reconcile to source evidence at minute(s) {mixed_failures[:5]}')
            else:
                source_proof=dict(source_evidence,segment=segment,start_ms=start,end_ms=end,
                    allowed_gap_pairs=[list(pair) for pair in gaps],mixed_status='matched',
                    mixed_minutes_verified=(enclosing_end-enclosing_start)//60000,mixed_minute_sha256=mixed_hash.hexdigest())
                source_proof['proof_sha256']=_proof_hash(source_proof)
        operation=dict(contract='native_repair_v1',market=list(identity),segment=segment,start_ms=start,end_ms=end,sources=provenance)
        semantic=dict(operation,sources=[{k:p[k] for k in ('sha256','source_type','unit')} for p in provenance])
        if source_proof is not None:semantic['source_proof_sha256']=source_proof['proof_sha256']
        repair_id=sha256(json.dumps(semantic,sort_keys=True).encode()).hexdigest()
        summary=dict(**operation,repair_id=repair_id,parents=parents,rows=count,source_rows=read,
                     start_utc=datetime.fromtimestamp(start/1000,timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z'),
                     end_exclusive_utc=datetime.fromtimestamp(end/1000,timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z'),
                     native_id_bounds=[first_id,last_id],observed_ms=[first_ms,last_ms],volume=str(volume),
                     removed_rows=removed,removed_volume=str(old_volume),overlap_native_ids=overlap,
                     exact_native_duplicates=duplicates,conflicts=conflicts+(detection['source_conflicts'] if detection else 0),issues=sorted(set(issues)),
                     native_id_gaps=gaps,boundary_native_trades=dict(before=before,after=after),
                     publishable=not issues,unverified_coverage='Outside explicit repair UTC bounds remains aggregate-source coverage; aggregate ID continuity does not prove native completeness.')
        if detection is not None:summary['detection']=detection
        if source_proof is not None:summary['source_proof']=source_proof
        summary['preview_sha256']=sha256(json.dumps(summary,sort_keys=True).encode()).hexdigest()
        yield summary,stage,affected


def native_repair(root, paths, identity, segment, start, end, unit, expected=None, *, auto_bounds=False, native_archives=()):
    """Mandatory preview, then explicit token-bound atomic repair publication."""
    from uuid import uuid4
    from heapq import merge
    from model_development.research_storage import exclusive_lock,digest
    root=physical_path(root)
    def execute():
        with native_repair_plan(root,paths,identity,segment,start,end,unit,auto_bounds=auto_bounds,native_archives=native_archives) as (preview,stage,parts):
            if expected is None:return preview
            if not preview['publishable']:raise ValueError('Repair cannot publish: '+'; '.join(preview['issues']))
            if preview.get('status')=='no_repair_needed':
                if preview['preview_sha256']!=expected:
                    with catalog(root) as db:
                        active=dict(db.execute('SELECT month,path FROM partitions WHERE market=?',(market_key(identity,segment),)))
                        for (saved,) in db.execute("SELECT summary FROM imports WHERE market=? AND status='COMMITTED' ORDER BY id DESC",(market_key(identity,segment),)):
                            receipt=json.loads(saved)
                            if (receipt.get('preview_sha256')==expected and receipt.get('sources')==preview['sources']
                                and all(active.get(p['month'])==p['path'] for p in receipt.get('partitions',[]))):
                                return dict(receipt,status='already_committed')
                    raise ValueError('Repair preview changed; review a fresh preview before publication')
                return preview
            repair_start,repair_end=preview['start_ms'],preview['end_ms']
            with catalog(root) as db:
                prior=db.execute("SELECT id,summary FROM imports WHERE fingerprint=? AND status='COMMITTED' ORDER BY id DESC LIMIT 1",(preview['repair_id'],)).fetchone()
                if prior:
                    receipt=json.loads(prior[1])
                    active=dict(db.execute('SELECT month,import_id FROM partitions WHERE market=?',(market_key(identity,segment),)))
                    if all(active.get(m)==prior[0] for m in receipt['months']):
                        return dict(receipt,status='already_committed')
                if preview['preview_sha256']!=expected:raise ValueError('Repair preview changed; review a fresh preview before publication')
                key=market_key(identity,segment)
                run=db.execute("INSERT INTO imports(market,source,fingerprint,status) VALUES (?,?,?,'RUNNING')",
                               (key,json.dumps(preview),preview['repair_id'])).lastrowid
                db.commit();generated=[];changed=[]
                try:
                    for part in parts:
                        def retained():
                            with closing(part_batches(root,part)) as batches:
                                for batch in batches:
                                    for row in batch.to_pylist():
                                        if not repair_start<=row['timestamp']<repair_end:
                                            yield dict(row,native_trade_id=row.get('native_trade_id'),source_type=row.get('source_type','aggTrades'))
                        month=part['month']
                        def native_rows():
                            with closing(stage.execute("SELECT id,price,qty,ts,maker FROM native WHERE strftime('%Y-%m',ts/1000,'unixepoch')=? ORDER BY ts,id",(month,))) as cursor:
                                for i,p,q,t,m in cursor:
                                    yield dict(agg_trade_id=None,price=p,qty=q,first_trade_id=i,last_trade_id=i,timestamp=t,
                                               is_buyer_maker=bool(m),native_trade_id=i,source_type='trades')
                        filename=local_part_name(identity,segment,month,uuid4().hex)
                        target=root/filename;target.parent.mkdir(parents=True,exist_ok=True);generated.append(target)
                        with pq.ParquetFile(root/part['path']) as old:history=repair_metadata(old.schema_arrow)
                        note={k:v for k,v in preview.items() if k not in ('parents','preview_sha256')}
                        permissions=native_gap_permissions(history+[note])
                        schema=NATIVE_SCHEMA.with_metadata({REPAIR_KEY:json.dumps(history+[note],sort_keys=True).encode()})
                        count=0;first=last=None;buffer=[];previous_event=None;previous_order=None
                        with closing(retained()) as old_rows, closing(native_rows()) as incoming, pq.ParquetWriter(target,schema,compression='zstd') as writer:
                            for row in merge(old_rows,incoming,key=lambda r:(r['timestamp'],r['first_trade_id'])):
                                order=(row['timestamp'],row['first_trade_id'])
                                if previous_order is not None and order<=previous_order:raise ValueError('Repair event order/identity conflicts')
                                previous_order=order;previous_event=validate_source_event(row,previous_event,native_gaps=permissions)
                                first=row['timestamp'] if first is None else first;last=row['timestamp'];buffer.append(row);count+=1
                                if len(buffer)>=BATCH_SIZE:
                                    writer.write_table(pa.Table.from_pylist(buffer,schema=schema));buffer.clear()
                            if buffer:writer.write_table(pa.Table.from_pylist(buffer,schema=schema))
                        with target.open('r+b') as handle:os.fsync(handle.fileno())
                        if pq.read_metadata(target).num_rows!=count:raise ValueError('Repair partition row count mismatch')
                        changed.append((key,month,filename,digest(target),first,last,count,run))
                    for parent in preview['parents']:
                        if digest(root/parent['path'])!=parent['sha256']:raise ValueError('Source partition changed during repair')
                    for source in preview['sources']:
                        if digest(Path(source['path']))!=source['sha256']:raise ValueError('Native CSV changed during repair publication')
                    for archive in preview.get('source_proof',{}).get('native_archives',[]):
                        if digest(Path(archive['path']))!=archive['sha256']:raise ValueError('Native evidence archive changed during publication')
                    receipt=dict(preview,status='committed',months=[r[1] for r in changed],partitions=[dict(month=r[1],path=r[2],sha256=r[3],rows=r[6]) for r in changed])
                    for row in changed:db.execute('INSERT OR REPLACE INTO partitions VALUES (?,?,?,?,?,?,?,?)',row)
                    db.execute("UPDATE imports SET status='COMMITTED',summary=? WHERE id=?",(json.dumps(receipt),run))
                    db.commit()
                    return receipt
                except BaseException as error:
                    db.rollback()
                    # Never remove a file that a committed catalog now references.
                    active={r[0] for r in db.execute('SELECT path FROM partitions')}
                    for target in generated:
                        if target.relative_to(root).as_posix() not in active:
                            try:target.unlink(missing_ok=True)
                            except OSError as secondary:
                                from model_development.research_storage import report_secondary
                                report_secondary(secondary,f'repair staging cleanup {target}')
                    try:
                        db.execute("UPDATE imports SET status='FAILED',summary=? WHERE id=? AND status='RUNNING'",(json.dumps({'error':type(error).__name__}),run));db.commit()
                    except Exception as secondary:
                        from model_development.research_storage import report_secondary
                        report_secondary(secondary,'repair failure receipt')
                    raise
    if expected is None:return execute()
    with exclusive_lock(root/'writer.lock'):return execute()


def local_window_parts(parts, start, end):
    selected=[p for p in parts if p["last"]>=start and p["first"]<end]
    left=[p for p in parts if p["last"]<start]
    right=[p for p in parts if p["first"]>=end]
    return sorted(([left[-1]] if left else [])+selected+([right[0]] if right else []),
                  key=lambda p:p["month"])


def local_snapshot(root, parts, start, end, output):
    import numpy as np
    import pyarrow.compute as pc
    from tempfile import TemporaryDirectory
    from model_development.observation_cache import validate_event_projection
    from model_development.research_storage import replace_file
    from utils.export_dataset import SCHEMA

    output=physical_path(output)
    if output.exists() or output.suffix != ".parquet":
        raise ValueError("Snapshot requires a new Parquet output")
    if not start < end or not parts:
        raise ValueError("Snapshot requires data and an increasing time range")
    # Consult only the boundary row groups to preserve initial state and the replay cutoff.
    previous_stamp=following_stamp=None
    for part in parts:
        with pq.ParquetFile(physical_path(Path(root)/part["path"])) as file:
            column=file.schema_arrow.get_field_index("timestamp")
            left=right=None
            for n in range(file.num_row_groups):
                stats=file.metadata.row_group(n).column(column).statistics
                if stats.min<=start:
                    left=n
                if right is None and stats.max>=end:
                    right=n
            for n in {left,right}-{None}:
                times = file.read_row_group(n, columns=["timestamp"])["timestamp"]
                if times.null_count:
                    raise ValueError("Null monthly timestamp at snapshot boundary")
                stamps = times.to_numpy()
                before = stamps[stamps <= start]
                after = stamps[stamps >= end]
                if before.size and (previous_stamp is None or before[-1] > previous_stamp):
                    previous_stamp = int(before[-1])
                if after.size and (following_stamp is None or after[0] < following_stamp):
                    following_stamp = int(after[0])
    if previous_stamp is None:
        raise ValueError("Data belum mencapai awal warm-up yang diperlukan.")
    start=previous_stamp
    end=following_stamp+1 if following_stamp is not None else end
    count=0
    previous_id=None
    previous_time=None
    repairs=[]
    for part in parts:
        with pq.ParquetFile(Path(root)/part['path']) as file:
            for note in repair_metadata(file.schema_arrow):
                if note not in repairs:repairs.append(note)
    contract=dict(contract='research_events_v1',
                  agg_trade_id='Compatibility replay ordinal alias of event_id, NOT an exchange aggregate ID',
                  source_agg_trade_id='Original Binance aggregate ID; null on native trades',
                  native_trade_id='Original Binance native trade ID; null on aggregate events',
                  ordering='timestamp then native range first ID; dense event_id scoped to pinned snapshot',
                  repairs=repairs,unverified_coverage='Outside explicit repair bounds, aggregate ID continuity does not prove native completeness.') if repairs else None
    output_schema=(SCHEMA.append(pa.field('source_agg_trade_id',pa.int64()))
                   .append(pa.field('native_trade_id',pa.int64())).append(pa.field('source_type',pa.string()))
                   .append(pa.field('event_id',pa.int64())).with_metadata({EVENT_KEY:json.dumps(contract,sort_keys=True).encode()})) if repairs else SCHEMA
    previous_event=None
    permissions=native_gap_permissions(repairs)
    last_progress = monotonic()
    with TemporaryDirectory(dir=output.parent,prefix=".snapshot-") as tmp:
        pending=Path(tmp)/"snapshot.parquet"
        with pq.ParquetWriter(pending,output_schema,compression="zstd") as writer:
            for part in parts:
                for batch in part_batches(root,part,start,end):
                    table=pa.Table.from_batches([batch])
                    table=table.filter(pc.and_(pc.greater_equal(table["timestamp"],start),pc.less(table["timestamp"],end)))
                    if not len(table):
                        continue
                    if repairs:
                        ordinal = pa.array(np.arange(count, count + len(table), dtype=np.int64))
                        native_ids = (table["native_trade_id"] if "native_trade_id" in table.column_names
                                      else pa.nulls(len(table), type=pa.int64()))
                        kinds = (table["source_type"] if "source_type" in table.column_names
                                 else pa.repeat("aggTrades", len(table)))
                        table = (table.select(COLUMNS)
                                 .append_column("source_agg_trade_id", table["agg_trade_id"])
                                 .append_column("native_trade_id", native_ids)
                                 .append_column("source_type", kinds)
                                 .append_column("event_id", ordinal)
                                 .set_column(0, "agg_trade_id", ordinal))
                        previous_event = validate_event_projection(table, previous_event, native_gaps=permissions)
                    else:
                        ids_column, time_column = table["agg_trade_id"], table["timestamp"]
                        if any(col.null_count or not pa.types.is_integer(col.type)
                               for col in (ids_column, time_column)):
                            raise ValueError("Monthly trade IDs and timestamps must be non-null integers")
                        ids, stamps = ids_column.to_numpy(), time_column.to_numpy()
                        if previous_id is not None and (int(ids[0]) != previous_id + 1 or stamps[0] < previous_time):
                            index = 0
                        else:
                            invalid = np.flatnonzero((ids[1:] <= ids[:-1]) | (ids[1:] != ids[:-1] + 1)
                                                     | (stamps[1:] < stamps[:-1]))
                            index = int(invalid[0]) + 1 if invalid.size else None
                        if index is not None:
                            old_id, old_time = ((previous_id, previous_time) if index == 0
                                                else (int(ids[index-1]), int(stamps[index-1])))
                            before = datetime.fromtimestamp(old_time/1000, timezone.utc).isoformat()
                            after = datetime.fromtimestamp(int(stamps[index])/1000, timezone.utc).isoformat()
                            raise ValueError(
                                f"Gap or conflicting order in selected monthly data: "
                                f"ID {old_id} at {before} -> ID {int(ids[index])} at {after}; "
                                f"partition {part['month']}. The selected input includes model warm-up.")
                        previous_id, previous_time = int(ids[-1]), int(stamps[-1])
                    table = table.cast(output_schema)
                    for field in ("price", "qty"):
                        values = table[field]
                        if values.null_count or not pc.all(pc.and_(pc.is_finite(values), pc.greater(values, 0))).as_py():
                            raise ValueError("Selected numeric values cannot fit the research float64 schema")
                    writer.write_table(table)
                    count += len(table)
                    if monotonic() - last_progress >= 15:
                        print(f"Snapshot {part['month']}: {count:,} trades written", file=sys.stderr, flush=True)
                        last_progress = monotonic()
        if not count:
            raise ValueError("No trades in selected window")
        replace_file(pending,output)
    return dict(rows=count,**({'event_contract':contract} if contract else {}))


def validate_source_event(row, previous=None, *, native_gaps=None):
    """Validate actual source domains; replay ordinals never prove source coverage."""
    kind=row['source_type']; agg=row['agg_trade_id'];native=row.get('native_trade_id')
    first,last,stamp=row['first_trade_id'],row['last_trade_id'],row['timestamp']
    if first is None or last is None or first<0 or last<first:
        raise ValueError('Invalid native-ID range in research events')
    if kind=='trades':
        if agg is not None or native is None or native!=first or native!=last:
            raise ValueError('Native trade identity conflicts with aggregate domain')
    elif kind=='aggTrades':
        if agg is None or agg<0 or native is not None:
            raise ValueError('Aggregate identity conflicts with native domain')
    else:raise ValueError('Unknown research source type')
    if previous:
        if stamp<previous['timestamp']:raise ValueError('Research event time moved backwards')
        if kind==previous['source_type']=='aggTrades':
            if agg!=previous['agg_trade_id']+1:raise ValueError('Aggregate ID discontinuity outside native repair')
            if first<=previous['last_trade_id']:raise ValueError('Overlapping underlying native-ID ranges in aggregates')
        elif first!=previous['last_trade_id']+1:
            scopes=(native_gaps or {}).get((previous['last_trade_id'],first),[])
            if kind!=previous['source_type'] or kind!='trades' or not any(a<=previous['timestamp']<=stamp<b for a,b in scopes):
                raise ValueError('Native trade coverage incomplete at repair boundary or unproved ID skip')
    return row



def utc_ms(text):
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if value.utcoffset() != timezone.utc.utcoffset(value) or value.microsecond % 1000:
            raise ValueError
        delta = value-datetime(1970, 1, 1, tzinfo=timezone.utc)
        return delta.days*86_400_000 + delta.seconds*1000 + delta.microseconds//1000
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use a UTC ISO timestamp with millisecond resolution, e.g. 2026-11-01T00:00:00Z") from error


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="action", required=True)
    commands.add_parser("init", help="Initialize the isolated pilot schema")
    listing = commands.add_parser("local-list", help="List monthly assets and their available months")
    listing.add_argument("--symbol", help="Show only this symbol")
    remove = commands.add_parser("local-remove", help="Retire a month from the active catalog, retaining pinned files")
    for name in ("venue","product","symbol","segment","month"):
        remove.add_argument("--"+name,required=True)
    local = commands.add_parser("local-import", help="Import into monthly Parquet with a SQLite catalog")
    local.add_argument("--input",type=Path,required=True)
    for name in ("venue","product","symbol","segment"):
        local.add_argument("--"+name,required=True)
    local.add_argument("--unit",choices=FACTORS,required=True)
    local.add_argument("--from",dest="start",type=utc_ms)
    local.add_argument("--to",dest="end",type=utc_ms)
    local.add_argument("--replace",action="store_true")
    local.add_argument("--row-groups",type=int,nargs=2)
    local.add_argument("--skip",type=int,default=0)
    local.add_argument("--limit",type=int)
    for action in ('repair-preview','repair-publish'):
        command=commands.add_parser(action,help='Preview/publish Binance native-trade replacement with explicit or automatic bounds')
        command.add_argument('--input',type=Path,nargs='+',required=True)
        for name in ('venue','product','symbol','segment'):
            command.add_argument('--'+name,required=True)
        command.add_argument('--unit',choices=FACTORS,required=True)
        command.add_argument('--auto-bounds',action='store_true',help='Find uncovered native trades and whole-aggregate replacement bounds from supplied CSVs')
        command.add_argument('--native-archive',type=Path,nargs='+',default=[],help='Exact daily native ZIP(s); verify official checksums and 1m reconciliation before allowing evidenced ID skips')
        command.add_argument('--from',dest='start',type=utc_ms)
        command.add_argument('--to',dest='end',type=utc_ms)
        if action=='repair-publish':command.add_argument('--expected-preview',required=True)
    for action in ("inspect", "ingest", "bounds", "coverage", "snapshot"):
        command = commands.add_parser(action)
        command.add_argument("--venue", required=True)
        command.add_argument("--product", required=True)
        command.add_argument("--symbol", required=True)
        command.add_argument("--segment", required=action != "inspect",
                             help="Explicit source ID segment declared by the operator")
        is_source = action in ("inspect", "ingest")
        if action != "bounds":
            command.add_argument("--from", dest="start", type=utc_ms, required=not is_source)
            command.add_argument("--to", dest="end", type=utc_ms, required=not is_source)
        if is_source:
            command.add_argument("--input", type=Path, required=True)
            command.add_argument("--unit", required=True, choices=FACTORS)
            command.add_argument("--row-groups", type=int, nargs=2, metavar=("START", "STOP"))
            command.add_argument("--skip", type=int, default=0)
            command.add_argument("--limit", type=int)
            if action == "ingest":
                command.add_argument("--expected-sha256", required=True,
                                     help="SHA-256 from inspect of the exact slice")
        else:
            command.add_argument("--version", type=int, required=action in ("bounds", "snapshot"))
        if action == "snapshot":
            command.add_argument("--output", type=Path, required=True)
            command.add_argument("--include-boundaries", action="store_true",
                                 help="Include trades at the nearest timestamp on each side of the window")
    return root


def run(args):
    if args.action in ('repair-preview','repair-publish'):
        return native_repair(local_root(),args.input,(args.venue,args.product,args.symbol),args.segment,
                             args.start,args.end,args.unit,getattr(args,'expected_preview',None),auto_bounds=args.auto_bounds,native_archives=args.native_archive)
    if args.action == "local-list":
        root=local_root()
        assets=[a for a in local_assets(root) if args.symbol is None or a["symbol"]==args.symbol]
        return [{**a,"first_month":(months:=local_parts(root,a))[0]["month"],
                 "last_month":months[-1]["month"],
                 "available_months":[p["month"] for p in months]} for a in assets]
    if args.action == "local-remove":
        return local_remove(local_root(),(args.venue,args.product,args.symbol),args.segment,args.month)
    if args.action == "local-import":
        selection=Selection(args.unit,tuple(args.row_groups) if args.row_groups else None,
                            args.skip,args.limit,args.start,args.end)
        if args.replace and (args.start is None or args.end is None):
            raise ValueError("--replace requires explicit UTC --from and --to")
        return local_import_source(local_root(),args.input,(args.venue,args.product,args.symbol),args.segment,selection,
                            replace_range=(args.start,args.end) if args.replace else None)
    if args.action == "init":
        with connect() as db, db.transaction():
            db.execute(DDL)
        return {"status": "initialized", "decoder": DECODER}
    identity = (args.venue, args.product, args.symbol)
    if any(not key.strip() for key in identity) or (args.segment is not None and not args.segment.strip()):
        raise ValueError("Market identity and any selected segment must be nonempty")
    if args.action in ("inspect", "ingest"):
        path = physical_path(args.input)
        selection = Selection(args.unit, tuple(args.row_groups) if args.row_groups else None, args.skip,
                              args.limit, args.start, args.end)
        if args.action == "inspect":
            return {**stream(path, selection), "market": identity, "segment": args.segment}
        with connect() as db:
            return ingest(db, path, identity, args.segment, selection, expected=args.expected_sha256, progress=True)
    if args.action != "bounds" and args.start >= args.end:
        raise ValueError("Coverage requires an increasing half-open time range")
    with connect() as db:
        market, version = resolve_version(db, identity, args.version)
        if args.action == "bounds":
            return bounds(db, market, version, args.segment)
        if args.action == "coverage":
            return coverage(db, market, version, args.segment, args.start, args.end)
        return snapshot(db, market, version, args.segment, args.start, args.end, args.output,
                        include_boundaries=args.include_boundaries)


def main():
    command = parser()
    args=command.parse_args()
    try:
        print(json.dumps(run(args)))
    except (OSError, ValueError, ImportError) as error:
        prefix='Dataset repair failed' if args.action in ('repair-preview','repair-publish') else 'Dataset pilot failed'
        command.exit(1, f"{prefix}: {error}\n")


if __name__ == "__main__":
    main()
