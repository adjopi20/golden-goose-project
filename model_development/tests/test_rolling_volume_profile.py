from pathlib import Path
import json

import numpy as np

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from model_development.phase_1.observe import main
from model_development.research_storage import read_batch


MODEL = Path(__file__).resolve().parents[1] / "models" / "mean_reversion_with_rolling_volume profile"
HOUR = 3_600_000
DAY = 24*HOUR


def extreme_model(**settings):
    from model_development.phase_1.observe import load_model
    defaults = dict(entry_mode="extreme", lookback_bars=24, stop_mode="attempt_extreme", target_mode="opposite_va")
    return load_model(MODEL / "strategy.py", defaults | settings)


def test_backtest_raw_driver_loss_streak_and_deadline_precedence(tmp_path):
    from model_development.lifecycle import Session
    from model_development.observation_cache import RawPrints
    from model_development.phase_2.backtest import Config
    from model_development.phase_2.stateful import drive_raw
    model = extreme_model(daily_entry_profile="4x")
    lane, = model.submodels
    window = dict(start_ms=0, end_exclusive_ms=DAY, filled=0, net_loss_streak=0,
                  loss_streak_halt=False, blocked_by_limit=0)
    model.daily_windows[0] = window
    rows = [(1,100.),(2,98.),(2,98.),(3,100.),(4,98.),(4,98.),(5,100.)]
    file = tmp_path/"TESTUSDT-aggTrades-streak.parquet"
    pq.write_table(pa.table(dict(
        timestamp=[x[0] for x in rows], price=[x[1] for x in rows],
        agg_trade_id=list(range(1,len(rows)+1)),qty=[1.]*len(rows))),file)
    for ts in (1,3,5):
        model.signals[ts] = dict(setup_id=str(ts), direction="long", stop=99., target=101.,
            feature_as_of_ms=ts, feature_available_at_ms=ts, decision_timestamp_ms=ts,
            entry_eligible_timestamp_ms=ts, expires_at_ms=10, daily_start_ms=0)
    session = Session(model, Config(1000., .01, 4., 10., max_entry_delay_ms=100))
    reader = RawPrints([file])
    try:
        drive_raw(session,reader,[(t,t) for t in (1,3,5)],1,6,
            lambda opening,closing,ts:model.evaluate_prepared(opening,decision_timestamp_ms=ts))
    finally:
        reader.close()
    trades = session.portfolios[lane].trades
    assert len(trades) == 2
    assert window["filled"] == 2 and window["loss_streak_halt"]
    assert window["blocked_by_limit"] == 1 and window["net_loss_streak"] == 2
    assert trades[1]["quantity"] < trades[0]["quantity"]

    # A stop triggered before the deadline executes on the next available print,
    # even when that print is beyond the deadline.
    model = extreme_model()
    model.signals[1] = dict(setup_id="deadline", direction="long", stop=99., target=110.,
        feature_as_of_ms=1, feature_available_at_ms=1, decision_timestamp_ms=1,
        entry_eligible_timestamp_ms=1, expires_at_ms=20)
    original = model.accept_fill
    def accept(*args, **kwargs):
        position = original(*args, **kwargs)
        position["force_exit_timestamp_ms"] = 3
        return position
    model.accept_fill = accept
    pq.write_table(pa.table(dict(timestamp=[1,2,4], price=[100.,98.,97.],
        agg_trade_id=[1,2,3],qty=[1.]*3)),file)
    session = Session(model, Config(1000., .01, 4., 10.))
    reader = RawPrints([file])
    try:
        drive_raw(session,reader,[(1,1)],1,5,
            lambda opening,closing,ts:model.evaluate_prepared(opening,decision_timestamp_ms=ts))
    finally:
        reader.close()
    trade, = session.portfolios[lane].trades
    assert trade["exit_reason"] == "initial_stop_next_print"
    assert trade["exit_timestamp_ms"] == 4


@pytest.mark.parametrize("interval", ["1h", "15m"])
@pytest.mark.parametrize("direction", ["long", "short"])
def test_extreme_backtest_next_print_and_actual_geometry(interval, direction, tmp_path, monkeypatch):
    from indicator import volume_profile
    from model_development.phase_2.backtest import main as backtest
    duration = HOUR if interval == "1h" else HOUR//4
    start = pd.Timestamp("2025-01-10T00:00:00Z")
    boundary = int(start.timestamp()*1000)
    warm = 210
    rows = []
    for i in range(-warm, 0):
        rows.extend([(boundary+i*duration, 90., 1.), (boundary+i*duration+1, 110., 1.)])
    rows.extend([(boundary, 89., 1.), (boundary+1, 92., 1.),
                 (boundary+duration, 92., 1.), (boundary+duration+1, 96., 1.),
                 (boundary+2*duration, 98., 1.), (boundary+2*duration, 99., 1.),
                 (boundary+2*duration+1, 106., 1.), (boundary+2*duration+1, 107., 1.),
                 (boundary+DAY, 100., 1.)])
    raw = pd.DataFrame(rows, columns=["timestamp", "price", "qty"])
    if direction == "short":
        raw["price"] = 200-raw.price
    raw["agg_trade_id"] = range(1, len(raw)+1)
    source = tmp_path/"TESTUSDT-aggTrades-synthetic.parquet"
    raw.to_parquet(source, index=False, row_group_size=7)
    monkeypatch.setattr(volume_profile, "build_basic_volume_profile", lambda *a, **kw:
        dict(val=95., vah=105., poc_price=100., session_low=90., session_high=110.))
    cases = [dict(entry_mode="extreme", lookback_bars=24 if interval=="1h" else 64,
                  calculation_timeframe=interval, target_mode=target, stop_mode=mode,
                  minimum_stop_to_target=1.2, reward_risk=1.5, max_holding_hours=24,
                  daily_entry_profile="4x", ema_slope_filter=False)
             for target in ("poc", "opposite_va")
             for mode in ("attempt_extreme", "attempt_extreme_minimum", "reward_risk")]
    grid = tmp_path/"grid.json"
    grid.write_text(json.dumps({"schema_version":1, "model_cases":cases}))
    output = tmp_path/"backtest"
    backtest(["--batch", "--model", str(MODEL/"strategy.py"), "--input", str(source),
        "--grid-file", str(grid), "--cache-dir", str(tmp_path/"cache"), "--output", str(output),
        "--model-config", json.dumps(dict(start_date="2025-01-10",end_date="2025-01-10")),
        "--initial-equity", "1000", "--risk-fraction", ".01", "--max-leverage", "100",
        "--fee-bps", "5", "--venue", "synthetic", "--product", "linear_quote_margined",
        "--quantity-unit", "TEST", "--pnl-unit", "USDT",
        "--iteration", "ITER-TEST", "--inspection-status", "development"])
    result = read_batch(output/"run.json", verify=True)
    assert result["status"] == "complete" and len(result["jobs"]) == 6
    trades = pd.read_parquet(output/"trades.parquet")
    trades = trades[trades.record_type.eq("closed_trade")]
    assert len(trades) == 6
    assert set(trades.entry_agg_trade_id) == {warm*2+5}
    assert set(trades.exit_agg_trade_id) == {warm*2+8}
    assert set(trades.direction) == {direction}
    for job in result["jobs"]:
        row, = trades[trades.batch_job_id.eq(job["job_id"])].to_dict("records")
        entry = 98. if direction == "long" else 102.
        target = (100. if job["model_config"]["target_mode"] == "poc"
                  else 105. if direction == "long" else 95.)
        distance = abs(target-entry)
        stop_distance = (distance/1.5 if job["model_config"]["stop_mode"] == "reward_risk"
                         else max(9.,1.2*distance) if job["model_config"]["stop_mode"] == "attempt_extreme_minimum"
                         else 9.)
        assert abs(row["entry_price"]-row["stop"]) == pytest.approx(stop_distance)
        assert row["target"] == target
        assert row["initial_risk"] == pytest.approx(10.)
        diagnostics = job["metadata"]["diagnostics"]
        assert diagnostics["exit_counts"]["tp"] == 1
        assert diagnostics["trade_windows"][0]["filled"] == 1
        assert diagnostics["trade_windows"][0]["net_loss_streak"] == 0


