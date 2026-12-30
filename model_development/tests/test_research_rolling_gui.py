"""Rolling profile GUI uses the same raw Observe grid, runner and final ledger."""
from datetime import date
from pathlib import Path
import json

import pandas as pd
import pyarrow.parquet as pq
import pytest
from streamlit.testing.v1 import AppTest

from model_development import research_run as run, research_plan as plan, research_results as results
from model_development.phase_1.observe import main as observe
from model_development.research_storage import read_batch

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def environment(tmp_path, monkeypatch):
    # Tests switch catalogue roots; Streamlit cache survives separate AppTest instances.
    import streamlit as st
    st.cache_data.clear()
    monkeypatch.setenv("GG_DATASET_ROOT", str(tmp_path / "datasets"))
    if hasattr(run, "JOBS"):
        monkeypatch.setattr(run, "JOBS", tmp_path / "jobs")
    storage = tmp_path / "storage"
    storage.mkdir()
    model = tmp_path / plan.ROLLING_PROFILE / "strategy.py"
    model.parent.mkdir()
    model.write_bytes(run.ROLLING_MODEL.read_bytes())
    for name, value in dict(STORAGE=storage,
                            ROLLING_MODEL=model, VP_RUNS=tmp_path / "vp").items():
        monkeypatch.setattr(run, name, value)
    monkeypatch.setattr(results, "MODELS", tmp_path)
    boundary = int(pd.Timestamp("2025-01-20", tz="UTC").timestamp() * 1000)
    rows = []
    for offset in range(-720, 0):
        opening = boundary + offset * 3600000
        rows.extend([(opening, 90., 1.), (opening+1, 110., 1.), (opening+2, 100.2, 100.)])
    for hour in range(24):
        for offset, price in [(0,99.95),(1,100.05),(2,99.95),(3,100.30),(4,100.35),
                              (5,100.45),(6,100.50),(7,100.10),(8,100.05)]:
            rows.append((boundary + hour * 3600000 + offset, price, 1.))
    rows.append((boundary + 24*3600000, 100.2, 1.))
    raw = pd.DataFrame(rows, columns=["timestamp","price","qty"])
    raw["agg_trade_id"] = range(1,len(raw)+1)
    dataset = storage / "TESTUSDT-aggTrades-synthetic.parquet"
    raw.to_parquet(dataset, index=False, row_group_size=97)
    calls=[]
    monkeypatch.setattr(run.subprocess,"Popen",lambda *a, **kw: calls.append(a))
    monkeypatch.setattr(run.sys,"argv",list(run.sys.argv))
    return tmp_path, dataset, calls


def settings(dataset):
    return dict(strategy=plan.ROLLING_PROFILE, mode="Observe", dataset=dataset.name,
                first="2025-01-20", last="2025-01-20", iteration=plan.ROLLING_CATALOGUE["iteration"],
                inspection="development", venue="binance", id_policy="error", fee_bps=4., quote_risk=10.)


def defaults():
    return {f["id"]:[f["default"]] for f in plan.ROLLING_CATALOGUE["fields"]}


def test_extreme_controls_and_independent_sweep(environment):
    app = open_app(environment)
    input_by_label(app.button_group, "Mekanisme Harga").set_value(["extreme"]).run()
    assert not app.exception
    labels = [item.label for item in app.button_group]
    for hidden in ["Profil volume terbaru (bar)", "Batas konfirmasi (jam)",
                   "Maksimum jarak POC ke entry", "Filter ATR harian", "Batas Risk/Reward aktual"]:
        assert hidden not in labels
    assert "Maksimum fee/R" in labels
    assert input_by_label(app.button_group,"Maksimum fee/R").value == [None]
    assert labels[:2] == ["Mekanisme Harga", "Jendela rolling"]
    assert "Interval bar" not in labels
    window_widget = input_by_label(app.button_group, "Jendela rolling")
    assert window_widget.options == ["200 × 1H", "24 × 1H", "64 × 15m"]
    assert window_widget.value == ["200x1h"]
    window_widget.set_value(["200x1h", "24x1h", "64x15m"]).run()
    assert not app.exception
    assert any("Long close > open, short close < open" in caption.value for caption in app.caption)
    assert input_by_label(app.button_group, "Take Profit").value == ["opposite_va"]
    assert input_by_label(app.button_group, "Stop Loss").value == ["attempt_extreme"]
    choices = defaults()
    choices.update(entry_mode=["extreme"], rolling_window=["24x1h", "64x15m"],
                   target_mode=["poc", "opposite_va"], stop_mode=["attempt_extreme", "reward_risk"],
                   reward_risk=[1.5], recent_bars=[24,48], confirmation_hours=[1,2],
                   max_poc_distance=[0., .03], horizon_hours=[24,48])
    cases, blocked, _ = plan.rolling_profile_cases(choices)
    assert not blocked and len(cases) == 8
    assert {(c["lookback_bars"], c["calculation_timeframe"]) for c in cases} == {(24, "1h"), (64, "15m")}
    assert all("rolling_window" not in c for c in cases)
    assert {c["recent_bars"] for c in cases} == {1}
    assert {c["max_poc_distance"] for c in cases} == {0.}
    info = run.dataset_info(environment[1].name)
    window = run.pilot_window(settings(environment[1]), cases, info)
    start = int(pd.Timestamp("2025-01-20", tz="UTC").timestamp()*1000)
    assert window[0] == start-24*3600000
    shorter = [case for case in cases if case["calculation_timeframe"] == "15m"]
    assert run.pilot_window(settings(environment[1]), shorter, info)[0] == start-16*3600000
    choices["max_fee_r"] = [None, .05, .10, .20]
    cases, blocked, _ = plan.rolling_profile_cases(choices)
    assert not blocked and len(cases) == 32
    input_by_label(app.button_group,"Maksimum fee/R").set_value([.05,.10,.20]).run()
    assert not app.exception
    assert input_by_label(app.button_group,"Maksimum fee/R").value == [.05,.10,.20]
    from model_development.research_gui import variation_value, variation_groups
    assert variation_value("min_reward_risk", 1/1.2) == "Maks Risk:Reward 1.2:1"
    assert variation_value("min_reward_risk", 1/1.5) == "1,5× TP"
    assert variation_value("min_reward_risk", .5) == "2× TP"
    assert variation_value("min_reward_risk", .4) == "2,5× TP"
    assert variation_value("min_reward_risk", 1.5) == "Min Reward:Risk 1.5:1"
    assert variation_value("min_reward_risk", None) == "Off"
    assert variation_groups(["config:min_reward_risk"], plan.ROLLING_PROFILE) == {
        "Filter entry": ["config:min_reward_risk"]}
    fee_tp = input_by_label(app.button_group, "Maksimum fee/TP")
    assert fee_tp.value == [None]
    choices["max_fee_tp"] = [None, .05, .10, .15, .20, .25]
    fee_tp.set_value(choices["max_fee_tp"]).run()
    assert not app.exception
    assert input_by_label(app.button_group, "Maksimum fee/TP").value == choices["max_fee_tp"]
    cases, blocked, _ = plan.rolling_profile_cases(choices)
    assert not blocked and len(cases) == 192
    assert variation_value("max_fee_tp", .10) == "10%"


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
def test_extreme_gui_reward_risk_and_wide_tp_atr(environment, mode):
    _, dataset, _ = environment
    app = open_app(environment)
    app.radio[0].set_value(mode).run()
    input_by_label(app.selectbox, "Sumber data").select("Arsip Parquet").run()
    input_by_label(app.button_group, "Mekanisme Harga").set_value(["extreme"]).run()
    input_by_label(app.button_group, "Jendela rolling").set_value(["24x1h"])
    input_by_label(app.button_group, "Take Profit").set_value(["poc"])
    input_by_label(app.button_group, "Stop Loss").set_value(["reward_risk"]).run()
    reward = input_by_label(app.button_group, "Reward:Risk")
    band = input_by_label(app.button_group, "Jarak TP / ATR 1H")
    assert "1,2:1 · SL ⅚× TP" in reward.options
    assert "0,5–<3 ATR" in band.options
    reward.set_value([1.2])
    band.set_value(["0.5-3"])
    if mode == "Observe":
        input_by_label(app.number_input, "Risiko tetap per trade (quote)").set_value(1.)
    input_by_label(app.selectbox, "Dataset dari storage").select(dataset.name).run()
    for widget in app.date_input:
        widget.set_value(date(2025, 1, 20))
    input_by_label(app.toggle, "Pratinjau kombinasi").set_value(True).run()
    assert not app.exception and any("1 siap" in e.value for e in app.subheader)
    input_by_label(app.button, "Run").click().run()
    request, = (run.ROLLING_MODEL.parent / "runs" / ".jobs").glob("*/job.json")
    grid = run.read_json(request.with_name("grid.json"))
    case, = grid if mode == "Observe" else grid["model_cases"]
    assert case["reward_risk"] == 1.2 and case["tp_atr_band"] == "0.5-3"
    assert case["stop_mode"] == "reward_risk" and case["target_mode"] == "poc"
    run.worker(request.parent.name)
    saved = run.read_json(request)
    assert saved["status"] == "complete", saved.get("error")
    receipt = read_batch(run.job_output(saved) / "run.json", verify=True)
    job, = receipt["jobs"]
    config = job["configuration"] if mode == "Observe" else job["model_config"]
    assert config["reward_risk"] == 1.2 and config["tp_atr_band"] == "0.5-3"


