"""Offline causal model checks; all fixture/run files live in the model runs tree."""
import json
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from model_development.models.trend_following_weekly.strategy import Config, DAY, WeeklyTrend
from model_development.observation_cache import RawPrints, candle_cache
from model_development.phase_1.observe import main
from model_development.phase_1.observe_batch import Lane
from model_development.research_storage import read_batch

MODEL = Path(__file__).resolve().parents[1]
START = int(pd.Timestamp("2026-01-01", tz="UTC").timestamp() * 1000)
END = START + 31 * DAY


def source(tmp_path, events=None, *, mirror=False, old_extremes=False, same_timestamp=False):
    events = events or {}
    rows = []
    for day in range(-56, 32):
        prices, quantities = events.get(day, ([100., 95., 105., 100.], [1., 1., 1., 10.]))
        if old_extremes and -14 <= day < -7:
            prices, quantities = [100., 80., 120., 100.], [1., 1., 1., 10.]
        for i, (price, qty) in enumerate(zip(prices, quantities)):
            rows.append((START + day * DAY + (0 if same_timestamp else i),
                         200 - price if mirror else price, qty, len(rows) + 1))
    path = tmp_path / "BTCUSDC-aggTrades-synthetic.parquet"
    pd.DataFrame(rows, columns=["timestamp", "price", "qty", "agg_trade_id"]).to_parquet(
        path, index=False, row_group_size=17)
    return path


def prepare(tmp_path, events=None, **kwargs):
    mode = kwargs.pop("profile_mode", "anchored")
    config = kwargs.pop("config", Config(profile_mode=mode))
    path = source(tmp_path, events, **kwargs)
    minutes, cache = candle_cache([path], tmp_path / "cache")
    reader = RawPrints([path])
    model = WeeklyTrend(config)
    model.prepare_observation_window("2026-01-01", "2026-02-01",
                                     cache["source_start_ms"], cache["source_end_ms"])
    schedule = model.prepare_observation_from_cache(minutes, start_ms=START, as_of_ms=END, prints=reader)
    return model, reader, schedule


def replay(model, reader, schedule):
    rows = []
    args = SimpleNamespace(risk=10., entry_fee_bps=4., exit_fee_bps=4.)
    lane = Lane(model, reader, dict(model_id="trend_following_weekly", instrument="BTCUSDC",
                configuration_id="synthetic"), args, [], rows.append)
    for opening, closing in schedule:
        if closing < END:
            lane.decision(opening, closing)
    lane.advance(reader.first(END))
    model.finish_observation()
    return rows


ACCEPTED = {
    0: ([100., 112., 110.], [1., 100., 100.]),
    1: ([110., 114., 112.], [1., 100., 100.]),
    2: ([112., 104., 103.], [1., 1., 1.]),
    3: ([102., 99., 100.], [1., 1., 1.]),
}


@pytest.mark.parametrize("mode", ["rolling", "anchored"])
@pytest.mark.parametrize("mirror", [False, True])
def test_price_volume_confirmation_and_shared_fee_accounting(tmp_path, mode, mirror):
    model, reader, schedule = prepare(tmp_path, ACCEPTED, profile_mode=mode, mirror=mirror)
    try:
        rows = replay(model, reader, schedule)
    finally:
        reader.close()
    rows = [r for r in rows if r["record_type"] == "closed_trade"]
    assert len(rows) == 3
    assert {r["direction"] for r in rows} == {"short" if mirror else "long"}
    by_key = {r["submodel_id"]: r for r in rows}
    assert by_key["B"]["entry_timestamp_ms"] == START + DAY
    assert by_key["C"]["entry_timestamp_ms"] == START + 2 * DAY
    assert by_key["T"]["entry_timestamp_ms"] == START + 2 * DAY
    for row in rows:
        assert row["exit_reason"] == "failed_breakout_close_next_print"
        assert row["exit_timestamp_ms"] == START + 3 * DAY
        assert row["quantity"] * abs(row["entry_price"] - row["stop"]) == pytest.approx(10.)
        expected_fees = row["quantity"] * (row["entry_price"] + row["exit_price"]) * .0004
        assert row["fees"] == pytest.approx(expected_fees)
        assert row["gross_R"] - row["net_R"] == pytest.approx(expected_fees / 10.)
    attempt = model.attempts[0]
    assert attempt["profile"]["end_exclusive_ms"] == START
    assert attempt["profile"]["high"] == 105
    assert attempt["profile"]["low"] == 95
    assert attempt["volume_accepted"] and attempt["value_migrated"]
    assert attempt["trend_accepted"]
    assert model.contexts[0]["invalidated_at_ms"] == START + 2 * DAY
    assert all(c["anchor_start_ms"] >= START + 2 * DAY for c in model.contexts[1:])