@pytest.mark.parametrize("timeframe,interval", [("1h", HOUR), ("15m", HOUR // 4)])
def test_ema_slope_uses_closed_setup_bars_and_reseeds_after_gap(timeframe, interval):
    model = extreme_model(calculation_timeframe=timeframe, ema_slope_filter=True, daily_entry_profile="1x")
    start = 300 * interval
    assert model.config.warmup_start_ms(start) == start - 201 * interval
    offsets = np.arange(-201, 202)
    closes = np.where(offsets < 0, 100 + offsets / 20, 100 - offsets / 20)
    closes[offsets == 0] = np.nan
    bars = pd.DataFrame(dict(open=closes, close=closes, timestamp_ms=start + offsets * interval,
                             end_ms=start + (offsets + 1) * interval))
    model._prepare_ema_slope(bars, start)
    assert list(model.ema_slope_by_end) == [start, start + 202 * interval]

    def attempt(direction, decision, fill, rejection=None):
        lane, = model.submodels
        sign = 1 if direction == "long" else -1
        model.positions.clear()
        window = model.daily_windows[start] = dict(filled=0, loss_streak_halt=False)
        model.pending[lane] = dict(setup_id="ema", direction=direction, stop=100 - sign,
                                   target=100 + sign, daily_start_ms=start, decision_timestamp_ms=decision)
        position = model.accept_fill(lane, price=100, timestamp_ms=fill)
        if rejection:
            assert position is None and window["filled"] == 0
            rejected = model.observation_diagnostics["ema_slope_filter"]["rejected_entries"][-1]
            assert rejected["reason"] == rejection
            assert rejected["ema_feature_as_of_ms"] == decision // interval * interval
        else:
            assert position["stop"] == 100 - sign and position["target"] == 100 + sign
            assert window["filled"] == 1
            assert model.entry_geometry["ema"]["ema200_slope"] * sign > 0

    attempt("long", start - 1, start, "not_ready")
    attempt("long", start, start)
    attempt("short", start, start, "opposite")
    resumed = start + 202 * interval
    attempt("short", resumed - 1, resumed, "not_ready")
    attempt("short", resumed, resumed)
    attempt("long", resumed, resumed, "opposite")
    model._prepare_ema_slope(bars.assign(open=100., close=100.), start)
    attempt("long", start, start, "flat")


@pytest.mark.parametrize("direction", ["long", "short"])
def test_extreme_stop_geometry_and_hourly_atr_at_fill(direction):
    sign = 1 if direction == "long" else -1
    for mode, config, structural, atr, accepted, expected in [
        ("attempt_extreme_minimum", {}, 1., 2., True, 2.4),
        ("attempt_extreme_minimum", {}, 3., 2., True, 3.),
        ("attempt_extreme_minimum", {}, 1., 1., False, None),
        ("attempt_extreme_minimum", {}, 1., None, False, None),
        ("attempt_extreme_minimum", {}, -1., 2., False, None),
        ("attempt_extreme", {"min_extreme_stop_to_target": 1.2}, 2.39, 2., False, None),
        ("attempt_extreme", {"min_extreme_stop_to_target": 1.2}, 2.4, 2., True, 2.4),
        ("reward_risk", {"reward_risk": 5/6}, 3., 2., True, 2.4),
        ("attempt_extreme", {}, 1.5, 2., False, None),
        ("attempt_extreme_minimum", dict(minimum_stop_to_target=.8, tp_atr_band="off", sl_atr_band="1+"),
         1., 1.5, True, 1.6),
        ("attempt_extreme_minimum", dict(minimum_stop_to_target=.8, sl_atr_band="1+"), 1., 2., False, None),
        ("attempt_extreme_minimum", dict(minimum_stop_to_target=.8, sl_atr_band="1+"), 2., 2., True, 2.),
        ("attempt_extreme_minimum", dict(minimum_stop_to_target=.8, sl_atr_band="1+"), 5., 2., True, 5.),
        ("attempt_extreme_minimum", dict(minimum_stop_to_target=.8), 4., 2., False, None),
        ("attempt_extreme_minimum", dict(tp_atr_band="off", sl_atr_band="1+"), 5., None, False, None),
        ("attempt_extreme", dict(tp_atr_band="0.5-1.5", sl_atr_band="off"), 2., 4., True, 2.),
        ("attempt_extreme", dict(tp_atr_band="0.5-1.5", sl_atr_band="off"), 2., 1.5, True, 2.),
        ("attempt_extreme", dict(tp_atr_band="0.5-1.5", sl_atr_band="off"), 2., 2/1.5, False, None),
        ("attempt_extreme", dict(tp_atr_band="0.5-2", sl_atr_band="off"), 2., 4.01, False, None),
        ("attempt_extreme", dict(tp_atr_band="0.5-2", sl_atr_band="off"), 2., 2/1.5, True, 2.),
        ("attempt_extreme", dict(tp_atr_band="0.5-2", sl_atr_band="off"), 2., 1., False, None),
        ("reward_risk", dict(reward_risk=1.2, tp_atr_band="0.5-3", sl_atr_band="off"), 9., 4., True, 2/1.2),
        ("reward_risk", dict(reward_risk=1.2, tp_atr_band="0.5-3", sl_atr_band="off"), 9., .8, True, 2/1.2),
        ("reward_risk", dict(reward_risk=1.2, tp_atr_band="0.5-3", sl_atr_band="off"), 9., 2/3, False, None),
    ]:
        defaults = dict(minimum_stop_to_target=1.2, tp_atr_band="1-2", sl_atr_band="1-2")
        model = extreme_model(stop_mode=mode, calculation_timeframe="15m", max_holding_hours=24,
                              daily_entry_profile="4x", **(defaults | config))
        start = 2 * DAY
        assert model.config.warmup_start_ms(start) == start - DAY
        fill = start + HOUR // 4 + 5
        model.distance_atr = {start + HOUR: 100.}
        if atr is not None:
            model.distance_atr[start] = atr
        lane, = model.submodels
        model.daily_windows[start] = dict(filled=0, loss_streak_halt=False)
        model.pending[lane] = dict(setup_id="distance", direction=direction, stop=100.-sign*structural,
                                   target=100.+sign*2., daily_start_ms=start)
        position = model.accept_fill(lane, price=100., timestamp_ms=fill)
        assert model.daily_windows[start]["filled"] == int(accepted)
        if accepted:
            assert position["stop"] == pytest.approx(100.-sign*expected)
            assert position["force_exit_timestamp_ms"] == fill + DAY
            assert model.entry_geometry["distance"]["atr_available_at_ms"] == start
        else:
            assert position is None and not model.positions


def test_observe_hourly_atr_filters_and_holding_from_fill(tmp_path, monkeypatch):
    from indicator import volume_profile

    start = pd.Timestamp("2025-01-20T00:00:00Z")
    boundary = int(start.timestamp()*1000)
    bar = HOUR//4
    entry = boundary + bar
    end = boundary + 2*DAY + HOUR
    rows = []
    for offset in range(-96, 4*49):
        timestamp = boundary + offset*bar
        prices = [95., 105., 100.] if offset < 0 else [100.]
        if offset == 0:
            prices = [90., 94., 102., 104.]
        if timestamp == entry + 2*DAY:
            prices = [112., 111.5]
        rows.extend((timestamp+i, price, 1.) for i, price in enumerate(prices))
    rows.append((end, 100., 1.))
    raw = pd.DataFrame(rows, columns=["timestamp", "price", "qty"])
    raw["agg_trade_id"] = range(1, len(raw)+1)
    source = tmp_path / "TESTUSDT-aggTrades-holding.parquet"
    raw.to_parquet(source, index=False, row_group_size=23)
    monkeypatch.setattr(volume_profile, "build_basic_volume_profile", lambda *a, **kw:
        dict(val=95., vah=115., poc_price=112., session_low=93., session_high=115.))
    grid = tmp_path / "grid.json"
    base = dict(entry_mode="extreme", target_mode="poc", calculation_timeframe="15m", lookback_bars=64,
                stop_mode="attempt_extreme_minimum", minimum_stop_to_target=1.2, max_fee_tp=.25)
    grid.write_text(json.dumps([dict(base, tp_atr_band="1-2", max_holding_hours=h) for h in (24, 48, None)]
                               + [dict(base, tp_atr_band="0.5-1", max_holding_hours=24)]))
    output = tmp_path / "result"
    main(["--batch", "--model", str(MODEL/"strategy.py"), "--input", str(source), "--grid-file", str(grid),
          "--cache-dir", str(tmp_path/"cache"), "--start", start.isoformat(),
          "--end", (start + pd.Timedelta(hours=49)).isoformat(), "--risk", "1", "--venue", "synthetic",
          "--iteration", "ITER-014", "--inspection-status", "development", "--output", str(output)])
    receipt = read_batch(output/"run.json", verify=True)
    trades = pd.read_parquet(output/"trades.parquet")
    for index, job in enumerate(receipt["jobs"]):
        diag = job["diagnostics"]
        assert diag["entry_geometry"]["atr_timeframe"] == "1h"
        assert diag["prepared_setup_cache"]["reused"] == (index > 0)
        rows = trades[(trades.record_type == "closed_trade") & (trades.configuration_id == job["configuration_id"])]
        if index == 3:
            assert rows.empty and diag["tp_atr_filter"]["rejected"] == 1
            continue
        row, = rows.to_dict("records")
        assert row["entry_timestamp_ms"] == entry
        assert row["stop"] == pytest.approx(85.6)
        snapshot, = diag["entry_geometry"]["entries"]
        assert snapshot["atr_available_at_ms"] == boundary
        assert 1 <= snapshot["tp_distance_atr"] < 2
        hours = job["configuration"]["max_holding_hours"]
        if hours is not None:
            assert row["exit_timestamp_ms"] == entry + hours*HOUR
            assert row["exit_reason"] == "time_exit_next_print"
            assert diag["exit_counts"] == dict(tp=0, sl=0, time=1, open=0)
        else:
            assert row["exit_timestamp_ms"] == entry + 2*DAY + 1
            assert row["exit_reason"] == "fixed_target_next_print"

def test_empty_15m_candle_preserves_clock_and_existing_position(tmp_path, monkeypatch):
    from indicator import volume_profile
    from model_development.observation_cache import aggregate_candles, candle_cache
    duration = HOUR//4
    start = pd.Timestamp("2025-01-10T00:00:00Z")
    boundary = int(start.timestamp()*1000)
    rows = []
    # Gap at bar 4. Exactly 64 complete bars later the profile is eligible again at bar 69.
    for offset in range(-64, 75):
        if offset == 4:
            continue
        prices = [90., 110., 100.]
        if offset == 0:
            prices = [89., 92.]
        elif offset == 1:
            prices = [92., 96., 97.]
        elif offset in (2, 3):
            prices = [98., 99.]
        elif offset == 5:
            prices = [110., 109.]
        elif offset == 69:
            prices = [89., 92.]
        elif offset == 70:
            prices = [92., 96., 97.]
        elif offset == 71:
            prices = [98., 106., 107.]
        rows.extend((boundary+offset*duration+i, price, 1.) for i, price in enumerate(prices))
    raw = pd.DataFrame(rows, columns=["timestamp","price","qty"])
    raw["agg_trade_id"] = range(1, len(raw)+1)
    source = tmp_path/"TESTUSDT-aggTrades-gap.parquet"
    raw.to_parquet(source, index=False, row_group_size=13)
    monkeypatch.setattr(volume_profile, "build_basic_volume_profile", lambda *a, **kw:
        dict(val=95., vah=105., poc_price=100., session_low=90., session_high=110.))
    minutes, _ = candle_cache([source], tmp_path/"candles")
    with pytest.raises(ValueError, match="No observed prices"):
        aggregate_candles(minutes, "15m", boundary, boundary+74*duration)
    grid = tmp_path/"grid.json"
    grid.write_text(json.dumps([dict(entry_mode="extreme", lookback_bars=64,
        calculation_timeframe="15m", target_mode="opposite_va", stop_mode="attempt_extreme",
        daily_entry_profile="unlimited")]))
    args = ["--batch","--model",str(MODEL/"strategy.py"),"--input",str(source),
            "--grid-file",str(grid),"--cache-dir",str(tmp_path/"cache"),
            "--start",start.isoformat(),"--end",(start+pd.Timedelta(milliseconds=74*duration)).isoformat(),
            "--risk","1","--venue","synthetic","--iteration","ITER-013",
            "--inspection-status","development","--output"]
    for name in ("cold", "warm"):
        output = tmp_path/name
        main([*args,str(output)])
        receipt = read_batch(output/"run.json", verify=True)
        assert receipt["status"] == "complete"
        job, = receipt["jobs"]
        quality = job["diagnostics"]["data_quality"]
        assert quality["empty_candles"][0]["start_ms"] == boundary+4*duration
        block, = quality["entry_blocked_intervals"]
        assert (block["start_ms"],block["end_exclusive_ms"]) == (boundary+4*duration,boundary+69*duration)
        t = pd.read_parquet(output/"trades.parquet")
        t = t[t.record_type=="closed_trade"]
        assert not ((t.entry_timestamp_ms>=boundary+4*duration)&(t.entry_timestamp_ms<boundary+69*duration)).any()
        first = t.iloc[0]
        assert first.entry_timestamp_ms == boundary+2*duration
        assert first.exit_timestamp_ms == boundary+5*duration+1
        entries = job["diagnostics"]["entry_geometry"]["entries"]
        assert any(e["entry_timestamp_ms"] >= boundary+69*duration for e in entries)
        if name == "cold":
            original = t.drop(columns="run_id").reset_index(drop=True)
        else:
            assert job["diagnostics"]["prepared_setup_cache"]["reused"]
            pd.testing.assert_frame_equal(original,t.drop(columns="run_id").reset_index(drop=True))


def test_daily_atr_reseeds_after_an_empty_day():
    model = extreme_model(atr_filter="p15_p85")
    minutes = daily_minutes(np.full(71, 2.)).drop(index=29)
    model._prepare_atr_filter(minutes, start_ms=29*DAY, as_of_ms=71*DAY)
    assert 29*DAY in model.atr_by_day
    assert not any(day*DAY in model.atr_by_day for day in range(30,59))
    assert 59*DAY in model.atr_by_day


def daily_minutes(ranges):
    ranges = np.asarray(ranges, dtype=float)
    return pd.DataFrame(dict(timestamp_ms=np.arange(len(ranges))*DAY,
        open=np.full(len(ranges),100.), high=100.+ranges/2, low=100.-ranges/2,
        close=np.full(len(ranges),100.), volume=np.ones(len(ranges))))


@pytest.mark.parametrize("rising", [True, False])
def test_atr_uses_previous_14_values_and_is_future_invariant(rising):
    from indicator.research.atr import average_true_range
    ranges = np.arange(1.,43.)
    minutes = daily_minutes(ranges if rising else ranges[::-1])
    model = extreme_model(atr_filter="p15_p85")
    model._prepare_atr_filter(minutes, start_ms=29*DAY, as_of_ms=42*DAY)
    snapshot = model.atr_by_day[29*DAY]
    atr = average_true_range(minutes.high, minutes.low, minutes.close, window=14)
    assert snapshot["atr"] == atr.iloc[28]
    assert snapshot["lower"] == pytest.approx(atr.iloc[14:28].quantile(.15))
    assert snapshot["upper"] == pytest.approx(atr.iloc[14:28].quantile(.85))
    assert snapshot["reference_start_ms"] == 14*DAY
    assert snapshot["reference_end_exclusive_ms"] == 28*DAY
    assert snapshot["atr"] > snapshot["upper"] if rising else snapshot["atr"] < snapshot["lower"]
    model.pending["rolling_volume_profile"] = dict(setup_id="computed-atr", direction="long", target=102., stop=99.)
    assert model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=29*DAY+HOUR) is None
    rejected = model.observation_diagnostics["atr_filter"]["rejected_entries"][0]
    assert rejected["reason"] == ("high" if rising else "low")
    minutes.loc[29:, "high"] = 1000.
    model._prepare_atr_filter(minutes, start_ms=29*DAY, as_of_ms=29*DAY+HOUR)
    assert model.atr_by_day[29*DAY] == snapshot
    assert len(model.atr_by_day) == 1


@pytest.mark.parametrize("value,allowed", [(1.,False),(2.,True),(3.,True),(4.,True),(5.,False),(None,False)])
def test_atr_band_and_missing_snapshot_do_not_consume_quota(value, allowed):
    model = extreme_model(atr_filter="p15_p85", daily_entry_profile="1x")
    model._prepare_atr_filter(daily_minutes(np.full(29, 2.)), start_ms=29*DAY, as_of_ms=29*DAY)
    if value is None:
        model.atr_by_day.clear()
    else:
        model.atr_by_day[29*DAY].update(atr=value, lower=2., upper=4.)
    model.daily_windows[0] = dict(filled=0, loss_streak_halt=False)
    model.pending["rolling_volume_profile"] = dict(setup_id="atr", direction="long",
        target=102., stop=99., daily_start_ms=0)
    position = model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=29*DAY+HOUR)
    assert (position is not None) == allowed
    assert model.daily_windows[0]["filled"] == int(allowed)
    assert model.observation_diagnostics["atr_filter"]["rejected"] == int(not allowed)


def test_atr_warmup_and_invalid_setting():
    model = extreme_model(atr_filter="p15_p85", calculation_timeframe="15m")
    start = pd.Timestamp("2025-01-30T12:00:00Z")
    ms = int(start.timestamp()*1000)
    window = model.prepare_observation_window(start, start+pd.Timedelta(hours=1),0,ms+2*HOUR)
    assert window["warmup_start_ms"] == int(start.normalize().timestamp()*1000)-29*DAY
    with pytest.raises(ValueError, match="ATR filter"):
        extreme_model(atr_filter="invalid")


@pytest.mark.parametrize("cap,allowed", [(None, True), (.05, False), (.10, True), (.20, True)])
@pytest.mark.parametrize("direction", ["long", "short"])
def test_fee_filter_at_actual_fill_and_does_not_consume_quota(cap, allowed, direction):
    model = extreme_model(max_fee_r=cap, daily_entry_profile="1x")
    model.configure_execution(entry_fee_bps=4., exit_fee_bps=4.)
    model.daily_windows[0] = dict(filled=0, loss_streak_halt=False)
    signal = dict(setup_id="fee-test", direction=direction, stop=99. if direction=="long" else 101.,
                  target=102. if direction=="long" else 98., daily_start_ms=0)
    model.pending["rolling_volume_profile"] = signal
    position = model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=1)
    assert (position is not None) == allowed
    assert model.daily_windows[0]["filled"] == int(allowed)
    if cap is not None:
        audit = model.observation_diagnostics["fee_filter"]
        assert audit["evaluated"] == 1 and audit["rejected"] == int(not allowed)
        if not allowed:
            assert audit["rejected_entries"][0]["estimated_fee_r"] == pytest.approx(.08)
            signal["stop"] = 98. if direction=="long" else 102.
            model.pending["rolling_volume_profile"] = signal
            assert model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=2)
            assert model.daily_windows[0]["filled"] == 1