def test_extreme_gui_dispatches_new_conditions_and_old_ratio_comparison(environment):
    _, dataset, _ = environment
    app = open_app(environment)
    input_by_label(app.button_group, "Mekanisme Harga").set_value(["extreme"]).run()
    input_by_label(app.button_group, "Jendela rolling").set_value(["24x1h", "64x15m"])
    input_by_label(app.button_group, "Batas trade harian").set_value(["4x"])
    input_by_label(app.button_group, "Take Profit").set_value(["poc"])
    input_by_label(app.button_group, "Stop Loss").set_value([
        "attempt_extreme", "attempt_extreme_minimum", "reward_risk"]).run()
    selection = {"Jarak TP / ATR 1H": ["off", "0.5-1", "1-2"], "Jarak SL / ATR 1H": ["off", "1-2"],
                 "Jarak minimum SL terhadap TP": [1., 1.2], "Syarat jarak SL ekstrem terhadap TP": [None, 1.2, 1.5],
                 "Reward:Risk": [2/3], "Max Holding Period": [None, 24, 48], "Maksimum fee/R": [None, .05],
                 "Maksimum fee/TP": [None, .15, .25]}
    for label, values in selection.items():
        input_by_label(app.button_group, label).set_value(values)
    input_by_label(app.selectbox, "Dataset dari storage").select(dataset.name).run()
    for widget in app.date_input:
        widget.set_value(date(2025, 1, 20))
    input_by_label(app.number_input, "Risiko tetap per trade (quote)").set_value(1.)
    input_by_label(app.toggle, "Pratinjau kombinasi").set_value(True).run()
    assert not app.exception
    # First confirm the planner can express each prior candidate with the GUI options.
    choices = defaults()
    choices.update({f["id"]: input_by_label(app.button_group, f["gui_title"]).value
                    for f in plan.ROLLING_CATALOGUE["fields"]
                    if any(w.label == f["gui_title"] for w in app.button_group)})
    cases, blocked, _ = plan.rolling_profile_cases(choices)
    assert not blocked and len(cases) == 1296
    def has(**overrides):
        expected = dict(lookback_bars=24, entry_mode="extreme", target_mode="poc", daily_entry_profile="4x",
                        stop_mode="attempt_extreme", max_fee_r=None, max_fee_tp=None,
                        tp_atr_band="off", sl_atr_band="off", max_holding_hours=None)
        expected.update(overrides)
        return any(all(case.get(k) == v for k, v in expected.items()) for case in cases)
    assert has(tp_atr_band="0.5-1") and has(tp_atr_band="0.5-1", sl_atr_band="1-2")
    assert has(stop_mode="reward_risk", reward_risk=2/3, max_fee_r=.05)
    assert has(lookback_bars=64, stop_mode="attempt_extreme_minimum", minimum_stop_to_target=1.2,
               tp_atr_band="1-2", max_fee_tp=.25)
    assert has(lookback_bars=64, min_extreme_stop_to_target=1.2, max_fee_tp=.15)
    # Dispatch a small real sweep on the synthetic data.
    bands = ["0.5-1.5", "0.5-2"]
    minimum_rewards = [None, 1/1.5, .5, .4]
    for label, value in {"Jendela rolling": ["64x15m"], "Stop Loss": ["attempt_extreme_minimum"],
                         "Jarak TP / ATR 1H": bands, "Jarak SL / ATR 1H": ["1+"],
                         "Maksimum jarak SL terhadap TP": minimum_rewards,
                         "Jarak minimum SL terhadap TP": [.8], "Max Holding Period": [24, 48],
                         "Maksimum fee/R": [None], "Maksimum fee/TP": [.25]}.items():
        input_by_label(app.button_group, label).set_value(value)
    app.run()
    assert any("16 siap" in e.value for e in app.subheader)
    button = input_by_label(app.button, "Run")
    assert not button.proto.disabled, [e.value for e in app.info]
    button.click().run()
    request = next(((run.ROLLING_MODEL.parent / "runs" / ".jobs")
                    if hasattr(run, "job_directory") else run.JOBS).glob("*/job.json"))
    grid = json.loads(request.with_name("grid.json").read_text())
    axes = {(h, band, ratio) for h in (24, 48) for band in bands for ratio in minimum_rewards}
    assert {(c["max_holding_hours"], c["tp_atr_band"], c["min_reward_risk"]) for c in grid} == axes
    assert all(c["sl_atr_band"] == "1+" and c["minimum_stop_to_target"] == .8
               and c["min_extreme_stop_to_target"] is None and c["max_fee_tp"] == .25 for c in grid)
    run.worker(request.parent.name)
    saved = run.read_json(request)
    receipt = read_batch(run.job_output(saved)/"run.json", verify=True)
    assert receipt["status"] == "complete"
    assert receipt["iteration_id"] == plan.ROLLING_CATALOGUE["iteration"]
    assert len(receipt["jobs"]) == len(axes)
    assert {(c["max_holding_hours"], c["tp_atr_band"], c["min_reward_risk"])
            for c in (j["configuration"] for j in receipt["jobs"])} == axes
    assert receipt["jobs"][1]["diagnostics"]["prepared_setup_cache"]["reused"]


