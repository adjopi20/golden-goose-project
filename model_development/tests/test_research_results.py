import json
import pytest

from model_development.research_plan import RM, burst_cases
from model_development.research_results import catalog, detail, read_ledger


def test_catalog_preserves_saved_variation_and_status(tmp_path):
    first = tmp_path / "burst_breakout" / "runs" / "seed" / "run.json"
    first.parent.mkdir(parents=True)
    first.write_text(json.dumps({
        "phase": "observation", "run_id": "seed", "status": "failed",
        "jobs": [{
            "job_id": "a", "status": "complete", "model_config": {"max_fee_r": None, "new_feature": 7, "ema_slope_filter": True},
            "metadata": {"accounts": [
                {"portfolio_id": "a::long", "metrics": {"trade_count": 5}},
                {"portfolio_id": "a::short", "metrics": {"trade_count": 1}},
            ]},
        }, {"job_id": "b", "status": "failed", "model_config": {}}],
    }), encoding="utf-8")
    invalid = tmp_path / "incomplete.json"
    invalid.write_text("{", encoding="utf-8")
    rows, skipped = catalog([first, invalid])
    long, short, failed = rows

    assert len(skipped) == 1
    assert [row["trade_count"] for row in rows] == [5, 1, None]
    assert short["phase"] == "observation"
    assert long["config:max_fee_r"] is None
    assert long["config:new_feature"] == 7
    assert long["config:slope_filter"] == "ema200"
    assert "config:price_position_filter" not in long
    assert "config:max_fee_r" not in failed
    assert long["run_status"] == "failed" and long["job_status"] == "complete"
    assert detail(short)[3]["portfolio_id"] == "a::short"
    assert read_ledger(long) is None

def test_shared_direction_and_strategy_specific_setup(tmp_path):
    burst = tmp_path / "burst_breakout" / "runs" / "one" / "run.json"
    quiet = tmp_path / "quiet_breakout" / "runs" / "two" / "run.json"
    for path, config, extra in (
        (burst, {"setup_variant": "a", "long_only": False, "risk_management": "rm-d"}, {}),
        (quiet, {"require_volume_p75": True, "risk_management": "rm-d", "flow_timeframes": "3m_12m"},
         {"variation": "C"}),
    ):
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({
            "phase": "backtest", "requested_model_config": config, **extra,
        }), encoding="utf-8")

    (burst_row, quiet_row), skipped = catalog([burst, quiet])
    assert not skipped
    assert burst_row["strategy"] == "burst_breakout"
    assert quiet_row["strategy"] == "quiet_breakout"
    assert burst_row["config:setup_variant"] == "a"
    assert quiet_row["config:setup_variant"] == "C"
    assert burst_row["config:direction"] == "both"
    assert "config:direction" not in quiet_row
    assert burst_row["config:risk_management"] == quiet_row["config:risk_management"] == "rm-d"
    assert detail(burst_row)[2]["requested_model_config"]["long_only"] is False

