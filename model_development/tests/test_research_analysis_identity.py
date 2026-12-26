"""Shared derived analysis must resolve accounts independently of batch labels."""
import hashlib
import json

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from model_development import research_results as results
from model_development.phase_2.lifecycle_output import observation_metrics

STRATEGIES = ["burst_breakout", "quiet_breakout", "mean_reversion_by_volume_profile",
    "mean_reversion_with_rolling_volume profile", "mean_reversion_by_vwap",
    "trend_following_preny_profile_15m", "trend_following_daily_pullback", "trend_following_weekly"]


def fixture(tmp_path, strategy="burst_breakout", phase="observation", layout="prepared"):
    folder = tmp_path / strategy / "runs" / "identity"
    folder.mkdir(parents=True)
    jobs, ledger, expected = [], [], {}
    start = int(pd.Timestamp("2026-01-01", tz="UTC").timestamp() * 1000)
    for instrument in ("ONEUSDT", "TWOUSDT"):
        for enabled in (False, True):
            batch = f"{instrument}-batch-{enabled}"
            accounts = []
            for book in range(2):
                account_job = f"{enabled}::book-{book}" if layout != "flat" else batch
                portfolio = f"book-{book}" if layout in ("prepared", "flat") else f"{batch}/book-{book}"
                configuration = f"configuration/{batch}/{book}"
                records = []
                for day in range(180):
                    reward = float(1 + book + enabled) if day % 3 else -float(book + 1)
                    cash = reward * (10. if phase == "observation" else 10. + day * .01)
                    row = dict(instrument=instrument, submodel_id=str(book), record_type="closed_trade",
                        entry_timestamp_ms=start + day * 86_400_000,
                        exit_timestamp_ms=start + day * 86_400_000 + 1000,
                        net_R=reward, net_pnl=cash, gross_pnl=cash + .2, fees=.2)
                    if layout == "configuration":
                        row["configuration_id"] = configuration
                    elif layout == "job_only":
                        row["job_id"] = account_job
                    else:
                        row["portfolio_id"] = portfolio
                        if layout != "legacy_no_job":
                            row["job_id"] = account_job
                    ledger.append(row)
                    records.append(dict(r=reward, pnl=cash, gross_pnl_before_costs=cash + .2, fees=.2, exit_timestamp_ms=row["exit_timestamp_ms"]))
                metrics = observation_metrics(records)
                if phase == "backtest":
                    metrics.update(max_drawdown=.123, final_equity=1000. + metrics["net_pnl_after_fees_slippage"])
                account = dict(portfolio_id=portfolio, submodel_id=str(book), metrics=metrics)
                if layout != "legacy_no_job":
                    account["job_id"] = account_job
                if layout == "configuration":
                    account["configuration_id"] = configuration
                accounts.append(account)
                expected[(batch, portfolio, str(book))] = metrics
            jobs.append(dict(job_id=batch, status="complete", instrument=instrument, pnl_unit="USDT",
                model_config=dict(test_flag=enabled, start_date="2026-01-01", end_date="2026-06-29"),
                metadata=dict(accounts=accounts)))
    path = folder / "run.json"
    path.write_text(json.dumps(dict(status="complete", phase=phase, jobs=jobs)), encoding="utf-8")
    # Neither an open position nor a blocked entry belongs to closed-outcome totals.
    for kind in ("open_position", "position_block"):
        ledger.append(dict(ledger[0], record_type=kind, net_R=99999., net_pnl=99999.))
    pq.write_table(pa.Table.from_pylist(ledger), folder / "trades.parquet")
    return path, expected


def signatures(path):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (path, path.with_name("trades.parquet"))}


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("phase", ["observation", "backtest"])
@pytest.mark.parametrize("layout", ["prepared", "flat", "configuration", "job_only", "legacy_no_job"])
def test_shared_account_identity_isolation_and_calendar_reconciliation(tmp_path, strategy, phase, layout):
    path, expected = fixture(tmp_path, strategy, phase, layout)
    before = signatures(path)
    receipt = results.analyze_run(path, iterations=100)
    root = path.parent / "analysis" / receipt["identity"]
    summary = pq.read_table(root / "summary.parquet").to_pylist()
    periods = pq.read_table(root / "period_metrics.parquet").to_pandas()
    assert len(summary) == len(expected) == 8
    master = pq.read_table(path.with_name("trades.parquet")).to_pandas()
    for row in summary:
        metrics = expected[(row["job"], row["portfolio"], row["submodel"])]
        for name in ("trade_count", "total_r", "net_pnl_after_fees_slippage", "total_fees"):
            assert row[name] == pytest.approx(metrics[name])
        if phase == "backtest":
            assert row["max_drawdown"] == .123
            assert row["final_equity"] == metrics["final_equity"]
        monthly = periods[(periods.account_index == row["index"]) & periods.period_kind.eq("month")]
        assert monthly.total_r.sum() == pytest.approx(row["total_r"])
        assert monthly.net_pnl_after_fees_slippage.sum() == pytest.approx(row["net_pnl_after_fees_slippage"])
        disk = results.read_ledger(row)
        memory = results.read_ledger(row, master=master)
        pd.testing.assert_frame_equal(disk.reset_index(drop=True), memory.reset_index(drop=True))
        closed = memory[memory.record_type.eq("closed_trade")]
        assert len(closed) == 180
        assert closed.net_R.sum() == pytest.approx(metrics["total_r"])
    assert any(r["inference_status"] == "conditional_calendar_block_bootstrap"
               for r in pq.read_table(root / "parameter_effects.parquet").to_pylist())
    assert signatures(path) == before
    assert results.analyze_run(path, iterations=100)["identity"] == receipt["identity"]
    for name, checksum in receipt["checksums"].items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == checksum


