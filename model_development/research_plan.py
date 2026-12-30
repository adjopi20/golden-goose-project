"""Expand research sweep selections into independent runner cases."""

from collections import Counter
from itertools import product
import json
from pathlib import Path

from model_development.models.burst_breakout.strategy import (
    DIRECT_FEATURE_WINDOWS, INITIATIVE_SIZING_FLOW_INTERPRETATIONS, RM_COMPONENTS, STOP_ANCHORS,
)


STOP_BY_LABEL = {label: anchor for anchor, label in STOP_ANCHORS.items()}
RM = {name: RM_COMPONENTS[name] for name in ("rm-a", "rm-b", "rm-d", "rm-e")}
RM_BY_PAIR = {pair: name for name, pair in RM.items()} | {("none", "none"): "none"}
SIZING = {
    "Off": (),
    "Dynamic sizing": ("Dynamic sizing",),
    "Capital addition": ("Capital addition",),
    "Keduanya": ("Dynamic sizing", "Capital addition"),
}
SIZING_FIELDS = {
    "Dynamic sizing": {
        "dynamic_multiplier": ("Pengali risiko awal", {1.5: "1,5× normal"}),
        "dynamic_precondition": ("Prasyarat", {"initiative": "Initiative tanpa exhaustion"}),
    },
    "Capital addition": {
        "addition_limit": ("Batas add", {0.8: "80% kuantitas dan risiko awal"}),
        "addition_trigger": ("Trigger", {2: "+2R"}),
        "addition_stop": ("Stop Loss", {"active_stop": "SL atau trailing aktif"}),
    },
}
DYNAMIC_BASE = (1.5, "initiative")
ADDITION_BASE = (0.8, 2, "active_stop")
SIZING_RECIPES = {
    ("Off", ()): None,
    ("Dynamic sizing", DYNAMIC_BASE): "initiative_1p5",
    ("Capital addition", ADDITION_BASE): "add_at_2r",
    ("Keduanya", DYNAMIC_BASE + ADDITION_BASE): "initiative_1p5_add_at_2r",
}


# Historical studies are browsable by their main research question.
VP_HISTORY = {
    "Setup": {
        "observation_2022_v01": "Reversal awal setelah 01:00 NY",
        "four_profiles_1300_v02": "Empat acuan POC untuk sesi 13:00–17:00",
        "poc_rr_aligned_v03": "Bias pagi dan posisi terhadap POC, entry 13:00",
        "previous_va_touch_v14": "First touch VAH/VAL",
        "open_poc_touch_v21": "Simple base: arah dari NY open terhadap POC",
        "second_push_utc_v17": "Second push, intrabar/final body, 15m–4h",
        "half_pullback_body_close_v19": "Retest body setelah pullback 50% via wick/close",
        "second_touch_base_v24": "First touch vs second touch, wick/close 15m",
    },
    "Order flow": {
        "va_orderflow_pre_touch_v16": "Agresi dan respons harga sebelum touch",
        "push_orderflow_v20": "Absorption dan exhaustion pada push",
        "delta_divergence_v23": "CVD dan divergence delta 15 menit",
    },
    "Filter entry": {
        "vwap_daily_utc_v05": "Filter VWAP harian beku",
        "frozen_vwap_bands_v07": "Observasi band VWAP beku",
        "rolling_24h_vwap_bands_v08": "Observasi band VWAP rolling 24 jam",
        "edge_context_v09": "Delta, volume, ADX, efficiency ratio dan konteks",
        "edge_context_value_areas_v09": "Data pelengkap value area",
        "edge_context_with_va_v09": "Perilaku terhadap value area",
        "volatility_context_v10": "Volatilitas pada entry 13:00",
        "adx4h_quality_v11": "Kualitas trade yang lolos ADX 4H",
        "previous_va_open_inside_v15": "Open di dalam value area",
        "second_push_regimes_v18": "Konteks regime pada second push",
        "simple_base_filters_v25": "Lokasi open / jarak target",
        "fixed_distance_v26": "Minimum jarak POC: 0,3 / 0,5 / 0,7 / 1 / 2%",
        "filter_sets_v27": "Irisan AND dan gabungan OR",
        "macro_volatility_v29": "ATR% dan deviasi return 30 hari, tiga regime",
    },
    "Risk management": {
        "poc_rr_performance_v04": "TP/SL 1:1 dan time exit sebelum 17:00",
        "profile_end_stop_v22": "SL di ujung profile, risiko dibatasi 1:1",
        "rr_checkpoint_v28": "Reward:risk 1 / 1,2 / 1,5 / 1,8 / 2",
    },
    "Position sizing": {
        "edge_sizing_v12": "Sizing konteks 0,5–1,5×",
        "va_previous_adx_sizing_v13": "Filter VA dengan sizing ADX 4H",
        "conditional_sizing_v30": "Boost lokasi, ATR tinggi, atau AND",
        "frozen_sizing_v31_full": "Full backtest: 14 skenario sizing per pair",
        "kelly_mc_v32_5000": "Risiko tetap, Kelly dan Monte Carlo",
    },
}