@pytest.mark.parametrize("direction", ["long", "short"])
def test_fee_filter_equality_and_actual_reward_risk_stop(direction):
    from dataclasses import replace
    model = extreme_model(max_fee_r=.05)
    model.config = replace(model.config, stop_mode="reward_risk", reward_risk=1.5)
    model.configure_execution(entry_fee_bps=3., exit_fee_bps=5.)
    sign = 1 if direction=="long" else -1
    model.pending["rolling_volume_profile"] = dict(setup_id="boundary", direction=direction,
        target=100.+sign*2.4, stop=100.-sign*.01)
    position = model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=1)
    assert position and position["stop"] == pytest.approx(100.-sign*1.6)


def test_fee_filter_requires_runner_rates_and_accepts_zero_fees():
    model = extreme_model(max_fee_r=0.)
    signal = dict(setup_id="fees", direction="long", target=102., stop=99.)
    model.pending["rolling_volume_profile"] = signal
    with pytest.raises(ValueError, match="execution fee rates"):
        model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=1)
    model.configure_execution(entry_fee_bps=0., exit_fee_bps=0.)
    model.pending["rolling_volume_profile"] = signal
    assert model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=2)


@pytest.mark.parametrize("cap", [-1., float("nan"), float("inf"), True])
def test_fee_filter_invalid_threshold(cap):
    with pytest.raises(ValueError, match="Maximum fee/R"):
        extreme_model(max_fee_r=cap)