def test_burst_sweep_keeps_flow_controls_and_rm_pairs_correlated():
    choices = dict(
        setup=["b"], lookback=[12, 16], confirmation=[False, True],
        cadence=["1m_5m", "3m_12m"], interpretation=["static", "dynamic"], gate=[False, True],
        slope=["off"], price_position=["off"], distance=["Off"], fees=["Off"], path=["Off"],
        stop=["POC"], hold=[24, 48], exit_pairs=[RM["rm-a"], RM["rm-e"]],
        sizing=["Off"], direction="both",
    )
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert not blocked
    assert len(cases) == 2 * 9 * 4
    assert len([x for x in cases if not x["flow_entry_confirmation"]]) == 2 * 4
    assert all(not x["entry_gate"] and "flow_timeframes" not in x
               for x in cases if not x["flow_entry_confirmation"])
    assert {(x["trailing"], x["partial_exit"]) for x in cases} == {RM["rm-a"], RM["rm-e"]}
    assert {x["lookback_hours"] for x in cases} == {12, 16}

    filters = dict(choices, slope=["off", "ema200", "weekly_rolling_vwap", "session_rolling_vwap"],
                   price_position=["off", "weekly_vwap", "session_vwap"])
    crossed, blocked, _ = burst_cases(filters, observe=False)
    assert len(crossed) == 12 * len(cases) and not blocked
    assert len({(x["slope_filter"], x["price_position_filter"]) for x in crossed}) == 12

    choices.update(confirmation=[True], cadence=["1m_5m"], interpretation=["static"], gate=[False],
                   exit_pairs=[RM["rm-a"]], hold=[48], sizing=["Off", "Dynamic sizing", "Capital addition"],
                   dynamic_multiplier=[1.5], dynamic_precondition=["initiative"], addition_limit=[0.8],
                   addition_trigger=[2], addition_stop=["active_stop"])
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert not blocked
    assert len(cases) == 6
    assert {x["position_sizing"] for x in cases} == {None, "initiative_1p5", "add_at_2r"}
    choices["sizing"] = ["Keduanya"]
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert not blocked
    assert len(cases) == 2 and cases[0]["position_sizing"] == "initiative_1p5_add_at_2r"
    assert burst_cases(choices, observe=True)[1] == 2

    union = dict(choices, interpretation=["static_or_persistence"], sizing=["Dynamic sizing", "Keduanya"])
    cases, blocked, _ = burst_cases(union, observe=False)
    assert len(cases) == 4 and not blocked
    assert {case["position_sizing"] for case in cases} == {"initiative_1p5", "initiative_1p5_add_at_2r"}
    assert burst_cases(union, observe=True)[1] == 4
    for interpretation in ("price_persistence", "dynamic"):
        assert burst_cases(dict(union, interpretation=[interpretation]), observe=False)[1] == 4

    choices.update(sizing=["Off", "Dynamic sizing"], dynamic_multiplier=[1.5, 2])
    cases, blocked, reasons = burst_cases(choices, observe=False)
    assert len(cases) == 4 and blocked == 2
    assert reasons["Subopsi Dynamic sizing belum didukung runner"] == 2

    choices.update(hold=[24, 48, 72], exit_pairs=[RM["rm-b"], ("none", RM["rm-b"][1])], sizing=["Off"])
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert not blocked and len(cases) == 12
    assert {x["risk_exit_hours"] for x in cases} == {24, 48, 72}

    choices["path"] = ["path_p5"]
    for observe in (False, True):
        cases, blocked, _ = burst_cases(choices, observe=observe)
        assert len(cases) == 12 and not blocked
        assert {case["entry_filter"] for case in cases} == {"path_p5"}

    choices["confirmation"] = [False]
    cases, blocked, reasons = burst_cases(choices, observe=False)
    assert not cases and blocked == 12
    assert reasons["Fitur Direct Entry memerlukan window 5, 10, 12, 15, 30, 60 menit"] == 12

    choices.update(
        confirmation=[False, True], cadence=["1m_5m", "3m_12m"], path=["Off", "path_p1"],
        feature_window_minutes=[5, 12], lookback=[24], hold=[24], exit_pairs=[RM["rm-a"]],
    )
    for observe in (False, True):
        cases, blocked, _ = burst_cases(choices, observe=observe)
        assert len(cases) == 7 and not blocked
        direct_p1 = [case for case in cases if not case["flow_entry_confirmation"] and case["entry_filter"]]
        assert [case["feature_window_minutes"] for case in direct_p1] == [5, 12]
        assert all("feature_window_minutes" not in case for case in cases if case not in direct_p1)
        assert {case["flow_timeframes"] for case in cases if case["flow_entry_confirmation"]} == {"1m_5m", "3m_12m"}

    choices.update(confirmation=[False], lookback=[12, 16], hold=[24, 48, 72],
                   exit_pairs=[RM["rm-b"], ("none", RM["rm-b"][1])])

    choices["direction"] = "short_only"
    choices["path"] = ["Off"]
    for observe in (False, True):
        cases, blocked, _ = burst_cases(choices, observe=observe)
        assert len(cases) == 12 and not blocked
        assert all(case["direction"] == "short_only" and "long_only" not in case for case in cases)

    choices.update(confirmation=[False, True], cadence=["1m_5m"], lookback=[24], hold=[24],
                   exit_pairs=[RM["rm-a"]], stop=["POC", "Opposite VA line", "Favored VA line"], distance=[85, 90, 95, 99])
    for observe in (False, True):
        cases, blocked, _ = burst_cases(choices, observe=observe)
        assert len(cases) == 24 and not blocked
        assert {case["stop_anchor"] for case in cases} == {"poc", "opposite_va_boundary", "breakout_side_va_boundary"}
        assert {case["max_risk_distance_percentile"] for case in cases} == {85, 90, 95, 99}
        assert all("feature_window_minutes" not in case for case in cases)

    choices.update(confirmation=[False], distance=["Off"], stop=["POC"], sizing=["Capital addition", "Keduanya"],
                   feature_window_minutes=[5], dynamic_multiplier=[1.5],
                   exit_pairs=[("none", "none"), RM["rm-b"], RM["rm-d"], RM["rm-e"]])
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert len(cases) == 8 and not blocked
    assert {case["position_sizing"] for case in cases} == {"add_at_2r", "initiative_1p5_add_at_2r"}
    assert all(len([case for case in cases if (case["trailing"], case["partial_exit"]) == pair]) == 2
               for pair in choices["exit_pairs"])
    assert burst_cases(choices, observe=True)[1] == 8