def test_gui_ema_slope_sweep_reaches_observe_and_requires_warmup(environment):
    _, dataset, _ = environment
    app = open_app(environment)
    ema = input_by_label(app.button_group, "EMA 200 slope")
    assert ema.options == ["Off", "On"] and ema.value == [False]
    ema.set_value([False, True])
    input_by_label(app.button_group, "Maksimum fee/R").set_value([None, .20])
    input_by_label(app.selectbox, "Dataset dari storage").select(dataset.name).run()
    for widget in app.date_input:
        widget.set_value(date(2025, 1, 20))
    input_by_label(app.number_input, "Risiko tetap per trade (quote)").set_value(1.)
    input_by_label(app.toggle, "Pratinjau kombinasi").set_value(True).run()
    assert not app.exception and any("4 siap" in e.value for e in app.subheader)
    button = input_by_label(app.button, "Run")
    assert not button.proto.disabled, [e.value for e in app.info]
    button.click().run()
    request = next(((run.ROLLING_MODEL.parent / "runs" / ".jobs")
                    if hasattr(run, "job_directory") else run.JOBS).glob("*/job.json"))
    grid = json.loads(request.with_name("grid.json").read_text())
    assert {(c["ema_slope_filter"], c["max_fee_r"]) for c in grid} == {
        (False, None), (False, .20), (True, None), (True, .20)}
    info = run.dataset_info(dataset.name)
    boundary = int(pd.Timestamp("2025-01-20", tz="UTC").timestamp() * 1000)
    short_info = dict(info, first=boundary-200*3600000)
    run.validate_launch(settings(dataset), grid, short_info)
    assert run.burst_warmup_notice(settings(dataset), grid, short_info)
    run.worker(request.parent.name)
    receipt = read_batch(run.job_output(run.read_json(request)) / "run.json", verify=True)
    assert receipt["status"] == "complete"
    jobs = receipt["jobs"]
    for job in jobs:
        enabled = job["configuration"]["ema_slope_filter"]
        assert (job["window"]["start_ms"] - job["window"]["warmup_start_ms"]) / 3600000 == (201 if enabled else 200)
        assert ("ema_slope_filter" in job["diagnostics"]) == enabled
    on = [job for job in jobs if job["configuration"]["ema_slope_filter"]]
    assert on[0]["diagnostics"]["ema_slope_filter"]["timeframe"] == "1h"
    assert on[0]["diagnostics"]["ema_slope_filter"]["evaluated"] > 0
    assert on[1]["diagnostics"]["prepared_setup_cache"]["reused"]


def test_catalogue_alternatives_and_longest_warmup(environment):
    _, dataset, _ = environment
    choices={f["id"]:[a["value"] for a in f["alternatives"]] for f in plan.ROLLING_CATALOGUE["fields"]}
    # Fill-only filters are covered by the independent sweep above.
    choices.update(tp_atr_band=["off"], sl_atr_band=["off"], max_holding_hours=[None], max_fee_tp=[None],
                   min_reward_risk=[None], ema_slope_filter=[False])
    cases, blocked, _ = plan.rolling_profile_cases(choices)
    assert cases and blocked > 0
    assert all(c["entry_mode"] != "extreme" or c["stop_mode"] != "profile" for c in cases)
    info=run.dataset_info(dataset.name)
    run.validate_launch(settings(dataset),cases,info)
    run.validate_launch(settings(dataset), cases,
                        dict(info, first=int(pd.Timestamp("2025-01-20", tz="UTC").timestamp()*1000)-200*3600000+1))
    run.validate_launch(dict(settings(dataset),mode="Backtest",initial_equity=1000.,
                             risk_pct=1.,leverage=5.),cases,info)
    geometric, geometric_blocked, _ = plan.rolling_profile_cases(choices, observe=False)
    assert geometric == cases and geometric_blocked == blocked
    with pytest.raises(ValueError, match="kontinu"):
        run.validate_launch(dict(settings(dataset),id_policy="record"),cases,info)


def open_app(environment, source="Arsip Parquet"):
    app=AppTest.from_file(str(ROOT/"model_development/research_gui.py"), default_timeout=30).run()
    app.selectbox[0].select(plan.ROLLING_PROFILE).run()
    input_by_label(app.selectbox,"Sumber data").select(source).run()
    assert not app.exception
    return app


def input_by_label(elements,label):
    return next(e for e in elements if e.label==label)


