import importlib.util
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

spec = importlib.util.spec_from_file_location("distance_study", Path(__file__).with_name("study.py"))
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)
from model_development.models.mean_reversion_by_volume_profile.distance_atr_study import controls


def test_unfiltered_candidates_paths_fees_and_causal_atr(tmp_path, monkeypatch):
    stamps = pd.date_range("2025-01-01", "2025-01-08", freq="min", inclusive="left", tz="UTC").as_unit("ms").asi8
    prices = 100 + .35 * np.sin(np.arange(len(stamps)) / 45)
    source = tmp_path / "SYNTHUSDT-aggTrades.parquet"
    def write(values):
        pq.write_table(pa.table(dict(timestamp=stamps, price=values, qty=np.ones(len(stamps)),
                                    agg_trade_id=np.arange(len(stamps), dtype=np.int64))), source)
    write(prices)
    monkeypatch.setattr(study, "build_basic_volume_profile", lambda *a, **kw: dict(
        poc_price=100., val=99.8, vah=100.2, total_volume=1000.))
    config = json.loads(Path(__file__).with_name("config.json").read_text())
    output = tmp_path / "first"
    study.run(source, date(2025, 1, 4), date(2025, 1, 5), output, config)
    receipt = json.loads((output / "receipt.json").read_text())
    assert receipt["status"] == "complete"
    candidates = pd.read_parquet(output / "candidates.parquet")
    assert len(candidates) == 2
    assert candidates.distance_pct.lt(.5).all()
    assert candidates.estimated_fee_r.gt(.2).all()
    assert candidates.atr14_1h.gt(0).all()
    np.testing.assert_allclose(candidates.net_r, candidates.gross_r-candidates.fee_r)
    np.testing.assert_allclose(candidates.estimated_fee_r,
        candidates.entry * .001 / candidates.risk_price)
    assert (candidates.feature_as_of_ms <= candidates.entry_ms).all()
    assert candidates.poc_hit_by_session_end.all()
    assert candidates.mfe_price.ge(0).all() and candidates.mae_price.ge(0).all()
    assert (output / "heatmap.png").stat().st_size > 0
    summary = pd.read_csv(output / "summary.csv")
    assert summary.loc[(summary.period == "all") & (summary.dimensions == "percent_band+atr_band"), "candidates"].sum() == 2
    with pytest.raises(FileExistsError):
        study.run(source, date(2025, 1, 4), date(2025, 1, 5), output, config)
    controlled = tmp_path / "controls"
    controls.run(output, controlled, draws=16)
    control_receipt = json.loads((controlled / "receipt.json").read_text())
    assert control_receipt["status"] == "complete" and control_receipt["paired_candidates"] == 2
    evidence = pd.read_parquet(controlled / "candidate_controls.parquet")
    assert evidence.paired.all() and evidence.control_mean_distance_pct.lt(.5).all()
    compared = pd.read_csv(controlled / "comparison.csv")
    total = compared[(compared.population == "all_candidates") & (compared.period == "all")
                     & (compared.metric == "net_total_r")].iloc[0]
    assert total.observed == pytest.approx(candidates.net_r.sum())
    assert 1/17 <= total.p_mc_one_sided <= 1
    controls.run(output, tmp_path / "repeat_controls", draws=16)
    assert (controlled / "null_totals.csv").read_bytes() == (tmp_path / "repeat_controls/null_totals.csv").read_bytes()
    with pytest.raises(FileExistsError):
        controls.run(output, controlled, draws=16)
    changed = prices.copy()
    changed[stamps >= study.vp.bounds(date(2025, 1, 4))[1]] += .01
    write(changed)
    with pytest.raises(ValueError, match="source identity/hash mismatch"):
        controls.run(output, tmp_path / "changed_source", draws=16)
    assert json.loads((tmp_path / "changed_source/receipt.json").read_text())["status"] == "failed"
    study.run(source, date(2025, 1, 4), date(2025, 1, 5), tmp_path / "future", config)
    future = pd.read_parquet(tmp_path / "future/candidates.parquet")
    # First entry's hourly feature was already available before altered prices.
    assert candidates.atr14_1h.iloc[0] == future.atr14_1h.iloc[0]


def test_summary_retains_candidates_without_atr():
    rows = pd.DataFrame(dict(atr14_1h=[np.nan], distance_pct=[.2], tp_distance_atr=[np.nan],
        estimated_fee_r=[.5], session_date=["2025-01-01"], status=["sl_first"], side=[1],
        poc_hit_by_session_end=[True], gross_r=[-1.], net_r=[-1.5], fee_r=[.5],
        mfe_atr=[np.nan], mae_atr=[np.nan], remaining_minutes=[60.]))
    result = study.summarize(rows)
    cells = result[(result.period == "all") & (result.dimensions == "percent_band+atr_band")]
    assert cells.candidates.sum() == 1 and cells.atr_band.tolist() == ["unavailable"]