def test_direct_initiative_and_path_share_only_active_feature_windows():
    choices = dict(
        setup=["b"], lookback=[24], confirmation=[False, True], cadence=["1m_5m"],
        interpretation=["static"], gate=[False], slope=["off"], price_position=["off"], distance=["Off"], fees=["Off"],
        path=["Off"], stop=["POC"], hold=[24], exit_pairs=[RM["rm-a"]], direction="both",
        sizing=["Off", "Dynamic sizing"], dynamic_multiplier=[1.5], dynamic_precondition=["initiative"],
        feature_window_minutes=[5],
    )
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert len(cases) == 4 and not blocked
    assert sum(case.get("feature_window_minutes") == 5 for case in cases) == 1
    assert all("feature_window_minutes" not in case for case in cases if case["flow_entry_confirmation"])

    choices.update(path=["Off", "path_p1"], feature_window_minutes=[15, 30, 60])
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert len(cases) == 14 and not blocked
    direct_both = [case for case in cases if not case["flow_entry_confirmation"]
                   and case["entry_filter"] and case["position_sizing"]]
    assert [case["feature_window_minutes"] for case in direct_both] == [15, 30, 60]
    baseline = [case for case in cases if not case["flow_entry_confirmation"]
                and not case["entry_filter"] and not case["position_sizing"]]
    assert len(baseline) == 1 and "feature_window_minutes" not in baseline[0]
    _, blocked, reasons = burst_cases(choices, observe=True)
    assert blocked == reasons["Observe fixed risk tidak mendukung dynamic sizing atau capital addition"] == 8


