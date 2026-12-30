"""Synthetic checks for dispatch and the maintained research runners."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from model_development import research_run


@pytest.mark.parametrize("mode", ["Backtest", "Observe"])
def test_gui_job_invokes_real_runner_and_reports_receipt(tmp_path, monkeypatch, mode):
    storage = tmp_path / "storage"
    runs = tmp_path / "results"
    for name, path in (("STORAGE", storage), ("RUNS", runs)):
        monkeypatch.setattr(research_run, name, path)
    asset = storage / "SYNTHUSDT"
    asset.mkdir(parents=True)
    dataset = asset / "SYNTHUSDT-aggTrades-synthetic.parquet"
    start = datetime(2026, 3, 31, tzinfo=timezone.utc)
    timestamps = [int((start + timedelta(minutes=i)).timestamp() * 1000) for i in range(4 * 1440)]
    rows = len(timestamps)
    pq.write_table(pa.table({
        "timestamp": timestamps, "agg_trade_id": list(range(rows)),
        "price": [100.0] * rows, "qty": [1.0] * rows, "is_buyer_maker": [False, True] * (rows // 2),
    }), dataset, row_group_size=800)

    relpath = dataset.relative_to(storage).as_posix()
    settings = dict(mode=mode, dataset=relpath, first="2026-04-02", last="2026-04-03",
                    inspection="development", iteration="synthetic-check", fee_bps=4.0, id_policy="error",
                    venue="binance", initial_equity=1000.0, risk_pct=1.0, leverage=5.0, quote_risk=10.0)
    cases = [{
        "mode": "profile_burst", "profile_timeframe": "1h", "long_only": False,
        "setup_variant": "b", "lookback_hours": 12, "flow_entry_confirmation": False, "entry_gate": False,
        "trailing": "none", "partial_exit": "none", "risk_exit_hours": 24, "position_sizing": None,
    }]
    cases = [{**cases[0], "daily_entry_profile": profile} for profile in ("1x", "2x", "4x", "unlimited")]
    cases[1].update(stop_anchor="opposite_va_boundary", max_risk_distance_percentile=85)
    cases[2].update(stop_anchor="breakout_side_va_boundary", max_risk_distance_percentile=90,
                    flow_entry_confirmation=True, flow_interpretation="static")
    cases.extend({**cases[2], "flow_interpretation": interpretation}
                 for interpretation in ("price_persistence", "static_or_persistence"))
    cases.extend(dict(case, max_risk_distance_percentile=p) for case in (cases[1], cases[2]) for p in (95, 99))
    cases.append(dict(cases[0], slope_filter="session_rolling_vwap", price_position_filter="session_vwap"))
    assert research_run.list_datasets() == [relpath]
    data = research_run.dataset_info(relpath)
    direct_dynamic = {**cases[0], "position_sizing": "initiative_1p5", "feature_window_minutes": 5}
    with pytest.raises(ValueError, match="is_buyer_maker"):
        research_run.validate_launch(settings, [direct_dynamic], {**data, "aggressor_side": False})
    assert (data["first"], data["last"]) == (timestamps[0], timestamps[-1])
    research_run.validate_launch({**settings, "first": "2026-03-31"}, cases, data)
    assert research_run.burst_warmup_notice({**settings, "first": "2026-03-31"}, cases, data)
    with pytest.raises(ValueError, match="di storage"):
        research_run.dataset_path(str(__file__))

    calls = []
    monkeypatch.setattr(research_run.subprocess, "Popen", lambda args, **kwargs: calls.append((args, kwargs)))
    monkeypatch.setattr(research_run.sys, "argv", list(research_run.sys.argv))
    run_id = research_run.launch_run(settings, cases)
    assert calls[0][0][-2:] == ["model_development.research_run", run_id]
    assert research_run.run_status()[1]
    with pytest.raises(research_run.RunBusy):
        research_run.launch_run(settings, cases)
    research_run.worker(run_id)

    status, busy = research_run.run_status()
    assert status["status"] == "complete", status.get("error")
    assert research_run.job_directory(status) == runs / ".jobs" / run_id
    assert (runs / ".jobs" / run_id / "worker.log").is_file()
    assert (runs / "cache" / "SYNTHUSDT").is_dir()
    assert datetime.fromisoformat(status["started_at"]) <= datetime.fromisoformat(status["finished_at"])
    assert not busy
    receipt = research_run.read_json(runs / run_id / "run.json")
    assert receipt["status"] == "complete"
    assert receipt["phase"] == ("observation" if mode == "Observe" else "backtest")
    assert len(receipt["jobs"]) == 11
    assert {(job["model_config"]["flow_entry_confirmation"], job["model_config"]["max_risk_distance_percentile"])
            for job in receipt["jobs"] if job["model_config"].get("max_risk_distance_percentile") in (95, 99)
            } == {(False, 95), (False, 99), (True, 95), (True, 99)}
    last_meta = receipt["jobs"][-1]["metadata"]
    assert last_meta["slope_filter"]["indicator"] == "session_rolling_vwap"
    assert last_meta["price_position_filter"]["period_ms"] == 86_400_000
    assert {job["model_config"]["flow_interpretation"] for job in receipt["jobs"]
            if job["model_config"]["flow_entry_confirmation"]} == {"static", "price_persistence", "static_or_persistence"}
    limits = {"1x": (1, None), "2x": (2, None), "4x": (4, 2), "unlimited": (None, None)}
    for job in receipt["jobs"]:
        assert job["status"] == "complete"
        assert datetime.fromisoformat(job["started_at"]) <= datetime.fromisoformat(job["finished_at"])
        profile = job["model_config"]["daily_entry_profile"]
        metadata = job["metadata"]
        assert metadata["daily_entry_profile"] == profile
        if job["model_config"]["flow_entry_confirmation"]:
            flow = metadata["flow_entry_confirmation"]
            assert flow["interpretation"] == job["model_config"]["flow_interpretation"]
            if flow["interpretation"] == "static_or_persistence":
                assert flow["confirmation_union"]["confirmed_by_route"] == {
                    "static": 0, "price_persistence": 0, "both": 0,
                }
        assert (metadata["max_entries_per_utc_day"], metadata["max_daily_loss_streak"]) == limits[profile]
        if "stop_anchor" in job["model_config"]:
            assert metadata["stop_anchor"] == job["model_config"]["stop_anchor"]
            assert metadata["max_risk_distance"]["quantile"] == job["model_config"]["max_risk_distance_percentile"] / 100
    assert receipt["jobs"][0]["model_config"]["end_date"] == "2026-04-03"
    assert receipt["jobs"][0]["execution"]["fee_bps"] == 4.0
    if mode == "Backtest":
        assert receipt["jobs"][0]["execution"]["risk_fraction"] == 0.01
    else:
        assert receipt["fixed_risk"] == 10.0
    assert (runs / run_id / "trades.parquet").is_file()



@pytest.mark.parametrize("mode,backend,resume", [
    ("Observe", "pilot", False), ("Backtest", "pilot", False),
    ("Observe", "monthly", False), ("Backtest", "monthly", False),
    ("Observe", "monthly", True),
])
def test_pilot_snapshot_matches_parquet_runner_and_pins_version(tmp_path, monkeypatch, mode, backend, resume):
    import json
    import os
    import subprocess
    from uuid import uuid4

    import pandas as pd
    import pyarrow.compute as pc

    storage = tmp_path / "storage"
    storage.mkdir()
    for name, path in (("STORAGE", storage), ("RUNS", tmp_path/"runs")):
        monkeypatch.setattr(research_run, name, path)
    start_process = subprocess.Popen

    def dispatch_only(args, **kwargs):
        if "model_development.research_run" in args:
            return None
        return start_process(args, **kwargs)

    monkeypatch.setattr(research_run.subprocess, "Popen", dispatch_only)
    monkeypatch.setattr(research_run.sys, "argv", list(research_run.sys.argv))
    source = dict(research_run.PILOT_SOURCE)
    opened = int(pd.Timestamp("2026-03-31", tz="UTC").timestamp() * 1000)
    minutes = range(3 * 1440)
    timestamps = [opened + (i*60+30)*1000 for i in minutes]
    prices = [100.0 + (i % 20)/10 for i in minutes]
    qty = [1.0 for i in minutes]
    for i in range(1500, 1560):
        prices[i], qty[i] = 100.0 + (i-1500)/5, 5.0
    prices[1560] = 112.0
    ids = list(minutes)
    table = pa.table(dict(timestamp=timestamps, price=prices, qty=qty, agg_trade_id=ids,
                          first_trade_id=ids, last_trade_id=ids,
                          is_buyer_maker=[False, True] * (len(ids)//2)))
    use_sql = os.getenv("GG_PILOT_RUN_GUI_SQL") == "1"
    if use_sql:
        source.update(venue="fixture", symbol="SYNTHUSDC"+uuid4().hex[:8].upper()+"USDC", version=1)
    archive = f"{source['symbol']}-aggTrades-fixture.parquet"
    pq.write_table(table, storage/archive)
    if backend == "monthly":
        from utils.dataset_store import local_import, Selection
        monkeypatch.setenv("GG_DATASET_ROOT",str(tmp_path/"datasets"))
        source.update(backend="monthly")
        source.pop("version",None)
        local_import(tmp_path/"datasets",storage/archive,
                     (source["venue"],source["product"],source["symbol"]),source["segment"],Selection("ms"))
    actions = []
    actual_cli = research_run.pilot_cli
    if use_sql:
        command = ["docker", "--context", "desktop-linux", "compose", "-f",
                   "model_development/research-pilot.compose.yaml", "run", "--rm", "--no-deps", "-T",
                   "--volume", f"{storage}:/fixture:ro", "cli"]
        identity = [arg for key in ("venue", "product", "symbol", "segment") for arg in (f"--{key}", source[key])]

        def ingest_file(name):
            args = [*identity, "--input", f"/fixture/{name}", "--unit", "ms"]
            def call(action, extra):
                reply = subprocess.check_output([*command, action, *args, *extra], cwd=research_run.ROOT,
                                                text=True, timeout=45)
                return json.loads(reply)
            return call("ingest", ["--expected-sha256", call("inspect", [])["sha256"]])

        assert ingest_file(archive)["dataset_version"] == 1
        monkeypatch.setattr(research_run, "PILOT_SOURCE", source)

    def snapshot_cli(action, selected, *options, directory=None):
        actions.append((action, selected["version"]))
        if use_sql:
            return actual_cli(action, selected, *options, directory=directory)
        if action == "bounds":
            return dict(first=timestamps[0], last=timestamps[-1], version=selected["version"], aggressor_side=True)
        assert action == "snapshot"
        start, end = (int(pd.Timestamp(options[options.index(flag)+1]).timestamp()*1000)
                      for flag in ("--from", "--to"))
        assert "--include-boundaries" in options
        previous = max(stamp for stamp in timestamps if stamp <= start)
        following = min(stamp for stamp in timestamps if stamp >= end)
        kept = table.filter(pc.and_(pc.greater_equal(table["timestamp"], previous),
                                    pc.less_equal(table["timestamp"], following)))
        output = Path(directory) / Path(options[-1]).name
        pq.write_table(kept, output)
        return {"rows": kept.num_rows, "dataset_version": selected["version"]}

    monkeypatch.setattr(research_run, "pilot_cli", snapshot_cli)
    settings = dict(strategy="burst_breakout", mode=mode, dataset=archive, first="2026-04-01",
                    last="2026-04-01", inspection="development", iteration="fixture", fee_bps=4.0,
                    id_policy="error", venue="binance", initial_equity=1000.0, risk_pct=1.0,
                    leverage=5.0, quote_risk=10.0)
    cases = [dict(mode="profile_burst", profile_timeframe="1h", setup_variant="b", lookback_hours=12,
                  risk_management="rm-a", risk_exit_hours=24)]
    research_run.validate_launch({**settings, "pilot": source, "first": "2026-03-31"},
                                 cases, research_run.pilot_info(source))
    actions.clear()
    if resume:
        cases.append(dict(cases[0], lookback_hours=16))
    pilot_run = research_run.launch_run({**settings, "pilot": source}, cases)
    if backend == "monthly":
        newer=table.slice(1560,1).set_column(table.schema.get_field_index("price"),"price",pa.array([999.0]))
        pq.write_table(newer,storage/"newer.parquet")
        stamp=timestamps[1560]
        local_import(tmp_path/"datasets",storage/"newer.parquet",
                     (source["venue"],source["product"],source["symbol"]),source["segment"],
                     Selection("ms",start_ms=stamp,end_ms=stamp+1),replace_range=(stamp,stamp+1))
    if use_sql:
        # A conflicting newer version in the requested time range must not affect the queued run.
        conflict = table.slice(1560, 1).set_column(table.schema.get_field_index("price"), "price", pa.array([999.0]))
        pq.write_table(conflict, storage/"new-conflict.parquet")
        assert ingest_file("new-conflict.parquet")["dataset_version"] == 2
    monkeypatch.setattr(research_run, "PILOT_SOURCE", {**source, "version": source.get("version",0) + 1})
    if resume:
        from model_development.phase_2 import model
        from model_development.research_storage import checkpoint_records
        real_run = model.run_model
        executed = []
        def interrupt(child, *, owner):
            executed.append(owner.current["job_id"])
            if len(executed) == 2:
                raise OSError("synthetic disk full")
            return real_run(child, owner=owner)

        monkeypatch.setattr(model, "run_model", interrupt)
        research_run.worker(pilot_run)
        output = research_run.RUNS / pilot_run
        assert research_run.run_status()[0]["status"] == "failed"
        [(record, shard)] = checkpoint_records(output)
        assert record["jobs"][0]["job_id"] == executed[0]
        original = shard.read_bytes()
        (shard.parent / "00000001.parquet").write_bytes(b"interrupted write")
        monkeypatch.setattr(model, "run_model", real_run)
        def forbid_snapshot(*args, **kwargs):
            pytest.fail("Resume must use the original snapshot")
        monkeypatch.setattr("utils.dataset_store.local_snapshot", forbid_snapshot)
        shard.write_bytes(b"damaged checkpoint")
        research_run.worker(pilot_run, resume=True)
        assert "Checkpoint ledger missing or changed" in research_run.run_status()[0]["error"]
        shard.write_bytes(original)
        def only_remaining(child, *, owner):
            assert owner.current["job_id"] == executed[1]
            return real_run(child, owner=owner)
        monkeypatch.setattr(model, "run_model", only_remaining)
        research_run.worker(pilot_run, resume=True)
        assert shard.read_bytes() == original
        assert (output / "analysis.json").is_file()
        monkeypatch.setattr(model, "run_model", real_run)
    else:
        research_run.worker(pilot_run)
    archive_run = research_run.launch_run(settings, cases)
    research_run.worker(archive_run)
    for label, run_id in (("pilot", pilot_run), ("archive", archive_run)):
        current = research_run.read_json(research_run.RUNS/".jobs"/run_id/"job.json")
        assert current["status"] == "complete", current.get("error")
        if label == "pilot":
            assert Path(current["source"][0]["path"]).is_relative_to(research_run.RUNS)
        result = research_run.job_output(current)
        receipt = research_run.read_json(result/"run.json")
        ledger = pq.read_table(result/"trades.parquet")
        columns = ["entry_timestamp_ms", "exit_timestamp_ms", "entry_price", "exit_price", "quantity",
                   "fees", "net_pnl", "record_type"]
        rows = ledger.select(columns).to_pylist()
        assert any(row["record_type"] == "closed_trade" for row in rows)
        accounts = receipt["jobs"][0]["metadata"]["accounts"]
        metrics = [account["metrics"] for account in accounts]
        if label == "pilot":
            if backend == "monthly":
                assert {p["month"] for p in receipt["research_data"]["parts"]} == {"2026-03","2026-04"}
            else:
                assert receipt["research_data"]["version"] == source["version"]
            assert receipt["research_data"]["first_ms"] < current["snapshot_window_ms"][0]
            assert receipt["research_data"]["last_ms"] >= current["snapshot_window_ms"][1]
            expected_rows, expected_metrics = rows, metrics
        else:
            assert rows == expected_rows
            assert metrics == expected_metrics
    assert actions == ([] if backend == "monthly" else
                       [("bounds",source["version"]),("snapshot",source["version"])])


def test_pilot_asset_displays_coverage_in_streamlit(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from model_development import research_gui

    monkeypatch.setattr(research_gui, "pilot_metadata", lambda source: {
        "first": 1793308467148, "last": 1793560163861, "instrument": source["symbol"],
    })
    app = AppTest.from_string("""
