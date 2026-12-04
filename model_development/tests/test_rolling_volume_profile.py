from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from model_development.phase_1.observe import main
from model_development.research_storage import read_batch


MODEL = Path(__file__).resolve().parents[1] / "models" / "mean_reversion_with_rolling_volume profile"
HOUR = 3_600_000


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

    main(["--batch", "--model", str(MODEL / "strategy.py"), "--input", str(source),
          "--grid-file", str(MODEL / "observe_grid.json"), "--cache-dir", str(tmp_path / "cache"),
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
