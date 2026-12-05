"""Local research pilot for incremental, versioned aggTrades ingestion."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from itertools import chain, islice
import json
import os
from pathlib import Path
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
    try:
        print(json.dumps(run(command.parse_args())))
    except (OSError, ValueError, ImportError) as error:
        command.exit(1, f"Dataset pilot failed: {error}\n")


if __name__ == "__main__":
    main()