from model_development.research_gui import sweep_dataset
sweep_dataset("burst_breakout", "Observe", "pilot-ui")
""").run()
    assert not app.exception
    app.selectbox(key="pilot-ui-data-source").select("PostgreSQL (pilot)").run()
    assert app.selectbox(key="pilot-ui-asset").value is None
    app.selectbox(key="pilot-ui-asset").select("BTCUSDC").run()
    assert not app.exception
    assert any("Data tersedia" in item.value and "2026-11-01 19:09 UTC" in item.value
               for item in app.caption)
    assert not any(item.label == "Dataset dari storage" for item in app.selectbox)
    app.selectbox(key="pilot-ui-data-source").select("Arsip Parquet").run()
    assert not app.exception
    assert any(item.label == "Dataset dari storage" for item in app.selectbox)


def test_monthly_asset_option_shows_latest_month(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from model_development import research_gui
    from utils import dataset_store

    monkeypatch.setattr(dataset_store,"local_assets",lambda root: [{
        "venue":"binance","product":"usd-m","symbol":"COPPERUSDT","segment":"main",
        "backend":"monthly","first":1772787601408,"last":1788220791259,
        "aggressor_side":True,
    }])
    app=AppTest.from_string("""
from model_development.research_gui import sweep_dataset
sweep_dataset("burst_breakout", "Observe", "monthly-ui")
""").run()
    assert not app.exception
    assert "COPPERUSDT · terakhir 2026-08" in app.selectbox(key="monthly-ui-asset").options


def test_monthly_reset_shows_one_asset_with_two_date_ranges(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from model_development import research_gui
    from utils import dataset_store

    segments=[{"venue":"binance","product":"usd-m","symbol":"BTCUSDC",
               "backend":"monthly","aggressor_side":True,"segment":segment,
               "first":first,"last":last}
              for segment,first,last in (
                  ("pre-2025-07-01",1704371519083,1751327999697),
                  ("oct-nov-2026-sequence",1751328004484,1796083199891))]
    monkeypatch.setattr(dataset_store,"local_assets",lambda root:segments)
    monkeypatch.setattr(research_gui,"pilot_metadata",lambda source: {
        **next(s for s in segments if s["segment"]==source["segment"]),
        "instrument":"BTCUSDC",
    })
    app=AppTest.from_string("""