@pytest.mark.parametrize("side", [1, -1])
def test_control_scorer_matches_core_crossing_prints(side):
    rng = np.random.default_rng(42)
    for prices in (np.array([100.]), np.array([100., 100., 100.]),
                   np.array([100., 103., 95., 102.]),
                   100+np.r_[0., rng.normal(0, .4, 200).cumsum()]):
        targets = np.array([.1, .5, 2., 10.])
        stamps = np.arange(len(prices)) // 2  # Multiple ordered prints in one millisecond.
        ids = np.arange(len(prices))
        for reward in (1., 1.2):
            scored = controls.score_targets(prices, side, targets, reward, 5.)
            for index, distance in enumerate(targets):
                reference = study.vp.score_touch(dict(side=side), prices, stamps, ids,
                    0, "first", "val", 100+side*distance, reward, 5.)
                for key in ("net", "gross", "fees"):
                    core_key = "fee_r" if key == "fees" else key+"_r"
                    assert scored[key][index] == pytest.approx(reference[core_key], abs=1e-10)
                assert scored["tp"][index] == (reference["status"] == "tp_first")
                assert scored["sl"][index] == (reference["status"] == "sl_first")
                assert scored["target_touch"][index] == bool(np.any(side*(prices[1:]-100) >= distance))


def test_control_geometry_is_entry_known_and_bands_match():
    from types import SimpleNamespace
    row = SimpleNamespace(side=1, entry=100., poc=103., val=102., vah=106.,
                          atr14_1h=1., distance_pct=3., tp_distance_atr=3.)
    assert controls.target_interval(row, 1.) == (2., 6.)
    row.poc, row.val, row.vah, row.atr14_1h = 101.2, 100.4, 103., .8
    row.distance_pct, row.tp_distance_atr = 1.2, 1.5
    assert controls.target_interval(row, 1.) == (1., 1.6)
    row.poc, row.val, row.vah, row.atr14_1h = 103., 102., 106., 1.
    row.distance_pct, row.tp_distance_atr = 3., 3.
    # Future outcomes cannot participate in the random target's admissible interval.
    row.net_r, row.status = -1000., "sl_first"
    assert controls.target_interval(row, 1.) == (2., 6.)
    row.side, row.poc, row.val, row.vah = -1, 97., 94., 98.
    assert controls.target_interval(row, 1.) == (2., 6.)
    row.val = row.vah = row.poc
    assert controls.target_interval(row, 1.) is None
    row.atr14_1h = np.nan
    assert controls.target_interval(row, 1.) is None
    row.atr14_1h, row.side = 1., 1
    with pytest.raises(ValueError, match="geometry"):
        controls.target_interval(row, 1.)


def test_control_portfolio_net_stability_and_holm():
    candidates = pd.DataFrame(dict(session_date=["2024-01-01", "2025-01-01", "2025-02-01"],
        side=[1, -1, 1], distance_pct=[3., 3., .2], tp_distance_atr=[3., 1., .2]))
    net = np.array([[1., -2., 3.], [0., -1., 2.], [-1., -2., 1.], [2., -2., 0.]])
    metrics = controls.portfolio_metrics(net, net+.1, net>0, net<0, net>0,
                                        np.array([2024, 2025, 2025]))
    assert metrics["max_drawdown_r"][0] == 2.
    assert metrics["profit_factor"][0] == 2.
    assert metrics["positive_years"][0] == 2
    compared, totals = controls.compare(candidates, np.ones(3, dtype=bool),
        dict(net=net, gross=net+.1, tp=net>0, sl=net<0, target_touch=net>0))
    primary = compared[(compared.period == "all") & (compared.metric == "net_total_r")]
    assert len(primary) == 3 and len(totals) == 3
    np.testing.assert_allclose(primary.p_mc_one_sided, [.25, .75, .5])
    np.testing.assert_allclose(primary.p_mc_holm_3, [.75, 1., 1.])
    excluded, _ = controls.compare(candidates, np.array([True, False, True]),
        dict(net=net, gross=net+.1, tp=net>0, sl=net<0, target_touch=net>0))
    paired_total = excluded[(excluded.population == "distance_ge_2pct")
                           & (excluded.period == "all") & (excluded.metric == "net_total_r")].iloc[0]
    assert paired_total.observed == 1. and paired_total.paired_candidates == 1
    assert paired_total.excluded_candidates == 1 and paired_total.eligible_candidates == 2