def sizing_fields(mode):
    return {name: field for group in SIZING[mode] for name, field in SIZING_FIELDS[group].items()}


def burst_cases(choices, *, observe):
    if not choices.get("candle", ["1h"]):
        return [], 0, Counter()
    flows = []
    if False in choices["confirmation"]:
        flows.append({"flow_entry_confirmation": False, "entry_gate": False})
    if True in choices["confirmation"]:
        for cadence, interpretation, gate in product(
            choices["cadence"], choices["interpretation"], choices["gate"],
        ):
            flows.append({
                "flow_entry_confirmation": True, "flow_timeframes": cadence,
                "flow_interpretation": interpretation, "entry_gate": gate,
            })

    exits = dict.fromkeys(choices["exit_pairs"])

    ready, blocked = [], Counter()
    count = 0
    risk_options = product(choices["stop"], choices["hold"], exits)
    entry_options = product(choices["slope"], choices["price_position"], choices["distance"], choices["fees"])
    sizing_options = [
        (mode, components)
        for mode in choices["sizing"]
        for components in product(*(choices[name] for name in sizing_fields(mode)))
    ]
    entry_modes = []
    for flow, path, recipe in product(flows, choices["path"], sizing_options):
        uses_direct_window = not flow["flow_entry_confirmation"] and (path != "Off" or "Dynamic sizing" in SIZING[recipe[0]])
        windows = (choices.get("feature_window_minutes") or [None]) if uses_direct_window else [None]
        entry_modes.extend((flow, path, recipe, window, uses_direct_window) for window in windows)

    for setup, lookback, entry_mode, risk, filters, daily_profile in product(
        choices["setup"], choices["lookback"], entry_modes, risk_options, entry_options,
        choices.get("daily_entry_profile", ["1x"]),
    ):
        flow, path, sizing_recipe, window, uses_direct_window = entry_mode
        sizing, _ = sizing_recipe
        stop, hold, (trail, partial) = risk
        slope, price_position, distance, fees = filters
        confirmed = flow["flow_entry_confirmation"]
        reasons = []
        if stop not in STOP_BY_LABEL:
            reasons.append(f"Stop {stop} belum didukung Burst")
        if uses_direct_window and (type(window) is not int or window not in DIRECT_FEATURE_WINDOWS):
            allowed = ", ".join(map(str, DIRECT_FEATURE_WINDOWS))
            reasons.append(f"Fitur Direct Entry memerlukan window {allowed} menit")
        if sizing_recipe not in SIZING_RECIPES:
            reasons.append(f"Subopsi {sizing} belum didukung runner")
        if sizing != "Off" and observe:
            reasons.append("Observe fixed risk tidak mendukung dynamic sizing atau capital addition")
        if (confirmed and "Dynamic sizing" in SIZING[sizing]
                and flow["flow_interpretation"] not in INITIATIVE_SIZING_FLOW_INTERPRETATIONS):
            reasons.append("Dynamic sizing pada Flow On memerlukan Static atau Static || Price Persistence")
        if reasons:
            for reason in reasons:
                blocked[reason] += 1
            count += 1
            continue

        case = {
            "mode": "profile_burst", "profile_timeframe": choices.get("candle", ["1h"])[0],
            "daily_entry_profile": daily_profile, "direction": choices["direction"], "stop_anchor": STOP_BY_LABEL[stop],
            "setup_variant": setup, "lookback_hours": lookback, **flow,
            "slope_filter": slope, "price_position_filter": price_position,
            "max_risk_distance_percentile": None if distance == "Off" else distance,
            "max_fee_r": None if fees == "Off" else fees, "entry_filter": None if path == "Off" else path,
            "trailing": trail, "partial_exit": partial, "risk_exit_hours": hold, "position_sizing": SIZING_RECIPES[sizing_recipe],
        }
        if window is not None:
            case["feature_window_minutes"] = window
        ready.append(case)
    return ready, count, blocked


