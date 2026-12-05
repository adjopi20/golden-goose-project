"""Offline exporter regressions: preserve trades, order, precision and old outputs."""
import csv
from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from utils import export_dataset as exporter

STAMP = 1_700_000_000_000
ROOT = Path(__file__).resolve().parents[1]


def row(ident, *, price="10.1", stamp=STAMP, maker="false"):
    return [ident, price, "1.0", 100, 100, stamp, maker]


def csv_file(path, rows, header=True):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer=csv.writer(stream)
        if header:writer.writerow(exporter.COLUMNS)
        writer.writerows(rows)
    return path


def parquet_file(path, rows):
    values=[dict(zip(exporter.COLUMNS,values)) for values in rows]
    pq.write_table(pa.Table.from_pylist(values),path)
    return path


def cli(inputs, output, *args):
    return subprocess.run([sys.executable,"-B",str(ROOT/"utils/export_dataset.py"),
                           "--input",*map(str,inputs),"--output",str(output),*args],
                          cwd=output.parent,capture_output=True,text=True,timeout=30)


def test_cli_combines_csv_and_parquet_in_argument_and_source_order(tmp_path):
    later=csv_file(tmp_path/"later.csv",[row(4,stamp=STAMP+4),row(5,stamp=STAMP+5)])
    earlier=parquet_file(tmp_path/"earlier.parquet",[row(1,stamp=STAMP+1,maker=False),row(3,stamp=STAMP+3,maker=True)])
    output=tmp_path/"combined.parquet"
    result=cli([later,earlier],output)
    assert result.returncode==0,result.stderr
    saved=pq.read_table(output)
    assert saved.schema==exporter.SCHEMA
    assert saved["agg_trade_id"].to_pylist()==[4,5,1,3]
    assert saved["timestamp"].to_pylist()==[STAMP+4,STAMP+5,STAMP+1,STAMP+3]
    summary=json.loads(result.stdout)
    assert [item["rows"] for item in summary["inputs"]]==[2,2]
    assert summary["input_rows"]==summary["output_rows"]==4


def test_cli_exact_default_dedup_keeps_other_id_same_timestamp_and_gap(tmp_path):
    source=csv_file(tmp_path/"source.csv",[row(1),row(2),row(1),row(4)])
    output=tmp_path/"combined.parquet";result=cli([source],output)
    assert result.returncode==0,result.stderr
    assert pq.read_table(output)["agg_trade_id"].to_pylist()==[1,2,4]
    summary=json.loads(result.stdout)
    assert (summary["input_rows"],summary["identical_copies_removed"],summary["output_rows"],summary["conflicting_ids"])==(4,1,3,0)


def test_global_dedup_nonadjacent_cross_file_batch_and_conflicting_versions(tmp_path,monkeypatch):
    monkeypatch.setattr(exporter,"BATCH_SIZE",2)
    a=csv_file(tmp_path/"a.csv",[row(1),row(2),row(3),row(1)])
    b=parquet_file(tmp_path/"b.parquet",[row(2,maker=False),row(2,price="11",maker=False),
                                           row(2,price="11",maker=False),row(4,maker=False)])
    output=tmp_path/"out.parquet";summary=exporter.export_dataset([a,b],output)
    saved=pq.read_table(output)
    assert saved["agg_trade_id"].to_pylist()==[1,2,3,2,4]
    assert saved["price"].to_pylist()==[10.1,10.1,10.1,11.,10.1]
    assert summary["input_rows"]==8 and summary["identical_copies_removed"]==3
    assert summary["conflicting_ids"]==1 and summary["output_rows"]==5


@pytest.mark.parametrize("extra",[False,True])
def test_headerless_binance_seven_or_eight_fields(tmp_path,extra):
    rows=[row(1,maker="f"),row(2,stamp=STAMP*1000,maker="t")]
    if extra:rows=[[*values,"true"] for values in rows]
    source=csv_file(tmp_path/"binance.csv",rows,header=False)
    output=tmp_path/"out.parquet";result=cli([source],output)
    assert result.returncode==0,result.stderr
    table=pq.read_table(output)
    assert table["timestamp"].to_pylist()==[STAMP,STAMP]
    assert table["is_buyer_maker"].to_pylist()==[False,True]


