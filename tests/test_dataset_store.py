"""Parser regressions and opt-in integration against an isolated pilot database."""
import csv
from decimal import Decimal
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

import pyarrow as pa
import pyarrow.parquet as pq

from utils.dataset_store import (
    DDL, Selection, bounds, connect, coverage, ingest, resolve_version, snapshot, stream, trades,
)
from utils.export_dataset import COLUMNS, SCHEMA

T = 1793491200000


def row(id, timestamp=None, price="0.1"):
    return id, price, "2", id, id, T+id if timestamp is None else timestamp, "true"


def csv_source(parent, name, rows, header=True):
    path = parent / name
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if header:
            w.writerow(COLUMNS)
        w.writerows(rows)
    return path


class Readers(unittest.TestCase):
    def test_large_id_and_converted_timestamp(self):
        with TemporaryDirectory() as folder:
            parent = Path(folder)
            agg = 9007199254740993
            for header in (True, False):
                path = csv_source(parent, f"{header}.csv", [row(agg,T*1000+57,"1.000000000000000001")], header)
                value = list(trades(path, Selection("us")))[0]
                self.assertEqual((value[1], value[2], value[6], value[7]),
                                 (agg, Decimal("1.000000000000000001"), T, 57000))

    def test_parquet_range_projection_and_exact_float(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"example.parquet"
            data = [(n, 0.1, 2., n, n, T+n, True) for n in range(1,7)]
            schema = pa.schema(list(SCHEMA) + [pa.field("other", pa.int32())])
            pq.write_table(pa.Table.from_pylist([dict(zip(COLUMNS, v), other=1) for v in data], schema=schema),
                           path, row_group_size=2)
            result = list(trades(path, Selection("ms", (1,3), 1, 2)))
            self.assertEqual([(r[0],r[1]) for r in result], [(4,4),(5,5)])
            self.assertEqual(result[0][2], Decimal.from_float(0.1))
            self.assertNotEqual(result[0][2], Decimal("0.1"))

    def test_bad_late_row_and_schema_are_loud(self):
        with TemporaryDirectory() as folder:
            parent = Path(folder)
            bad = csv_source(parent, "bad.csv", [row(1), row(2, price="NaN")])
            self.assertEqual(stream(bad, Selection("ms",limit=1))["rows"],1)
            with self.assertRaisesRegex(ValueError, "bad.csv: record 3"):
                stream(bad, Selection("ms"))
            missing = parent/"missing.csv"
            missing.write_text("price,qty,timestamp\n1,2,1793491200000\n")
            with self.assertRaisesRegex(ValueError, "agg_trade_id"):
                stream(missing, Selection("ms"))
            with self.assertRaisesRegex(ValueError, "declared unit"):
                stream(bad, Selection("ns",limit=1))

    def test_slice_hash_stable_and_sensitive_to_order_and_sub_ms(self):
        with TemporaryDirectory() as folder:
            parent = Path(folder)
            variants = [
                [row(1,T*1000), row(2,T*1000+1)],
                [row(2,T*1000+1), row(1,T*1000)],
                [row(1,T*1000), row(2,T*1000+2)],
            ]
            hashes = []
            for i, data in enumerate(variants):
                path = csv_source(parent, f"{i}.csv", data)
                left = stream(path, Selection("us"))
                right = stream(path, Selection("us"))
                self.assertEqual(left,right)
                hashes.append(left["sha256"])
            self.assertEqual(len(set(hashes)),3)


@unittest.skipUnless(os.getenv("GG_PILOT_RUN_SQL_TESTS") == "1", "requires isolated PostgreSQL pilot")
class PostgreSQL(unittest.TestCase):
    def test_merge_replay_gap_repair_conflict_and_rollback(self):
        identity = ("fixture","usd-m","TEST"+uuid4().hex)
        with TemporaryDirectory() as folder, connect() as db:
            p = Path(folder)
            db.execute(DDL)
            a = csv_source(p, "a.csv", [row(1),row(3),row(3)])
            b = csv_source(p, "b.csv", [row(2)])
            first = ingest(db,a,identity,"seg-a",Selection("ms"))
            self.assertEqual((first["inserted"],first["exact_duplicates"],first["dataset_version"]), (2,1,1))
            again = ingest(db,a,identity,"seg-a",Selection("ms"))
            self.assertEqual((again["status"],again["inserted"]),("already_committed",0))
            market, v1 = resolve_version(db,identity,None)
            old = coverage(db,market,v1,"seg-a",T,T+10)
            self.assertEqual(old["transitions"][0]["kind"],"gap_candidate")
            repair = ingest(db,b,identity,"seg-a",Selection("ms"))
            self.assertEqual((repair["inserted"],repair["dataset_version"]),(1,2))
            self.assertEqual(coverage(db,market,2,"seg-a",T,T+10)["transitions"],[])
            self.assertEqual(old,coverage(db,market,1,"seg-a",T,T+10))
            output = p/"repaired.parquet"
            snapshot(db,market,2,"seg-a",T,T+10,output)
            self.assertEqual(pq.read_table(output)["agg_trade_id"].to_pylist(),[1,2,3])
            future = csv_source(p,"conflict.csv",[row(2,T+5000,price="0.100000000000000001")])
            changed = ingest(db,future,identity,"seg-a",Selection("ms"))
            self.assertEqual((changed["inserted"],changed["conflicting_ids"]), (1,1))
            self.assertEqual(coverage(db,market,3,"seg-a",T,T+10)["issues"],{"CONFLICT":1})
            with self.assertRaisesRegex(ValueError, "conflict-free"):
                snapshot(db,market,3,"seg-a",T,T+10,p/"rejected.parquet")

            invalid = csv_source(p, "invalid.csv", [row(4),row(5,price="NaN")])
            from unittest.mock import patch
            with patch("utils.dataset_store.BATCH_SIZE",1), self.assertRaisesRegex(ValueError,"invalid.csv"):
                ingest(db,invalid,identity,"seg-a",Selection("ms"))
            with self.assertRaisesRegex(ValueError,"fingerprint"):
                ingest(db,b,identity,"seg-a",Selection("ms"),expected="different")
            self.assertEqual(resolve_version(db,identity,None)[1],3)
            self.assertEqual(db.execute("SELECT count(*) FROM ingest_run WHERE market_id=%s AND status='FAILED'",
                                        (market,)).fetchone()[0],2)
            distinct_segment = ingest(db,b,identity,"seg-b",Selection("ms"))
            self.assertEqual((distinct_segment["inserted"],distinct_segment["conflicting_ids"]),(1,0))

    def test_parquet_and_csv_share_exact_dedup_and_version_boundary(self):
        identity = ("fixture","usd-m","TEST"+uuid4().hex)
        with TemporaryDirectory() as folder, connect() as db:
            p = Path(folder)
            db.execute(DDL)
            data = [(1,0.5,2.,1,1,T,True),(2,0.1,2.,2,2,T+1,True)]
            parquet = p/"seed.parquet"
            pq.write_table(pa.Table.from_pylist([dict(zip(COLUMNS, v)) for v in data],schema=SCHEMA),parquet)
            ingest(db,parquet,identity,"seg",Selection("ms"))
            delta = csv_source(p,"incoming.csv",[row(1,T,price="0.50"),row(2,T+1,price="0.10"),row(3,T+2)])
            result = ingest(db,delta,identity,"seg",Selection("ms"))
            self.assertEqual((result["inserted"],result["exact_duplicates"],result["conflicting_ids"]), (2,1,1))
            market,v = resolve_version(db,identity,None)
            self.assertEqual(coverage(db,market,v,"seg",T,T+10)["rows"],4)
            self.assertEqual(bounds(db, market, 1, "seg"),
                             {"first": T, "last": T+1, "version": 1, "aggressor_side": True})
            snapshot(db,market,1,"seg",T+1,T+10,p/"old.parquet")
            self.assertEqual(pq.read_table(p/"old.parquet").num_rows, 1)
            snapshot(db,market,1,"seg",T,T+10,p/"full.parquet")
            self.assertTrue(pq.read_table(p/"full.parquet").equals(pq.read_table(parquet)))
            with self.assertRaisesRegex(ValueError, "awal warm-up"):
                snapshot(db,market,1,"seg",T-1,T+10,p/"early.parquet",include_boundaries=True)
            # The last print at or before warm-up stays in the snapshot.
            spaced = csv_source(p,"spaced.csv",[row(20,T),row(21,T+2),row(22,T+4)])
            edge_version = ingest(db,spaced,identity,"warmup",Selection("ms"))["dataset_version"]
            snapshot(db,market,edge_version,"warmup",T+1,T+3,p/"edges.parquet",include_boundaries=True)
            self.assertEqual(pq.read_table(p/"edges.parquet")["timestamp"].to_pylist(), [T,T+2,T+4])

            # A conflict at the largest accepted ID must be reported without bigint overflow.
            max_id = 2**63-1
            edge = csv_source(p,"edge.csv",[row(max_id,T),row(max_id,T+1,price="0.2")])
            added = ingest(db,edge,identity,"bigint-edge",Selection("ms"))
            check = coverage(db,market,added["dataset_version"],"bigint-edge",T,T+10)
            self.assertEqual(check["issues"],{"CONFLICT":1})
            self.assertEqual(check["transitions"][0]["kind"],"identity_or_order")




class MonthlyCatalog(unittest.TestCase):
    def test_incremental_overlap_repair_and_pinned_cross_month_snapshot(self):
        from unittest.mock import patch
        from utils.dataset_store import local_import, local_parts, local_assets, local_snapshot, local_remove
        with TemporaryDirectory() as folder:
            base=Path(folder)
            root=base/"datasets"
            identity=("binance","usd-m","BTCUSDC")
            source=dict(zip(("venue","product","symbol"),identity),segment="continuous")
            october=csv_source(base,"oct.csv",[row(1,T-2),row(2,T-1)])
            november=csv_source(base,"nov.csv",[row(3,T),row(4,T+1)])
            first=local_import(root,october,identity,"continuous",Selection("ms"))
            old_part=local_parts(root,source)[0]
            self.assertTrue(old_part["path"].startswith("assets/BTCUSDC/binance-usd-m/continuous/2026-10--"))
            with patch("utils.dataset_store.part_batches",side_effect=AssertionError("Old month scanned")):
                added=local_import(root,november,identity,"continuous",Selection("ms"))
            self.assertEqual(added["inserted"],2)
            self.assertEqual(local_parts(root,source)[0],old_part)
            self.assertEqual(local_assets(root)[0]["last"],T+1)
            from utils.dataset_store import parser,run
            with patch("utils.dataset_store.local_root",return_value=root):
                listed=run(parser().parse_args(["local-list","--symbol","BTCUSDC"]))
            self.assertEqual(listed[0]["last_month"],"2026-11")
            self.assertEqual(listed[0]["available_months"],["2026-10","2026-11"])
            pinned=local_parts(root,source)
            snapshot_path=base/"old.parquet"
            local_snapshot(root,pinned,T-1,T+1,snapshot_path)
            self.assertEqual(pq.read_table(snapshot_path)["agg_trade_id"].to_pylist(),[2,3,4])
            repeated=local_import(root,november,identity,"continuous",Selection("ms"))
            self.assertEqual(repeated["inserted"],0)
            conflict=csv_source(base,"conflict.csv",[row(3,T,price="999")])
            with self.assertRaisesRegex(ValueError,"Conflicting overlap"):
                local_import(root,conflict,identity,"continuous",Selection("ms"))
            self.assertEqual(local_parts(root,source),pinned)
            fixed=local_import(root,conflict,identity,"continuous",Selection("ms",start_ms=T,end_ms=T+1),
                               replace_range=(T,T+1))
            self.assertEqual(fixed["replaced"],1)
            self.assertEqual(local_parts(root,source)[0],old_part)
            local_snapshot(root,pinned,T-1,T+1,base/"pinned.parquet")
            self.assertEqual(pq.read_table(base/"pinned.parquet"),pq.read_table(snapshot_path))
            local_snapshot(root,local_parts(root,source),T-1,T+1,base/"fixed.parquet")
            self.assertEqual(pq.read_table(base/"fixed.parquet")["price"].to_pylist(),[.1,999.,.1])
            local_remove(root,identity,"continuous","2026-11")
            self.assertEqual(len(local_parts(root,source)),1)
            restored=local_import(root,november,identity,"continuous",Selection("ms"))
            self.assertEqual(restored["inserted"],2)
            local_snapshot(root,pinned,T-1,T+1,base/"retired.parquet")
            self.assertEqual(pq.read_table(base/"retired.parquet"),pq.read_table(snapshot_path))

    def test_long_parquet_bootstrap_uses_month_slices_and_resumes(self):
        from utils.dataset_store import local_import_source,local_parts
        with TemporaryDirectory() as folder:
            base=Path(folder)
            path=base/"BTCUSDC-aggTrades-long.parquet"
            rows=[dict(zip(COLUMNS,(ident,.5,2.,ident,ident,stamp,False)))
                  for ident,stamp in ((1,T-2),(2,T-1),(3,T),(4,T+1))]
            pq.write_table(pa.Table.from_pylist(rows,schema=SCHEMA),path,row_group_size=3)
            root=base/"datasets"
            identity=("binance","usd-m","BTCUSDC")
            source=dict(zip(("venue","product","symbol"),identity),segment="seg")
            result=local_import_source(root,path,identity,"seg",Selection("ms"))
            self.assertEqual((result["read"],result["inserted"]),(4,4))
            original=local_parts(root,source)
            self.assertEqual([(p["month"],p["rows"]) for p in original],[("2026-10",2),("2026-11",2)])
            retry=local_import_source(root,path,identity,"seg",Selection("ms"))
            self.assertEqual(retry["inserted"],0)
            self.assertEqual(local_parts(root,source),original)

    def test_long_parquet_utc_bounds_split_declared_id_reset(self):
        from utils.dataset_store import local_import_source,local_parts
        with TemporaryDirectory() as folder:
            base=Path(folder)
            path=base/"reset.parquet"
            rows=[dict(zip(COLUMNS,(ident,.5,2.,ident,ident,stamp,False)))
                  for ident,stamp in ((100,T-2),(101,T-1),(1,T),(2,T+1))]
            pq.write_table(pa.Table.from_pylist(rows,schema=SCHEMA),path,row_group_size=3)
            root=base/"datasets"
            identity=("binance","usd-m","BTCUSDC")
            old=local_import_source(root,path,identity,"before-reset",Selection("ms",end_ms=T))
            new=local_import_source(root,path,identity,"after-reset",Selection("ms",start_ms=T))
            self.assertEqual((old["inserted"],new["inserted"]),(2,2))
            self.assertEqual(local_parts(root,dict(zip(("venue","product","symbol"),identity),segment="before-reset"))[0]["rows"],2)
            self.assertEqual(local_parts(root,dict(zip(("venue","product","symbol"),identity),segment="after-reset"))[0]["rows"],2)

    def test_atomic_late_failure_exact_precision_and_gaps(self):
        from utils.dataset_store import local_import, local_parts, local_snapshot
        with TemporaryDirectory() as folder:
            base=Path(folder)
            root=base/"datasets"
            identity=("binance","usd-m","BTCUSDC")
            source=dict(zip(("venue","product","symbol"),identity),segment="seg")
            original=csv_source(base,"a.csv",[row(1,T,price="1.000000000000000001"),row(3,T+2)])
            local_import(root,original,identity,"seg",Selection("ms"))
            parts=local_parts(root,source)
            self.assertEqual(pq.read_table(root/parts[0]["path"])["price"][0].as_py(),"1.000000000000000001")
            with self.assertRaisesRegex(ValueError,r"ID 1 at .* -> ID 3 at .*partition 2026-11.*warm-up"):
                local_snapshot(root,parts,T,T+3,base/"gap.parquet")
            patch=csv_source(base,"repair.csv",[row(2,T+1)])
            local_import(root,patch,identity,"seg",Selection("ms"))
            repaired=local_parts(root,source)
            local_snapshot(root,repaired,T,T+3,base/"repaired.parquet")
            bad=csv_source(base,"late.csv",[row(4,T+3),row(5,T+4,price="NaN")])
            with self.assertRaises(ValueError):
                local_import(root,bad,identity,"seg",Selection("ms"))
            self.assertEqual(local_parts(root,source),repaired)
            duplicates=csv_source(base,"dupes.csv",[row(4,T+3),row(4,T+3,price="0.2")])
            with self.assertRaisesRegex(ValueError,"Conflicting source"):
                local_import(root,duplicates,identity,"seg",Selection("ms"))
            self.assertEqual(local_parts(root,source),repaired)


if __name__ == "__main__":
    unittest.main()