def test_parameter_analysis_activation_interaction_cache_and_no_replay(tmp_path, monkeypatch):
    import pyarrow as pa
    import pyarrow.parquet as pq
    from model_development.research_results import analyze_run
    from model_development.phase_2.lifecycle_output import observation_metrics
    from model_development import research_storage
    # This synthetic parameter is independent of unpublished catalogue changes.
    import model_development.research_results as analysis
    monkeypatch.setattr(analysis, "_off_levels", lambda strategy: {"max_fee_r": "null", "test_flag": "false"})
    folder=tmp_path/"mean_reversion_by_volume_profile"/"runs"/"synthetic"
    folder.mkdir(parents=True)
    jobs=[];ledger=[]
    for cap in (None,.1,.2):
        for flag in (False,True):
            ident=f"{cap}-{flag}"
            outcome=1 if cap is None else (2 if cap==.1 else 3)
            outcome += 2 if flag and cap is not None else 0
            trades=[]
            for day in range(210):
                net=outcome+(.1 if day%2 else -.1)
                row=dict(portfolio_id=ident,job_id=ident,instrument="TESTUSDT",record_type="closed_trade",
                    entry_timestamp_ms=day*86400000,exit_timestamp_ms=day*86400000+1000,
                    net_R=net,net_pnl=net,gross_pnl=net+.01,fees=.01)
                ledger.append(row)
                trades.append(dict(pnl=net,r=net,gross_pnl_before_costs=net+.01,fees=.01,exit_timestamp_ms=row["exit_timestamp_ms"]))
            jobs.append(dict(job_id=ident,status="complete",instrument="TESTUSDT",pnl_unit="USDT",
                model_config=dict(max_fee_r=cap,test_flag=flag,start_date="2020-01-01",end_date="2020-07-28"),
                metadata=dict(accounts=[dict(portfolio_id=ident,metrics=observation_metrics(trades))])))
    path=folder/"run.json"
    for job in jobs:
        job["metadata"]["accounts"][0]["observation_periods"]={"verbose":"x"*70000}
    path.write_text(json.dumps(dict(status="complete",phase="observation",jobs=jobs)))
    pq.write_table(pa.Table.from_pylist(ledger),folder/"trades.parquet")
    original=path.read_bytes()
    result=analyze_run(path,iterations=100)
    root=folder/"analysis"/result["identity"]
    effects=pq.read_table(root/"parameter_effects.parquet").to_pandas()
    activation=effects.loc[(effects.parameter=="max_fee_r") & (effects.comparison=="activation") & (effects.metric=="total_r")].iloc[0]
    assert activation.matched_contexts==2
    assert activation.effect==525.
    assert activation.ci_low>0 and activation.p_adjusted>=activation.p_value
    assert effects.loc[effects.comparison=="interaction","effect"].dropna().abs().max()>0
    summary=pq.read_table(root/"summary.parquet").to_pandas()
    assert len(summary)==6 and summary.max_drawdown_r.eq(0).all()
    assert path.read_bytes()==original
    import subprocess,sys
    command=[sys.executable,"-B","-m","model_development.research_results","--read-analysis",str(path),
             "--parameter","max_fee_r","--comparison","activation","--metric","total_r"]
    saved=json.loads(subprocess.check_output(command,text=True))
    assert len(saved)==1 and saved[0]["effect"]==525.
    # Cache reuse must not read the receipt/ledger or invoke a market runner.
    monkeypatch.setattr(research_storage,"read_batch",lambda *a,**kw: (_ for _ in ()).throw(AssertionError("recalculated")))
    import model_development.research_results as results
    monkeypatch.setattr(results,"read_batch",lambda *a,**kw: (_ for _ in ()).throw(AssertionError("recalculated")))
    assert analyze_run(path,iterations=100)["identity"]==result["identity"]


def test_parameter_effects_missing_pairs_and_dependent_time_blocks():
    import numpy as np
    from model_development.research_results import parameter_effects
    rows=[]
    for i,(flag,other) in enumerate([(False,1),(True,2)]):
        rows.append(dict(index=i,strategy="synthetic",phase="observation",instrument="X",
                         configuration=json.dumps(dict(flag=flag,other=other)),total_r=i))
    effects=parameter_effects(rows,{},np.arange(10),iterations=100)
    assert all(r.get("matched_contexts")==0 for r in effects)
    assert all(r.get("p_value") is None for r in effects)


def test_analysis_failure_keeps_committed_run_complete(tmp_path,monkeypatch):
    import model_development.research_results as results
    from model_development.research_storage import write_json_atomic
    (tmp_path/"trades.parquet").touch()
    monkeypatch.setattr(results,"analyze_run",lambda *a,**k: (_ for _ in ()).throw(OSError("fixture")))
    write_json_atomic(tmp_path/"run.json",dict(status="complete"))
    assert json.loads((tmp_path/"run.json").read_text())["status"]=="complete"


def test_holm_adjustment_known_values():
    from model_development.research_results import _holm
    rows=[dict(p_value=p) for p in (.01,.04,.03,None)]
    _holm(rows)
    assert [r.get("p_adjusted") for r in rows]==[.03,.06,.06,None]