def test_failed_breakout_preserves_anchor_after_trade_exit(tmp_path):
    events = {0: ACCEPTED[0], 1: ([110., 99., 100.], [1., 1., 10.])}
    model, reader, schedule = prepare(tmp_path, events)
    try:
        rows = replay(model, reader, schedule)
    finally:
        reader.close()
    assert len(model.contexts) == 1
    assert model.contexts[0]["status"] == "active"
    assert model.contexts[0]["anchor_start_ms"] == START - 14 * DAY
    assert model.contexts[0]["profile_end_ms"] > START + 14 * DAY
    attempt, = model.attempts
    assert attempt["state"] == "failed_acceptance"
    assert attempt["status"] == {"B": "closed", "C": "failed_acceptance", "T": "failed_acceptance"}
    assert len([r for r in rows if r["record_type"] == "closed_trade"]) == 1


def test_rolling_and_anchored_keep_different_range_memory(tmp_path):
    attempts = {}
    for mode in ("rolling", "anchored"):
        folder = tmp_path / mode
        folder.mkdir()
        model, reader, schedule = prepare(folder, ACCEPTED, profile_mode=mode, old_extremes=True)
        try:
            replay(model, reader, schedule)
        finally:
            reader.close()
        attempts[mode] = model.attempts
    assert attempts["rolling"][0]["edge"] == 105
    assert attempts["rolling"][0]["profile"]["start_ms"] == START - 7 * DAY
    assert attempts["anchored"] == []


def test_price_acceptance_without_volume_does_not_enter_confirmed_arms(tmp_path):
    events = {
        0: ([100., 112., 110.], [1000., 1., 1.]),
        1: ([110., 100., 114., 112.], [1., 1000., 1., 1.]),
        2: ([112., 104., 103.], [1., 1., 1.]),
    }
    model, reader, schedule = prepare(tmp_path, events)
    try:
        rows = replay(model, reader, schedule)
    finally:
        reader.close()
    attempt = model.attempts[0]
    assert attempt["state"] == "price_accepted"
    assert not attempt["volume_accepted"]
    assert attempt["status"]["C"] == attempt["status"]["T"] == "volume_rejected"
    assert {r["submodel_id"] for r in rows} == {"B"}
    # Price invalidates the context even when the trading filters reject entry.
    assert model.contexts[0]["status"] == "invalidated_by_escape"


def test_long_trend_filter_is_additional_to_confirmation(tmp_path):
    # A long-term declining history followed by a locally balanced range.
    model, reader, schedule = prepare(tmp_path, ACCEPTED)
    opening = START + DAY
    model.days[opening] = model.days[opening]._replace(ema=120., prior_ema=121.)
    try:
        rows = replay(model, reader, schedule)
    finally:
        reader.close()
    assert model.attempts[0]["status"]["T"] == "trend_rejected"
    assert {r["submodel_id"] for r in rows} == {"B", "C"}


def test_poc_midpoint_rebinning_is_not_value_migration(tmp_path):
    prices = [100., *map(float, range(110, 161)), 112.]
    quantities = [49., *([1.] * 51), .001]
    events = {0: (prices, quantities), 1: (prices, quantities)}
    model, reader, schedule = prepare(tmp_path, events)
    try:
        replay(model, reader, schedule)
    finally:
        reader.close()
    attempt = model.attempts[0]
    assert attempt["volume_accepted"]
    assert attempt["acceptance_poc"] > attempt["value_edge"]
    assert not attempt["value_migrated"]
    assert attempt["status"]["C"] == attempt["status"]["T"] == "value_not_migrated"


@pytest.mark.parametrize("mirror", [False, True])
def test_initial_stop_fills_on_following_print(tmp_path, mirror):
    events = dict(ACCEPTED)
    events[2] = ([112., 94., 93.], [1., 1., 1.])
    model, reader, schedule = prepare(tmp_path, events, mirror=mirror)
    try:
        rows = replay(model, reader, schedule)
    finally:
        reader.close()
    assert len(rows) == 3
    for row in rows:
        assert row["exit_reason"] == "initial_stop_next_print"
        assert row["exit_timestamp_ms"] == START + 2 * DAY + 2
        assert row["exit_price"] == (107. if mirror else 93.)


