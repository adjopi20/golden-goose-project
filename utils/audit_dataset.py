"""Audit active monthly datasets without writing reports.

Usage: python -B -m utils.audit_dataset --symbol AAVEUSDC
Duplicate means repeated source event ID, including nonadjacent occurrences.
"""
from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from utils.dataset_store import local_root, market_key, native_gap_permissions, repair_metadata


class SeenIDs:
    """Compressed union of IDs, avoiding a set with hundreds of millions of entries."""
    def __init__(self):
        self.ranges = []

    def add(self, values):
        if not len(values):
            return 0
        ids = np.unique(values)
        duplicates = len(values) - len(ids)
        cuts = np.flatnonzero(np.diff(ids) != 1) + 1
        for run in np.split(ids, cuts):
            lo, hi = int(run[0]), int(run[-1])
            at = bisect_left(self.ranges, (lo, -1))
            if at and self.ranges[at - 1][1] >= lo - 1:
                at -= 1
            stop = at
            left, right = lo, hi
            while stop < len(self.ranges) and self.ranges[stop][0] <= right + 1:
                a, b = self.ranges[stop]
                duplicates += max(0, min(hi, b) - max(lo, a) + 1)
                left, right = min(left, a), max(right, b)
                stop += 1
            self.ranges[at:stop] = [(left, right)]
        return duplicates


def utc(value):
    return datetime.fromtimestamp(int(value) / 1000, timezone.utc).isoformat(timespec='milliseconds')


class Audit:
    def __init__(self, max_examples=10):
        self.counts = Counter()
        self.examples = []
        self.limit = max_examples
        self.seen = {0: SeenIDs(), 1: SeenIDs()}
        self.previous = None
        self.candidate_days = {}

    def feed(self, table, permissions=None):
        if not len(table):
            return
        required = ['agg_trade_id', 'first_trade_id', 'last_trade_id', 'timestamp']
        for name in required:
            if name not in table.column_names or not pa.types.is_int64(table[name].type):
                raise ValueError(f'Invalid or missing int64 column: {name}')
        mixed = 'source_type' in table.column_names
        if mixed:
            kinds = table['source_type'].to_pylist()
            if any(k not in ('aggTrades', 'trades') for k in kinds):
                raise ValueError('Unknown/null source_type')
            if 'native_trade_id' not in table.column_names or not pa.types.is_int64(table['native_trade_id'].type):
                raise ValueError('Missing/invalid native_trade_id')
            kind = np.fromiter((k == 'trades' for k in kinds), dtype=np.int8)
        else:
            kind = np.zeros(len(table), dtype=np.int8)
        arrays = {n: pc.fill_null(table[n], -1).to_numpy()
                  for n in required + (['native_trade_id'] if mixed else [])}
        agg, first, last, stamps = (arrays[n] for n in required)
        if np.any(first < 0) or np.any(last < first) or np.any(stamps < 0):
            raise ValueError('Invalid/null timestamp or native-ID range')
        native = arrays.get('native_trade_id', np.full(len(table), -1, dtype=np.int64))
        if np.any((kind == 0) & ((agg < 0) | (native != -1))):
            raise ValueError('Invalid aggregate event identity')
        if np.any((kind == 1) & ((agg != -1) | (native != first) | (native != last))):
            raise ValueError('Invalid native event identity')
        for domain, values in ((0, agg[kind == 0]), (1, native[kind == 1])):
            duplicates = self.seen[domain].add(values)
            self.counts['duplicate_ids'] += duplicates
            if duplicates and len(self.examples) < self.limit:
                self.examples.append(f'{utc(stamps[0])} .. {utc(stamps[-1])}: {duplicates} repeated source IDs')
        if self.previous is not None:
            kind, agg, first, last, stamps = [np.r_[p, v] for p, v in
                zip(self.previous, (kind, agg, first, last, stamps))]
        self.previous = tuple(int(v[-1]) for v in (kind, agg, first, last, stamps))
        aggregate_pair = (kind[:-1] == 0) & (kind[1:] == 0)
        delta = np.diff(agg)
        reversal = (aggregate_pair & (delta < 0)) | (~aggregate_pair & (first[1:] < first[:-1]))
        self.counts['time_reversals'] += int(np.count_nonzero(np.diff(stamps) < 0))
        self.counts['id_reversals'] += int(np.count_nonzero(reversal))
        overlap = first[1:] <= last[:-1]
        self.counts['native_overlaps'] += int(np.count_nonzero(overlap))
        gaps = aggregate_pair & (delta > 1)
        self.counts['aggregate_gap_events'] += int(np.count_nonzero(gaps))
        self.counts['missing_aggregate_ids'] += int(np.sum(delta[gaps] - 1))
        skips = first[1:] > last[:-1] + 1
        unproved = np.zeros(len(skips), dtype=bool)
        for i in np.flatnonzero(skips & ~aggregate_pair):
            pair = (int(last[i]), int(first[i + 1]))
            allowed = (permissions or {}).get(pair, [])
            proven = kind[i] == kind[i + 1] == 1 and any(
                a <= stamps[i] <= stamps[i + 1] < b for a, b in allowed)
            self.counts['evidenced_native_skips' if proven else 'unproved_native_gaps'] += 1
            unproved[i] = not proven
        candidates = skips & aggregate_pair
        self.counts['native_candidate_events'] += int(np.count_nonzero(candidates))
        self.counts['native_candidate_ids'] += int(np.sum((first[1:] - last[:-1] - 1)[candidates]))
        for i in np.flatnonzero(candidates):
            before, after = utc(stamps[i]), utc(stamps[i + 1])
            date = after[:10]
            size = int(first[i + 1] - last[i] - 1)
            day = self.candidate_days.setdefault(date, dict(events=0, ids=0, largest=0))
            day['events'] += 1
            day['ids'] += size
            if size > day['largest']:
                day.update(largest=size, before=before, after=after,
                           left=int(last[i]), right=int(first[i + 1]))
        bad = gaps | (np.diff(stamps) < 0) | overlap | reversal | unproved
        for i in np.flatnonzero(bad):
            if len(self.examples) >= self.limit:
                break
            self.examples.append(f'{utc(stamps[i])} -> {utc(stamps[i+1])}; '
                                 f'agg {agg[i]} -> {agg[i+1]}, native {last[i]} -> {first[i+1]}')

    @property
    def failed(self):
        return any(self.counts[k] for k in ('duplicate_ids', 'time_reversals', 'id_reversals',
                   'native_overlaps', 'aggregate_gap_events', 'unproved_native_gaps', 'missing_months'))


