from argparse import Namespace
import sqlite3

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from utils.audit_dataset import Audit, SeenIDs, run


def events(rows):
    schema = pa.schema([
        ('agg_trade_id', pa.int64()), ('first_trade_id', pa.int64()),
        ('last_trade_id', pa.int64()), ('timestamp', pa.int64()),
        ('native_trade_id', pa.int64()), ('source_type', pa.string()),
    ])
    return pa.Table.from_pylist([
        dict(zip(schema.names, row)) for row in rows
    ], schema=schema)


def test_duplicate_ids_include_nonadjacent_and_cross_batch_repeats():
    seen = SeenIDs()
    assert seen.add(np.array([10, 12, 10], dtype=np.int64)) == 1
    assert seen.add(np.array([11, 12, 14], dtype=np.int64)) == 1
    assert seen.ranges == [(10, 12), (14, 14)]
    assert seen.add(np.array([9, 13, 15], dtype=np.int64)) == 0
    assert seen.ranges == [(9, 15)]


def test_month_seam_gap_and_time_reversal():
    audit = Audit()
    audit.feed(events([(10, 100, 101, 1000, None, 'aggTrades')]))
    audit.feed(events([(13, 104, 105, 999, None, 'aggTrades')]))
    assert audit.counts['aggregate_gap_events'] == 1
    assert audit.counts['missing_aggregate_ids'] == 2
    assert audit.counts['time_reversals'] == 1
    assert audit.failed


def test_native_repair_does_not_create_false_aggregate_gap():
    audit = Audit()
    audit.feed(events([
        (10, 100, 101, 1000, None, 'aggTrades'),
        (None, 102, 102, 1001, 102, 'trades'),
    ]))
    audit.feed(events([
        (None, 104, 104, 1002, 104, 'trades'),
        (15, 105, 107, 1003, None, 'aggTrades'),
    ]), {(102, 104): [(1000, 1004)]})
    assert audit.counts['evidenced_native_skips'] == 1
    assert audit.counts['aggregate_gap_events'] == 0
    assert not audit.failed


def test_native_skip_needs_exact_proof_and_utc_scope():
    for permission in ({}, {(102, 104): [(1001, 1002)]}):
        audit = Audit()
        audit.feed(events([
            (None, 102, 102, 1001, 102, 'trades'),
            (None, 104, 104, 1002, 104, 'trades'),
        ]), permission)
        assert audit.counts['unproved_native_gaps'] == 1
        assert audit.failed


def test_aggregate_native_skip_is_candidate():
    audit = Audit()
    audit.feed(events([
        (10, 100, 101, 1000, None, 'aggTrades'),
        (11, 105, 106, 1001, None, 'aggTrades'),
    ]))
    assert audit.counts['native_candidate_ids'] == 3
    assert not audit.failed
    assert audit.candidate_days['1970-01-01']['ids'] == 3
    assert audit.candidate_days['1970-01-01']['largest'] == 3


def test_candidate_dates_accumulate_across_batches_and_preserve_utc_span():
    audit = Audit()
    # One seam at UTC midnight, then a second candidate on the same UTC date.
    audit.feed(events([(10, 100, 101, 86399999, None, 'aggTrades')]))
    audit.feed(events([
        (11, 105, 106, 86400000, None, 'aggTrades'),
        (12, 110, 110, 86401000, None, 'aggTrades'),
    ]))
    day = audit.candidate_days['1970-01-02']
    assert day['events'] == 2
    assert day['ids'] == 6
    assert day['largest'] == 3
    assert day['before'].startswith('1970-01-01')
    assert day['after'].startswith('1970-01-02')
    assert audit.counts['native_candidate_ids'] == sum(d['ids'] for d in audit.candidate_days.values())


def test_cli_scope_reads_neighbor_seam_and_writes_no_reports(tmp_path, monkeypatch, capsys):
    from utils import audit_dataset
    market = '["binance","usd-m","TESTUSDT","main"]'
    with sqlite3.connect(tmp_path / 'catalog.sqlite') as db:
        db.execute('CREATE TABLE partitions (market TEXT,month TEXT,path TEXT,rows INTEGER)')
        for month, ident, stamp in [('2022-01', 10, 1000), ('2022-02', 12, 1001), ('2022-03', 13, 1002)]:
            name = month + '.parquet'
            pq.write_table(events([(ident, ident, ident, stamp, None, 'aggTrades')]), tmp_path / name)
            db.execute('INSERT INTO partitions VALUES (?,?,?,?)', (market, month, name, 1))
    before = set(tmp_path.iterdir())
    monkeypatch.setattr(audit_dataset, 'local_root', lambda: tmp_path)
    args = Namespace(path=None, symbol='TESTUSDT', venue='binance', product='usd-m',
                     segment='main', from_month='2022-02', to_month='2022-02', max_examples=10)
    assert run(args) == 1
    output = capsys.readouterr().out
    assert '1 partitions | 1 rows' in output
    assert 'missing_aggregate_ids: 1' in output
    assert 'TESTUSDT-trades-1970-01-01.zip' in output
    assert 'NATIVE COVERAGE: UNVERIFIED' in output
    assert 'STRUCTURE: FAIL' in output
    assert set(tmp_path.iterdir()) == before