def test_aliases_extra_fields_and_exact_numeric_not_textual_equality(tmp_path):
    a=tmp_path/"a.csv"
    a.write_text("aggTradeId,p,quantity,f,l,transactTime,isBuyerMaker,is_best_match\n1,10.10,1.00,100,100,1700000000000,FALSE,true\n",encoding="utf8")
    b=csv_file(tmp_path/"b.csv",[row(1,price="1.01e1",stamp=STAMP*1000,maker="0")])
    output=tmp_path/"out.parquet";result=exporter.export_dataset([a,b],output)
    assert result["identical_copies_removed"]==1 and result["output_rows"]==1


def test_timestamp_rounding_never_deduplicates_distinct_source_times(tmp_path):
    source=csv_file(tmp_path/"source.csv",[row(1,stamp=STAMP*1000+1),row(1,stamp=STAMP*1000+2),row(1,stamp=STAMP*1000+1)])
    output=tmp_path/"out.parquet";summary=exporter.export_dataset([source],output)
    assert pq.read_table(output)["timestamp"].to_pylist()==[STAMP,STAMP]
    assert summary["conflicting_ids"]==1 and summary["identical_copies_removed"]==1


def test_float_and_decimal_context_rounding_cannot_merge_source_values(tmp_path):
    p1="0.1234567890123456789012345678901";p2="0.1234567890123456789012345678902"
    source=csv_file(tmp_path/"source.csv",[row(1,price=p1),row(1,price=p2),row(1,price=p1)])
    output=tmp_path/"out.parquet";summary=exporter.export_dataset([source],output)
    assert summary["output_rows"]==2 and summary["identical_copies_removed"]==1
    assert summary["conflicting_ids"]==1
    prices=pq.read_table(output)["price"].to_pylist()
    assert prices[0]==prices[1]


def test_parquet_decimal_and_timestamp_types_keep_full_precision(tmp_path):
    price=Decimal("0.1234567890123456789012345678901")
    source=parquet_file(tmp_path/"source.parquet",[row(1,price=price,stamp=STAMP*1_000_000+1,maker=False),
                                                   row(1,price=price,stamp=STAMP*1_000_000+2,maker=False)])
    table=pq.read_table(source)
    table=table.set_column(5,"timestamp",table["timestamp"].cast(pa.timestamp("ns",tz="UTC")))
    pq.write_table(table,source)
    output=tmp_path/"out.parquet";summary=exporter.export_dataset([source],output)
    assert summary["output_rows"]==2 and summary["conflicting_ids"]==1
    assert pq.read_table(output)["timestamp"].to_pylist()==[STAMP,STAMP]


def test_large_ids_are_never_rounded_through_float(tmp_path):
    source=csv_file(tmp_path/"source.csv",[row(2**53),row(2**53+1)])
    output=tmp_path/"out.parquet";exporter.export_dataset([source],output)
    assert pq.read_table(output)["agg_trade_id"].to_pylist()==[2**53,2**53+1]


@pytest.mark.parametrize("bad",[row("1.5"),row(1,price="NaN"),row(1,price="bad"),
                                  row(1,price="1e-999"),row(1,maker="maybe"),row(1,stamp=123)])
def test_conversion_failure_in_last_input_keeps_old_output(tmp_path,bad):
    good=csv_file(tmp_path/"good.csv",[row(2)])
    last=csv_file(tmp_path/"bad.csv",[row(3),bad])
    output=tmp_path/"out.parquet";output.write_bytes(b"previous output bytes")
    result=cli([good,last],output)
    assert result.returncode!=0 and str(last) in result.stderr
    assert output.read_bytes()==b"previous output bytes"
    assert not list(tmp_path.glob(".*.export-*"))


def test_unreadable_last_input_keeps_old_parquet(tmp_path):
    source=csv_file(tmp_path/"good.csv",[row(1)])
    bad=tmp_path/"corrupt.parquet";bad.write_bytes(b"not parquet")
    output=parquet_file(tmp_path/"out.parquet",[row(99)])
    before=output.read_bytes();result=cli([source,bad],output)
    assert result.returncode!=0 and str(bad) in result.stderr
    assert output.read_bytes()==before


def test_output_alias_to_input_is_rejected(tmp_path):
    source=csv_file(tmp_path/"source.csv",[row(1)])
    before=source.read_bytes();result=cli([source],source)
    assert result.returncode!=0 and "Output must not" in result.stderr
    assert source.read_bytes()==before
    alias=tmp_path/"alias.parquet"
    try:os.link(source,alias)
    except OSError:pytest.skip("Native hard links unavailable")
    result=cli([source],alias)
    assert result.returncode!=0 and source.read_bytes()==before