def test_apptest_run_baseline_matches_cli_and_preserves_receipt(environment):
    tmp, dataset, calls = environment
    app=open_app(environment)
    assert not app.text_input  # Research metadata is resolved behind the scenes.
    for field in plan.ROLLING_CATALOGUE["fields"]:
        if field["id"] in {"reward_risk", "minimum_stop_to_target", "min_extreme_stop_to_target"}:
            continue
        assert input_by_label(app.button_group,field["gui_title"]).value == [field["default"]]
    assert [tab.label for tab in app.tabs[:6]] == ["Setup", "Order Flow", "Filter entry", "Risk management", "Position sizing", "Dataset dan periode"]
    assert input_by_label(app.button_group,"Take Profit").value == ["poc"]
    input_by_label(app.selectbox,"Dataset dari storage").select(dataset.name).run()
    for label in ["Tanggal mulai", "Tanggal terakhir (inklusif)"]:
        input_by_label(app.date_input,label).set_value(date(2025,1,20))
    input_by_label(app.number_input,"Risiko tetap per trade (quote)").set_value(10.)
    input_by_label(app.toggle,"Pratinjau kombinasi").set_value(True).run()
    assert any("1 siap" in e.value for e in app.subheader)
    input_by_label(app.button,"Run").click().run()
    assert not app.exception and len(calls)==1
    request=next((run.ROLLING_MODEL.parent / "runs" / ".jobs").glob("*/job.json"))
    run_id=request.parent.name
    saved=run.read_json(request)
    assert saved["settings"]==settings(dataset)
    grid=request.with_name("grid.json")
    module,args=run.runner_args(saved["settings"],run.dataset_info(dataset.name),grid,tmp/"cli")
    assert "--prepared" not in args and "--segment-source" not in args
    run.worker(run_id)
    assert run.read_json(request)["status"]=="complete"
    output=run.job_output(saved)
    original=(output/"run.json").read_bytes()
    observe(args)
    pd.testing.assert_frame_equal(pd.read_parquet(output/"trades.parquet").drop(columns="run_id"),pd.read_parquet(tmp/"cli/trades.parquet").drop(columns="run_id"))
    ledger=pd.read_parquet(output/"trades.parquet")
    assert (ledger.record_type=="closed_trade").any()
    rows,skipped=results.catalog([output/"run.json"])
    assert not skipped and len(rows)==1 and rows[0]["trade_count"]>0
    assert rows[0]["config:lookback_bars"]==200
    job = results.read_receipt(output/"run.json")["jobs"][0]
    episodes = job["diagnostics"]["episodes"]
    assert episodes and episodes[0]["entry_status"] == "filled"
    assert "recent_volume_outside_fraction" in episodes[0]
    assert len(results.read_ledger(rows[0]))==len(ledger)
    assert (output/"run.json").read_bytes()==original
    detail_app=AppTest.from_string(
        "from pathlib import Path\n"
        "from model_development.research_results import catalog\n"
        "from model_development.research_gui import show_detail\n"
        f"rows, _ = catalog([Path({str(output / 'run.json')!r})])\n"
        "show_detail(rows[0], 'Observe')\n", default_timeout=30).run()
    assert not detail_app.exception
    assert any("target" in list(frame.value.columns) for frame in detail_app.dataframe)
    assert any("first_outcome" in list(frame.value.columns) for frame in detail_app.dataframe)
    assert any("Entry terisi" in list(frame.value.columns) for frame in detail_app.dataframe)

    # History and detail render the runner ledger on the same page.
    app.run()
    assert not app.exception
    app.radio[0].set_value("Backtest").run()
    assert not app.exception
    assert input_by_label(app.tabs[4].number_input, "Risiko per trade (%)").value == 1.
    assert any(b.label=="Run" for b in app.button)


@pytest.mark.parametrize("source", ["Arsip Parquet", "Katalog bulanan"])
def test_backtest_gui_sweep_dispatches_geometric_runner(environment, monkeypatch, source):
    tmp, dataset, _ = environment
    if source == "Katalog bulanan":
        import pyarrow as pa
        from utils.dataset_store import Selection, local_import
        root = tmp/"datasets"
        monkeypatch.setenv("GG_DATASET_ROOT", str(root))
        table = pq.read_table(dataset)
        ids = table["agg_trade_id"]
        native = tmp/"monthly-input.parquet"
        pq.write_table(table.append_column("first_trade_id", ids)
            .append_column("last_trade_id", ids)
            .append_column("is_buyer_maker", pa.array([False]*len(ids))), native)
        local_import(root, native, ("binance","usd-m","TESTUSDT"), "main", Selection("ms"))
    app = open_app(environment)
    app.radio[0].set_value("Backtest").run()
    assert [tab.label for tab in app.tabs[:6]] == [
        "Setup", "Order Flow", "Filter entry", "Risk management", "Position sizing", "Dataset dan periode"]
    input_by_label(app.selectbox, "Sumber data").select(source).run()
    input_by_label(app.button_group, "Maksimum fee/R").set_value([None, .20])
    if source == "Katalog bulanan":
        assets = input_by_label(app.selectbox, "Aset")
        assets.select(assets.options[0]).run()
    else:
        input_by_label(app.selectbox, "Dataset dari storage").select(dataset.name).run()
    for widget in app.date_input:
        widget.set_value(date(2025, 1, 20))
    input_by_label(app.toggle, "Pratinjau kombinasi").set_value(True).run()
    assert not app.exception and any("2 siap" in e.value for e in app.subheader)
    button = input_by_label(app.button, "Run")
    assert not button.proto.disabled, [e.value for e in app.info]
    button.click().run()
    request = next(((run.ROLLING_MODEL.parent / "runs" / ".jobs")
                    if hasattr(run, "job_directory") else run.JOBS).glob("*/job.json"))
    saved = run.read_json(request)
    grid = run.read_json(request.with_name("grid.json"))
    assert grid["execution"] == {"risk_fraction": [.01]}
    assert len(grid["model_cases"]) == 2
    run.worker(request.parent.name)
    result = run.read_json(request)
    assert result["status"] == "complete", result.get("error")
    output = run.job_output(result)
    receipt = read_batch(output/"run.json", verify=True)
    assert receipt["status"] == "complete" and len(receipt["jobs"]) == 2
    if source == "Katalog bulanan":
        assert receipt["research_data"]["symbol"] == "TESTUSDT"
        assert receipt["research_data"]["parts"]
    assert (output/"equity_curve.png").is_file()
    jobs = receipt["jobs"]
    assert all(j["metadata"]["adapter"] == "prepared_raw_lifecycle_v1" for j in jobs)
    assert jobs[1]["metadata"]["diagnostics"]["prepared_setup_cache"]["reused"]
    ledger = pd.read_parquet(output/"trades.parquet")
    closed = ledger[ledger.record_type.eq("closed_trade")]
    assert not closed.empty
    assert closed.target.notna().all()
    for row in closed.itertuples():
        distance = abs(row.entry_price - row.stop)
        expected = min(row.equity_before_entry*.01/distance,
                       row.equity_before_entry*5/row.entry_price)
        assert row.quantity == pytest.approx(expected)
        assert row.equity_after_exit == pytest.approx(row.equity_before_entry + row.net_pnl)
    rows, skipped = results.catalog([output/"run.json"])
    assert not skipped and len(rows) == 2 and all(r["phase"] == "backtest" for r in rows)