VP_FILTERS = {
    "off": "Off", "distance": "Jarak", "location": "Lokasi open",
    "intersection": "Jarak AND lokasi open", "union": "Jarak OR open di luar VA",
}
VP_FILTER_FIELDS = {field["id"]: field for field in json.loads(
    (Path(__file__).resolve().parents[1] / "docs/catalogue/mean_reversion_by_volume_profile.json").read_text(encoding="utf-8")
)["fields"]}
VP_OPEN_LOCATIONS = ("inside", "outside_inclusive", "both")
VP_BOOSTS = {
    "none": "Off", "location": "Open di luar VA", "atr_high": "ATR% 30 hari tinggi",
    "location_and_atr": "Open di luar VA AND ATR tinggi",
}
VP_SETUPS = {"open_poc": "Bias open terhadap POC", "first_edge": "A · batas VA pertama"}
VP_PROFILE_WINDOWS = {
    "previous_ny_24h": "Previous Day (09:30 Previous Day–09:30)",
    "pre_ny": "Pre-NY (01:30–09:30)",
}
VP_SETUP_LABELS = {
    "candle_timeframe": "Candle",
    "open_location": "NY Open location",
    "outside_route": "Setup saat open di luar VA",
    "boundary_selection": "Boundary selection",
    "setup_pattern": "Pola setup",
    "candle_open_rule": "Candle open terhadap batas",
    "candle_close_rule": "Candle close terhadap batas",
    "pullback_rule": "Syarat pullback",
    "entry_timing": "Entry execution",
    "order_flow_signal": "Order flow confirmation",
    "poc_before_entry": "POC sebelum entry",
}
VP_SETUP_VALUES = {
    "candle_timeframe": {"aggtrades": "AggTrades", "30m": "30m", "1h": "1H", "2h": "2H", "4h": "4H"},
    "open_location": {"inside": "Di dalam VA", "outside_inclusive": "Di luar VA",
                      "both": "Di dalam OR di luar VA", "any": "Semua lokasi (historis)",
                      "outside": "Di luar VA, batas eksklusif (historis)",
                      "inside_or_outside": "Di dalam OR di luar VA, batas eksklusif (historis)"},
    "outside_route": {"wait": "Tunggu sentuhan batas", "direct": "Kandidat langsung saat NY open"},
    "boundary_selection": {"first": "Batas pertama", "favored": "Favored · sisi open",
                           "adverse": "Adverse · sisi seberang"},
    "setup_pattern": {"first_touch": "First touch", "second_touch": "Second touch",
                      "first_push": "First push · body final", "second_push": "Second push · body final",
                      "second_push_intrabar": "Second push · body retest intrabar"},
    "candle_open_rule": {"any": "Bebas", "inside": "Sisi menuju POC", "outside": "Sisi menjauhi POC"},
    "candle_close_rule": {"any": "Bebas", "inside": "Sisi menuju POC", "outside": "Sisi menjauhi POC"},
    "pullback_rule": {"inside_closer": "Close di dalam VA dan lebih dekat ke POC",
                      "half_touch": "Sentuh 50% menuju POC", "half_close": "Close melewati 50% menuju POC"},
    "entry_timing": {"on_setup": "Print saat setup siap", "next_print": "Next print",
                     "next_candle": "Next candle", "flow": "Setelah order flow"},
    "order_flow_signal": {"off": "Off", "cvd": "CVD divergence", "delta15": "Delta divergence 15m"},
    "poc_before_entry": {"allow": "Lanjut", "cancel": "Batalkan kandidat"},
}

VP_DISTANCES = (0.3, 0.5, 0.7, 1.0, 2.0)
VP_REWARDS = (1.0, 1.2, 1.5, 1.8, 2.0)
VP_MULTIPLIERS = (1.5, 2.0)
VWAP_CANDLES = ("15m", "30m", "1h", "2h", "4h", "8h", "1d")
VWAP_MODES = {
    "base": "Band touch", "retest": "Retest initiative (15m)",
    "micro_price": "Micro breakout harga (5m)", "micro_flow": "Micro breakout + flow (5m)",
    "burst": "Burst flow (1m)",
}
VWAP_ANCHORS = {"month": "Bulanan", "week": "Mingguan", "session": "Harian UTC"}
VWAP_FLOW = {"off": "Off", "ready": "Flow tersedia", "initiative": "Initiative"}