@pytest.mark.parametrize("direction,cap,allowed", [
    ("long", None, True), ("long", .10, False), ("short", .10, False),
    ("long", .15, True), ("short", .15, True),
])
def test_fee_tp_uses_final_target_and_preserves_quota(direction, cap, allowed):
    model = extreme_model(max_fee_tp=cap, max_fee_r=.05, daily_entry_profile="1x")
    model.configure_execution(entry_fee_bps=3., exit_fee_bps=9.)
    model.daily_windows[0] = dict(filled=0, loss_streak_halt=False)
    sign = 1 if direction == "long" else -1
    target = 100. + sign
    signal = dict(setup_id="fee-tp", direction=direction, target=target, stop=100.-sign*4.,
                  daily_start_ms=0)
    model.pending["rolling_volume_profile"] = signal
    result = model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=1)
    assert (result is not None) == allowed
    assert model.daily_windows[0]["filled"] == int(allowed)
    expected = (3*100 + 9*target)/10000
    if allowed:
        assert result["target"] == target and result["stop"] == signal["stop"]
        assert model.entry_geometry["fee-tp"]["estimated_fee_tp"] == pytest.approx(expected)
    else:
        audit = model.observation_diagnostics["fee_tp_filter"]
        assert audit["rejected"] == 1 and audit["evaluated"] == 1
        assert audit["rejected_entries"][0]["estimated_fee_tp"] == pytest.approx(expected)
        assert model.daily_windows[0]["blocked_by_fee_tp"] == 1
        model.pending["rolling_volume_profile"] = dict(signal, target=100.+sign*2.)
        assert model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=2)
        assert model.daily_windows[0]["filled"] == 1


def test_fee_tp_equality_on_historical_target_and_zero_fees():
    from model_development.phase_1.observe import load_model
    model = load_model(MODEL/"strategy.py", dict(max_fee_tp=.10, target_mode="1r"))
    signal = dict(setup_id="fee-tp-1r", direction="long", target=101., stop=95.)
    model.pending["rolling_volume_profile"] = signal
    with pytest.raises(ValueError, match="fee/TP requires execution fee"):
        model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=1)
    model.configure_execution(entry_fee_bps=50., exit_fee_bps=0.)
    model.pending["rolling_volume_profile"] = signal
    result = model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=2)
    assert result["target"] == 105.
    assert model.entry_geometry["fee-tp-1r"]["estimated_fee_tp"] == pytest.approx(.10)
    assert model.observation_diagnostics["fee_tp_filter"]["rejected"] == 0
    model.configure_execution(entry_fee_bps=0., exit_fee_bps=0.)
    model.pending["rolling_volume_profile"] = signal
    assert model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=3)
    assert model.entry_geometry["fee-tp-1r"]["estimated_fee_tp"] == 0.


@pytest.mark.parametrize("cap", [-.1, 1.1, float("nan"), float("inf"), True, "10%"])
def test_fee_tp_rejects_invalid_threshold(cap):
    with pytest.raises(ValueError, match="Maximum fee/TP"):
        extreme_model(max_fee_tp=cap)


