from pathlib import Path

import pandas as pd
import pytest

from model_development.phase_1.observe import main
from model_development.research_storage import read_batch
from utils.closed_candle_context import timeframe_ms


MODEL = Path(__file__).resolve().parents[1]
DAY = timeframe_ms("1d")
START = int(pd.Timestamp("2026-01-01", tz="UTC").timestamp() * 1000)


def observe_synthetic(tmp_path, daily_prices, grid):
    rows = []

    def add(offset, prices):
        for i, price in enumerate(prices):
            rows.append((START + offset * DAY + i, price, 100. if price == 100 else 1.))

    for offset in range(-24, 0):
        add(offset, [95, 105, 100])
    for offset, prices in enumerate(daily_prices):
        add(offset, prices)
    for offset in range(len(daily_prices), 32):
        add(offset, [102])
    source = tmp_path / "XAUUSDT-aggTrades-synthetic.parquet"
    raw = pd.DataFrame(rows, columns=["timestamp", "price", "qty"])
    raw["agg_trade_id"] = range(1, len(rows) + 1)
    raw.to_parquet(source, index=False, row_group_size=13)
    output = tmp_path / "run"
    main(["--batch", "--model", str(MODEL / "strategy.py"), "--input", str(source),
          "--grid-file", str(MODEL / grid), "--cache-dir", str(tmp_path / "cache"),
          "--start", "2026-01-01", "--end", "2026-02-01", "--risk", "10",
          "--venue", "synthetic", "--iteration", "ITER-001", "--inspection-status", "development",
          "--output", str(output)])
    receipt = read_batch(output / "run.json", include_plan=True, verify=True)
    assert receipt["status"] == "complete"
    return receipt["jobs"], pd.read_parquet(output / "trades.parquet")


@pytest.mark.parametrize("last_prices, expected_exit", [
    ([110, 100.1, 101], "ema_close_next_print"),
    ([110, 94], "initial_stop_next_print"),
])
def test_daily_observe(tmp_path, last_prices, expected_exit):
    jobs, trades = observe_synthetic(
        tmp_path, [[98, 112, 110], [110, 104, 108], [108, 100, 107], last_prices],
        "observe_xauusdt.json",
    )
    diagnostics = jobs[0]["diagnostics"]
    opportunity, = diagnostics["opportunities"]
    assert opportunity["level"] == 105
    assert opportunity["vah"] == pytest.approx(100.2)
    trades = trades.set_index("submodel_id").sort_index()
    assert list(trades.index) == ["A", "B", "C"]
    assert list(trades.entry_timestamp_ms) == [START + n * DAY for n in (1, 2, 3)]
    assert list(trades.stop) == pytest.approx([97.99, 103.99, 99.99])
    assert trades.loc["B", "exit_timestamp_ms"] == START + 2 * DAY + 2
    assert trades.loc["B", "exit_reason"] == "initial_stop_next_print"
    assert (trades.loc[["A", "C"], "exit_timestamp_ms"] == START + 4 * DAY).all()
    assert (trades.loc[["A", "C"], "exit_reason"] == expected_exit).all()
    assert (trades.net_pnl < trades.gross_pnl).all()
    assert diagnostics["comparable_breakouts"] == 1
    for key in trades.index:
        assert diagnostics["per_breakout"][key]["net_R"] == trades.loc[key, "net_R"]


def test_b_tolerance_grid_uses_frozen_d0_atr(tmp_path):
    jobs, trades = observe_synthetic(
        tmp_path, [[98, 112, 110], [110, 107, 109], [109, 106, 108], [108, 105, 107], [110, 94]],
        "observe_xauusdt_b_atr.json",
    )
    assert len(jobs) == len(trades) == 3
    assert set(trades.submodel_id) == {"B"}
    d0_atr = (13 * 10 + 14) / 14
    for job, tolerance, entry_day, stop in zip(jobs, [0, .15, .30], [4, 3, 2], [104.99, 105.99, 106.99]):
        assert job["configuration"]["pullback_tolerance_atr"] == tolerance
        opportunity, = job["diagnostics"]["opportunities"]
        assert opportunity["atr_d0"] == pytest.approx(d0_atr)
        assert opportunity["entry_limits"]["B"] == pytest.approx(105 + d0_atr * tolerance)
        trade, = trades[trades.configuration_id == job["configuration_id"]].itertuples()
        assert trade.entry_timestamp_ms == START + entry_day * DAY
        assert trade.stop == pytest.approx(stop)
        assert trade.exit_reason == "initial_stop_next_print"


def test_tolerance_does_not_relax_close_invalidation(tmp_path):
    jobs, trades = observe_synthetic(
        tmp_path, [[98, 112, 110], [110, 104, 104], [106, 105, 109]],
        "observe_xauusdt_b_atr.json",
    )
    assert trades.empty
    assert all(job["diagnostics"]["opportunities"][0]["status"] == {"B": "invalidated"} for job in jobs)