def test_terminal_positions_and_unconfirmed_attempts_are_censored(tmp_path):
    events = {29: ACCEPTED[0], 30: ACCEPTED[1]}
    model, reader, schedule = prepare(tmp_path, events)
    try:
        rows = replay(model, reader, schedule)
    finally:
        reader.close()
    assert rows == []
    assert model.attempts[-1]["status"] == {
        "B": "censored", "C": "incomplete_acceptance", "T": "incomplete_acceptance"}
    assert len(model.positions) == 1


def test_future_changes_do_not_change_earlier_signals(tmp_path):
    snapshots = []
    for name, tail in (("a", [100., 95., 105.]), ("b", [1., 10000., 9999.])):
        folder = tmp_path / name
        folder.mkdir()
        events = dict(ACCEPTED)
        events[6] = (tail, [999., 999., 999.])
        model, reader, schedule = prepare(folder, events)
        try:
            for opening, closing in schedule[:2]:
                model.evaluate_prepared(opening, decision_timestamp_ms=closing)
                for key in list(model.pending):
                    model.accept_fill(key, price=112., timestamp_ms=closing)
            snapshots.append(deepcopy((model.contexts, model.attempts,
                {key: {k: v for k, v in s.items() if k != "attempt"}
                 for key, s in model.positions.items()})))
        finally:
            reader.close()
    assert snapshots[0] == snapshots[1]


def test_warmup_waits_and_decision_availability_fails_closed(tmp_path):
    model = WeeklyTrend(Config())
    window = model.prepare_observation_window("2026-01-01", "2026-02-01", START, END)
    assert window["warmup_missing_days"] == 55
    assert window["warmup_start_ms"] == START
    model, reader, _ = prepare(tmp_path)
    try:
        with pytest.raises(ValueError, match="causal"):
            model.evaluate_prepared(START, decision_timestamp_ms=START + DAY - 1)
    finally:
        reader.close()


def test_frozen_boundaries_fill_geometry_position_block_and_channel_exit(tmp_path):
    model, reader, _ = prepare(tmp_path, ACCEPTED)
    try:
        model.evaluate_prepared(START, decision_timestamp_ms=START + DAY)
        initial = deepcopy(model.attempt["profile"])
        with pytest.raises(ValueError, match="premature"):
            model.accept_fill("B", price=110., timestamp_ms=START + DAY - 1)
        model.accept_fill("B", price=110., timestamp_ms=START + DAY)
        model._signal("B", model.attempt, model.days[START], START + DAY)
        assert len(model.position_blocks) == 1 and not model.pending
        model.evaluate_prepared(START + DAY, decision_timestamp_ms=START + 2 * DAY)
        assert model.attempts[0]["profile"] == initial
        assert model.accept_fill("C", price=1., timestamp_ms=START + 2 * DAY) is None
        model.accept_fill("T", price=112., timestamp_ms=START + 2 * DAY)
        signal = model.positions["T"]
        signal["edge"] = 90.
        day = START + 2 * DAY
        model.days[day] = model.days[day]._replace(close=103., exit_low=104.)
        model.evaluate_prepared(day, decision_timestamp_ms=day + DAY)
        assert model.decision_exit_reason("T") == "channel_close_next_print"
    finally:
        reader.close()


def test_same_timestamp_prints_preserve_stop_trigger_then_fill_order(tmp_path):
    events = dict(ACCEPTED)
    events[2] = ([112., 94., 93.], [1., 1., 1.])
    model, reader, schedule = prepare(tmp_path, events, same_timestamp=True)
    try:
        rows = replay(model, reader, schedule)
    finally:
        reader.close()
    for row in rows:
        assert row["exit_timestamp_ms"] == START + 2 * DAY
        assert row["exit_price"] == 93.
        assert row["exit_agg_trade_id"] > row["entry_agg_trade_id"]


