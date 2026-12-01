import json

from model_development.research_plan import RM, burst_cases
from model_development.research_results import catalog, detail, read_ledger


def test_catalog_preserves_saved_variation_and_status(tmp_path):
    first = tmp_path / "burst_breakout" / "runs" / "seed" / "run.json"
    first.parent.mkdir(parents=True)
    first.write_text(json.dumps({
        "phase": "observation", "run_id": "seed", "status": "failed",
        "jobs": [{
            "job_id": "a", "status": "complete", "model_config": {"max_fee_r": None, "new_feature": 7, "ema_slope_filter": True},
            "metadata": {"accounts": [
                {"portfolio_id": "a::long", "metrics": {"trade_count": 5}},
                {"portfolio_id": "a::short", "metrics": {"trade_count": 1}},
            ]},
        }, {"job_id": "b", "status": "failed", "model_config": {}}],
    }), encoding="utf-8")
    invalid = tmp_path / "incomplete.json"
    invalid.write_text("{", encoding="utf-8")
    rows, skipped = catalog([first, invalid])
    long, short, failed = rows

    assert len(skipped) == 1
    assert [row["trade_count"] for row in rows] == [5, 1, None]
    assert short["phase"] == "observation"
    assert long["config:max_fee_r"] is None
    assert long["config:new_feature"] == 7
    assert long["config:slope_filter"] == "ema200"
    assert "config:price_position_filter" not in long
    assert "config:max_fee_r" not in failed
    assert long["run_status"] == "failed" and long["job_status"] == "complete"
    assert detail(short)[3]["portfolio_id"] == "a::short"
    assert read_ledger(long) is None

def test_shared_direction_and_strategy_specific_setup(tmp_path):
    burst = tmp_path / "burst_breakout" / "runs" / "one" / "run.json"
    quiet = tmp_path / "quiet_breakout" / "runs" / "two" / "run.json"
    for path, config, extra in (
        (burst, {"setup_variant": "a", "long_only": False, "risk_management": "rm-d"}, {}),
        (quiet, {"require_volume_p75": True, "risk_management": "rm-d", "flow_timeframes": "3m_12m"},
         {"variation": "C"}),
    ):
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({
            "phase": "backtest", "requested_model_config": config, **extra,
        }), encoding="utf-8")

    (burst_row, quiet_row), skipped = catalog([burst, quiet])
    assert not skipped
    assert burst_row["strategy"] == "burst_breakout"
    assert quiet_row["strategy"] == "quiet_breakout"
    assert burst_row["config:setup_variant"] == "a"
    assert quiet_row["config:setup_variant"] == "C"
    assert burst_row["config:direction"] == "both"
    assert "config:direction" not in quiet_row
    assert burst_row["config:risk_management"] == quiet_row["config:risk_management"] == "rm-d"
    assert detail(burst_row)[2]["requested_model_config"]["long_only"] is False