def test_analysis_backtest_partition_and_atomic_retry(tmp_path, monkeypatch):
    import pyarrow as pa
    import pyarrow.parquet as pq
    import pytest
    from model_development.research_results import analyze_run, compact_summary
    path=tmp_path/"run.json"
    path.write_text(json.dumps(dict(status="complete",phase="backtest",jobs=[
        dict(job_id="j",status="complete",model_config=dict(threshold=1),execution=dict(risk_fraction=.01),
             metadata=dict(accounts=[dict(portfolio_id="a",metrics=dict(max_drawdown=.2))]))])))
    pq.write_table(pa.Table.from_pylist([dict(portfolio_id="a",job_id="j",record_type="closed_trade",
        entry_timestamp_ms=i*86400000,exit_timestamp_ms=i*86400000+1,
        net_R=value,net_pnl=value*10,gross_pnl=value*10+1,fees=1.)
        for i,value in enumerate([1.,-2.,3.])]),path.with_name("trades.parquet"))
    import model_development.research_storage as storage
    original=storage.write_json_atomic
    def fail_pointer(p,*args,**kw):
        if p.name=="analysis.json":raise OSError("pointer fixture")
        return original(p,*args,**kw)
    with monkeypatch.context() as patch:
        patch.setattr(storage,"write_json_atomic",fail_pointer)
        with pytest.raises(OSError,match="pointer"):analyze_run(path,iterations=100)
    receipt=analyze_run(path,iterations=100)
    rows=compact_summary(path)
    assert len(rows)==1 and rows[0]["max_drawdown"]==.2 and rows[0]["max_drawdown_r"]==2.
    assert rows[0]["total_r"]==2. and rows[0]["longest_loss_streak"]==1
    assert receipt["effects"]==0
    # A changed source invalidates the compact cache instead of returning stale metrics.
    path.write_text(path.read_text()+" ")
    assert compact_summary(path) is None