@pytest.mark.parametrize("entry_mode", ["touch", "reentry"])
@pytest.mark.parametrize("leverage", [.1, 1000.])
def test_backtest_matches_observe_fills_and_compounds(environment, entry_mode, leverage):
    from model_development.phase_2.backtest import main as backtest
    tmp, dataset, _ = environment
    choices = defaults()
    choices.update(entry_mode=[entry_mode], daily_entry_profile=["unlimited"])
    cases, _, _ = plan.rolling_profile_cases(choices)
    backtest_cases, blocked, _ = plan.rolling_profile_cases(choices, observe=False)
    assert cases == backtest_cases and not blocked
    fixed_grid = tmp/"observe-grid.json"
    fixed_grid.write_text(json.dumps(cases))
    output = tmp/"fixed"
    _, args = run.runner_args(settings(dataset), run.dataset_info(dataset.name), fixed_grid, output)
    observe(args)
    cfg = dict(settings(dataset), mode="Backtest", initial_equity=1000., risk_pct=1., leverage=leverage)
    grid = tmp/"backtest-grid.json"
    grid.write_text(json.dumps(run.make_grid(cfg, cases)))
    geometric = tmp/"geometric"
    _, argv = run.runner_args(cfg, run.dataset_info(dataset.name), grid, geometric)
    backtest(argv)
    def closed(path):
        g = pd.read_parquet(path/"trades.parquet")
        return g[g.record_type.eq("closed_trade")].sort_values("entry_agg_trade_id").reset_index(drop=True)
    fixed, dynamic = closed(output), closed(geometric)
    assert len(fixed) == len(dynamic) > 1
    for field in ("entry_agg_trade_id", "exit_agg_trade_id", "entry_price", "exit_price", "stop", "target", "exit_reason"):
        assert fixed[field].tolist() == dynamic[field].tolist(), field
    assert dynamic.net_R.tolist() == pytest.approx(fixed.net_R.tolist())
    equity = 1000.
    for trade in dynamic.itertuples():
        assert trade.equity_before_entry == pytest.approx(equity)
        quantity = min(equity*.01/abs(trade.entry_price-trade.stop), equity*leverage/trade.entry_price)
        assert trade.quantity == pytest.approx(quantity)
        equity += trade.net_pnl
    assert dynamic.quantity.nunique() > 1


def test_monthly_asset_runs_same_rolling_observe_as_archive(environment, monkeypatch):
    import pyarrow as pa
    from utils.dataset_store import Selection, local_import

    tmp, dataset, calls=environment
    root=tmp/"datasets"
    monkeypatch.setenv("GG_DATASET_ROOT",str(root))
    table=pq.read_table(dataset)
    shift=int((pd.Timestamp("2025-02-01",tz="UTC")-pd.Timestamp("2025-01-20",tz="UTC")).total_seconds()*1000)
    table=table.set_column(table.schema.get_field_index("timestamp"),"timestamp",
                           pa.array([stamp.as_py()+shift for stamp in table["timestamp"]]))
    pq.write_table(table,dataset)
    ids=table["agg_trade_id"]
    source=tmp/"TESTUSDT-source.parquet"
    pq.write_table(table.append_column("first_trade_id",ids)
                        .append_column("last_trade_id",ids)
                        .append_column("is_buyer_maker",pa.array([False]*len(ids))),source)
    identity=("binance","usd-m","TESTUSDT")
    local_import(root,source,identity,"main",Selection("ms"))

    app=open_app(environment,"Katalog bulanan")
    assets=input_by_label(app.selectbox,"Aset")
    assert assets.options==["TESTUSDT · terakhir 2025-02"]
    assets.select(assets.options[0]).run()
    assert any("Data tersedia" in caption.value for caption in app.caption)
    for label in ["Tanggal mulai","Tanggal terakhir (inklusif)"]:
        input_by_label(app.date_input,label).set_value(date(2025,2,1))
    input_by_label(app.number_input,"Risiko tetap per trade (quote)").set_value(10.)
    input_by_label(app.toggle,"Pratinjau kombinasi").set_value(True)
    app.run()
    assert not app.exception
    assert not input_by_label(app.button,"Run").disabled, ([message.value for message in app.info], [(item.label, item.value) for item in app.date_input])
    input_by_label(app.button,"Run").click().run()
    assert not app.exception and len(calls)==1
    request=next((run.ROLLING_MODEL.parent / "runs" / ".jobs").glob("*/job.json"))
    monthly=run.read_json(request)
    assert monthly["settings"]["pilot"]["segment"]=="main"
    assert {part["month"] for part in monthly["monthly_parts"]}=={"2025-01","2025-02"}
    assert monthly["snapshot_window_ms"][0]==int(pd.Timestamp("2025-02-01",tz="UTC").timestamp()*1000)-200*3600000
    run.worker(request.parent.name)
    assert run.read_json(request)["status"]=="complete"
    monthly_ledger=pd.read_parquet(run.job_output(monthly)/"trades.parquet").drop(columns="run_id")

    cases,_,_=plan.rolling_profile_cases(defaults())
    monthly_id = run.launch_run(monthly["settings"], cases)
    run.worker(monthly_id)
    warm_job = run.read_json((run.ROLLING_MODEL.parent / "runs" / ".jobs")/monthly_id/"job.json")
    assert warm_job["status"] == "complete"
    first_job = run.read_json(request)
    assert first_job["source"] == warm_job["source"]
    assert Path(first_job["source"][0]["path"]).is_relative_to(run.ROLLING_MODEL.parent / "runs" / "cache")
    assert not first_job["research_data"]["snapshot_cache"]["reused"]
    assert warm_job["research_data"]["snapshot_cache"]["reused"]
    warm = read_batch(run.job_output(warm_job)/"run.json", verify=True)
    assert warm["sources"]["TESTUSDT"]["reused"]
    assert warm["jobs"][0]["diagnostics"]["prepared_setup_cache"]["reused"]
    pd.testing.assert_frame_equal(monthly_ledger,
        pd.read_parquet(run.job_output(warm_job)/"trades.parquet").drop(columns="run_id"))

    archive_id=run.launch_run({**settings(dataset),"first":"2025-02-01","last":"2025-02-01"},cases)
    run.worker(archive_id)
    archive=run.read_json((run.ROLLING_MODEL.parent / "runs" / ".jobs")/archive_id/"job.json")
    assert archive["status"]=="complete"
    archive_ledger=pd.read_parquet(run.job_output(archive)/"trades.parquet").drop(columns="run_id")
    fields=["entry_timestamp_ms","exit_timestamp_ms","entry_price","exit_price",
            "quantity","fees","net_pnl","record_type"]
    pd.testing.assert_frame_equal(monthly_ledger[fields],archive_ledger[fields])
    original_snapshot = Path(first_job["source"][0]["path"])
    window_start, window_end = monthly["snapshot_window_ms"]
    shifted, snapshot = run.rolling_monthly_snapshot(
        dict(monthly, snapshot_window_ms=[window_start+3600000, window_end]),
        original_snapshot.name, backend=monthly["settings"]["pilot"])
    assert shifted != original_snapshot and not snapshot["reused"]
    receipt = original_snapshot.with_name("snapshot.json")
    saved = run.read_json(receipt)
    run.write_json_atomic(receipt, dict(saved, sha256="damaged checksum"))
    with pytest.raises(ValueError, match="Verified monthly snapshot changed"):
        run.rolling_monthly_snapshot(monthly, original_snapshot.name, backend=monthly["settings"]["pilot"])
    assert run.source_identity([original_snapshot]) == first_job["source"]