@pytest.mark.parametrize("threshold", [None, 1., 1/1.2, 1/1.5, .5, .4, 1.5])
@pytest.mark.parametrize("actual", [.39, .4, .49, .5, 1/1.5, 1/1.2, 1., 1.5, 2.])
@pytest.mark.parametrize("direction", ["long", "short"])
def test_actual_reward_risk_filter_and_fill_quota(threshold, actual, direction):
    model = extreme_model(min_reward_risk=threshold, daily_entry_profile="1x")
    model.daily_windows[0] = dict(filled=0, loss_streak_halt=False)
    sign = 1 if direction == "long" else -1
    signal = dict(setup_id="ratio", direction=direction, target=100.+sign*actual,
                  stop=100.-sign, daily_start_ms=0)
    model.pending["rolling_volume_profile"] = signal
    position = model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=1)
    allowed = threshold is None or actual >= threshold
    assert (position is not None) == allowed
    assert model.daily_windows[0]["filled"] == int(allowed)
    if position:
        assert position["target"] == signal["target"] and position["stop"] == signal["stop"]
    if threshold is None:
        assert "reward_risk_filter" not in model.observation_diagnostics
    else:
        audit = model.observation_diagnostics["reward_risk_filter"]
        assert audit["evaluated"] == 1 and audit["rejected"] == int(not allowed)
        if not allowed:
            assert audit["rejected_entries"][0]["actual_reward_risk"] == pytest.approx(actual)
            assert model.daily_windows[0]["blocked_by_reward_risk"] == 1
            assert not model.positions and not model.pending
            model.pending["rolling_volume_profile"] = dict(signal, target=100.+sign*2.)
            assert model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=2)
            assert model.daily_windows[0]["filled"] == 1


@pytest.mark.parametrize("direction", ["long", "short"])
def test_ratio_filter_resolves_reward_risk_stop_before_filter_and_fee(direction):
    from dataclasses import replace
    model = extreme_model(min_reward_risk=1.5, max_fee_r=.05)
    model.config = replace(model.config, stop_mode="reward_risk", reward_risk=1.5)
    model.configure_execution(entry_fee_bps=3., exit_fee_bps=5.)
    sign = 1 if direction == "long" else -1
    model.pending["rolling_volume_profile"] = dict(setup_id="resolved-stop", direction=direction,
        target=100.+sign*2.4, stop=100.-sign*.01)
    position = model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=1)
    assert position and position["stop"] == pytest.approx(100.-sign*1.6)
    assert model.observation_diagnostics["reward_risk_filter"]["rejected"] == 0
    assert model.observation_diagnostics["fee_filter"]["rejected"] == 0


def test_ratio_filter_uses_actual_fill_and_historical_target():
    from dataclasses import replace
    from model_development.phase_1.observe import load_model
    model = load_model(MODEL/"strategy.py", dict(min_reward_risk=1.5))
    # Signal would have 2:1 at 100, but an actual fill at 101 has only 0.5:1.
    model.pending["rolling_volume_profile"] = dict(setup_id="fill", direction="long", target=102., stop=99.)
    assert model.accept_fill("rolling_volume_profile", price=101., timestamp_ms=1) is None
    assert model.observation_diagnostics["reward_risk_filter"]["rejected_entries"][0]["actual_reward_risk"] == .5
    model.config = replace(model.config, target_mode="1r", min_reward_risk=1.5)
    model.pending["rolling_volume_profile"] = dict(setup_id="historical", direction="long", target=102., stop=99.)
    assert model.accept_fill("rolling_volume_profile", price=100., timestamp_ms=2) is None
    audit = model.observation_diagnostics["reward_risk_filter"]["rejected_entries"][-1]
    assert audit["target"] == 101. and audit["actual_reward_risk"] == 1.


@pytest.mark.parametrize("threshold", [0., -1., float("nan"), float("inf"), True, "1.5"])
def test_invalid_min_reward_risk(threshold):
    with pytest.raises(ValueError, match="Minimum reward/risk"):
        extreme_model(min_reward_risk=threshold)


def extreme_bar(model, opening, prices, *, previous=100., profile=None, stamps=None, first_id=1):
    profile = profile or dict(val=95., vah=105., poc_price=100., session_low=90., session_high=110.)
    stamps = np.array(stamps if stamps is not None else np.arange(len(prices))+opening)
    model._schedule_extreme(opening, profile, previous, stamps, np.array(prices),
                            np.arange(first_id, first_id+len(prices)))


@pytest.mark.parametrize("direction", ["long", "short"])
def test_extreme_close_route_uses_entry_profile_and_attempt_extreme(direction):
    model = extreme_model()
    prices = [89., 88., 96.] if direction == "long" else [111., 112., 104.]
    extreme_bar(model, 0, prices)
    assert not model.signals
    updated = dict(val=94., vah=106., poc_price=101., session_low=88., session_high=112.)
    extreme_bar(model, HOUR, [97., 98.] if direction == "long" else [103., 102.],
                previous=prices[-1], profile=updated, first_id=4)
    signal = model.signals[(HOUR, 4)]
    assert signal["target"] == (106. if direction == "long" else 94.)
    assert signal["stop"] == (88. if direction == "long" else 112.)
    assert signal["feature_as_of_ms"] == HOUR


def test_extreme_later_crossing_waits_for_close_and_next_bar():
    model = extreme_model()
    extreme_bar(model, 0, [89., 92.])
    # Moving VAL below stationary price cannot confirm a crossing.
    updated = dict(val=91., vah=105., poc_price=100., session_low=89., session_high=110.)
    extreme_bar(model, HOUR, [92., 93.], previous=92., profile=updated, first_id=3)
    assert not model.signals
    extreme_bar(model, 2*HOUR, [90., 92., 93.], previous=93., profile=updated,
                stamps=[2*HOUR, 2*HOUR+1, 2*HOUR+1], first_id=5)
    assert not model.signals
    extreme_bar(model, 3*HOUR, [94., 95.], previous=93., profile=updated,
                stamps=[3*HOUR, 3*HOUR], first_id=8)
    signal = model.signals[(3*HOUR, 8)]
    assert signal["decision_timestamp_ms"] == 3*HOUR
    assert signal["entry_agg_trade_id"] == 8
    assert signal["stop"] == 89.


def test_extreme_expiry_follows_trigger_bar_without_refresh_on_repeat():
    model = extreme_model(calculation_timeframe="15m")
    extreme_bar(model, 0, [89., 92.])
    expiry = model.extreme_candidate["expires_at_ms"]
    assert expiry == 25*900000
    extreme_bar(model, 900000, [88., 92.], first_id=3)
    assert model.extreme_candidate["expires_at_ms"] == expiry
    extreme_bar(model, expiry, [96., 97.], previous=92., first_id=5)
    assert not model.signals and model.extreme_candidate is None


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize("confirmation", [[97., 94., 96.], [96., 94., 96.], [90., 96., 94.]])
def test_extreme_rejects_wrong_body_doji_and_close_outside_va(direction, confirmation):
    model = extreme_model()
    mirror = lambda values: [200.-v for v in values] if direction == "short" else values
    extreme_bar(model, 0, mirror([89., 92.]))
    extreme_bar(model, HOUR, mirror(confirmation), previous=mirror([92.])[0], first_id=3)
    extreme_bar(model, 2*HOUR, mirror([97.]), previous=mirror([confirmation[-1]])[0], first_id=6)
    assert not model.signals


def test_extreme_qualifying_candle_needs_prior_extreme_and_real_crossing():
    model = extreme_model()
    extreme_bar(model, 0, [94., 96.])
    extreme_bar(model, HOUR, [97.], previous=96., first_id=3)
    assert not model.signals and model.extreme_candidate is None


def test_extreme_confirmation_at_expiry_cannot_fill():
    model = extreme_model()
    extreme_bar(model, 0, [89., 92.])
    expiry = model.extreme_candidate["expires_at_ms"]
    extreme_bar(model, expiry-HOUR, [92., 96.], previous=92., first_id=3)
    assert model.extreme_candidate["close_confirmed"]
    extreme_bar(model, expiry, [97.], previous=96., first_id=5)
    assert not model.signals and model.extreme_candidate is None


def test_extreme_opposite_test_replaces_candidate_and_poc_can_be_rejected():
    model = extreme_model()
    extreme_bar(model, 0, [109., 89., 111., 104.])
    assert model.extreme_candidate["direction"] == "short"
    assert model.extreme_candidate["low"] == 104.
    extreme_bar(model, HOUR, [103.], previous=104., first_id=5)
    key = (HOUR, 5)
    model.evaluate_prepared(key, decision_timestamp_ms=HOUR)
    assert model.accept_fill("rolling_volume_profile", price=103., timestamp_ms=HOUR)["target"] == 95.
    from dataclasses import replace
    model = extreme_model()
    model.config = replace(model.config, target_mode="poc", stop_mode="reward_risk", reward_risk=1.5)
    extreme_bar(model, 0, [89., 96.])
    extreme_bar(model, HOUR, [101.], previous=96., first_id=3)
    model.evaluate_prepared((HOUR, 3), decision_timestamp_ms=HOUR)
    assert model.accept_fill("rolling_volume_profile", price=101., timestamp_ms=HOUR) is None