def test_entry_gap_inside_range_is_rejected(tmp_path):
    model, reader, _ = prepare(tmp_path, ACCEPTED)
    try:
        model.evaluate_prepared(START, decision_timestamp_ms=START + DAY)
        assert model.accept_fill("B", price=104., timestamp_ms=START + DAY) is None
        assert model.attempts[0]["status"]["B"] == "entry_no_longer_valid"
    finally:
        reader.close()


@pytest.mark.parametrize("settings", [
    {"profile_mode": "calendar"}, {"range_days": True}, {"acceptance_days": 1},
    {"acceptance_volume_fraction": 1.1}, {"range_max_width_atr": float("nan")},
    {"variants": "BBC"}, {"directions": "spot"}, {"base_timeframe": "1h"},
    {"breakout_buffer_atr": -1}, {"stop_buffer_atr": 0},
])
def test_invalid_configuration(settings):
    with pytest.raises(ValueError):
        Config(**settings)


@pytest.mark.parametrize("end", ["2026-02-01", "2026-01-30"])
def test_global_batch_receipt_grid_and_provenance(tmp_path, end):
    path = source(tmp_path, ACCEPTED)
    main(["--batch", "--model", str(MODEL / "strategy.py"), "--input", str(path),
          "--grid-file", str(MODEL / "observe_btcusdc.json"),
          "--cache-dir", str(tmp_path / "cache"), "--start", "2026-01-01",
          "--end", end, "--risk", "10", "--venue", "synthetic",
          "--iteration", "ITER-002", "--inspection-status", "development",
          "--output", str(tmp_path / "observe")])
    receipt = read_batch(tmp_path / "observe/run.json", include_plan=True, verify=True)
    assert receipt["status"] == "complete" and len(receipt["jobs"]) == 2
    assert {job["configuration"]["profile_mode"] for job in receipt["jobs"]} == {"rolling", "anchored"}
    for job in receipt["jobs"]:
        assert set(job["configuration"]) == set(asdict(Config()))
        assert job["diagnostics"]["opportunities"][0]["state"] == "price_accepted"
        assert job["window"]["end_ms"] == int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)
    dependencies = receipt["dependencies"]
    for relative in ("indicator/volume_profile.py", "indicator/research/atr.py",
                     "indicator/research/moving_average.py", "utils/closed_candle_context.py"):
        assert str((MODEL.parents[2] / relative).resolve()) in dependencies
    trades = pd.read_parquet(tmp_path / "observe/trades.parquet")
    assert len(trades[trades.record_type == "closed_trade"]) == 6
    assert (trades.exit_timestamp_ms.dropna() < int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)).all()
    # No Python NaN/Infinity is needed in strategy diagnostics/config provenance.
    for job in receipt["jobs"]:
        json.dumps(job["diagnostics"], allow_nan=False)


def test_catalogue_defaults_match_model_and_grid():
    catalogue = json.loads((MODEL.parents[2] / "docs/catalogue/trend_following_weekly.json").read_text())
    defaults = {field["runner_key"]: field["default"] for field in catalogue["fields"]}
    assert defaults == asdict(Config())
    grid = json.loads((MODEL / "observe_btcusdc.json").read_text())
    assert set(grid).issubset(defaults)
    assert {key for key, values in grid.items() if len(values) > 1} == {"profile_mode"}


def test_daily_cutoff_keeps_original_monthly_window_and_strict_coverage():
    from model_development.phase_1.observe import timestamp
    model = WeeklyTrend(Config())
    window = model.prepare_observation_window("2026-01-01", "2026-02-01", START-56*DAY, END+DAY)
    assert window["start_ms"] == timestamp("2026-01-01")
    assert window["end_ms"] == timestamp("2026-02-01")
    assert window["warmup_start_ms"] == START-55*DAY
    window = model.prepare_observation_window("2026-01-01", "2026-01-30", START-56*DAY, END+DAY)
    assert window["end_ms"] == START+29*DAY
    with pytest.raises(ValueError, match="requested window"):
        model.prepare_observation_window("2026-01-01", "2026-01-30", START-56*DAY, START+29*DAY-1)


@pytest.mark.parametrize("end", [None, "NaT", "2026-01-30T00:00:01Z", "2026-01-30T00:00:00+07:00"])
def test_daily_cutoff_rejects_missing_or_non_utc_midnight(end):
    with pytest.raises(ValueError, match="UTC midnight"):
        WeeklyTrend(Config()).prepare_observation_window("2026-01-01", end, START-56*DAY, END+DAY)