def test_apptest_multiple_values_preview_and_worker_jobs(environment):
    _, dataset, _=environment
    app=open_app(environment)
    input_by_label(app.button_group,"Jendela rolling").set_value(["200x1h"])
    input_by_label(app.button_group,"Profil volume terbaru (bar)").set_value([24,48])
    input_by_label(app.button_group,"Batas trade harian").set_value(["1x", "2x"])
    input_by_label(app.button_group,"Stop Loss").set_value(["profile", "reward_risk"]).run()
    input_by_label(app.button_group,"Buffer stop").set_value([0., .001])
    input_by_label(app.button_group,"Reward:Risk").set_value([1., 1.5, 2/3])
    input_by_label(app.button_group,"Maksimum jarak POC ke entry").set_value([0., .03])
    input_by_label(app.button_group,"Mekanisme Harga").set_value(["touch", "reentry"])
    input_by_label(app.selectbox,"Dataset dari storage").select(dataset.name)
    for e in app.date_input:
        e.set_value(date(2025,1,20))
    input_by_label(app.number_input,"Risiko tetap per trade (quote)").set_value(10.)
    input_by_label(app.toggle,"Pratinjau kombinasi").set_value(True).run()
    assert not app.exception
    assert any("80 siap" in e.value for e in app.subheader)
    input_by_label(app.button,"Run").click().run()
    request=next((run.ROLLING_MODEL.parent / "runs" / ".jobs").glob("*/job.json"))
    grid = json.loads(request.with_name("grid.json").read_text())
    assert len(grid)==80
    assert all(case["target_mode"] == "poc" for case in grid)
    assert {case["stop_mode"] for case in grid} == {"profile", "reward_risk"}
    assert {case["daily_entry_profile"] for case in grid} == {"1x", "2x"}
    assert {case["max_poc_distance"] for case in grid} == {0., .03}
    run.worker(request.parent.name)
    saved=run.read_json(request)
    assert saved["status"]=="complete"
    receipt=read_batch(run.job_output(saved)/"run.json",include_plan=True,verify=True)
    assert len(receipt["jobs"])==80
    assert all(job["status"]=="complete" for job in receipt["jobs"])


def test_worker_requires_final_ledger(environment, monkeypatch):
    _, dataset, _ = environment
    cases, _, _ = plan.rolling_profile_cases(defaults())
    run_id = run.launch_run(settings(dataset), cases)
    output = run.job_output(run.read_json((run.ROLLING_MODEL.parent / "runs" / ".jobs") / run_id / "job.json"))
    def incomplete_runner(args):
        output.mkdir(parents=True)
        run.write_json_atomic(output / "run.json", {"status": "complete"})
    monkeypatch.setattr("model_development.phase_1.observe.main", incomplete_runner)
    run.worker(run_id)
    saved = run.read_json((run.ROLLING_MODEL.parent / "runs" / ".jobs") / run_id / "job.json")
    assert saved["status"] == "failed"
    assert not (output / "trades.parquet").exists()


