"""Batch chart parity, stable identities and display-only selection."""
import json
from pathlib import Path
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest
from model_development import research_gui as gui, research_results as results


def fixture_batch(tmp_path, mode="Observe", count=3):
    path=tmp_path/"burst_breakout/runs/sweep/run.json"
    path.parent.mkdir(parents=True)
    jobs, records=[],[]
    start=int(pd.Timestamp("2026-01-01",tz="UTC").timestamp()*1000)
    for i in range(count):
        port=f"portfolio-{i}"
        closed=0 if i==2 else 2
        jobs.append(dict(job_id=f"job-{i}",instrument="TESTUSDT",status="complete",
            model_config=dict(start_date="2026-01-01",end_date="2026-01-02", threshold=i%2),
            execution=dict(initial_equity=100*(i+1)),
            metadata=dict(accounts=[dict(portfolio_id=port,metrics=dict(trade_count=closed,total_r=i+1))])))
        for n in range(closed):
            records.append(dict(portfolio_id=port,job_id=f"job-{i}",instrument="TESTUSDT",record_type="closed_trade",
                exit_timestamp_ms=start+(n+1)*3600000,net_R=(i+1)/2,
                equity_after_exit=100*(i+1)*(1+.1*(n+1)),net_pnl=1.,fees=.1))
        records.append(dict(portfolio_id=port,job_id=f"job-{i}",instrument="TESTUSDT",record_type="open_position",
                            exit_timestamp_ms=None,net_R=999.,equity_after_exit=999999.))
    path.write_text(json.dumps(dict(run_id="sweep",phase="observation" if mode=="Observe" else "backtest",
        status="complete",jobs=jobs)),encoding="utf-8")
    pd.DataFrame(records).to_parquet(path.with_name("trades.parquet"),index=False)
    rows, errors=results.catalog([path])
    assert not errors
    return path,rows


@pytest.mark.parametrize("mode",["Observe","Backtest"])
def test_curves_boundaries_closed_outcomes_and_account_equity(tmp_path,mode):
    path,rows=fixture_batch(tmp_path,mode)
    curves,errors=gui.batch_curve_data(rows,mode)
    assert not errors and len(curves)==3
    assert len({c["id"] for c in curves})==3
    assert len({c["label"] for c in curves})==3
    for i,item in enumerate(curves):
        curve=item["curve"]
        assert curve.UTC.iloc[0]==pd.Timestamp("2026-01-01",tz="UTC")
        assert curve.UTC.iloc[-1]==pd.Timestamp("2026-01-03",tz="UTC")
        assert curve.Nilai.iloc[0]==0
        assert curve.Nilai.iloc[-1]==pytest.approx((i+1 if mode=="Observe" else 20) if i!=2 else 0)
    assert gui.batch_curve_data(list(reversed(rows)),mode)[0][0]["id"]==curves[-1]["id"]
    assert gui.batch_curve_data(list(reversed(rows)),mode)[0][0]["color"]==curves[-1]["color"]
    # Reader selects the stored account/job and retains legacy direct read behavior.
    pd.testing.assert_frame_equal(results.read_ledger(rows[0]).reset_index(drop=True),
        results.read_ledger(rows[0],master=gui.batch_master_ledger(str(path.with_name("trades.parquet")),
            path.with_name("trades.parquet").stat().st_size,path.with_name("trades.parquet").stat().st_mtime_ns,rows[0])).reset_index(drop=True))


def test_missing_metrics_failed_job_and_master(tmp_path):
    path,rows=fixture_batch(tmp_path)
    rows[0]["job_status"]="failed"
    rows[1]["trade_count"]=None
    curves,errors=gui.batch_curve_data(rows,"Observe")
    assert len(curves)==1 and len(errors)==2
    assert "gagal" in errors[0]["Alasan"]
    assert "Jumlah trade" in errors[1]["Alasan"]
    path.with_name("trades.parquet").unlink()
    curves,errors=gui.batch_curve_data(rows,"Observe")
    assert not curves and len(errors)==3


def test_nonfinite_and_missing_equity_are_not_invented(tmp_path):
    path,rows=fixture_batch(tmp_path,"Backtest")
    receipt=json.loads(path.read_text())
    receipt["jobs"][0]["execution"]={}
    path.write_text(json.dumps(receipt))
    curves,errors=gui.batch_curve_data(rows,"Backtest")
    assert len(curves)==2 and "Ekuitas awal" in errors[0]["Alasan"]
    ledger=pd.read_parquet(path.with_name("trades.parquet"))
    ledger.loc[ledger.portfolio_id.eq("portfolio-1"),"equity_after_exit"]=float("inf")
    ledger.to_parquet(path.with_name("trades.parquet"),index=False)
    curves,errors=gui.batch_curve_data(rows,"Backtest")
    assert len(curves)==1 and len(errors)==2