@pytest.mark.parametrize("interval", ["1h", "15m"])
def test_extreme_raw_runner_fills_first_trade_after_confirmation_candle(interval, tmp_path, monkeypatch):
    from indicator import volume_profile
    duration = HOUR if interval == "1h" else HOUR//4
    start = pd.Timestamp("2025-01-10T00:00:00Z")
    boundary = int(start.timestamp()*1000)
    rows = []
    warmup_bars = 30*DAY//duration
    for offset in range(-warmup_bars, 0):
        rows.extend([(boundary+offset*duration, 90., 1.),
                     (boundary+offset*duration+1, 110., 1.)])
    rows.extend([(boundary, 89., 1.), (boundary+1, 92., 1.),
                 (boundary+duration, 92., 1.), (boundary+duration+1, 96., 1.),
                 (boundary+duration+1, 97., 1.), (boundary+2*duration, 98., 1.),
                 (boundary+2*duration, 99., 1.), (boundary+2*duration+1, 106., 1.),
                 (boundary+2*duration+2, 107., 1.), (boundary+3*duration, 100., 1.)])
    raw = pd.DataFrame(rows, columns=["timestamp", "price", "qty"])
    raw["agg_trade_id"] = range(1, len(raw)+1)
    source = tmp_path/"TESTUSDT-aggTrades-synthetic.parquet"
    raw.to_parquet(source, index=False, row_group_size=7)
    monkeypatch.setattr(volume_profile, "build_basic_volume_profile", lambda *a, **kw:
        dict(val=95., vah=105., poc_price=100., session_low=90., session_high=110.))
    grid = tmp_path/"grid.json"
    cases = [dict(entry_mode="extreme", lookback_bars=64 if interval == "15m" else 24,
        calculation_timeframe=interval, target_mode="opposite_va", stop_mode="reward_risk",
        reward_risk=1.5, daily_entry_profile="unlimited", max_fee_r=cap, atr_filter=atr,
        min_reward_risk=minimum)
        for cap in [None,.05,.1,.2] for atr in ["off","p15_p85"] for minimum in [None,1.5,2.]]
    cases.extend([dict(cases[0], max_fee_tp=.05), dict(cases[0], max_fee_tp=.10)])
    grid.write_text(json.dumps(cases))
    output = tmp_path/"runs"/"extreme"
    args = ["--batch", "--model", str(MODEL/"strategy.py"), "--input", str(source),
          "--grid-file", str(grid), "--cache-dir", str(tmp_path/"cache"),
          "--start", start.isoformat(), "--end", (start+pd.Timedelta(milliseconds=3*duration)).isoformat(),
          "--risk", "10", "--venue", "synthetic", "--iteration", "ITER-006",
          "--entry-fee-bps", "4", "--exit-fee-bps", "40",
          "--inspection-status", "development", "--output", str(output)]
    main(args)
    ledger = pd.read_parquet(output/"trades.parquet")
    trades = ledger[ledger.record_type == "closed_trade"]
    assert len(trades) == 13
    receipt = read_batch(output/"run.json", include_plan=True, verify=True)
    rejected, = [j for j in receipt["jobs"] if j["configuration"]["max_fee_r"] == .05
                 and j["configuration"]["atr_filter"] == "p15_p85"
                 and j["configuration"]["min_reward_risk"] is None]
    assert rejected["counts"]["closed_trades"] == 0
    assert rejected["diagnostics"]["fee_filter"]["rejected"] == 1
    assert rejected["diagnostics"]["fee_filter"]["exit_fee_bps"] == 40.
    assert rejected["diagnostics"]["fee_filter"]["rejected_entries"][0]["estimated_fee_r"] == pytest.approx(.0924)
    assert rejected["diagnostics"]["atr_filter"]["evaluated"] == 1
    assert rejected["diagnostics"]["atr_filter"]["rejected"] == 0
    assert rejected["diagnostics"]["atr_filter"]["snapshots"][0]["atr"] == pytest.approx(20.)
    fee_tp_cases = {j["configuration"]["max_fee_tp"]: j for j in receipt["jobs"]
                    if j["configuration"]["max_fee_tp"] is not None}
    assert fee_tp_cases[.05]["counts"]["closed_trades"] == 0
    assert fee_tp_cases[.10]["counts"]["closed_trades"] == 1
    assert fee_tp_cases[.05]["diagnostics"]["fee_tp_filter"]["rejected_entries"][0]["estimated_fee_tp"] == pytest.approx(
        (98*4+105*40)/10000/7)
    assert all(j["diagnostics"]["prepared_setup_cache"]["reused"] for j in fee_tp_cases.values())
    for job in receipt["jobs"]:
        if job["configuration"]["min_reward_risk"] == 2.:
            assert job["counts"]["closed_trades"] == 0
            assert job["diagnostics"]["reward_risk_filter"]["rejected"] == 1
            assert job["diagnostics"]["reward_risk_filter"]["rejected_entries"][0]["actual_reward_risk"] == pytest.approx(1.5)
    trade = trades.iloc[0].to_dict()
    assert trade["entry_price"] == 98.
    assert trade["entry_agg_trade_id"] == warmup_bars*2+6
    assert trade["decision_timestamp_ms"] == boundary+2*duration
    assert trade["entry_timestamp_ms"] == boundary+2*duration
    assert trade["target"] == 105.
    assert trade["stop"] == pytest.approx(98.-7./1.5)
    assert trade["exit_price"] == 107.
    job = next(j for j in receipt["jobs"] if j["configuration_id"] == trade["configuration_id"])
    geometry = job["diagnostics"]["entry_geometry"]
    assert geometry["atr_timeframe"] == interval
    entry, = geometry["entries"]
    last_atr = ((20*13+21)/14*13+5)/14
    assert entry["atr"] == pytest.approx(last_atr)
    assert entry["atr_available_at_ms"] == trade["entry_timestamp_ms"]
    assert entry["tp_distance_pct"] == pytest.approx(100*7/98)
    assert entry["sl_distance_pct"] == pytest.approx(100*7/1.5/98)
    assert entry["tp_distance_atr"] == pytest.approx(7/last_atr)
    assert entry["sl_distance_atr"] == pytest.approx(7/1.5/last_atr)
    assert entry["estimated_fee_at_tp_r"] == pytest.approx((98*4+105*40)/10000/(7/1.5))
    assert entry["fee_R"] == pytest.approx(trade["fees"]/trade["initial_risk"])
    assert entry["net_R"] == trade["net_R"]
    group, = geometry["atr_groups"]
    assert group["closed"] == 1 and group["open"] == 0
    assert group["net_expectancy_r"] == trade["net_R"]
    assert sum(not j["diagnostics"]["prepared_setup_cache"]["reused"] for j in receipt["jobs"]) == 2

    # A repeat from the same source must use both caches and produce the same ledger.
    repeat = output.with_name("repeat")
    main([*args[:-1], str(repeat)])
    warm = read_batch(repeat/"run.json", verify=True)
    assert warm["sources"]["TESTUSDT"]["reused"]
    assert all(j["diagnostics"]["prepared_setup_cache"]["reused"] for j in warm["jobs"])
    pd.testing.assert_frame_equal(ledger.drop(columns="run_id"),
                                  pd.read_parquet(repeat/"trades.parquet").drop(columns="run_id"))
    for cold_job, warm_job in zip(receipt["jobs"], warm["jobs"]):
        cold_diagnostics = dict(cold_job["diagnostics"])
        warm_diagnostics = dict(warm_job["diagnostics"])
        cold_diagnostics.pop("prepared_setup_cache")
        warm_diagnostics.pop("prepared_setup_cache")
        assert cold_diagnostics == warm_diagnostics