def test_native_repair_reads_through_existing_observe_entry(environment,monkeypatch):
    import csv
    from decimal import Decimal
    import pyarrow as pa
    from utils.dataset_store import Selection,local_import,native_repair

    tmp,dataset,_=environment
    root=tmp/'datasets';monkeypatch.setenv('GG_DATASET_ROOT',str(root))
    original=pq.read_table(dataset);ids=original['agg_trade_id'].to_pylist()
    complete=original.append_column('first_trade_id',pa.array([2*i for i in ids]))
    complete=complete.append_column('last_trade_id',pa.array([2*i+1 for i in ids]))
    complete=complete.append_column('is_buyer_maker',pa.array([False]*len(ids)))
    source=tmp/'source.parquet';pq.write_table(complete,source)
    local_import(root,source,('binance','usd-m','TESTUSDT'),'main',Selection('ms'))
    day=int(pd.Timestamp('2025-01-20',tz='UTC').timestamp()*1000)
    start,end=day+3600000,day+7200000
    csv_path=tmp/'native.csv'
    with csv_path.open('w',newline='') as handle:
        w=csv.writer(handle);w.writerow(['id','price','qty','quote_qty','time','is_buyer_maker'])
        for row in original.to_pylist():
            for offset in (0,1):
                qty=Decimal.from_float(row['qty'])/2
                w.writerow([row['agg_trade_id']*2+offset,format(Decimal.from_float(row['price']),'f'),str(qty),
                            str(Decimal.from_float(row['price'])*qty),row['timestamp'],'false'])
    preview=native_repair(root,[csv_path],('binance','usd-m','TESTUSDT'),'main',start,end,'ms')
    assert preview['publishable'],preview['issues']
    native_repair(root,[csv_path],('binance','usd-m','TESTUSDT'),'main',start,end,'ms',preview['preview_sha256'])
    cases,_,_=plan.rolling_profile_cases(defaults())
    selected={**settings(dataset),'dataset':None,'pilot':dict(backend='monthly',venue='binance',product='usd-m',symbol='TESTUSDT',segment='main')}
    run_id=run.launch_run(selected,cases);run.worker(run_id)
    job=run.read_json((run.ROLLING_MODEL.parent / "runs" / ".jobs")/run_id/'job.json')
    assert job['status']=='complete',job.get('error')
    result=read_batch(run.job_output(job)/'run.json',verify=True)
    contract=result['research_data']['event_contract']
    assert contract['contract']=='research_events_v1'
    assert contract['repairs'][0]['repair_id']==preview['repair_id']
    assert 'Outside explicit' in contract['unverified_coverage']
    assert result['sources']['TESTUSDT']['event_contracts']
    raw=pq.read_table(Path(job['research_data']['snapshot']['path']))
    assert sum(v is not None for v in raw['native_trade_id'].to_pylist())==18
    # A compatible repeat pins/reuses the same repaired snapshot, not the old source.
    repeat=run.launch_run(selected,cases)
    run.worker(repeat)
    second=run.read_json((run.ROLLING_MODEL.parent / "runs" / ".jobs")/repeat/'job.json')
    assert second['status']=='complete',second.get('error')
    assert second['research_data']['snapshot_cache']['reused']
    assert second['research_data']['event_contract']==contract


def test_18_raw_observe_jobs_survive_locked_staging(environment,monkeypatch):
    from model_development import research_storage as storage
    _,dataset,_=environment
    choices=defaults()
    choices.update(stop_buffer_fraction=[0.,.001],profile_bins=[30,50,70],value_area_fraction=[.65,.7,.75])
    cases,_,_=plan.rolling_profile_cases(choices)
    assert len(cases)==18
    monkeypatch.setattr(storage.BatchStore,'chunk_jobs',1)
    stages=[]
    progress=storage.BatchStore.progress
    def record_stage(self,*args,**kwargs):
        progress(self,*args,**kwargs)
        snapshot=storage.read_progress(self.output)
        if kwargs.get('stage'):stages.append(snapshot)
    monkeypatch.setattr(storage.BatchStore,'progress',record_stage)
    unlink=Path.unlink
    def denied(path,*args,**kwargs):
        if path.name.startswith('.pending-'):
            error=PermissionError(13,'synthetic locked staging');error.winerror=32;raise error
        return unlink(path,*args,**kwargs)
    with monkeypatch.context() as held:
        held.setattr(Path,'unlink',denied)
        run_id=run.launch_run(settings(dataset),cases)
        run.worker(run_id)
        request=run.read_json((run.ROLLING_MODEL.parent / "runs" / ".jobs")/run_id/'job.json')
        assert request['status']=='complete',request.get('error')
        output=run.job_output(request)
        records=list(storage.checkpoint_records(output))
        assert len(records)==18
        assert len({j['configuration_id'] for r,_ in records for j in r['jobs']})==18
        assert pq.read_metadata(output/'trades.parquet').num_rows==sum(r['rows'] for r,_ in records)
        assert read_batch(output/'run.json',verify=True)['status']=='complete'
        names=[item['stage']['name'] for item in stages]
        assert names[0]=='candles' and names[-1]=='finalizing'
        assert names.index('setups')<names.index('replay')
        first_setup=next(item for item in stages if item['stage']['name']=='setups')
        assert first_setup['completed']==0 and first_setup['active'] is None
        first_replay=next(item for item in stages if item['stage']['name']=='replay')
        assert first_replay['completed']==0 and first_replay['active']['number']==1



def test_observe_keeps_primary_error_when_failure_recording_fails(environment,monkeypatch,capsys,caplog):
    from model_development import research_storage as storage
    _,dataset,_=environment
    cases,_,_=plan.rolling_profile_cases(defaults())
    def primary(*args,**kwargs):raise ValueError('primary Observe checkpoint failure')
    def secondary(*args,**kwargs):raise OSError('secondary failure recording')
    monkeypatch.setattr(storage.BatchStore,'add',primary)
    monkeypatch.setattr(storage.BatchStore,'fail',secondary)
    run_id=run.launch_run(settings(dataset),cases);run.worker(run_id)
    request=run.read_json((run.ROLLING_MODEL.parent / "runs" / ".jobs")/run_id/'job.json')
    assert request['status']=='failed' and 'primary Observe checkpoint failure' in request['error']
    assert 'primary Observe checkpoint failure' in capsys.readouterr().err
    assert 'secondary failure recording' in caplog.text


def test_gui_status_failure_keeps_primary_traceback(environment,monkeypatch,capsys,caplog):
    _,dataset,_=environment
    cases,_,_=plan.rolling_profile_cases(defaults())
    run_id=run.launch_run(settings(dataset),cases)
    def primary(*args,**kwargs):raise ValueError('primary runner failure')
    save=run.save_job
    def status(directory,job):
        if job['status']=='failed':raise OSError('secondary GUI status failure')
        save(directory,job)
    monkeypatch.setattr('model_development.phase_1.observe.main',primary)
    monkeypatch.setattr(run,'save_job',status)
    run.worker(run_id)
    assert 'primary runner failure' in capsys.readouterr().err
    assert 'secondary GUI status failure' in caplog.text
    assert run.read_json((run.ROLLING_MODEL.parent / "runs" / ".jobs")/run_id/'job.json')['status']!='complete'


