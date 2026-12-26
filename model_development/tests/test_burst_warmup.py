"""Source-bound warmup: wait causally instead of rejecting a Burst run."""
from datetime import date
from types import SimpleNamespace

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from model_development import research_run
from model_development.models.burst_breakout import strategy

HOUR = 3_600_000
FIRST = int(pd.Timestamp("2026-03-31T10:30:00Z").timestamp() * 1000)
FULL = int(pd.Timestamp("2026-03-31T11:00:00Z").timestamp() * 1000)


def source(tmp_path, hours=50):
    path = tmp_path / "SYNTHUSDT-aggTrades-warmup.parquet"
    stamps, prices, quantities = [FIRST, FULL - 30_000], [100., 101.], [1., 1.]
    for n in range(hours):
        opening = FULL + n * HOUR
        stamps.extend([opening, opening + HOUR - 30_000])
        prices.extend([100. + n, 102. + n * 1.1])
        quantities.extend([float(n + 2)] * 2)
    ids = list(range(len(stamps)))
    pq.write_table(pa.table(dict(timestamp=stamps, price=prices, qty=quantities,
        agg_trade_id=ids, first_trade_id=ids, last_trade_id=ids,
        is_buyer_maker=[False, True] * (len(stamps) // 2))), path, row_group_size=20)
    return path


def settings(mode="Backtest", **kwargs):
    return dict(strategy="burst_breakout", mode=mode, dataset="SYNTHUSDT-aggTrades-warmup.parquet",
        first="2026-03-31", last="2026-04-02", inspection="development", iteration="warmup-test",
        fee_bps=4., id_policy="error", venue="binance", initial_equity=1000., risk_pct=1.,
        leverage=5., quote_risk=10., **kwargs)


def case(lookback=24, **kwargs):
    return dict(mode="profile_burst", setup_variant="b", lookback_hours=lookback,
                risk_exit_hours=24, **kwargs)


def prepare(path, config):
    return strategy.prepare_backtest(SimpleNamespace(input=path, cache_dir=path.parent / "cache",
        id_policy="error", model_config=dict(start_date="2026-03-31",
        end_date="2026-04-02", **config), initial_equity=1000., risk_fraction=.01,
        fee_bps=4., max_leverage=5.))


@pytest.mark.parametrize("lookback", [12, 16, 24])
def test_profile_uses_only_full_source_hours_and_waits_per_case(tmp_path, lookback):
    path = source(tmp_path)
    result = prepare(path, case(lookback))
    entries = [s["entry_eligible_timestamp_ms"] for s in result["signals"]]
    assert entries and entries[0] == FULL + (lookback + 1) * HOUR
    warmup = result["metadata"]["warmup"]
    assert warmup["history_shortfall_ms"] > 0
    assert warmup["first_complete_bar_open_ms"] == FULL
    assert warmup["first_entry_candidate_ms"] == entries[0]
    assert result["start_day"] == date(2026, 3, 31)
    assert result["end_day"] == date(2026, 4, 2)


@pytest.mark.parametrize("mode", ["profile_burst", "body_volume"])
def test_too_short_source_produces_no_candidates_not_an_error(tmp_path, mode):
    path = source(tmp_path, hours=0)
    config = dict(mode=mode, lookback_hours=12)
    result = strategy.prepare_backtest(SimpleNamespace(input=path, cache_dir=tmp_path / "cache",
        id_policy="error", model_config=dict(start_date="2026-03-31", end_date="2026-03-31", **config),
        initial_equity=1000., risk_fraction=.01, fee_bps=4., max_leverage=5.))
    assert result["signals"] == []
    assert result["metadata"]["warmup"]["first_entry_candidate_ms"] is None


def test_existing_available_history_and_future_data_do_not_change_entries(tmp_path):
    path = source(tmp_path)
    initial = prepare(path, case(12))
    later = dict(case(12), start_date="2026-04-02", end_date="2026-04-02")
    request = SimpleNamespace(input=path, cache_dir=tmp_path / "cache", id_policy="error",
        model_config=later, initial_equity=1000., risk_fraction=.01, fee_bps=4., max_leverage=5.)
    result = strategy.prepare_backtest(request)
    boundary = int(pd.Timestamp("2026-04-02", tz="UTC").timestamp() * 1000)
    assert result["signals"] == [s for s in initial["signals"] if s["entry_eligible_timestamp_ms"] >= boundary]
    assert result["metadata"]["warmup"]["history_shortfall_ms"] == 0
    cutoff = FULL + 40 * HOUR
    table = pq.read_table(path).to_pandas()
    # Mutate only prints after a shared cutoff, keeping valid chronology and IDs.
    table.loc[table.timestamp >= cutoff, "price"] *= 10
    changed = tmp_path / "SYNTHUSDT-aggTrades-future.parquet"
    table.to_parquet(changed, index=False)
    changed_signals = prepare(changed, case(12))["signals"]
    assert [s for s in initial["signals"] if s["entry_eligible_timestamp_ms"] <= cutoff] == [
        s for s in changed_signals if s["entry_eligible_timestamp_ms"] <= cutoff]


def test_ema_waits_for_its_own_seed_and_slope(tmp_path):
    path = source(tmp_path, hours=220)
    request = SimpleNamespace(input=path, cache_dir=tmp_path / "cache", id_policy="error",
        model_config=dict(case(24, slope_filter="ema200"), start_date="2026-03-31", end_date="2026-04-09"),
        initial_equity=1000., risk_fraction=.01, fee_bps=4., max_leverage=5.)
    result = strategy.prepare_backtest(request)
    assert result["signals"][0]["entry_eligible_timestamp_ms"] == FULL + 201 * HOUR
    assert result["metadata"]["ema_slope_filter"]["status_counts"]["unavailable"] > 0


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
@pytest.mark.parametrize("monthly", [False, True])
@pytest.mark.parametrize("hours", [0, 50])
def test_cold_start_runs_through_real_worker_and_records_readiness(tmp_path, monkeypatch, mode, monthly, hours):
    path = source(tmp_path, hours=hours)
    monkeypatch.setattr(research_run, "STORAGE", tmp_path)
    monkeypatch.setattr(research_run, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(research_run.subprocess, "Popen", lambda *args, **kwargs: None)
    chosen = settings(mode)
    cases = [case(12), case(24), case(24, flow_entry_confirmation=True, flow_timeframes="5m_10m")]
    if monthly:
        from utils.dataset_store import local_import, Selection
        root = tmp_path / "datasets"
        monkeypatch.setenv("GG_DATASET_ROOT", str(root))
        local_import(root, path, ("binance", "usd-m", "SYNTHUSDT"), "main", Selection("ms"))
        chosen["pilot"] = dict(backend="monthly", venue="binance", product="usd-m", symbol="SYNTHUSDT", segment="main")
    info = research_run.pilot_info(chosen["pilot"]) if monthly else research_run.dataset_info(path.name)
    chosen["last"] = str(pd.Timestamp(info["last"], unit="ms", tz="UTC").date())
    research_run.validate_launch(chosen, cases, info)
    assert research_run.burst_warmup_notice(chosen, cases, info)
    assert research_run.pilot_window(chosen, cases, info) == [info["first"], info["last"] + 1]
    ident = research_run.launch_run(chosen, cases)
    research_run.worker(ident)
    job = research_run.read_json((research_run.RUNS / ".jobs" / ident / "job.json") if hasattr(research_run, "job_directory") else (research_run.JOBS / ident / "job.json"))
    assert job["status"] == "complete", job.get("error")
    receipt = research_run.read_json(research_run.job_output(job) / "run.json")
    assert len(receipt["jobs"]) == 3
    for item in receipt["jobs"]:
        assert item["metadata"]["warmup"]["history_shortfall_ms"] > 0
    assert receipt["jobs"][0]["metadata"]["warmup"]["first_entry_candidate_ms"] == (FULL + 13 * HOUR if hours else None)
    assert receipt["jobs"][1]["metadata"]["warmup"]["first_entry_candidate_ms"] == (FULL + 25 * HOUR if hours else None)
    ledger = pq.read_table(research_run.job_output(job) / "trades.parquet").to_pandas()
    if hours:
        assert len(ledger)
        assert ledger.entry_timestamp_ms.min() >= FULL + 13 * HOUR
    else:
        assert ledger.empty


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
def test_gui_explains_cold_start_and_enables_run_but_rejects_missing_dates(monkeypatch, mode):
    from streamlit.testing.v1 import AppTest
    from model_development import research_gui
    monkeypatch.setattr(research_gui, "run_status", lambda: (None, False))
    code = """
import streamlit as st
from model_development.research_gui import finish_sweep
from model_development.tests.test_burst_warmup import settings, case, FIRST, FULL, HOUR
chosen = settings(st.session_state.get('test-mode', 'Backtest'))
chosen['last'] = st.session_state.get('test-last', chosen['last'])
info = dict(first=FIRST, last=FULL + 50*HOUR - 30_000, instrument='SYNTHUSDT', quote='USDT', aggressor_side=True, path='fixture.parquet')
finish_sweep(chosen, info, {}, {}, lambda *args, **kwargs: ([case(12), case(24)], 0, {}), 'warmup-ui')
"""
    app = AppTest.from_string(code)
    app.session_state["test-mode"] = mode
    app.session_state["warmup-ui-preview"] = True
    app.run()
    assert not app.exception
    assert not app.button(key="warmup-ui-run").proto.disabled
    assert any("Warm-up otomatis" in item.value and "Setiap kombinasi" in item.value for item in app.info)
    app.session_state["test-last"] = "2026-04-03"
    app.run()
    assert not app.exception
    assert app.button(key="warmup-ui-run").proto.disabled
    assert any("2026-04-02 UTC" in item.value and "cakupan" in item.value for item in app.info)
