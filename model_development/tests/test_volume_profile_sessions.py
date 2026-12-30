from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from model_development.models.mean_reversion_by_volume_profile import strategy as vp


def replay(prices, times=None, **settings):
    prices = np.asarray(prices, dtype=float)
    times = np.arange(len(prices), dtype=np.int64) if times is None else np.asarray(times, dtype=np.int64)
    arrays = (times, prices, np.ones(len(prices)), np.arange(len(prices), dtype=np.int64))
    base = dict(session_date="2026-01-01", valid_session=True, opening_ms=0,
                end_ms=int(times[-1])+1, val=98., vah=102., poc=100., location=False,
                status="no_selected_edge_touch")
    case = dict(candle_timeframe="aggtrades", open_location="both", outside_route="wait",
                boundary_selection="first", setup_pattern="first_touch", entry_timing="on_setup",
                reward_risk=1., min_target_distance_pct=2., filter_location_enabled=False,
                filter_operator="and", session_entry_profile="4x", retry_failed_candidate=False)
    case.update(settings)
    archive = SimpleNamespace(window=lambda *args: arrays)
    return vp.session_trades(pd.DataFrame([base]), archive, case, 4.)


def test_four_entries_halt_after_two_consecutive_net_losses():
    ledger, _ = replay([100, 98, 96, 100, 98, 96, 100, 98, 100])
    assert len(ledger) == 2
    assert ledger.session_net_loss_streak.tolist() == [1, 2]


def test_win_resets_streak_and_exit_has_no_cooldown():
    ledger, _ = replay([100, 98, 96, 100, 98, 100, 100, 98, 96, 100, 98, 100, 100, 98])
    assert len(ledger) == 4
    assert ledger.session_net_loss_streak.tolist() == [1, 0, 1, 0]
    assert ledger.entry_ms.max() < vp.HOUR
    assert (ledger.entry_ms.to_numpy()[1:] > ledger.exit_ms.to_numpy()[:-1]).all()


def test_failed_filter_hour_boundary_and_fresh_touch():
    prices = [100, 98, 100, 97, 100, 97, 100]
    times = [0, 1, 2, vp.HOUR, vp.HOUR+1, vp.HOUR+2, vp.HOUR+3]
    ledger, _ = replay(prices, times, min_target_distance_pct=2.5,
                       retry_failed_candidate=True, session_entry_profile="1x")
    assert len(ledger) == 1 and ledger.entry_ms.iloc[0] == vp.HOUR+2
    ledger, _ = replay(prices, times, min_target_distance_pct=2.5,
                       retry_failed_candidate=False, session_entry_profile="1x")
    assert ledger.empty


def test_return_inside_is_required_after_stop():
    ledger, _ = replay([100, 98, 96, 97, 98, 96])
    assert len(ledger) == 1


def test_new_failure_restarts_cooldown():
    h = vp.HOUR
    ledger, _ = replay([100, 98, 100, 98, 100, 97, 100, 97, 100],
        [0, 1, 2, h+1, h+2, 2*h, 2*h+1, 2*h+2, 2*h+3],
        min_target_distance_pct=2.5, retry_failed_candidate=True)
    assert len(ledger) == 1 and ledger.entry_ms.iloc[0] == 2*h+2


def test_new_controls_reject_unsupported_setup():
    with pytest.raises(ValueError, match="first_touch"):
        vp.validate_entry_filters(dict(session_entry_profile="4x", setup_pattern="second_touch"))


def test_two_atr_band_uses_closed_hour_and_inclusive_lower_bound():
    row = pd.DataFrame([dict(entry=98., tp=100., side=1, risk_price=2., entry_ms=vp.HOUR)])
    features = pd.DataFrame(dict(feature_as_of_ms=[0, vp.HOUR, vp.HOUR+1], atr14_1h=[2., 1., .01]))
    selected, _ = vp.apply_entry_filters(row, dict(tp_atr_band="2+"), 4., features)
    assert len(selected) == 1 and selected.tp_distance_atr.iloc[0] == 2.


@pytest.mark.parametrize("band,lower", [("0.5-3", .5), ("1-3", 1.), ("2-3", 2.)])
def test_three_atr_bands_include_lower_and_exclude_upper(band, lower):
    distances = np.array([lower - .01, lower, 2.99, 3.])
    rows = pd.DataFrame(dict(entry=100., tp=100. + distances, side=1,
                             risk_price=distances, entry_ms=vp.HOUR))
    features = pd.DataFrame(dict(feature_as_of_ms=[vp.HOUR], atr14_1h=[1.]))
    selected, _ = vp.apply_entry_filters(rows, dict(tp_atr_band=band), 4., features)
    assert selected.tp_distance_atr.tolist() == pytest.approx([lower, 2.99])


@pytest.mark.parametrize("mode", ["Observe", "Backtest"])
def test_new_session_policy_through_normal_runner(tmp_path, monkeypatch, mode):
    from model_development.tests.test_research_run import (
        _volume_profile_history_env, _volume_profile_settings, _run_volume_profile_job,
    )
    fixture = _volume_profile_history_env(tmp_path, monkeypatch, start="2026-10-01",
                                         dense_start="2026-10-01")
    case = dict(candle_timeframe="aggtrades", open_location="both", outside_route="wait",
        boundary_selection="first", setup_pattern="first_touch", entry_timing="on_setup",
        reward_risk=1., min_target_distance_pct=None, filter_location_enabled=False,
        filter_operator="and", boost_condition="none", risk_multiplier=1.,
        session_entry_profile="4x", retry_failed_candidate=True)
    job, ledger = _run_volume_profile_job(
        dict(_volume_profile_settings(mode, "2026-11-02", "2026-11-06"),
             dataset=fixture["path"].name), [case, dict(case, max_fee_r=0.)])
    assert len(ledger) > 5
    assert ledger.groupby("session_date").size().le(4).all()
    assert ledger.session_net_loss_streak.le(2).all()
    assert (ledger.entry_timestamp_ms.to_numpy()[1:] > ledger.exit_timestamp_ms.to_numpy()[:-1]).all()
    if mode == "Backtest":
        assert ledger.equity_before.nunique() > 1


def test_default_candidate_matches_pinned_historical_source():
    from model_development.models.mean_reversion_by_volume_profile.frozen_sizing_v31 import backtest as old
    prices = np.array([100., 98., 96., 100., 102., 100.])
    arrays = (np.arange(len(prices)), prices, np.ones(len(prices)), np.arange(len(prices)))
    row = dict(val=98., vah=102., poc=100., opening_ms=0, end_ms=10, location=False)
    touches = dict(val=np.array([1, 3]), vah=np.array([4]))
    settings = dict(open_location="both", boundary_selection="first")
    expected = old.score_setup(row.copy(), arrays, 0, len(prices), touches,
                               old.SetupRules(**settings), 1., 4., {}, {})
    actual = vp.score_setup(row.copy(), arrays, 0, len(prices), touches,
                            vp.SetupRules(**settings), 1., 4., {}, {})
    assert actual == expected
