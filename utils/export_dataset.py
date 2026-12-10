"""Combine explicit aggTrades CSV/Parquet inputs, preserving order and source precision.

Select files for ONE symbol and market product. The seven trade fields do not
identify the market; selecting a consistent dataset is the caller's responsibility.
"""
from __future__ import annotations

import argparse
import csv
from decimal import Decimal, InvalidOperation
from itertools import islice
import json
import math
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

import pyarrow as pa
import pyarrow.parquet as pq

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model_development.research_storage import physical_path, replace_file


COLUMNS = ("agg_trade_id", "price", "qty", "first_trade_id", "last_trade_id", "timestamp", "is_buyer_maker")
SCHEMA = pa.schema([(name, pa.bool_() if name == "is_buyer_maker" else
                     pa.float64() if name in ("price", "qty") else pa.int64()) for name in COLUMNS])
BATCH_SIZE = 50_000
ALIASES = {
    "agg_trade_id": ("agg_trade_id", "aggtradeid", "a"),
    "price": ("price", "p"), "qty": ("qty", "quantity", "q"),
    "first_trade_id": ("first_trade_id", "firsttradeid", "f"),
    "last_trade_id": ("last_trade_id", "lasttradeid", "l"),
    "timestamp": ("timestamp", "time", "transact_time", "transacttime", "t"),
    "is_buyer_maker": ("is_buyer_maker", "isbuyermaker", "m"),
}


def column_indices(names):
    lowered = [str(name).strip().lower() for name in names]
    result = []
    for column in COLUMNS:
        matches = [i for i, name in enumerate(lowered) if name in ALIASES[column]]
        if len(matches) != 1:
            raise ValueError(f"Require exactly one {column} column; found {len(matches)}")
        result.append(matches[0])
    return result


def source_batches(path):
    """Read bounded batches without guessing numeric dtypes or skipping bad CSV rows."""
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, strict=True)
            first = next(reader, None)
            if first is None:
                raise ValueError("Empty CSV has no schema")
            aliases = {name for names in ALIASES.values() for name in names}
            header = sum(cell.strip().lower() in aliases for cell in first) >= 2
            indices = column_indices(first) if header else list(range(7))
            if not header and len(first) not in (7, 8):
                raise ValueError("Binance headerless CSV requires seven or eight columns")
            width = len(first)
            pending = [] if header else [first]
            while True:
                rows = pending + list(islice(reader, BATCH_SIZE-len(pending)))
                if not rows:
                    break
                for row in rows:
                    if len(row) != width:
                        raise ValueError(f"CSV ending near line {reader.line_num}: expected {width} columns, got {len(row)}")
                yield [[row[i] for i in indices] for row in rows], None
                pending = []
        return
    if path.suffix.lower() != ".parquet":
        raise ValueError("Only explicit CSV and Parquet files are supported")
    with pq.ParquetFile(path) as parquet:
        if ({b'gg_native_repair_v1',b'gg_research_events_v1'} & set(parquet.schema_arrow.metadata or {})
                or {'event_id','source_agg_trade_id','native_trade_id'} & set(parquet.schema_arrow.names)):
            raise ValueError('Typed native-repair data cannot be exported as seven-column aggTrades; use dataset_store reader')
        indices = column_indices(parquet.schema_arrow.names)
        names = [parquet.schema_arrow.names[i] for i in indices]
        stamp_type = parquet.schema_arrow.field(names[5]).type
        unit = stamp_type.unit if pa.types.is_timestamp(stamp_type) else None
        for batch in parquet.iter_batches(batch_size=BATCH_SIZE, columns=names):
            columns = [batch.column(i).cast(pa.int64()).to_pylist() if i == 5 and unit
                       else batch.column(i).to_pylist() for i in range(7)]
            yield zip(*columns), unit


def number(value, column):
    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{column} is not a number") from None
    if not result.is_finite():
        raise ValueError(f"{column} must be finite and non-null")
    return result


def integer(value, column):
    decimal = number(value, column)
    if decimal != decimal.to_integral_value():
        raise ValueError(f"{column} must be an integer")
    if not -(2**63) <= decimal <= 2**63-1:
        raise ValueError(f"{column} is outside int64 range")
    return int(decimal)


def decimal_identity(value):
    # Decimal.normalize() can round under the process context; tuple stripping cannot.
    sign, digits, exponent = value.as_tuple()
    digits = list(digits)
    if not any(digits):
        return (0, [], 0)
    while digits[-1] == 0:
        digits.pop(); exponent += 1
    return sign, digits, exponent