def vp_setup_choices(choices):
    if "boundary_selection" not in choices:
        for setup in choices["setup"]:
            yield dict(setup_variant=setup)
        return
    timings = []
    if False in choices["flow_enabled"]:
        timings.extend((timing, "off") for timing in choices["entry_timing"])
    if True in choices["flow_enabled"]:
        timings.extend(("flow", signal) for signal in choices["order_flow_signal"])
    for candle, location, poc, (timing, signal) in product(
        choices["candle_timeframe"], choices["open_location"], choices["poc_before_entry"], timings,
    ):
        routes = ["wait"] if location == "inside" else choices["outside_route"]
        for route in routes:
            if location in {"outside", "outside_inclusive"} and route == "direct":
                outlines = [("favored", "first_touch", "any", "any", "half_touch")]
            else:
                opens = choices["candle_open_rule"] if candle != "aggtrades" else ["any"]
                closes = choices["candle_close_rule"] if candle != "aggtrades" else ["any"]
                outlines = ((boundary, pattern, op, cl, pullback)
                            for boundary, pattern, op, cl in product(
                                choices["boundary_selection"], choices["setup_pattern"], opens, closes)
                            for pullback in (choices["pullback_rule"] if pattern.startswith("second") else ["half_touch"]))
            for boundary, pattern, op, cl, pullback in outlines:
                yield dict(candle_timeframe=candle, open_location=location, outside_route=route,
                           boundary_selection=boundary, setup_pattern=pattern, candle_open_rule=op,
                           candle_close_rule=cl, pullback_rule=pullback, entry_timing=timing,
                           order_flow_signal=signal, poc_before_entry=poc)


def vp_filter_choices(choices):
    if "distance_filter" not in choices:
        for preset in choices["entry_filter"]:
            thresholds = choices["distance"] if preset in {"distance", "union", "intersection"} else [None]
            for threshold in thresholds:
                yield {"entry_filter_preset": preset, "min_target_distance_pct": threshold}
        return
    for threshold, location in product(choices["distance_filter"], choices["location_filter"]):
        operators = choices["filter_operator"] if threshold is not None and location else ["and"]
        for operator in operators:
            yield dict(min_target_distance_pct=threshold, filter_location_enabled=location,
                       filter_operator=operator)


def volume_profile_cases(choices, *, observe):
    from model_development.models.mean_reversion_by_volume_profile.strategy import (
        setup_rules, validate_setup_rules, validate_entry_filters,
    )

    ready, blocked = [], Counter()
    setup_choices = []
    for setup in vp_setup_choices(choices):
        try:
            validate_setup_rules(setup_rules(setup))
        except ValueError as error:
            setup_choices.append((setup, str(error)))
        else:
            setup_choices.append((setup, None))
    for profile_window, (setup, reason), filters, reward, boost in product(
        choices.get("profile_window", ["previous_ny_24h"]), setup_choices,
        list(vp_filter_choices(choices)), choices["reward"], choices["boost"],
    ):
        multipliers = choices["multiplier"] if boost != "none" else [1.0]
        for multiple in multipliers:
            if reason:
                blocked[reason] += 1
                continue
            if observe and boost != "none":
                blocked["Observe memakai risiko tetap. Gunakan Backtest untuk boost."] += 1
                continue
            if setup.get("setup_variant") == "first_edge" or setup.get("open_location") == "inside":
                if filters.get("entry_filter_preset") in {"location", "intersection", "union"}:
                    blocked["NY open di dalam VA · filter lokasi di luar VA gugur atau setara dengan Jarak."] += 1
                    continue
                if boost in {"location", "location_and_atr"}:
                    blocked["NY open di dalam VA · boost open di luar VA tidak bisa aktif."] += 1
                    continue
            ready.append(dict(profile_window=profile_window, **setup, **filters,
                              reward_risk=reward, boost_condition=boost, risk_multiplier=multiple))
    expanded = []
    fields = ("max_fee_r", "max_fee_tp", "tp_atr_band", "ema_endpoint_filter",
              "retry_failed_candidate", "session_entry_profile")
    for case in ready:
        for values in product(*(choices.get(name, [VP_FILTER_FIELDS[name]["default"]]) for name in fields)):
            resolved = dict(case, **dict(zip(fields, values)))
            try:
                validate_entry_filters(resolved)
            except ValueError as error:
                blocked[str(error)] += 1
                continue
            expanded.append(resolved)
    return expanded, sum(blocked.values()), blocked