def test_rolling_profile_observe_uses_closed_hours_and_next_millisecond(tmp_path):
    start = pd.Timestamp("2025-01-10T00:00:00Z")
    boundary = int(start.timestamp() * 1000)
    rows = []
    for offset in range(-200, 0):
        opening = boundary + offset * HOUR
        low, high = (90.0, 110.0) if offset == -200 else (94.0, 106.0)
        rows.extend([(opening, low, 1.0), (opening + 1, high, 1.0), (opening + 2, 100.2, 100.0)])
    first_hour = [(0, 99.95), (0, 99.90), (1, 100.05), (2, 99.95), (3, 100.30),
                  (4, 100.35), (5, 100.45), (6, 100.50), (7, 100.10), (8, 100.05)]
    second_hour = [(0, 100.25), (1, 100.26), (2, 106.20), (3, 106.30),
                   (4, 100.04), (5, 99.90), (6, 99.80)]
    for hour, prints in enumerate((first_hour, second_hour)):
        rows.extend((boundary + hour * HOUR + offset, price, 1.0) for offset, price in prints)
    rows.append((boundary + 2 * HOUR, 100.2, 1.0))
    source = tmp_path / "TESTUSDT-aggTrades-synthetic.parquet"
    raw = pd.DataFrame(rows, columns=["timestamp", "price", "qty"])
    raw["agg_trade_id"] = range(1, len(rows) + 1)
    raw.to_parquet(source, index=False, row_group_size=97)
    output = tmp_path / "runs" / "rolling-vp"
    grid = tmp_path / "legacy-grid.json"
    grid.write_text(json.dumps({"lookback_bars": [200]}))

    main(["--batch", "--model", str(MODEL / "strategy.py"), "--input", str(source),
          "--grid-file", str(grid), "--cache-dir", str(tmp_path / "cache"),
          "--start", start.isoformat(), "--end", (start + pd.Timedelta(hours=2)).isoformat(),
          "--risk", "10", "--venue", "synthetic", "--iteration", "ITER-001",
          "--inspection-status", "development", "--output", str(output)])

    receipt = read_batch(output / "run.json", include_plan=True, verify=True)
    assert receipt["status"] == "complete"
    counts = receipt["jobs"][0]["counts"]
    assert counts["omitted_open_positions"] == {"rolling_volume_profile": 1}
    records = pq.read_table(output / "trades.parquet").to_pylist()
    trades = [record for record in records if record["record_type"] == "closed_trade"]
    assert [trade["direction"] for trade in trades] == ["long", "short", "short"]
    assert [trade["entry_price"] for trade in trades] == [100.05, 100.50, 100.26]
    assert [trade["target"] for trade in trades] == pytest.approx([100.2, 100.2, 100.12])
    assert [trade["stop"] for trade in trades] == pytest.approx([90 * .999, 110 * 1.001, 106 * 1.001])
    assert [trade["feature_as_of_ms"] for trade in trades] == [boundary, boundary, boundary + HOUR]
    assert trades[0]["decision_timestamp_ms"] == boundary
    assert trades[0]["entry_timestamp_ms"] == boundary + 1
    assert trades[0]["exit_timestamp_ms"] == boundary + 4
    assert trades[2]["exit_price"] == 106.30
    assert trades[2]["gross_R"] < -1
    assert all(trade["initial_risk"] == 10 and trade["net_R"] < trade["gross_R"] for trade in trades)
    block, = [record for record in records if record["record_type"] == "position_block"]
    assert block["blocking_setup_id"] == trades[0]["setup_id"]
    assert block["net_R"] is None

    # The same runner must exit at the selected 1R level, not the diagnostic POC.
    raw.loc[raw.timestamp.isin([boundary+7, boundary+8]), "price"] = [111., 110.9]
    alternate = tmp_path / "TESTUSDT-aggTrades-1r.parquet"
    raw.to_parquet(alternate, index=False, row_group_size=97)
    grid.write_text(json.dumps({"daily_entry_profile": ["1x"], "target_mode": ["1r"]}))
    selected = tmp_path / "runs" / "rolling-1r"
    main(["--batch", "--model", str(MODEL / "strategy.py"), "--input", str(alternate),
          "--grid-file", str(grid), "--cache-dir", str(tmp_path / "cache"),
          "--start", start.isoformat(), "--end", (start + pd.Timedelta(hours=2)).isoformat(),
          "--risk", "10", "--venue", "synthetic", "--iteration", "ITER-003",
          "--inspection-status", "development", "--output", str(selected)])
    trade, = [record for record in pq.read_table(selected / "trades.parquet").to_pylist()
              if record["record_type"] == "closed_trade"]
    assert trade["entry_timestamp_ms"] == boundary + 1
    assert trade["target"] == pytest.approx(2 * trade["entry_price"] - trade["stop"])
    assert trade["exit_timestamp_ms"] == boundary + 8
    assert trade["exit_price"] == 110.9
    assert trade["exit_reason"] == "fixed_target_next_print"

    grid.write_text(json.dumps({"daily_entry_profile": ["1x"], "stop_mode": ["reward_risk"],
                                "reward_risk": [1., 1.5, 2/3]}))
    reward_output = tmp_path / "runs" / "poc-reward-risk"
    main(["--batch", "--model", str(MODEL / "strategy.py"), "--input", str(alternate),
          "--grid-file", str(grid), "--cache-dir", str(tmp_path / "cache"),
          "--start", start.isoformat(), "--end", (start + pd.Timedelta(hours=2)).isoformat(),
          "--risk", "10", "--venue", "synthetic", "--iteration", "ITER-004",
          "--inspection-status", "development", "--output", str(reward_output)])
    reward_receipt = read_batch(reward_output / "run.json", include_plan=True, verify=True)
    ledger = pq.read_table(reward_output / "trades.parquet").to_pandas()
    for job in reward_receipt["jobs"]:
        closed = ledger[(ledger.record_type == "closed_trade") & (ledger.configuration_id == job["configuration_id"])]
        assert len(closed) == 1
        row = closed.iloc[0]
        assert row.target == pytest.approx(100.2)
        assert row.stop == pytest.approx(row.entry_price - abs(row.target-row.entry_price)/job["configuration"]["reward_risk"])


def episode_model(**config):
    from model_development.phase_1.observe import load_model
    return load_model(MODEL / "strategy.py", dict(episode_policy="episodes", **config))


def observe_hour(model, ticks, prices, *, opening=0, previous=100., profile=None):
    profile = profile or dict(val=95., vah=105., poc_price=100., session_low=90., session_high=110.)
    recent = dict(val=94., vah=98., poc_price=96.)
    model._observe_hour(opening, profile, recent, np.array([92., 96., 100.]), np.array([1., 2., 1.]),
                        previous, np.array(ticks), np.array(prices), np.arange(1, len(ticks)+1)+opening)


@pytest.mark.parametrize("prices,outcome,bounce", [
    ([95., 94., 89., 94., 100.], "stop_first", True),
    ([95., 94., 100., 94., 89.], "poc_first", False),
    ([95., 94., 96., 94., 96.], "neither", False),
])
def test_episode_outcomes_and_after_stop_continue(prices, outcome, bounce):
    model = episode_model()
    observe_hour(model, [0, 1, 2, 3, 4], prices)
    model._finish_episode(24 * HOUR)
    episode, = model.observation_diagnostics["episodes"]
    assert episode["first_outcome"] == outcome
    assert (episode["return_to_entry_after_stop_ms"] is not None) == bounce
    assert episode["recent_volume_outside_fraction"] == .25
    assert episode["recent_va_overlap_fraction"] == .75
    assert len(model.signals) == 1


def test_reentry_crosses_hour_with_frozen_boundary_and_strict_next_timestamp():
    model = episode_model(entry_mode="reentry")
    observe_hour(model, [HOUR-3, HOUR-2, HOUR-1], [95., 94., 96.])
    assert not model.signals
    # New hourly VA is deliberately disjoint. Confirmation/fill uses the original episode.
    observe_hour(model, [HOUR, HOUR+1], [97., 98.], opening=HOUR, previous=96.,
                 profile=dict(val=80., vah=90., poc_price=85., session_low=75., session_high=92.))
    signal, = model.signals.values()
    assert signal["decision_timestamp_ms"] == HOUR-1
    assert signal["entry_eligible_timestamp_ms"] == HOUR
    assert signal["target"] == 100.
    assert signal["stop"] == 89.91
    assert signal["feature_as_of_ms"] == 0