def test_failed_writer_cannot_publish_partial_parquet(tmp_path,monkeypatch):
    source=csv_file(tmp_path/"source.csv",[row(1),row(2)])
    output=tmp_path/"out.parquet";output.write_bytes(b"old")
    monkeypatch.setattr(exporter,"BATCH_SIZE",1)
    real=pq.ParquetWriter
    class FailSecondWrite:
        def __init__(self,*args,**kwargs):self.writer=real(*args,**kwargs);self.calls=0
        def __enter__(self):return self
        def write_table(self,table):
            self.calls+=1
            if self.calls==2:raise OSError("synthetic mid-write failure")
            self.writer.write_table(table)
        def __exit__(self,*args):self.writer.close()
    monkeypatch.setattr(exporter.pq,"ParquetWriter",FailSecondWrite)
    with pytest.raises(ValueError,match="mid-write failure"):exporter.export_dataset([source],output)
    assert output.read_bytes()==b"old"


def test_metadata_count_mismatch_prevents_publication(tmp_path,monkeypatch):
    source=csv_file(tmp_path/"source.csv",[row(1)])
    output=tmp_path/"out.parquet";output.write_bytes(b"old")
    real=pq.ParquetFile
    class WrongMetadata:
        def __init__(self,*args,**kwargs):self.file=real(*args,**kwargs)
        def __enter__(self):
            return SimpleNamespace(schema_arrow=self.file.schema_arrow,metadata=SimpleNamespace(num_rows=self.file.metadata.num_rows+1))
        def __exit__(self,*args):self.file.close()
    monkeypatch.setattr(exporter.pq,"ParquetFile",WrongMetadata)
    with pytest.raises(ValueError,match="reconciliation"):exporter.export_dataset([source],output)
    assert output.read_bytes()==b"old"


def test_replace_failure_preserves_previous_destination(tmp_path,monkeypatch):
    source=csv_file(tmp_path/"source.csv",[row(1)])
    output=tmp_path/"out.parquet";output.write_bytes(b"old")
    def denied(*args):raise PermissionError("synthetic persistent destination lock")
    monkeypatch.setattr(exporter,"replace_file",denied)
    with pytest.raises(PermissionError):exporter.export_dataset([source],output)
    assert output.read_bytes()==b"old" and not list(tmp_path.glob(".*.export-*"))


@pytest.mark.parametrize("contents",["agg_trade_id,price,qty,timestamp,is_buyer_maker\n1,10,1,1700000000000,false\n",
                                      "1,10,1,100,100,1700000000000,false\n2,20\n",
                                      '1,"unterminated,1,100,100,1700000000000,false'])
def test_missing_schema_or_malformed_row_never_silently_skipped(tmp_path,contents):
    source=tmp_path/"bad.csv";source.write_text(contents)
    output=tmp_path/"out.parquet";result=cli([source],output)
    assert result.returncode!=0 and str(source) in result.stderr and not output.exists()


def test_header_only_input_publishes_typed_empty_parquet(tmp_path):
    source=csv_file(tmp_path/"source.csv",[])
    output=tmp_path/"out.parquet";summary=exporter.export_dataset([source],output)
    assert summary["input_rows"]==summary["output_rows"]==0
    assert pq.read_schema(output)==exporter.SCHEMA and pq.read_metadata(output).num_rows==0


def test_obsolete_cli_options_and_directories_are_not_expanded(tmp_path):
    source=csv_file(tmp_path/"source.csv",[row(1)])
    output=tmp_path/"out.parquet"
    assert cli([source],output,"--dedupe-subset","timestamp").returncode==2
    assert cli([tmp_path],output).returncode!=0 and not output.exists()


@pytest.mark.parametrize("column,value",[(2,"2"),(3,101),(4,101),(6,"true")])
def test_all_seven_fields_participate_in_exact_identity(tmp_path,column,value):
    original=row(1);different=list(original);different[column]=value
    source=csv_file(tmp_path/"source.csv",[original,different,original,different])
    output=tmp_path/"out.parquet";summary=exporter.export_dataset([source],output)
    assert summary["output_rows"]==2 and summary["identical_copies_removed"]==2
    assert summary["conflicting_ids"]==1