from model_development.research_gui import sweep_dataset
sweep_dataset("burst_breakout", "Observe", "btc-ui")
""").run()
    assert not app.exception
    assert app.selectbox(key="btc-ui-asset").options==["BTCUSDC · terakhir 2026-11"]
    app.selectbox(key="btc-ui-asset").select("BTCUSDC · terakhir 2026-11").run()
    assert not app.exception
    ranges=app.selectbox(key="btc-ui-segment").options
    assert ranges==["2024-01-04 sampai 2025-06-30","2025-07-01 sampai 2026-11-30"]
    assert app.selectbox(key="btc-ui-segment").value==ranges[1]
    app.selectbox(key="btc-ui-segment").select(ranges[0]).run()
    assert not app.exception
    assert any("2024-01-04" in item.value and "Data tersedia" in item.value for item in app.caption)


def test_v31_raw_and_ledger_replay_share_the_gui_worker(tmp_path, monkeypatch):
    import pandas as pd
    from model_development import research_results

    storage = tmp_path / "storage"
    runs = tmp_path / research_run.VOLUME_PROFILE / "runs"
    for key, value in (("STORAGE", storage), ("VP_RUNS", runs)):
        monkeypatch.setattr(research_run, key, value)
    monkeypatch.setattr(research_run.subprocess, "Popen", lambda *args, **kwargs: None)

    first = pd.Timestamp("2025-01-01", tz="UTC")
    times = pd.date_range(first, periods=4*1440, freq="min")
    datasets = {}
    for symbol in research_run.VP_PAIRS:
        path = storage / f"{symbol}-aggTrades-synthetic.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.table(dict(timestamp=[int(t.timestamp()*1000) for t in times],
                                     agg_trade_id=list(range(len(times))),
                                     price=[100 + i % 100 / 20 for i in range(len(times))],
                                     qty=[1.0]*len(times))), path)
        datasets[symbol] = path.name

    base = dict(strategy=research_run.VOLUME_PROFILE, mode="Backtest")
    with pytest.raises(ValueError, match="mendukung Backtest"):
        research_run.launch_run({**base, "mode": "Observe", "input_mode": "raw"}, [])
    with pytest.raises(ValueError, match="tidak cocok"):
        research_run.launch_run({**base, "input_mode": "raw",
                                 "datasets": dict.fromkeys(datasets, datasets["LTCUSDC"])}, [])

    raw_id = research_run.launch_run({**base, "input_mode": "raw", "datasets": datasets}, [])
    research_run.worker(raw_id)
    status, busy = research_run.run_status()
    assert status["status"] == "complete", status.get("error")
    assert status["total"] == 28 and not busy
    raw_audit = runs / raw_id / "audit.json"
    raw_bytes = raw_audit.read_bytes()
    assert research_run.read_json(raw_audit)["raw_pass_completed"] is True

    monkeypatch.setattr(research_run, "VP_ORIGINAL", raw_audit.parent)
    replay_id = research_run.launch_run({**base, "input_mode": "ledger"}, [])
    research_run.worker(replay_id)
    status, busy = research_run.run_status()
    assert status["status"] == "complete", status.get("error")
    assert not busy and raw_audit.read_bytes() == raw_bytes

    replay_audit = runs / replay_id / "audit.json"
    assert research_run.read_json(replay_audit)["raw_pass_completed"] is False
    rows, skipped = research_results.catalog([raw_audit, replay_audit])
    assert not skipped and len(rows) == 56
    assert {(row["config:entry_filter_preset"], row["config:risk_multiplier"]) for row in rows} == {
        (name, weight) for name in ("Irisan (AND)", "Gabungan (OR)") for weight in (1., 1.5, 2.)
    }
    assert [row["return_geometric"] for row in rows[:28]] == [row["return_geometric"] for row in rows[28:]]
    assert "record_type" in research_results.read_ledger(rows[0])
    with raw_audit.with_name("summary.csv").open("ab") as handle:
        handle.write(b"\\n")
    with pytest.raises(ValueError, match="Hash artefak"):
        research_run.volume_profile_inputs({**base, "input_mode": "ledger"})



@pytest.mark.parametrize("strategy", [research_run.VOLUME_PROFILE, research_run.VWAP])
@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
def test_mean_reversion_sweeps_write_selectable_results(tmp_path, monkeypatch, strategy, mode):
    import numpy as np
    import pandas as pd
    from model_development import research_plan, research_results

    storage = tmp_path / "storage"
    storage.mkdir()
    path = storage / "SYNTHUSDT-aggTrades-synthetic.parquet"
    first = pd.Timestamp("2026-03-01", tz="UTC")
    index = np.arange(10 * 1440)
    ts = first.value // 1_000_000 + index * 60_000
    prices = 100. + 5. * np.sin(index / 61.) + 2. * np.cos(index / 270.)
    pq.write_table(pa.table(dict(timestamp=ts, agg_trade_id=index, price=prices,
                                 qty=np.ones_like(prices), is_buyer_maker=index % 2 == 0)), path,
                   row_group_size=1600)
    runs = tmp_path / strategy / "runs"
    for name, value in (("STORAGE", storage), ("VP_RUNS", runs)):
        monkeypatch.setattr(research_run, name, value)
    if strategy == research_run.VWAP:
        monkeypatch.setattr(research_run, "model_runs", lambda settings: runs)
    monkeypatch.setattr(research_run.subprocess, "Popen", lambda *args, **kwargs: None)
    monkeypatch.setattr(research_run.sys, "argv", list(research_run.sys.argv))

    settings = dict(strategy=strategy, mode=mode, dataset=path.name, iteration="synthetic",
        inspection="development", id_policy="error", venue="binance", fee_bps=4.,
        initial_equity=1., risk_pct=.5, leverage=5., quote_risk=10.)
    if strategy == research_run.VOLUME_PROFILE:
        settings.update(first="2026-03-02", last="2026-03-07")
        cases, blocked, _ = research_plan.volume_profile_cases(
            dict(setup=["open_poc"], entry_filter=["off", "intersection"], reward=[1., 1.5],
                 distance=[.3, 1.], boost=["none"], multiplier=[1.5, 2.],
                 profile_window=list(research_plan.VP_PROFILE_WINDOWS)),
            observe=mode == "Observe")
        assert len(cases) == 12
        assert len([case for case in cases if case["entry_filter_preset"] == "off"]) == 4
        from model_development.models.mean_reversion_by_volume_profile.strategy import SetupRules

        base = {k: v for k, v in cases[0].items() if k != "setup_variant"}
        advanced = dict(base, **SetupRules()._asdict())
        flow = dict(advanced, entry_timing="flow", order_flow_signal="cvd")
        explicit = {k: v for k, v in advanced.items() if k != "entry_filter_preset"}
        cases.extend([dict(explicit, min_target_distance_pct=.3, filter_location_enabled=True, filter_operator=operator)
                      for operator in ("and", "or")])
        cases.extend([advanced, dict(advanced, candle_timeframe="1h", entry_timing="next_candle"), flow])
        info = research_run.dataset_info(path.name)
        with pytest.raises(ValueError, match="is_buyer_maker"):
            research_run.validate_launch(settings, [flow], dict(info, aggressor_side=False))
        with pytest.raises(ValueError, match="Lookback profile"):
            research_run.validate_launch(settings, [dict(cases[0], profile_window="unknown")],
                                         research_run.dataset_info(path.name))
    else:
        settings.update(first="2026-03-02", last="2026-03-08")
        cases, blocked, _ = research_plan.vwap_cases(
            dict(setup=["base"], candle=["1h"], anchor=["week"], sd=[1., 2.], flow=["off"], er=[None]),
            observe=mode == "Observe")
        assert len(cases) == 2
    assert not blocked

    run_id = research_run.launch_run(settings, cases)
    if strategy == research_run.VOLUME_PROFILE:
        from model_development.models.mean_reversion_by_volume_profile import strategy as backtest
        finish = research_run.finish_volume_profile_sweep
        def fail_final_receipt(store):
            store.assemble()
            raise RuntimeError("synthetic finalization interruption")
        monkeypatch.setattr(research_run, "finish_volume_profile_sweep", fail_final_receipt)
        research_run.worker(run_id)
        assert research_run.run_status()[0]["status"] == "failed"
        monkeypatch.setattr(research_run, "finish_volume_profile_sweep", finish)
        with monkeypatch.context() as recovery:
            recovery.setattr(backtest, "raw_pass", lambda *a, **k: pytest.fail("Durable jobs must not rescan raw input"))
            research_run.worker(run_id, resume=True)
    else:
        research_run.worker(run_id)
    status, busy = research_run.run_status()
    assert status["status"] == "complete" and not busy, status.get("error")
    rows, skipped = research_results.catalog([runs / run_id / "run.json"])
    assert not skipped and len(rows) == len(cases)
    assert all(row["portfolio"] and row["job_status"] == "complete" for row in rows)
    assert all(row["start"] == settings["first"] and row["end"] == settings["last"] for row in rows)
    assert research_results.read_ledger(rows[0]) is not None
    if strategy == research_run.VOLUME_PROFILE:
        baseline_ledgers = {}
        for window, minutes in (("previous_ny_24h", 1440), ("pre_ny", 480)):
            window_rows = [row for row in rows if row["config:profile_window"] == window
                           and row.get("config:setup_variant") == "open_poc"]
            assert len(window_rows) == 6
            one, other = (research_results.read_ledger(row) for row in window_rows[:2])
            assert len(one) > 0 and len(other) > 0
            assert set(one["profile_window"]) == {window}
            assert set(one["profile_rows"]) == {minutes}
            assert set(one["opening_ms"] - one["profile_start_ms"]) == {minutes * 60_000}
            np.testing.assert_allclose(abs(one["target"] - one["entry_price"]),
                                       abs(one["stop"] - one["entry_price"]))
            np.testing.assert_allclose(abs(other["target"] - other["entry_price"]),
                                       1.5 * abs(other["stop"] - other["entry_price"]))
            baseline_ledgers[window] = one.set_index("session_date").poc
        aligned = pd.DataFrame(baseline_ledgers).dropna()
        assert not aligned.empty and aligned["previous_ny_24h"].ne(aligned["pre_ny"]).any()
        assert rows[0]["trade_count"] == rows[-3]["trade_count"]
        legacy, new = (research_results.read_ledger(row) for row in (rows[0], rows[-3]))
        evidence = ["entry_agg_trade_id", "exit_agg_trade_id", "net_R", "net_pnl"]
        pd.testing.assert_frame_equal(legacy[evidence], new[evidence])
        paired = [research_results.read_ledger(row) for row in rows[-5:-3]]
        assert rows[-5]["config:filter_operator"] == "and"
        assert rows[-4]["config:filter_operator"] == "or"
        reference = research_results.read_ledger(rows[2])
        pd.testing.assert_frame_equal(paired[0][evidence], reference[evidence])
        assert (paired[0].location & paired[0].distance).all()
        assert (paired[1].location | paired[1].distance).all()
        assert set(paired[0].entry_agg_trade_id).issubset(set(paired[1].entry_agg_trade_id))
        for row in rows[-2:]:
            ledger = research_results.read_ledger(row)
            assert not ledger.empty
            assert (ledger.entry_timestamp_ms >= ledger.setup_ready_ms).all()



def test_volume_profile_filter_expansion_and_truth_table():
    import pandas as pd
    from model_development.research_plan import volume_profile_cases
    from model_development.models.mean_reversion_by_volume_profile import strategy as backtest

    choices = dict(setup=["open_poc"], distance_filter=[None, 1.],
                   location_filter=[False, True], filter_operator=["and", "or"],
                   reward=[1.], boost=["none"], multiplier=[], profile_window=["previous_ny_24h"])
    cases, blocked, _ = volume_profile_cases(choices, observe=True)
    assert not blocked and len(cases) == 5
    data = pd.DataFrame(dict(entry_ms=range(4), distance=[False, True, False, True],
                             location=[False, False, True, True]))
    expected = {"off": [0, 1, 2, 3], "distance": [1, 3], "location": [2, 3],
                "intersection": [3], "union": [1, 2, 3]}
    for case in cases:
        preset = backtest.entry_filter_preset(case)
        assert backtest.select_trades(data, preset).entry_ms.tolist() == expected[preset]
    assert {backtest.entry_filter_preset(c) for c in cases} == set(expected)
    for bad in (dict(cases[0], filter_location_enabled="on"),
                dict(cases[0], filter_operator="xor"), dict(cases[0], min_target_distance_pct=-1)):
        with pytest.raises(ValueError):
            backtest.entry_filter_preset(bad)


def test_volume_profile_hourly_filters_endpoint_and_future_invariance():
    import numpy as np
    import pandas as pd
    from model_development.models.mean_reversion_by_volume_profile import strategy as vp

    h = vp.HOUR
    # A constant price creates exactly flat EMA; 399 closed hours seed 200 points.
    hours = pd.DataFrame(dict(timestamp_ms=np.arange(410)*h, open=100., high=101., low=99.,
                              close=100., volume=1.))
    features = vp.entry_filter_features(hours, 399*h, atr=True, ema=True)
    trades = pd.DataFrame(dict(entry_ms=[398*h+1, 399*h+1, 399*h+1], entry=100., tp=102.,
                               risk_price=1., side=[1., 1., -1.]))
    case = dict(ema_endpoint_filter=True, tp_atr_band="1-2", max_fee_r=.1, max_fee_tp=.1)
    accepted, evidence = vp.apply_entry_filters(trades, case, 4, features)
    assert accepted.side.tolist() == [1., -1.]
    assert accepted.ema200_endpoint_slope.eq(0).all()
    assert accepted.feature_as_of_ms.eq(399*h).all()
    assert evidence["ema_endpoint_filter"]["not_ready"] == 1
    changed = hours.copy()
    changed.loc[changed.timestamp_ms >= 399*h, ["open", "high", "low", "close"]] += 100
    future = vp.entry_filter_features(changed, 399*h, atr=True, ema=True)
    again, _ = vp.apply_entry_filters(trades, case, 4, future)
    pd.testing.assert_frame_equal(accepted, again)
    # Mixed ATR+EMA warm-up must not change ATR's seed or values.
    atr_only = vp.entry_filter_features(hours, 399*h, atr=True)
    np.testing.assert_allclose(features.atr14_1h.iloc[-12:], atr_only.atr14_1h.iloc[-12:], equal_nan=True)
    rising = hours.copy()
    rising[["open", "high", "low", "close"]] += np.arange(410)[:, None]
    up = vp.entry_filter_features(rising, 399*h, ema=True)
    accepted, _ = vp.apply_entry_filters(trades.iloc[1:], dict(ema_endpoint_filter=True), 4, up)
    assert accepted.side.tolist() == [1.]
    # A missing hour invalidates contiguous EMA readiness instead of filling prices.
    missing = hours.copy()
    missing.loc[200, ["open", "high", "low", "close", "volume"]] = np.nan
    broken = vp.entry_filter_features(missing, 399*h, ema=True)
    accepted, _ = vp.apply_entry_filters(trades.iloc[1:], dict(ema_endpoint_filter=True), 4, broken)
    assert accepted.empty


def test_volume_profile_cost_gate_boundaries_and_sweep():
    import pandas as pd
    from model_development import research_plan
    from model_development.models.mean_reversion_by_volume_profile import strategy as vp

    trades = pd.DataFrame(dict(entry_ms=[1, 2], entry=[100., 100.], tp=[101., 100.5],
                               risk_price=[.8, .4], side=[1., 1.]))
    accepted, _ = vp.apply_entry_filters(trades, dict(max_fee_r=.1), 4)
    assert accepted.entry_ms.tolist() == [1]
    accepted, _ = vp.apply_entry_filters(trades, dict(max_fee_tp=.0804), 4)
    assert accepted.entry_ms.tolist() == [1]
    legacy = dict(setup=["open_poc"], distance_filter=[None], location_filter=[False],
                  filter_operator=["and"], reward=[1.], boost=["none"], multiplier=[])
    for observe in (True, False):
        cases, blocked, _ = research_plan.volume_profile_cases(dict(legacy, max_fee_r=[None,.1],
            max_fee_tp=[None,.5], tp_atr_band=["off","1+"], ema_endpoint_filter=[False,True]), observe=observe)
        assert not blocked and len(cases) == 16
    for case in (dict(max_fee_r=float("nan")), dict(tp_atr_band="bad"), dict(ema_endpoint_filter="on")):
        with pytest.raises(ValueError):
            vp.validate_entry_filters(case)


@pytest.mark.parametrize("code", [5, 32, 33])
def test_atomic_json_retries_windows_locks(tmp_path, monkeypatch, code):
    import json
    from pathlib import Path
    from model_development.models.mean_reversion_by_volume_profile import strategy as backtest

    target = tmp_path / "run.json"
    target.write_text('{"old": true}')
    original = Path.replace
    attempts, sleeps = [], []

    def locked(source, destination):
        attempts.append(source)
        assert json.loads(target.read_text()) == {"old": True}
        if len(attempts) <= 2:
            error = PermissionError("Windows sharing/access lock")
            error.winerror = code
            raise error
        return original(source, destination)

    monkeypatch.setattr(Path, "replace", locked)
    monkeypatch.setattr(__import__("model_development.research_storage", fromlist=["sleep"]), "sleep", sleeps.append)
    backtest.write_json_atomic(target, {"new": True})
    assert json.loads(target.read_text()) == {"new": True}
    assert len(attempts) == 3 and len(set(attempts)) == 1
    assert sleeps == [.05, .1]
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("code,attempt_count", [(5, 9), (17, 1)])
def test_atomic_json_preserves_last_receipt_on_failure(tmp_path, monkeypatch, code, attempt_count):
    from pathlib import Path
    from model_development.models.mean_reversion_by_volume_profile import strategy as backtest

    target = tmp_path / "run.json"
    prior = b'{"old": true}'
    target.write_bytes(prior)
    attempts = []

    def blocked(source, destination):
        attempts.append(source)
        error = PermissionError("persistent or unrelated failure")
        error.winerror = code
        raise error

    monkeypatch.setattr(Path, "replace", blocked)
    monkeypatch.setattr(__import__("model_development.research_storage", fromlist=["sleep"]), "sleep", lambda delay: None)
    with pytest.raises(PermissionError):
        backtest.write_json_atomic(target, {"new": True})
    assert len(attempts) == attempt_count
    assert target.read_bytes() == prior
    assert not list(tmp_path.glob("*.tmp"))


def test_atomic_json_encoding_failure_keeps_receipt(tmp_path):
    from model_development.models.mean_reversion_by_volume_profile import strategy as backtest
    target = tmp_path / "run.json"
    target.write_bytes(b'{"old": true}')
    with pytest.raises(ValueError):
        backtest.write_json_atomic(target, {"invalid": float("nan")}, allow_nan=False)
    assert target.read_bytes() == b'{"old": true}'
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.skipif(__import__("os").name != "nt", reason="Native Windows file sharing")
def test_atomic_json_waits_for_real_windows_reader(tmp_path):
    import ctypes
    import json
    from ctypes import wintypes
    from threading import Timer
    from model_development.models.mean_reversion_by_volume_profile import strategy as backtest

    target = tmp_path / "run.json"
    target.write_bytes(b'{"old": true}')
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    # Share reads/writes but deny delete/rename, reproducing the Windows reader race.
    handle = kernel.CreateFileW(str(target), 0x80000000, 3, None, 3, 0x80, None)
    assert handle != wintypes.HANDLE(-1).value, ctypes.get_last_error()
    release = Timer(.2, lambda: kernel.CloseHandle(handle))
    release.start()
    try:
        backtest.write_json_atomic(target, {"new": True})
    finally:
        release.join()
    assert json.loads(target.read_text()) == {"new": True}
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize('stage,label',[(None,'Job 1 dari 18 berjalan'),
    ('candles','cache candle'),('setups','cache setup'),('replay','Replay job 1'),('finalizing','Finalisasi')])
def test_observe_progress_displays_preparation_without_completed_jobs(tmp_path,monkeypatch,stage,label):
    from streamlit.testing.v1 import AppTest
    from model_development import research_gui as gui
    job=dict(id='synthetic',status='running',total=18,instrument='SYNTH',
             created='2026-12-12T00:00:00+00:00',settings=dict(strategy='burst_breakout',mode='Observe'))
    receipt=dict(schema_version=1,status='running',completed=0,total=18,buffered=0,recent=[],
                 active=dict(number=1,started_at='2026-12-12T00:00:00+00:00',config={}))
    if stage:receipt['stage']=dict(name=stage,started_at='2026-12-12T00:00:00+00:00')
    monkeypatch.setattr(gui,'run_status',lambda:(job,True))
    monkeypatch.setattr(gui,'read_progress',lambda _:receipt)
    monkeypatch.setattr(gui,'job_output',lambda _:tmp_path)
    monkeypatch.setattr(gui,'job_directory',lambda _:tmp_path)
    app=AppTest.from_string("from model_development.research_gui import show_run_status\nshow_run_status('burst_breakout','Observe')").run()
    assert not app.exception
    assert any(label in item.label for item in app.status)
    assert '0 dari 18 job selesai' in app.get('progress')[0].proto.text
    if stage in {'candles','setups'}:assert any('Tahap ini' in item.value for item in app.caption)


def test_vp_status_shows_failed_finalization_from_previous_job_directory(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from model_development import research_gui as gui

    run_id = "gui_20261225_083116_test"
    runs = tmp_path / "runs"
    output = runs / run_id
    directory = tmp_path / "tmp" / "research_gui" / run_id
    output.mkdir(parents=True)
    directory.mkdir(parents=True)
    job = dict(id=run_id, status="failed", total=72, instrument="ETHUSDC",
               created="2026-12-25T08:31:16+00:00",
               settings=dict(strategy=gui.VOLUME_PROFILE, mode="Observe"))
    research_run.save_job(directory, job)
    research_run.write_json_atomic(output / "progress.json", dict(
        schema_version=1, status="failed", completed=72, total=72, buffered=0,
        recent=[], active=None, error="Research dependency changed before completion"))
    (directory / "worker.log").write_text("original traceback", encoding="utf-8")
    monkeypatch.setattr(gui, "ROOT", tmp_path)
    monkeypatch.setattr(gui, "VP_RUNS", runs)
    monkeypatch.setattr(gui, "run_status", lambda: (None, False))
    monkeypatch.setattr(gui, "job_output", lambda _: output)
    gui.previous_vp_failure.clear()
    app = AppTest.from_string(
        'from model_development.research_gui import show_run_status, VOLUME_PROFILE\n'
        'show_run_status(VOLUME_PROFILE, "Observe")').run()
    assert not app.exception
    assert "72 dari 72" in app.get("progress")[0].proto.text
    assert "finalisasi hasil gagal" in app.error[0].value
    assert "dependency changed" in app.error[0].value
    assert app.code[0].value == "original traceback"
    assert gui.previous_vp_failure("Backtest", "") is None
    assert gui.previous_vp_failure("Observe", "gui_20261226") is None
    gui.previous_vp_failure.clear()


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
@pytest.mark.parametrize("repaired", [False, True])
def test_volume_profile_monthly_asset_matches_archive(tmp_path, monkeypatch, mode, repaired):
    import csv
    import numpy as np
    import pandas as pd
    from utils import dataset_store as store
    from model_development.research_storage import read_batch

    storage=tmp_path/"storage";storage.mkdir()
    root=tmp_path/"datasets"
    monkeypatch.setenv("GG_DATASET_ROOT",str(root))
    for name,value in dict(STORAGE=storage,VP_RUNS=tmp_path/"runs").items():
        monkeypatch.setattr(research_run,name,value)
    monkeypatch.setattr(research_run.subprocess,"Popen",lambda *a,**k:None)
    path=storage/"SYNTHUSDT-aggTrades-synthetic.parquet"
    index=np.arange(10*1440)
    times=pd.Timestamp("2026-10-30",tz="UTC").value//1_000_000+index*60000
    prices=100.+5.*np.sin(index/61.)+2.*np.cos(index/270.)
    table=pa.table(dict(timestamp=times,agg_trade_id=index,price=prices,qty=np.ones(len(index)),
                        first_trade_id=index*2,last_trade_id=index*2+1,is_buyer_maker=index%2==0))
    pq.write_table(table,path,row_group_size=1600)
    identity=("binance","usd-m","SYNTHUSDT")
    store.local_import_source(root,path,identity,"main",store.Selection("ms"))
    source=dict(backend="monthly",venue="binance",product="usd-m",symbol="SYNTHUSDT",segment="main")
    if repaired:
        native=tmp_path/"native.csv"
        start,end=int(times[3*1440]),int(times[3*1440+60])
        with native.open("w",newline="") as handle:
            writer=csv.writer(handle)
            writer.writerow(["id","price","qty","quote_qty","time","is_buyer_maker"])
            for i in range(3*1440-1,3*1440+61):
                for offset in (0,1):
                    writer.writerow([2*i+offset,repr(float(prices[i])),"0.5","0",int(times[i]),str(bool(i%2==0)).lower()])
        preview=store.native_repair(root,[native],identity,"main",start,end,"ms")
        assert preview["publishable"],preview["issues"]
        store.native_repair(root,[native],identity,"main",start,end,"ms",preview["preview_sha256"])
    settings=dict(strategy=research_run.VOLUME_PROFILE,mode=mode,dataset=path.name,iteration="monthly-parity",
                  first="2026-10-31",last="2026-11-05",inspection="development",id_policy="error",venue="binance",
                  fee_bps=4.,quote_risk=10.,initial_equity=100.,risk_pct=.5,leverage=5.)
    cases=[dict(setup_variant="open_poc",profile_window=window,entry_filter_preset="off",
                reward_risk=1.,min_target_distance_pct=None,boost_condition="none",risk_multiplier=1.5)
           for window in ("previous_ny_24h","pre_ny")]
    ledgers=[]
    for monthly in (False,True,True):
        selected=dict(settings,dataset=None,pilot=source) if monthly else settings
        run_id=research_run.launch_run(selected,cases)
        if monthly and len(ledgers)==1:
            def interrupted(store):
                store.assemble()
                raise RuntimeError("synthetic finalization failure")
            with monkeypatch.context() as failure:
                failure.setattr(research_run,"finish_volume_profile_sweep",interrupted)
                research_run.worker(run_id)
            assert research_run.read_json(research_run.VP_RUNS/".jobs"/run_id/"job.json")["status"]=="failed"
            research_run.worker(run_id,resume=True)
        else:
            research_run.worker(run_id)
        job=research_run.read_json(research_run.VP_RUNS/".jobs"/run_id/"job.json")
        assert job["status"]=="complete",job.get("error")
        output=research_run.job_output(job)
        receipt=read_batch(output/"run.json",verify=True)
        assert len(receipt["jobs"])==2
        ledgers.append(pd.read_parquet(output/"trades.parquet"))
        if monthly:
            assert {p["month"] for p in job["monthly_parts"]}=={"2026-10","2026-11"}
            expected=dict(job["research_data"])
            expected["snapshot_cache"]={k:v for k,v in expected["snapshot_cache"].items() if k!="reused"}
            assert receipt["research_data"]==expected
            from model_development.models.mean_reversion_by_volume_profile import strategy as backtest
            expected_start = max(int(times[0]), min(
                backtest.bounds(date(2026, 10, 31), window)[0] for window in ("previous_ny_24h", "pre_ny")))
            assert job["snapshot_window_ms"][0] == expected_start > int(times[0])
            assert job["volume_profile_history"] == dict(
                version=1, source_start_ms=int(times[0]), required_start_ms=expected_start, atr_required=False,
                window=job["snapshot_window_ms"])
            if repaired:assert receipt["research_data"]["event_contract"]["contract"]=="research_events_v1"
    fields=["entry_timestamp_ms","exit_timestamp_ms","entry_price","exit_price","stop","target",
            "quantity","fees","gross_R","net_R","net_pnl"]
    assert len(ledgers[0])>0
    for frame in ledgers[1:]:
        pd.testing.assert_frame_equal(ledgers[0][fields],frame[fields])
    assert job["research_data"]["snapshot_cache"]["reused"]


def _volume_profile_history_env(tmp_path, monkeypatch, *, start="2025-12-01", end="2026-11-08",
                                dense_start="2026-11-01", dense_end="2026-11-08", gap=None):
    import numpy as np
    import pandas as pd
    from utils import dataset_store as store

    storage, root = tmp_path / "storage", tmp_path / "datasets"
    storage.mkdir()
    monkeypatch.setenv("GG_DATASET_ROOT", str(root))
    for name, value in dict(STORAGE=storage, VP_RUNS=tmp_path / "runs").items():
        monkeypatch.setattr(research_run, name, value)
    origin = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    first_day, last_day = (pd.Timestamp(value, tz="UTC").date() for value in (start, end))
    dense = (pd.Timestamp(dense_start, tz="UTC").date(), pd.Timestamp(dense_end, tz="UTC").date())
    gap_day, skip = gap if gap else (None, 0)
    timestamps, ids, prices = [], [], []
    next_id = 0
    day = first_day
    while day <= last_day:
        if day == gap_day:
            next_id += skip
        day_start = (day - date(1970, 1, 1)).days * 86_400_000
        minutes = range(1440) if dense[0] <= day <= dense[1] else (0, 360, 720, 1439)
        for minute in minutes:
            stamp = day_start + minute * 60_000
            phase = (stamp - origin) // 60_000
            timestamps.append(stamp)
            ids.append(next_id)
            prices.append(100. + 5. * np.sin(phase / 61.) + 2. * np.cos(phase / 270.))
            next_id += 1
        day += timedelta(days=1)
    rows = len(ids)
    table = pa.table(dict(
        timestamp=timestamps, agg_trade_id=ids, price=prices, qty=np.ones(rows),
        first_trade_id=np.asarray(ids, dtype=np.int64) * 2,
        last_trade_id=np.asarray(ids, dtype=np.int64) * 2 + 1,
        is_buyer_maker=np.arange(rows) % 2 == 0))
    path = storage / "SYNTHUSDT-aggTrades-synthetic.parquet"
    pq.write_table(table, path, row_group_size=4096)
    store.local_import_source(root, path, ("binance", "usd-m", "SYNTHUSDT"), "main", store.Selection("ms"))
    return dict(storage=storage, root=root, path=path,
                source=dict(backend="monthly", venue="binance", product="usd-m",
                            symbol="SYNTHUSDT", segment="main"))


def _volume_profile_settings(mode, first, last, **overrides):
    settings = dict(strategy=research_run.VOLUME_PROFILE, mode=mode, dataset=None, first=first, last=last,
                    iteration="synthetic-history", inspection="development", id_policy="error",
                    venue="binance", fee_bps=4., quote_risk=10., initial_equity=1000.,
                    risk_pct=1., leverage=5.)
    settings.update(overrides)
    return settings


def _run_volume_profile_job(settings, cases):
    import pandas as pd

    run_id = research_run.launch_run(settings, cases)
    research_run.worker(run_id)
    job = research_run.read_json(research_run.VP_RUNS / ".jobs" / run_id / "job.json")
    assert job["status"] == "complete", job.get("error")
    return job, pd.read_parquet(research_run.job_output(job) / "trades.parquet")


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
def test_volume_profile_new_filters_archive_monthly_parity(tmp_path, monkeypatch, mode):
    import pandas as pd

    fixture = _volume_profile_history_env(tmp_path, monkeypatch, start="2026-10-01",
                                         dense_start="2026-10-01")
    case = dict(setup_variant="open_poc", profile_window="previous_ny_24h",
                entry_filter_preset="off", reward_risk=1.2, min_target_distance_pct=None,
                boost_condition="none", risk_multiplier=1., max_fee_r=.5, max_fee_tp=.5,
                tp_atr_band="0.5+", ema_endpoint_filter=True)
    base = _volume_profile_settings(mode, "2026-11-02", "2026-11-06")
    _, archive = _run_volume_profile_job({**base, "dataset": fixture["path"].name}, [case])
    job, monthly = _run_volume_profile_job({**base, "pilot": fixture["source"]}, [case])
    assert len(monthly) > 0
    fields = ["entry_timestamp_ms", "exit_timestamp_ms", "net_pnl", "quantity", "fees",
              "atr14_1h", "tp_distance_atr", "ema200_1h", "ema200_first", "ema200_endpoint_slope"]
    pd.testing.assert_frame_equal(archive[fields], monthly[fields])
    assert (monthly.side*monthly.ema200_endpoint_slope >= 0).all()
    assert (monthly.feature_as_of_ms <= monthly.entry_timestamp_ms).all()
    assert job["snapshot_window_ms"][0] == research_run.volume_profile_history(base, [case],
        dict(first=0, last=10**15))["window"][0]


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
def test_volume_profile_new_filter_widgets(monkeypatch, mode):
    from streamlit.testing.v1 import AppTest
    from model_development import research_gui

    monkeypatch.setattr(research_gui, "sweep_dataset", lambda *args: ({}, {}))
    recorded = []
    def preview(settings, info, choices, required, builder, scope):
        cases, blocked, _ = builder(choices, observe=mode == "Observe")
        assert not blocked
        recorded.extend(cases)
    monkeypatch.setattr(research_gui, "finish_sweep", preview)
    app = AppTest.from_string(
        f'from model_development.research_gui import volume_profile_plan\nvolume_profile_plan("{mode}")').run()
    assert not app.exception
    assert recorded and recorded[0]["ema_endpoint_filter"] is False
    assert recorded[0]["max_fee_r"] is None and recorded[0]["tp_atr_band"] == "off"
    labels = [element.proto.label for element in app.get("button_group")]
    for label in ("Maksimum fee/R", "Maksimum fee/TP", "Jarak TP / ATR 1H", "EMA200 1H endpoint slope",
                  "Cari ulang kandidat gagal", "Maksimum entry per sesi NY"):
        assert label in labels

    bands = ["off", "0.5-2", "1-2", "0.5-3", "1-3", "2-3"]
    selections = {"tp_atr_band": bands, "retry_failed_candidate": [False, True],
                  "distance_filter": [0.5], "reward": [1.2]}
    for widget in app.get("button_group"):
        name = widget.key.rsplit("-", 1)[-1]
        if name in selections:
            widget.set_value(selections[name])
    recorded.clear()
    app.run()
    assert not app.exception
    assert len(recorded) == 12
    assert {(case["tp_atr_band"], case["retry_failed_candidate"]) for case in recorded} == {
        (band, retry) for band in bands for retry in (False, True)
    }
    assert all(case["min_target_distance_pct"] == .5 and case["reward_risk"] == 1.2
               for case in recorded)


@pytest.mark.parametrize("mode,boost,profile_window,first_date,expected_start", [
    ("Backtest", "none", "previous_ny_24h", "2026-11-02", "2026-11-01 14:30"),
    ("Observe", "none", "previous_ny_24h", "2026-07-02", "2026-07-01 13:30"),
    ("Backtest", "none", "pre_ny", "2026-11-02", "2026-11-01 00:00"),
    ("Backtest", "atr_high", "previous_ny_24h", "2026-11-02", "2026-01-30 00:00"),
    ("Backtest", "location_and_atr", "previous_ny_24h", "2026-07-02", "2025-10-02 00:00"),
    ("Observe", "atr_high", "previous_ny_24h", "2026-11-02", "2026-11-01 14:30"),
])
def test_volume_profile_history_window_depends_on_active_configuration(
        mode, boost, profile_window, first_date, expected_start):
    import pandas as pd

    cases = [dict(profile_window=profile_window, boost_condition=boost,
                  risk_multiplier=2. if boost != "none" else 1.)]
    settings = _volume_profile_settings(mode, first_date, "2026-11-06")
    info = dict(first=int(pd.Timestamp("2025-01-01", tz="UTC").timestamp() * 1000),
                last=int(pd.Timestamp("2026-11-10", tz="UTC").timestamp() * 1000))
    history = research_run.volume_profile_history(settings, cases, info)
    assert history["window"][0] == int(pd.Timestamp(expected_start, tz="UTC").timestamp() * 1000)
    assert history["atr_required"] is (boost in ("atr_high", "location_and_atr") and mode == "Backtest")
    assert history["source_start_ms"] == info["first"]


def test_volume_profile_history_mixed_cases_use_earliest_bound():
    import pandas as pd

    cases = [dict(profile_window="pre_ny", boost_condition="none", risk_multiplier=1.),
             dict(profile_window="previous_ny_24h", boost_condition="atr_high", risk_multiplier=2.)]
    settings = _volume_profile_settings("Backtest", "2026-11-02", "2026-11-06")
    info = dict(first=int(pd.Timestamp("2025-01-01", tz="UTC").timestamp() * 1000),
                last=int(pd.Timestamp("2026-11-10", tz="UTC").timestamp() * 1000))
    history = research_run.volume_profile_history(settings, cases, info)
    assert history["atr_required"] is True
    assert history["window"][0] == int(pd.Timestamp("2026-01-30", tz="UTC").timestamp() * 1000)


def test_volume_profile_monthly_atr_history_matches_full_archive(tmp_path, monkeypatch):
    import pandas as pd

    fixture = _volume_profile_history_env(tmp_path, monkeypatch)
    cases = [dict(setup_variant="open_poc", profile_window="previous_ny_24h",
                  entry_filter_preset="off", reward_risk=1., min_target_distance_pct=None,
                  boost_condition="atr_high", risk_multiplier=2.0)]
    base = _volume_profile_settings("Backtest", "2026-11-02", "2026-11-06")
    _, archive = _run_volume_profile_job({**base, "dataset": fixture["path"].name}, cases)
    job, monthly = _run_volume_profile_job({**base, "pilot": fixture["source"]}, cases)
    fields = ["entry_timestamp_ms", "exit_timestamp_ms", "entry_price", "exit_price", "stop",
              "target", "quantity", "fees", "gross_R", "net_R", "net_pnl",
              "atr_ready", "atr_high", "boost_condition", "actual_risk_fraction"]
    assert len(monthly) > 0
    pd.testing.assert_frame_equal(archive[fields], monthly[fields])
    assert monthly["atr_ready"].all()
    assert monthly["boost_condition"].any()
    assert job["volume_profile_history"]["atr_required"] is True
    assert job["snapshot_window_ms"][0] == int(pd.Timestamp("2026-01-30", tz="UTC").timestamp() * 1000)


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
def test_volume_profile_monthly_pre_ny_without_atr_keeps_utc_state_warmup(tmp_path, monkeypatch, mode):
    import pandas as pd

    fixture = _volume_profile_history_env(tmp_path, monkeypatch, start="2026-10-01")
    cases = [dict(setup_variant="open_poc", profile_window="pre_ny", entry_filter_preset="off",
                  reward_risk=1., min_target_distance_pct=None,
                  boost_condition="none", risk_multiplier=1.)]
    base = _volume_profile_settings(mode, "2026-11-02", "2026-11-06")
    _, archive = _run_volume_profile_job({**base, "dataset": fixture["path"].name}, cases)
    job, monthly = _run_volume_profile_job({**base, "pilot": fixture["source"]}, cases)
    fields = ["entry_timestamp_ms", "exit_timestamp_ms", "entry_price", "exit_price", "stop",
              "target", "quantity", "fees", "gross_R", "net_R", "net_pnl"]
    assert len(monthly) > 0
    pd.testing.assert_frame_equal(archive[fields], monthly[fields])
    assert job["snapshot_window_ms"][0] == int(pd.Timestamp("2026-11-01", tz="UTC").timestamp() * 1000)
    assert job["volume_profile_history"]["atr_required"] is False


@pytest.mark.parametrize("mode,boost", [("Observe", "none"), ("Backtest", "none"), ("Backtest", "atr_high")])
def test_volume_profile_monthly_gap_outside_required_history_is_ignored(tmp_path, monkeypatch, mode, boost):
    fixture = _volume_profile_history_env(tmp_path, monkeypatch, start="2025-01-01",
                                           gap=(date(2025, 6, 15), 7))
    cases = [dict(setup_variant="open_poc", profile_window="previous_ny_24h",
                  entry_filter_preset="off", reward_risk=1., min_target_distance_pct=None,
                  boost_condition=boost, risk_multiplier=2.0 if boost != "none" else 1.0)]
    job, ledger = _run_volume_profile_job(
        _volume_profile_settings(mode, "2026-11-02", "2026-11-06", pilot=fixture["source"]), cases)
    assert len(ledger) > 0
    assert job["volume_profile_history"]["atr_required"] is (boost == "atr_high" and mode == "Backtest")


@pytest.mark.parametrize("boost,gap_day", [("none", date(2026, 11, 2)), ("none", date(2026, 11, 3)),
                                           ("atr_high", date(2026, 2, 15)), ("atr_high", date(2026, 6, 15))])
def test_volume_profile_monthly_gap_inside_required_history_is_rejected(tmp_path, monkeypatch, boost, gap_day):
    fixture = _volume_profile_history_env(tmp_path, monkeypatch, start="2025-01-01", gap=(gap_day, 7))
    cases = [dict(setup_variant="open_poc", profile_window="previous_ny_24h",
                  entry_filter_preset="off", reward_risk=1., min_target_distance_pct=None,
                  boost_condition=boost, risk_multiplier=2.0 if boost != "none" else 1.0)]
    run_id = research_run.launch_run(
        _volume_profile_settings("Backtest", "2026-11-02", "2026-11-06", pilot=fixture["source"]), cases)
    research_run.worker(run_id)
    job = research_run.read_json(research_run.VP_RUNS / ".jobs" / run_id / "job.json")
    assert job["status"] == "failed"
    assert "Gap or conflicting order" in job["error"]


def test_volume_profile_monthly_atr_history_insufficient_falls_back_like_archive(tmp_path, monkeypatch):
    import pandas as pd

    fixture = _volume_profile_history_env(tmp_path, monkeypatch, start="2026-09-01")
    cases = [dict(setup_variant="open_poc", profile_window="previous_ny_24h",
                  entry_filter_preset="off", reward_risk=1., min_target_distance_pct=None,
                  boost_condition="atr_high", risk_multiplier=2.0)]
    base = _volume_profile_settings("Backtest", "2026-11-02", "2026-11-06")
    _, archive = _run_volume_profile_job({**base, "dataset": fixture["path"].name}, cases)
    job, monthly = _run_volume_profile_job({**base, "pilot": fixture["source"]}, cases)
    fields = ["entry_timestamp_ms", "exit_timestamp_ms", "entry_price", "exit_price", "stop",
              "target", "quantity", "fees", "gross_R", "net_R", "net_pnl",
              "atr_ready", "atr_high", "boost_condition", "actual_risk_fraction"]
    assert len(monthly) > 0
    pd.testing.assert_frame_equal(archive[fields], monthly[fields])
    assert not monthly["atr_ready"].any()
    assert not monthly["boost_condition"].any()
    assert job["snapshot_window_ms"][0] == int(pd.Timestamp("2026-09-01", tz="UTC").timestamp() * 1000)


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
def test_volume_profile_monthly_selector_shows_assets_and_ny_dates(monkeypatch, mode):
    from streamlit.testing.v1 import AppTest
    from model_development import research_gui as gui
    from utils import dataset_store
    assets=[dict(venue="binance",product="usd-m",symbol=symbol,segment="main",backend="monthly",
                 first=1790726400000,last=1796083199891,aggressor_side=True)
            for symbol in ("BTCUSDC","LTCUSDC","INJUSDT")]
    monkeypatch.setattr(dataset_store,"local_assets",lambda root:assets)
    monkeypatch.setattr(gui,"pilot_metadata",lambda source:dict(
        first=assets[0]["first"],last=assets[0]["last"],instrument=source["symbol"],quote="USDC",
        aggressor_side=True,parts=[]))
    app=AppTest.from_string(
        f"from model_development.research_gui import sweep_dataset\n"
        f"sweep_dataset('mean_reversion_by_volume_profile','{mode}','vp-monthly-ui')").run()
    assert not app.exception
    assert app.selectbox(key="vp-monthly-ui-data-source").options==["Katalog bulanan","Arsip Parquet"]
    assert app.selectbox(key="vp-monthly-ui-asset").options==[
        "BTCUSDC \u00b7 terakhir 2026-11","INJUSDT \u00b7 terakhir 2026-11","LTCUSDC \u00b7 terakhir 2026-11"]
    app.selectbox(key="vp-monthly-ui-asset").select("LTCUSDC \u00b7 terakhir 2026-11").run()
    assert not app.exception
    assert any(e.label=="Tanggal mulai" for e in app.date_input)
    assert any("Data tersedia" in e.value for e in app.caption)
    assert not any(e.label=="Dataset dari storage" for e in app.selectbox)