@pytest.mark.parametrize("prices", [[95., 89., 96., 97.], [95., 100., 96., 97.]])
def test_reentry_invalidated_by_stop_or_poc(prices):
    model = episode_model(entry_mode="reentry")
    observe_hour(model, [0, 1, 2, 3], prices)
    assert not model.signals


def test_future_outcome_cannot_change_earlier_signal_and_tail_is_censored():
    before, after = episode_model(), episode_model()
    observe_hour(before, [0, 1], [95., 94.])
    observe_hour(after, [0, 1, 2, 3], [95., 94., 89., 100.])
    assert before.signals == after.signals
    before._finish_episode(HOUR)
    episode, = before.observation_diagnostics["episodes"]
    assert not episode["complete_horizon"]
    assert episode["first_outcome"] == "censored"


def test_short_and_confirmation_deadline():
    model = episode_model(entry_mode="reentry")
    observe_hour(model, [0, 1, 2, 3], [105., 104., 103., 100.])
    signal, = model.signals.values()
    assert signal["direction"] == "short"
    assert signal["decision_timestamp_ms"] == 1
    assert signal["entry_eligible_timestamp_ms"] == 2
    late = episode_model(entry_mode="reentry")
    observe_hour(late, [0, HOUR, HOUR+1], [95., 96., 97.])
    assert not late.signals


def schedule_daily(model, tmp_path, ticks, prices):
    from model_development.observation_cache import RawPrints

    raw = pd.DataFrame({"timestamp": ticks, "price": prices, "agg_trade_id": range(1, len(ticks)+1)})
    path = tmp_path / "daily.parquet"
    raw.to_parquet(path, index=False, row_group_size=3)
    profile = dict(val=95., vah=105., poc_price=100., session_low=90., session_high=110.)
    model.observation_diagnostics["trade_windows"] = []
    reader = RawPrints([path])
    try:
        previous = 100.
        for hour, rows in raw.groupby(raw.timestamp // HOUR):
            model._schedule_daily_crossings(hour * HOUR, profile, previous, rows.timestamp.to_numpy(),
                rows.price.to_numpy(), rows.agg_trade_id.to_numpy(), reader, max(ticks) + HOUR)
            previous = rows.price.iloc[-1]
    finally:
        reader.close()


@pytest.mark.parametrize("mode,net,count", [
    ("1x", [-1] * 5, 1), ("2x", [-1] * 5, 2), ("4x", [-1] * 5, 2),
    ("4x", [-1, 0, -1, 1, -1], 4), ("unlimited", [-1] * 5, 5),
])
def test_daily_windows_count_fills_and_reset_at_setup_plus_24h(tmp_path, mode, net, count):
    model = episode_model(daily_entry_profile=mode, horizon_hours=48)
    start = 6 * HOUR + 10
    boundary = start + 24 * HOUR
    ticks = [start+i for i in range(15)] + [boundary, boundary+1]
    schedule_daily(model, tmp_path, ticks, [95., 94., 97.] * 5 + [95., 94.])
    for eligible in sorted(model.signals):
        model.evaluate_prepared(eligible, decision_timestamp_ms=eligible)
        if model.submodels[0] not in model.pending:
            continue
        key = model.submodels[0]
        position = model.accept_fill(key, price=94., timestamp_ms=eligible)
        if position is not None:
            model.record_exit(key, price=96., timestamp_ms=eligible+1, reason="synthetic")
            i = (eligible-start)//3 if eligible<boundary else 0
            model.record_trade_outcome(key, timestamp_ms=eligible+1, net_pnl=net[i])
    first, second = model.observation_diagnostics["trade_windows"]
    assert (first["start_ms"], first["end_exclusive_ms"], second["start_ms"]) == (start, boundary, boundary)
    assert (first["filled"], second["filled"]) == (count, 1)
    assert first["blocked_by_limit"] == 5-count
    assert first["loss_streak_halt"] == (mode == "4x" and count == 2)


@pytest.mark.parametrize("side,poc,stop,expected", [("long",103.,96.,104.),("short",97.,104.,96.)])
def test_one_r_uses_fill_and_poc_gate_keeps_exact_boundary(side, poc, stop, expected):
    model = episode_model(target_mode="1r", max_poc_distance=.03)
    key = model.submodels[0]
    signal = dict(setup_id="fixture", direction=side, target=poc, stop=stop)
    model.pending[key] = dict(signal, target=poc+(.01 if side=="long" else -.01))
    assert model.accept_fill(key, price=100., timestamp_ms=1) is None
    model.pending[key] = signal
    position = model.accept_fill(key, price=100., timestamp_ms=2)
    assert position["target"] == expected and position["stop"] == stop


@pytest.mark.parametrize("between,expected", [(96., True), (100., False), (89., False)])
def test_daily_reentry_across_hour_keeps_frozen_levels_and_next_print(tmp_path, between, expected):
    model = episode_model(daily_entry_profile="2x", entry_mode="reentry")
    schedule_daily(model, tmp_path, [HOUR-2, HOUR-2, HOUR-1, HOUR-1, HOUR, HOUR+1],
                   [95., 94., 96., between, 97., 98.])
    if not expected:
        assert not model.signals
    else:
        signal = model.signals[HOUR]
        assert signal["decision_timestamp_ms"] == HOUR-1
        assert signal["target"] == 100. and signal["stop"] == 89.91


@pytest.mark.parametrize("direction,poc,ratio,expected", [
    ("long", 103., 1., 97.), ("long", 103., 1.5, 98.), ("long", 103., 2/3, 95.5),
    ("short", 97., 1., 103.), ("short", 97., 1.5, 102.), ("short", 97., 2/3, 104.5),
])
def test_reward_risk_computes_stop_from_fill_and_fixed_poc(direction, poc, ratio, expected):
    model = episode_model(stop_mode="reward_risk", reward_risk=ratio)
    key = model.submodels[0]
    model.pending[key] = dict(setup_id="rr", direction=direction, target=poc, stop=101. if direction=="long" else 99.)
    position = model.accept_fill(key, price=100., timestamp_ms=3)
    assert position["target"] == poc
    assert position["stop"] == pytest.approx(expected)
    assert abs(poc-100.)/abs(position["stop"]-100.) == pytest.approx(ratio)


@pytest.mark.parametrize("buffer,expected", [(0., 90.), (.001, 89.91)])
def test_profile_stop_with_and_without_buffer(tmp_path, buffer, expected):
    model = episode_model(daily_entry_profile="1x", stop_buffer_fraction=buffer)
    schedule_daily(model, tmp_path, [0, 1, 2], [95., 94., 97.])
    signal, = model.signals.values()
    assert signal["stop"] == pytest.approx(expected)


def test_reward_stop_diagnostics_use_fill_and_skip_prefill_extreme(tmp_path):
    model = episode_model(daily_entry_profile="2x", stop_mode="reward_risk", reward_risk=1.5)
    observe_hour(model, [0, 1, 2, 3], [95., 94., 89., 100.])
    model._finish_episode(24 * HOUR)
    episode, = model.observation_diagnostics["episodes"]
    assert episode["stop"] == pytest.approx(90.)
    assert episode["stop_touch_ms"] == 2
    assert episode["poc_touch_ms"] == 3
    assert episode["entry_price"] == 94.


def test_partial_source_day_does_not_seed_daily_atr():
    from dataclasses import replace
    minutes = daily_minutes(np.full(31, 2.))
    complete = extreme_model(atr_filter="p15_p85")
    complete._prepare_atr_filter(minutes, start_ms=29*DAY, as_of_ms=31*DAY)
    partial = extreme_model(atr_filter="p15_p85")
    partial.config = replace(partial.config, observation_window={"source_start_ms": 1})
    partial._prepare_atr_filter(minutes, start_ms=29*DAY, as_of_ms=31*DAY)
    assert 29*DAY in complete.atr_by_day
    assert 29*DAY not in partial.atr_by_day
    assert 30*DAY in partial.atr_by_day