def vwap_cases(choices, *, observe):
    ready, blocked = [], Counter()
    for setup, candle, anchor, sd in product(
        choices["setup"], choices["candle"], choices["anchor"], choices["sd"],
    ):
        common = dict(timeframe=candle, anchor_period=anchor, sd_levels=[sd])
        if setup == "base":
            ready.extend(dict(common, order_flow_entry=flow, daily_er_max=er)
                         for flow, er in product(choices["flow"], choices["er"]))
        elif candle != "8h":
            blocked["Retest initiative, micro breakout, dan Burst flow memakai candle setup 8H."] += 1
        elif not observe and setup in {"micro_price", "micro_flow", "burst"}:
            blocked["Micro breakout dan Burst flow memakai runner Observe raw-print."] += 1
        else:
            flag = {
                "retest": {"retest_initiative": True},
                "micro_price": {"micro_breakout": True, "micro_breakout_require_flow": False},
                "micro_flow": {"micro_breakout": True},
                "burst": {"burst_flow_confirmation": True},
            }
            ready.append(dict(common, **flag))
    return ready, sum(blocked.values()), blocked


def load_rolling_catalogue():
    path = Path(__file__).resolve().parents[1] / "docs/catalogue/mean_reversion_with_rolling_volume_profile.json"
    return json.loads(path.read_text(encoding="utf-8"))


ROLLING_CATALOGUE = load_rolling_catalogue()
ROLLING_PROFILE = Path(ROLLING_CATALOGUE["source"][0]).parent.name


def rolling_profile_warmup_start(cases, start_ms):
    from model_development.phase_1.observe import load_model

    model = Path(__file__).resolve().parent / "models" / ROLLING_PROFILE / "strategy.py"
    config_type = type(load_model(model, {}).config)
    return min(config_type(**case).warmup_start_ms(start_ms) for case in cases)


def rolling_profile_cases(choices, *, observe=True, catalogue=None):
    from model_development.phase_1.observe import load_model

    fields = (catalogue if catalogue is not None else load_rolling_catalogue())["fields"]
    windows = next(field for field in fields if field["id"] == "rolling_window")
    window_values = {option["value"]: option["runner_values"] for option in windows["alternatives"]}
    for field in fields:
        allowed = [option["value"] for option in field["alternatives"]]
        if any(value not in allowed for value in choices[field["id"]]):
            raise ValueError(f"Alternatif tidak terdaftar: {field['gui_title']}")
    model = Path(__file__).resolve().parent / "models" / ROLLING_PROFILE / "strategy.py"
    config_type = type(load_model(model, {}).config)
    cases = {}
    blocked = {}
    keys = [field["runner_key"] for field in fields]
    for mode, stop_mode in product(choices["entry_mode"], choices["stop_mode"]):
        selected = {field["id"]: choices[field["id"]] for field in fields}
        selected["entry_mode"] = [mode]
        selected["stop_mode"] = [stop_mode]
        if stop_mode != "profile":
            selected["stop_buffer_fraction"] = [0.0]
        if stop_mode != "reward_risk":
            selected["reward_risk"] = [1.0]
        if stop_mode != "attempt_extreme_minimum":
            selected["minimum_stop_to_target"] = [1.0]
        if stop_mode != "attempt_extreme":
            selected["min_extreme_stop_to_target"] = [None]
        if mode == "extreme":
            selected.update(recent_bars=[1], confirmation_hours=[1], max_poc_distance=[0.0], horizon_hours=[24])
        elif mode == "touch":
            selected["confirmation_hours"] = [1]
        for values in product(*(selected[field["id"]] for field in fields)):
            case = dict(zip(keys, values))
            case.update(window_values[case.pop("rolling_window")])
            key = tuple(case.values())
            if key in cases or key in blocked:
                continue
            try:
                config_type(**case)
            except ValueError as error:
                blocked[key] = str(error)
                continue
            cases[key] = case
    reasons = {}
    for reason in blocked.values():
        reasons[reason] = reasons.get(reason, 0)+1
    return list(cases.values()), len(blocked), reasons