def normalize_row(raw, timestamp_unit=None):
    values = list(raw)
    for i in (0, 3, 4):
        values[i] = integer(values[i], COLUMNS[i])
    keys = list(values)
    for i in (1, 2):
        exact = number(values[i], COLUMNS[i])
        numeric = float(exact)
        if not math.isfinite(numeric) or (numeric == 0 and exact != 0):
            raise ValueError(f"{COLUMNS[i]} cannot be represented as finite float64 without underflow")
        values[i] = numeric
        keys[i] = decimal_identity(exact)
    stamp = integer(values[5], "timestamp")
    if timestamp_unit is None:
        magnitude = abs(stamp)
        if magnitude < 100_000_000_000:
            raise ValueError("Unsupported timestamp magnitude; expected epoch ms/us/ns")
        factor = 1 if magnitude >= 100_000_000_000_000_000 else 1000 if magnitude >= 100_000_000_000_000 else 1_000_000
    else:
        factor = {"s": 1_000_000_000, "ms": 1_000_000, "us": 1000, "ns": 1}[timestamp_unit]
    exact_ns = stamp * factor
    values[5] = exact_ns // 1_000_000
    if not 100_000_000_000 <= values[5] <= 99_999_999_999_999:
        raise ValueError("Timestamp cannot be normalized to supported UTC milliseconds")
    keys[5] = exact_ns
    text = str(values[6]).strip().lower()
    if text not in ("true", "false", "1", "0", "t", "f"):
        raise ValueError("is_buyer_maker must be true/false or 1/0")
    values[6] = keys[6] = text in ("true", "1", "t")
    return values, json.dumps(keys, separators=(",", ":")).encode("ascii")


def export_dataset(inputs, output):
    paths = [physical_path(path) for path in inputs]
    destination = physical_path(output)
    if not paths:
        raise ValueError("At least one input file is required")
    for path in paths:
        if destination.resolve() == path.resolve() or (destination.exists() and path.exists() and destination.samefile(path)):
            raise ValueError(f"Output must not refer to input: {path}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    inputs_summary = []
    duplicates = output_rows = 0
    with TemporaryDirectory(prefix=f".{destination.name}.export-", dir=destination.parent) as temp:
        pending = Path(temp)/"dataset.parquet"
        connection = sqlite3.connect(Path(temp)/"seen.sqlite")
        try:
            connection.execute("PRAGMA cache_size=-16384")
            connection.execute("PRAGMA temp_store=FILE")
            connection.execute("CREATE TABLE seen (id INTEGER, source_row BLOB, PRIMARY KEY(id,source_row)) WITHOUT ROWID")
            with pq.ParquetWriter(pending, SCHEMA, compression="snappy") as writer:
                for path in paths:
                    count = 0
                    try:
                        for batch, unit in source_batches(path):
                            retained = []
                            for raw in batch:
                                count += 1
                                values, identity = normalize_row(raw, unit)
                                inserted = connection.execute("INSERT OR IGNORE INTO seen VALUES (?,?)", (values[0], identity)).rowcount
                                if inserted:
                                    retained.append(dict(zip(COLUMNS, values)))
                                else:
                                    duplicates += 1
                            if retained:
                                writer.write_table(pa.Table.from_pylist(retained, schema=SCHEMA))
                                output_rows += len(retained)
                            connection.commit()
                    except Exception as error:
                        raise ValueError(f"{path} (at/near source row {max(1,count)}): {error}") from error
                    inputs_summary.append(dict(path=str(path), rows=count))
            conflicts = connection.execute("SELECT count(*) FROM (SELECT id FROM seen GROUP BY id HAVING count(*) > 1)").fetchone()[0]
        finally:
            connection.close()
        total = sum(item["rows"] for item in inputs_summary)
        with pq.ParquetFile(pending) as parquet:
            if parquet.schema_arrow != SCHEMA or parquet.metadata.num_rows != output_rows or output_rows != total-duplicates:
                raise ValueError("Output schema/row-count reconciliation failed")
        replace_file(pending, destination)
    summary = dict(inputs=inputs_summary, input_rows=total, identical_copies_removed=duplicates,
                   conflicting_ids=conflicts, output_rows=output_rows)
    print(json.dumps(summary, indent=2))
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, nargs="+", type=Path, help="Explicit CSV/Parquet files in the required row order; one symbol/product")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        return export_dataset(args.input, args.output)
    except (OSError, ValueError, sqlite3.Error, pa.ArrowException) as error:
        parser.exit(1, f"Export failed: {error}\n")


if __name__ == "__main__":
    main()