@pytest.mark.parametrize("phase", ["observation", "backtest"])
def test_publisher_builds_prepared_analysis_after_committed_result(tmp_path, phase):
    from model_development.research_storage import write_json_atomic
    path, _ = fixture(tmp_path, phase=phase)
    ledger_before = signatures(path)["trades.parquet"]
    write_json_atomic(path, json.loads(path.read_text()))
    pointer = json.loads(path.with_name("analysis.json").read_text())
    assert pointer["status"] == "complete" and pointer["accounts"] == 8
    assert signatures(path)["trades.parquet"] == ledger_before
    assert json.loads(path.read_text())["status"] == "complete"


@pytest.mark.parametrize("phase", ["observation", "backtest"])
@pytest.mark.parametrize("empty", [False, True])
def test_bad_identity_is_rejected_even_without_comparisons_or_long_calendar(tmp_path, phase, empty):
    path, _ = fixture(tmp_path, phase=phase)
    run = json.loads(path.read_text())
    run["jobs"] = run["jobs"][:1]
    run["jobs"][0]["metadata"]["accounts"] = run["jobs"][0]["metadata"]["accounts"][:1]
    run["jobs"][0]["metadata"]["accounts"][0]["job_id"] = "unknown-account"
    path.write_text(json.dumps(run))
    table = pq.read_table(path.with_name("trades.parquet"))
    pq.write_table(table.slice(0, 0 if empty else 1), path.with_name("trades.parquet"))
    before = signatures(path)
    with pytest.raises(ValueError, match="account ledger totals disagree.*metric=trade_count"):
        results.analyze_run(path, iterations=100)
    assert signatures(path) == before
    assert not path.with_name("analysis.json").exists()


@pytest.mark.parametrize("phase", ["observation", "backtest"])
def test_empty_accounts_have_valid_zero_analysis(tmp_path, phase):
    path, _ = fixture(tmp_path, phase=phase)
    run = json.loads(path.read_text())
    for job in run["jobs"]:
        for account in job["metadata"]["accounts"]:
            account["metrics"] = observation_metrics([])
    path.write_text(json.dumps(run))
    table = pq.read_table(path.with_name("trades.parquet"))
    pq.write_table(table.slice(0, 0), path.with_name("trades.parquet"))
    receipt = results.analyze_run(path, iterations=100)
    summary = pq.read_table(path.parent / "analysis" / receipt["identity"] / "summary.parquet").to_pylist()
    assert len(summary) == 8 and all(row["trade_count"] == 0 and row["total_r"] == 0 for row in summary)


@pytest.mark.parametrize("disk", [False, True])
def test_explicit_configuration_disambiguates_reused_portfolio(tmp_path, disk):
    import pandas as pd
    frame = pd.DataFrame(dict(portfolio_id=["book", "book"],
        configuration_id=["one", "two"], instrument=["ONEUSDT", "ONEUSDT"],
        net_R=[1., 9.]))
    path = tmp_path/"run.json"
    frame.to_parquet(path.with_name("trades.parquet"), index=False)
    row = dict(path=str(path), portfolio="book", ledger_configuration="one",
               ledger_job=None, job="parent", instrument="ONEUSDT")
    result = results.read_ledger(row) if disk else results.read_ledger(row, master=frame)
    assert result.net_R.tolist() == [1.]


def test_raw_configuration_identity_reads_legacy_summary_without_replay(tmp_path, monkeypatch):
    import pandas as pd
    frame = pd.DataFrame(dict(configuration_id=["raw", "other"],
        instrument=["ONEUSDT", "ONEUSDT"], net_R=[1., 9.]))
    path=tmp_path/"run.json"
    frame.to_parquet(path.with_name("trades.parquet"), index=False)
    row=dict(path=str(path), portfolio=None, job="raw", instrument="ONEUSDT")
    assert results.read_ledger(row).net_R.tolist() == [1.]
    assert results.read_ledger(row, master=frame).net_R.tolist() == [1.]
    assert len(results.read_ledger(row, all_accounts=True)) == 2