def test_batch_reads_master_once_and_cache_reuses_it(tmp_path,monkeypatch):
    _,rows=fixture_batch(tmp_path,count=8)
    gui.batch_master_ledger.clear();gui.batch_result_contexts.clear()
    original=results.pq.read_table
    calls=[]
    def read(*a,**kw):
        calls.append(a[0]);return original(*a,**kw)
    monkeypatch.setattr(results.pq,"read_table",read)
    gui.batch_curve_data(rows,"Observe")
    gui.batch_curve_data(rows,"Observe")
    assert len(calls)==1


def app_for(path,mode="Observe", all_batches=False, history=False):
    return AppTest.from_string(
        "from pathlib import Path\nfrom model_development import research_gui as g\n"
        "from model_development.research_results import catalog\n"
        f"p=Path({str(path)!r})\nrows,_=catalog([p])\n"
        f"g.show_batch_chart(rows,{mode!r},'test',{{str(p):'sweep'}},{'' if all_batches else str(path)!r})\n"
        +(f"g.show_history(rows,list(range(len(rows))),{mode!r},'burst_breakout','history')\n" if history else ""),
        default_timeout=30).run()


def traces(app):
    return json.loads(app.get("plotly_chart")[0].proto.spec)["data"]


def test_apptest_default_all_subset_clear_all_and_pagination(tmp_path):
    path,_=fixture_batch(tmp_path,count=55)
    app=app_for(path,history=True)
    assert not app.exception
    assert len(traces(app))==55
    select=next(x for x in app.multiselect if x.label=="Konfigurasi yang ditampilkan")
    options=list(select.value)
    select.set_value(options[:2]).run()
    assert not app.exception and len(traces(app))==2
    next(x for x in app.button if x.label=="Kosongkan pilihan").click().run()
    assert not app.get("plotly_chart")
    next(x for x in app.button if x.label=="Pilih semua").click().run()
    assert len(traces(app))==55
    next(x for x in app.number_input if x.label=="Halaman").set_value(2).run()
    assert not app.exception and len(traces(app))==55
    assert len({trace["legendgroup"] for trace in traces(app)})==55
    assert all(trace["line"]["shape"]=="hv" for trace in traces(app))


def test_apptest_all_batches_requires_explicit_choice_and_detail_works(tmp_path):
    path,_=fixture_batch(tmp_path)
    app=app_for(path,all_batches=True)
    assert not app.exception and not app.get("plotly_chart")
    app.selectbox[0].select(str(path)).run()
    assert not app.exception and len(traces(app))==3
    detail=AppTest.from_string(
        "from pathlib import Path\nfrom model_development import research_gui as g\n"
        "from model_development.research_results import catalog\n"
        f"rows,_=catalog([Path({str(path)!r})])\ng.show_detail(rows[0],'Observe')\n",
        default_timeout=30).run()
    assert not detail.exception
    assert detail.get("plotly_chart")


def test_account_identity_is_separate_across_instruments(tmp_path):
    path,rows=fixture_batch(tmp_path,"Backtest",count=2)
    receipt=json.loads(path.read_text())
    # Same config and account names, independently saved for two instruments.
    receipt["jobs"][1]["job_id"]="job-0"
    receipt["jobs"][1]["instrument"]="OTHERUSDC"
    receipt["jobs"][1]["metadata"]["accounts"][0]["portfolio_id"]="portfolio-0"
    path.write_text(json.dumps(receipt))
    ledger=pd.read_parquet(path.with_name("trades.parquet"))
    mask=ledger.instrument.eq("TESTUSDT") & ledger.job_id.eq("job-1")
    ledger.loc[mask,"instrument"]="OTHERUSDC"
    ledger.loc[mask,"job_id"]="job-0"
    ledger.loc[mask,"portfolio_id"]="portfolio-0"
    ledger.to_parquet(path.with_name("trades.parquet"),index=False)
    rows,_=results.catalog([path])
    curves,errors=gui.batch_curve_data(rows,"Backtest")
    assert not errors and len(curves)==2
    assert all(c["curve"].Nilai.iloc[-1]==pytest.approx(20) for c in curves)


def test_account_config_does_not_hide_saved_initial_and_ambiguous_ids_fail(tmp_path):
    path,rows=fixture_batch(tmp_path,"Backtest",count=2)
    receipt=json.loads(path.read_text())
    receipt["jobs"][0]["metadata"]["accounts"][0]["config"]={"risk_fraction":.01}
    path.write_text(json.dumps(receipt))
    curves,errors=gui.batch_curve_data(rows,"Backtest")
    assert len(curves)==2 and not errors
    receipt["jobs"][1]["metadata"]["accounts"][0]["portfolio_id"]="portfolio-0"
    path.write_text(json.dumps(receipt))
    ledger=pd.read_parquet(path.with_name("trades.parquet")).drop(columns="job_id")
    ledger["portfolio_id"]="portfolio-0"
    ledger.to_parquet(path.with_name("trades.parquet"),index=False)
    rows,_=results.catalog([path])
    curves,errors=gui.batch_curve_data(rows,"Backtest")
    assert not curves and len(errors)==2
    assert all("ambigu" in e["Alasan"] for e in errors)