def test_burst_sweep_keeps_flow_controls_and_rm_pairs_correlated():
    choices = dict(
        setup=["b"], lookback=[12, 16], confirmation=[False, True],
        cadence=["1m_5m", "3m_12m"], interpretation=["static", "dynamic"], gate=[False, True],
        slope=["off"], price_position=["off"], distance=["Off"], fees=["Off"], path=["Off"],
        stop=["POC"], hold=[24, 48], exit_pairs=[RM["rm-a"], RM["rm-e"]],
        sizing=["Off"], direction="both",
    )
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert not blocked
    assert len(cases) == 2 * 9 * 4
    assert len([x for x in cases if not x["flow_entry_confirmation"]]) == 2 * 4
    assert all(not x["entry_gate"] and "flow_timeframes" not in x
               for x in cases if not x["flow_entry_confirmation"])
    assert {(x["trailing"], x["partial_exit"]) for x in cases} == {RM["rm-a"], RM["rm-e"]}
    assert {x["lookback_hours"] for x in cases} == {12, 16}

    filters = dict(choices, slope=["off", "ema200", "weekly_rolling_vwap", "session_rolling_vwap"],
                   price_position=["off", "weekly_vwap", "session_vwap"])
    crossed, blocked, _ = burst_cases(filters, observe=False)
    assert len(crossed) == 12 * len(cases) and not blocked
    assert len({(x["slope_filter"], x["price_position_filter"]) for x in crossed}) == 12

    choices.update(confirmation=[True], cadence=["1m_5m"], interpretation=["static"], gate=[False],
                   exit_pairs=[RM["rm-a"]], hold=[48], sizing=["Off", "Dynamic sizing", "Capital addition"],
                   dynamic_multiplier=[1.5], dynamic_precondition=["initiative"], addition_limit=[0.8],
                   addition_trigger=[2], addition_stop=["active_stop"])
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert not blocked
    assert len(cases) == 6
    assert {x["position_sizing"] for x in cases} == {None, "initiative_1p5", "add_at_2r"}
    choices["sizing"] = ["Keduanya"]
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert not blocked
    assert len(cases) == 2 and cases[0]["position_sizing"] == "initiative_1p5_add_at_2r"
    assert burst_cases(choices, observe=True)[1] == 2

    union = dict(choices, interpretation=["static_or_persistence"], sizing=["Dynamic sizing", "Keduanya"])
    cases, blocked, _ = burst_cases(union, observe=False)
    assert len(cases) == 4 and not blocked
    assert {case["position_sizing"] for case in cases} == {"initiative_1p5", "initiative_1p5_add_at_2r"}
    assert burst_cases(union, observe=True)[1] == 4
    for interpretation in ("price_persistence", "dynamic"):
        assert burst_cases(dict(union, interpretation=[interpretation]), observe=False)[1] == 4

    choices.update(sizing=["Off", "Dynamic sizing"], dynamic_multiplier=[1.5, 2])
    cases, blocked, reasons = burst_cases(choices, observe=False)
    assert len(cases) == 4 and blocked == 2
    assert reasons["Subopsi Dynamic sizing belum didukung runner"] == 2

    choices.update(hold=[24, 48, 72], exit_pairs=[RM["rm-b"], ("none", RM["rm-b"][1])], sizing=["Off"])
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert not blocked and len(cases) == 12
    assert {x["risk_exit_hours"] for x in cases} == {24, 48, 72}

    choices["path"] = ["path_p5"]
    for observe in (False, True):
        cases, blocked, _ = burst_cases(choices, observe=observe)
        assert len(cases) == 12 and not blocked
        assert {case["entry_filter"] for case in cases} == {"path_p5"}

    choices["confirmation"] = [False]
    cases, blocked, reasons = burst_cases(choices, observe=False)
    assert not cases and blocked == 12
    assert reasons["Fitur Direct Entry memerlukan window 5, 10, 12, 15, 30, 60 menit"] == 12

    choices.update(
        confirmation=[False, True], cadence=["1m_5m", "3m_12m"], path=["Off", "path_p1"],
        feature_window_minutes=[5, 12], lookback=[24], hold=[24], exit_pairs=[RM["rm-a"]],
    )
    for observe in (False, True):
        cases, blocked, _ = burst_cases(choices, observe=observe)
        assert len(cases) == 7 and not blocked
        direct_p1 = [case for case in cases if not case["flow_entry_confirmation"] and case["entry_filter"]]
        assert [case["feature_window_minutes"] for case in direct_p1] == [5, 12]
        assert all("feature_window_minutes" not in case for case in cases if case not in direct_p1)
        assert {case["flow_timeframes"] for case in cases if case["flow_entry_confirmation"]} == {"1m_5m", "3m_12m"}

    choices.update(confirmation=[False], lookback=[12, 16], hold=[24, 48, 72],
                   exit_pairs=[RM["rm-b"], ("none", RM["rm-b"][1])])

    choices["direction"] = "short_only"
    choices["path"] = ["Off"]
    for observe in (False, True):
        cases, blocked, _ = burst_cases(choices, observe=observe)
        assert len(cases) == 12 and not blocked
        assert all(case["direction"] == "short_only" and "long_only" not in case for case in cases)

    choices.update(confirmation=[False, True], cadence=["1m_5m"], lookback=[24], hold=[24],
                   exit_pairs=[RM["rm-a"]], stop=["POC", "Opposite VA line", "Favored VA line"], distance=[85, 90, 95, 99])
    for observe in (False, True):
        cases, blocked, _ = burst_cases(choices, observe=observe)
        assert len(cases) == 24 and not blocked
        assert {case["stop_anchor"] for case in cases} == {"poc", "opposite_va_boundary", "breakout_side_va_boundary"}
        assert {case["max_risk_distance_percentile"] for case in cases} == {85, 90, 95, 99}
        assert all("feature_window_minutes" not in case for case in cases)

    choices.update(confirmation=[False], distance=["Off"], stop=["POC"], sizing=["Capital addition", "Keduanya"],
                   feature_window_minutes=[5], dynamic_multiplier=[1.5],
                   exit_pairs=[("none", "none"), RM["rm-b"], RM["rm-d"], RM["rm-e"]])
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert len(cases) == 8 and not blocked
    assert {case["position_sizing"] for case in cases} == {"add_at_2r", "initiative_1p5_add_at_2r"}
    assert all(len([case for case in cases if (case["trailing"], case["partial_exit"]) == pair]) == 2
               for pair in choices["exit_pairs"])
    assert burst_cases(choices, observe=True)[1] == 8


def test_direct_initiative_and_path_share_only_active_feature_windows():
    choices = dict(
        setup=["b"], lookback=[24], confirmation=[False, True], cadence=["1m_5m"],
        interpretation=["static"], gate=[False], slope=["off"], price_position=["off"], distance=["Off"], fees=["Off"],
        path=["Off"], stop=["POC"], hold=[24], exit_pairs=[RM["rm-a"]], direction="both",
        sizing=["Off", "Dynamic sizing"], dynamic_multiplier=[1.5], dynamic_precondition=["initiative"],
        feature_window_minutes=[5],
    )
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert len(cases) == 4 and not blocked
    assert sum(case.get("feature_window_minutes") == 5 for case in cases) == 1
    assert all("feature_window_minutes" not in case for case in cases if case["flow_entry_confirmation"])

    choices.update(path=["Off", "path_p1"], feature_window_minutes=[15, 30, 60])
    cases, blocked, _ = burst_cases(choices, observe=False)
    assert len(cases) == 14 and not blocked
    direct_both = [case for case in cases if not case["flow_entry_confirmation"]
                   and case["entry_filter"] and case["position_sizing"]]
    assert [case["feature_window_minutes"] for case in direct_both] == [15, 30, 60]
    baseline = [case for case in cases if not case["flow_entry_confirmation"]
                and not case["entry_filter"] and not case["position_sizing"]]
    assert len(baseline) == 1 and "feature_window_minutes" not in baseline[0]
    _, blocked, reasons = burst_cases(choices, observe=True)
    assert blocked == reasons["Observe fixed risk tidak mendukung dynamic sizing atau capital addition"] == 8