def month(value):
    try:
        if datetime.strptime(value, '%Y-%m').strftime('%Y-%m') != value:
            raise ValueError()
    except ValueError:
        raise argparse.ArgumentTypeError('Use YYYY-MM') from None
    return value


def run(args):
    directory = Path(args.path).resolve() if args.path else None
    root = local_root()
    if directory:
        root = next((p for p in (directory, *directory.parents) if (p / 'catalog.sqlite').is_file()), None)
        if root is None:
            raise ValueError('No dataset catalog.sqlite found above this directory')
    elif not args.symbol:
        raise ValueError('Supply a dataset directory or --symbol')
    with sqlite3.connect((root / 'catalog.sqlite').as_uri() + '?mode=ro', uri=True) as db:
        if directory:
            all_parts = [r for r in db.execute('SELECT market,month,path,rows FROM partitions ORDER BY month')
                         if (root / r[2]).resolve().parent == directory]
        else:
            key = market_key((args.venue, args.product, args.symbol.upper()), args.segment)
            all_parts = db.execute('SELECT market,month,path,rows FROM partitions WHERE market=? ORDER BY month', (key,)).fetchall()
        parts = [r for r in all_parts if (not args.from_month or r[1] >= args.from_month)
                 and (not args.to_month or r[1] <= args.to_month)]
        if not parts:
            raise ValueError('No active partitions in selected scope')
        audit = Audit(args.max_examples)
        for a, b in zip(parts, parts[1:]):
            distance = (int(b[1][:4]) - int(a[1][:4])) * 12 + int(b[1][5:]) - int(a[1][5:])
            if distance > 1:
                audit.counts['missing_months'] += distance - 1
                if len(audit.examples) < audit.limit:
                    audit.examples.append(f'Missing months between {a[1]} and {b[1]}')
        left = [p for p in all_parts if p[1] < parts[0][1]]
        right = [p for p in all_parts if p[1] > parts[-1][1]]
        work = ([(left[-1], 'last')] if left else []) + [(p, None) for p in parts] + ([(right[0], 'first')] if right else [])
        total = 0
        started = time.monotonic()
        for record, edge in work:
            _, label, relative, expected_rows = record
            path = (root / relative).resolve()
            if not path.is_relative_to(root.resolve()):
                raise ValueError('Catalog partition escapes dataset root')
            before = path.stat()
            with pq.ParquetFile(path) as file:
                notes = repair_metadata(file.schema_arrow)
                permissions = native_gap_permissions(notes)
                identity = json.loads(record[0])
                if any(note.get('market') != identity[:3] or note.get('segment') != identity[3]
                       for note in notes):
                    raise ValueError(f'{label}: repair proof belongs to a different market/segment')
                columns = [n for n in ('agg_trade_id', 'first_trade_id', 'last_trade_id',
                           'timestamp', 'native_trade_id', 'source_type') if n in file.schema_arrow.names]
                if file.metadata.num_rows != expected_rows:
                    raise ValueError(f'{label}: row count differs from catalog')
                if edge:
                    rg = file.read_row_group(file.num_row_groups - 1 if edge == 'last' else 0, columns=columns)
                    audit.feed(rg.slice(len(rg)-1 if edge == 'last' else 0, 1), permissions)
                else:
                    for batch in file.iter_batches(batch_size=262144, columns=columns):
                        audit.feed(pa.Table.from_batches([batch]), permissions)
                        total += len(batch)
                    print(f'Checked {label}: {expected_rows:,} rows', flush=True)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError(f'{label}: partition changed during audit')
        current = db.execute('SELECT market,month,path,rows FROM partitions ORDER BY month').fetchall()
        if any(r not in current for r, _ in work):
            raise ValueError('Active catalog changed during audit; repeat with a stable dataset')
    c = audit.counts
    print(f'\n{parts[0][0]} | {parts[0][1]} through {parts[-1][1]} | {len(parts)} partitions | {total:,} rows | {time.monotonic()-started:.1f}s')
    for key in ('duplicate_ids', 'id_reversals', 'time_reversals', 'native_overlaps',
                'aggregate_gap_events', 'missing_aggregate_ids', 'missing_months', 'unproved_native_gaps',
                'native_candidate_events', 'native_candidate_ids', 'evidenced_native_skips'):
        print(f'{key}: {c[key]:,}')
    for example in audit.examples:
        print('  ' + example)
    if audit.candidate_days:
        symbol = json.loads(parts[0][0])[2]
        print('\nNATIVE CANDIDATES BY UTC DATE (source verification needed before repair)')
        print('UTC date     Events  Candidate IDs  Largest jump  Trades archive to check')
        for date, day in sorted(audit.candidate_days.items()):
            print(f'{date}  {day["events"]:6,}  {day["ids"]:13,}  {day["largest"]:12,}  '
                  f'{symbol}-trades-{date}.zip')
        print(f'\nLargest {min(audit.limit, len(audit.candidate_days))} daily examples:')
        for date, day in sorted(audit.candidate_days.items(),
                               key=lambda item: item[1]['largest'], reverse=True)[:audit.limit]:
            print(f'  {day["before"]} -> {day["after"]}; '
                  f'native {day["left"]} -> {day["right"]}; {day["largest"]:,} candidate IDs')
            if day['before'][:10] != date:
                print(f'  Source spans UTC dates {day["before"][:10]} through {date}; check those days too.')
    print('Native candidates between aggregates require source confirmation; elapsed time alone is not a gap.')
    print('STRUCTURE: FAIL (detected integrity issues)' if audit.failed
          else 'STRUCTURE: PASS (duplicate/order/proven gap checks)')
    if c['native_candidate_events']:
        print(f'NATIVE COVERAGE: UNVERIFIED - {c["native_candidate_ids"]:,} candidate IDs '
              f'on {len(audit.candidate_days)} UTC dates; verify sources before deciding to repair.')
    else:
        print('NATIVE COVERAGE: no additional candidate skips detected; full native completeness is not certified.')
    return 1 if audit.failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', nargs='?', help='Active monthly dataset directory')
    parser.add_argument('--symbol')
    parser.add_argument('--venue', default='binance')
    parser.add_argument('--product', default='usd-m')
    parser.add_argument('--segment', default='main')
    parser.add_argument('--from-month', type=month)
    parser.add_argument('--to-month', type=month)
    parser.add_argument('--max-examples', type=int, default=10)
    args = parser.parse_args()
    if args.from_month and args.to_month and args.from_month > args.to_month:
        parser.error('--from-month must not exceed --to-month')
    try:
        code = run(args)
    except (OSError, ValueError, sqlite3.Error, pa.ArrowException) as error:
        print(f'ERROR: {error}')
        code = 2
    raise SystemExit(code)


if __name__ == '__main__':
    main()