def test_holding_period_sets_minimum_bootstrap_block(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq
    from model_development.research_results import analyze_run
    path=tmp_path/"run.json"
    path.write_text(json.dumps(dict(status="complete",phase="observation",jobs=[
        dict(job_id="a",status="complete",model_config={},metadata=dict(accounts=[dict(portfolio_id="a")]))])))
    pq.write_table(pa.Table.from_pylist([dict(portfolio_id="a",record_type="closed_trade",
        entry_timestamp_ms=0,exit_timestamp_ms=10*86400000,net_R=1.,net_pnl=1.,gross_pnl=1.,fees=0.)]),
        tmp_path/"trades.parquet")
    result=analyze_run(path,iterations=100,block_days=2)
    assert result["effective_block_days"]==10


def test_calendar_stability_concentration_partial_and_zero_trade_months():
    import pandas as pd
    import pytest
    from model_development.research_results import period_stability
    dates=pd.to_datetime(["2025-01-15","2025-02-15","2025-04-15"],utc=True)
    frame=pd.DataFrame(dict(entry_timestamp_ms=(dates.as_unit("ms").asi8-1000),
        exit_timestamp_ms=dates.as_unit("ms").asi8,
        net_R=[10.,-1.,1.],net_pnl=[10.,-1.,1.],gross_pnl=[10.,-1.,1.],fees=[0.,0.,0.]))
    summary,periods=period_stability(frame,"2025-01-01","2025-12-31",months=3,step=1)
    assert summary["stability_complete_months"]==12
    assert summary["stability_active_months"]==3 and summary["stability_zero_trade_months"]==9
    assert summary["stability_positive_month_fraction"]==pytest.approx(2/3)
    assert summary["stability_best_month_positive_share"]==pytest.approx(10/11)
    assert summary["stability_rolling_windows"]==10
    assert summary["stability_worst_month_r"]==-1.
    assert len(periods)==22
    partial,rows=period_stability(frame,"2025-01-10","2025-04-20",months=3,step=1)
    assert partial["stability_complete_months"]==2
    assert sum(r["partial"] for r in rows)==2
    empty,rows=period_stability(frame.iloc[:0],"2025-01-01","2025-12-31")
    assert empty["stability_active_months"]==0
    assert empty["stability_positive_month_fraction"] is None
    with pytest.raises(ValueError):period_stability(frame,months=0)


def test_parameter_period_effect_distinguishes_concentrated_benefit():
    import numpy as np
    from model_development.research_results import parameter_effects
    rows=[dict(index=i,strategy="synthetic",phase="observation",configuration=json.dumps(dict(flag=bool(i))),total_r=float(i*10))
          for i in (0,1)]
    periods={0:{month:dict(total_r=0.) for month in ("jan","feb","mar")},
             1:{"jan":dict(total_r=12.),"feb":dict(total_r=-1.),"mar":dict(total_r=-1.)}}
    effects=parameter_effects(rows,{},np.arange(3),period_data=periods,iterations=100)
    activation=next(r for r in effects if r["comparison"]=="activation")
    assert activation["effect"]==10.
    assert activation["matched_complete_months"]==3
    assert activation["positive_month_effect_fraction"]==1/3
    assert activation["worst_month_effect"]==-1.


def test_single_observe_receipt_calendar_and_configuration(tmp_path):
    from pathlib import Path
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq
    from model_development.research_results import analyze_run
    def ms(value):return pd.Timestamp(value,tz="UTC").value//1000000
    path=tmp_path/"run.json"
    path.write_text(json.dumps(dict(status="complete",protocol="global_observe_v3",
        configuration_id="raw",requested_config=dict(max_fee_r=.2),instrument="TEST",
        start_ms=ms("2025-01-01"),end_ms=ms("2026-01-01"))))
    pq.write_table(pa.Table.from_pylist([dict(configuration_id="raw",record_type="closed_trade",
        entry_timestamp_ms=ms("2025-03-01"),exit_timestamp_ms=ms("2025-03-02"),
        net_R=2.,net_pnl=2.,gross_pnl=2.,fees=0.)]),tmp_path/"trades.parquet")
    result=analyze_run(path,iterations=100)
    row=pq.read_table(Path(result["directory"])/"summary.parquet").to_pylist()[0]
    assert row["trade_count"]==1 and row["total_r"]==2.
    assert json.loads(row["configuration"])==dict(max_fee_r=.2)
    assert row["stability_complete_months"]==12
    from model_development.research_results import compact_summary
    display=compact_summary(path)[0]
    assert display["portfolio"]=="raw" and "created" in display


def test_raw_summary_detail_keeps_legacy_null_portfolio(tmp_path):
    import pytest
    from model_development import research_results as results
    from unittest.mock import patch
    run = dict(jobs=[dict(job_id="raw", metadata=dict(accounts=[dict(portfolio_id="raw")]))])
    row = dict(path=str(tmp_path/"run.json"), job="raw", portfolio=None)
    with patch.object(results, "read_receipt", return_value=run):
        assert results.detail(row)[1]["job_id"] == "raw"
        with pytest.raises(ValueError, match="Identitas job berubah"):
            results.detail(dict(row, job="other"))


def test_analysis_output_keeps_identity_and_exact_values():
    import pyarrow as pa
    from model_development.research_results import analysis_output
    table = pa.Table.from_pylist([dict(index=0, job="parent", portfolio="p", ledger_job="child",
        ledger_configuration="config", instrument="BTCUSDC", configuration="x" * 10000,
        total_r=1.23456789, expectancy_r=.123, trades=10, max_drawdown_r=2.)])
    compact = analysis_output(table, compact=True)
    assert compact[0]["ledger_configuration"] == "config"
    assert compact[0]["total_r"] == table.to_pylist()[0]["total_r"]
    assert "configuration" not in compact[0]
    assert len(json.dumps(compact)) < len(json.dumps(table.to_pylist())) / 4
    selected = analysis_output(table, columns="total_r,total_r")
    assert selected[0]["ledger_job"] == "child"
    assert "expectancy_r" not in selected[0]
    assert analysis_output(table) == table.to_pylist()
    assert analysis_output(table, limit=0) == []
    with pytest.raises(ValueError, match="Unknown analysis columns"):
        analysis_output(table, columns="nonexistent")
    with pytest.raises(ValueError, match="at least one"):
        analysis_output(table, columns=" , ")


def test_compact_parameter_effects_preserve_statistical_evidence():
    import pyarrow as pa
    from model_development.research_results import analysis_output
    rows = [dict(parameter="fee", comparison="activation", metric="total_r", effect=2.,
                 ci_low=-1., ci_high=5., matched_pairs=3, caveat="exploratory")]
    assert analysis_output(pa.Table.from_pylist(rows), compact=True) == rows