@pytest.mark.parametrize("planner",["burst_plan","volume_profile_plan","rolling_profile_plan"])
@pytest.mark.parametrize("mode",["Observe","Backtest"])
def test_shared_gui_titles_locations_order_and_dispatch(environment,monkeypatch,planner,mode):
    from model_development import research_gui as gui
    captured=[]
    monkeypatch.setattr(gui,"finish_sweep",lambda settings,*a:captured.append(dict(settings)))
    app=AppTest.from_string(
        f"from model_development.research_gui import {planner}\n{planner}({mode!r})",
        default_timeout=30).run()
    assert not app.exception
    assert [tab.label for tab in app.tabs]==gui.SWEEP_TABS
    tabs={tab.label:tab for tab in app.tabs}
    size=tabs["Position sizing"]
    dataset=tabs["Dataset dan periode"]
    names=[n.label for n in size.number_input]
    if mode=="Observe":
        assert names[0]=="Risiko tetap per trade (quote)"
        assert "Risiko tetap per trade (quote)" not in [n.label for n in dataset.number_input]
        input_by_label(size.number_input,"Risiko tetap per trade (quote)").set_value(12.).run()
        assert captured[-1]["quote_risk"]==12.
    else:
        assert names[:3]==["Ekuitas awal","Risiko per trade (%)","Leverage maksimum"]
        input_by_label(size.number_input,"Risiko per trade (%)").set_value(1.25).run()
        assert captured[-1]["risk_pct"]==1.25
    assert "Fee per sisi (bps)" in [n.label for n in dataset.number_input]
    labels=[w.label for w in tabs["Filter entry"].button_group]
    assert labels[0]=="Maksimum fee/R"
    risklabels=[w.label for w in tabs["Risk management"].button_group]
    if planner!="volume_profile_plan":
        assert "Stop Loss" in risklabels and "Max Holding Period" in risklabels
        assert risklabels.index("Stop Loss")<risklabels.index("Max Holding Period")
        assert "Batas trade harian" in risklabels
        assert "Batas trade harian" not in [w.label for w in tabs["Setup"].button_group]
    assert not app.exception


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
@pytest.mark.parametrize("cold", [False, True, "short"])
def test_available_history_cli_gui_parity(environment, mode, cold):
    import importlib
    _, dataset, _ = environment
    start = int(pd.Timestamp("2025-01-20", tz="UTC").timestamp()*1000)
    if cold:
        raw = pq.read_table(dataset).to_pandas()
        raw = raw.loc[raw.timestamp >= start+2]
        if cold == "short":
            raw = raw.loc[raw.timestamp < start+3600000]
        raw.to_parquet(dataset, index=False, row_group_size=97)
    chosen = dict(settings(dataset), mode=mode, initial_equity=1000., risk_pct=1., leverage=5.)
    choices = defaults()
    choices.update(entry_mode=["extreme"], stop_mode=["reward_risk"],
                   tp_atr_band=["off"], max_fee_r=[None], max_fee_tp=[None])
    cases, _, _ = plan.rolling_profile_cases(choices, observe=mode=="Observe")
    base = dict(cases[0])
    cases = [dict(base, lookback_bars=n, recent_bars=2) for n in (4, 12)]
    cases += [dict(base, lookback_bars=12, recent_bars=2, ema_slope_filter=True)]
    info = run.dataset_info(dataset.name)
    run.validate_launch(chosen, cases, info)
    assert bool(run.burst_warmup_notice(chosen, cases, info)) == bool(cold)
    if cold:
        assert run.pilot_window(chosen, cases, info)[0] == info["first"]
    ident = run.launch_run(chosen, cases)
    run.worker(ident)
    request = run.read_json((run.job_directory(dict(settings=chosen,id=ident))
                             if hasattr(run, "job_directory") else run.RUNS/ident)/"job.json")
    assert request["status"] == "complete", request.get("error")
    gui = run.job_output(request)
    receipt = read_batch(gui/"run.json", verify=True)
    cli = dataset.parent.parent/"cli-output"
    grid = cli.parent/"cli-grid.json"
    grid.write_text(json.dumps(run.make_grid(chosen, cases)))
    module, arguments = run.runner_args(chosen, info, grid, cli)
    importlib.import_module(module).main(arguments)
    direct = read_batch(cli/"run.json", verify=True)
    assert direct["status"] == "complete"
    left = pq.read_table(gui/"trades.parquet").to_pandas()
    right = pq.read_table(cli/"trades.parquet").to_pandas()
    # Invocation identities differ; compare complete economic/timing rows.
    ignored = {"run_id", "portfolio_id", "job_id", "submodel_account"}
    columns = [c for c in left.columns if c not in ignored]
    pd.testing.assert_frame_equal(left[columns].reset_index(drop=True),
                                  right[columns].reset_index(drop=True))
    windows = [j["window"] if "window" in j else j["metadata"]["window"]
               for j in receipt["jobs"]]
    assert all(w["start_ms"] == start for w in windows)
    if cold:
        assert all(w["history_shortfall_ms"] > 0 for w in windows)
        assert all(w["first_complete_bar_open_ms"] == start+3600000 for w in windows)
        # EMA has no seed in this short source and remains an honest zero-trade case.
        assert receipt["jobs"][-1].get("counts", {}).get("closed_trades", 0) == 0


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
def test_cold_start_gui_shows_readiness_instead_of_blocking(environment, monkeypatch, mode):
    from model_development import research_gui
    _, dataset, _ = environment
    start = int(pd.Timestamp("2025-01-20", tz="UTC").timestamp()*1000)
    raw = pq.read_table(dataset).to_pandas()
    raw.loc[raw.timestamp >= start+2].to_parquet(dataset, index=False)
    monkeypatch.setattr(research_gui, "run_status", lambda: (None, False))
    info = run.dataset_info(dataset.name)
    chosen = dict(settings(dataset), mode=mode, initial_equity=1000., risk_pct=1., leverage=5.)
    cases, _, _ = plan.rolling_profile_cases(defaults(), observe=mode=="Observe")
    code = """
import streamlit as st
from model_development.research_gui import finish_sweep
finish_sweep(st.session_state['chosen'], st.session_state['info'], {}, {},
             lambda *a, **k: (st.session_state['cases'], 0, {}), 'cold-shared')
"""
    app = AppTest.from_string(code)
    for k,v in dict(chosen=chosen,info=info,cases=cases).items(): app.session_state[k]=v
    app.session_state['cold-shared-preview'] = True
    app.run()
    assert not app.exception
    assert not app.button(key='cold-shared-run').proto.disabled
    assert any('Warm-up otomatis' in x.value for x in app.info)
