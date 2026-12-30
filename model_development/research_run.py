"""Local research dispatch and status for the Streamlit GUI."""

from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from itertools import chain
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import gettempdir
import traceback
from uuid import uuid4

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from model_development.models.burst_breakout.strategy import INITIATIVE_SIZING_MODES, vwap_history_start
from model_development.research_plan import ROLLING_PROFILE, rolling_profile_warmup_start
from model_development.observation_cache import source_identity
from model_development.phase_1.observe import infer_instrument
from utils.engine.adapters.paper_execution import Config, validate_config
from model_development.research_storage import BatchStore, RunBusy, digest, exclusive_lock, replace_file, write_json_atomic, physical_path, read_json_file, record_failure, report_secondary


ROOT = Path(__file__).resolve().parents[1]
STORAGE = ROOT / "storage"
MODEL = ROOT / "model_development" / "models" / "burst_breakout" / "strategy.py"
RUNS = MODEL.parent / "runs"
VOLUME_PROFILE = "mean_reversion_by_volume_profile"
VWAP = "mean_reversion_by_vwap"
VWAP_MODEL = MODEL.parent.parent / VWAP / "monthly_sd_reversion.py"
ROLLING_MODEL = MODEL.parent.parent / ROLLING_PROFILE / "strategy.py"
SWEEP_STRATEGIES = ("burst_breakout", VOLUME_PROFILE, VWAP, ROLLING_PROFILE)
VP_MODEL = MODEL.parent.parent / VOLUME_PROFILE / "strategy.py"
VP_RUNS = VP_MODEL.parent / "runs"
VP_ORIGINAL = VP_RUNS / "frozen_sizing_v31_full"
VP_PAIRS = ("LTCUSDC", "LTCUSDT")
VP_REPLAY_FILES = ("config_snapshot.json", "sessions.csv", "trades.parquet", "summary.csv")
ACTIVE_STATES = {"queued", "running"}
PILOT_SOURCE = dict(venue="binance", product="usd-m", symbol="BTCUSDC",
                    segment="oct-nov-2026-sequence", version=2)


def pilot_cli(action, source, *args, directory=None):
    env = os.environ.copy()
    if not env.get("GG_RESEARCH_PILOT_PASSWORD"):
        password_file = Path(gettempdir()) / "golden-goose-research-pilot.password"
        try:
            env["GG_RESEARCH_PILOT_PASSWORD"] = password_file.read_text(encoding="utf-8").strip()
        except OSError:
            raise ValueError("Atur kata sandi Docker pilot PostgreSQL untuk membuka sumber ini.") from None
    mount = ["--volume", f"{physical_path(directory)}:/out"] if directory is not None else []
    identity = [part for key in ("venue", "product", "symbol", "segment", "version")
                for part in (f"--{key}", str(source[key]))]
    command = ["docker", "--context", "desktop-linux", "compose", "-f",
               "model_development/research-pilot.compose.yaml", "run", "--rm", "--no-deps", "-T",
               *mount, "cli", action, *identity, *args]
    try:
        result = subprocess.run(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=20 if action == "bounds" else 300, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("PostgreSQL pilot tidak dapat diakses lewat Docker Desktop.") from None
    if result.returncode:
        prefix = "Dataset pilot failed: "
        detail = next((line[len(prefix):] for line in result.stderr.splitlines() if line.startswith(prefix)), None)
        raise ValueError(detail or "Periksa koneksi dan status PostgreSQL pilot di Docker Desktop.")
    return json.loads(result.stdout)


def pilot_info(source):
    symbol = source["symbol"]
    if source.get("backend") == "monthly":
        from utils.dataset_store import local_root, local_parts
        parts=local_parts(local_root(),source)
        if not parts:
            raise ValueError("Aset belum terdaftar di katalog bulanan.")
        return dict(first=parts[0]["first"],last=parts[-1]["last"],parts=parts,
                    instrument=symbol,quote=symbol[-4:],aggressor_side=True)
    return {**pilot_cli("bounds", source), "instrument": symbol, "quote": symbol[-4:]}


def burst_warmup_hours(start_ms, cases):
    hour = 3_600_000
    return max(max(case["lookback_hours"] + 1,
                   201 if case.get("slope_filter") == "ema200" else 0,
                   (start_ms - vwap_history_start(
                       start_ms, case.get("slope_filter", "off"), case.get("price_position_filter", "off"))) // hour)
               for case in cases)


def burst_warmup_notice(settings, cases, info):
    """Shared GUI notice from each supported model's history requirement."""
    strategy = settings.get("strategy", "burst_breakout")
    start = int(pd.Timestamp(settings["first"], tz="UTC").timestamp() * 1000)
    if strategy == ROLLING_PROFILE:
        required = rolling_profile_warmup_start(cases, start)
    elif strategy == VOLUME_PROFILE:
        required = volume_profile_history(settings, cases, info)["required_start_ms"]
    elif strategy == "burst_breakout":
        required = start - burst_warmup_hours(start, cases) * 3_600_000
    else:
        return None
    hours = (start - required + 3_599_999) // 3_600_000
    if info["first"] <= required:
        return None
    available = pd.Timestamp(info["first"], unit="ms", tz="UTC")
    return (f"Warm-up otomatis: kebutuhan riwayat terpanjang {hours} jam; "
            f"data tersedia mulai {available:%Y-%m-%d %H:%M:%S} UTC. "
            "Riwayat sebelum tanggal mulai dipakai jika tersedia. Setiap kombinasi menunggu "
            "profil dan indikatornya siap; bagian awal periode dapat tanpa trade. "
            "Tidak ada candle atau data historis yang dibuat-buat.")


def volume_profile_history(settings, cases, info):
    from model_development.models.mean_reversion_by_volume_profile import strategy as backtest

    first, last = (date.fromisoformat(settings[key]) for key in ("first", "last"))
    start = min(backtest.bounds(first, case.get("profile_window", backtest.DEFAULT_PROFILE_WINDOW))[0]
                for case in cases)
    # add_regimes joins a UTC daily state before each entry. Even when ATR is
    # unused, the first session needs the preceding completed UTC daily bar.
    # When the profile window starts on or after the session's UTC day, include
    # that preceding UTC day explicitly.
    first_utc = (first - date(1970, 1, 1)).days * backtest.DAY
    if start >= first_utc:
        start = min(start, first_utc - backtest.DAY)
    entry_start = backtest.bounds(first)[1] // backtest.HOUR * backtest.HOUR
    if any(case.get("ema_endpoint_filter", False) for case in cases):
        start = min(start, entry_start - 399 * backtest.HOUR)
    if any(case.get("tp_atr_band", "off") != "off" for case in cases):
        start = min(start, entry_start - 24 * backtest.HOUR)
    atr_required = settings["mode"] == "Backtest" and any(
        case.get("boost_condition", "none") in ("atr_high", "location_and_atr") for case in cases)
    if atr_required:
        # NY calibration availability selects UTC ATR states; include their previous close.
        train = backtest.block_start(first) - pd.DateOffset(months=backtest.RULES["calibration_months"])
        atr_start = backtest.ny_midnight(train) // backtest.DAY * backtest.DAY - backtest.RULES["atr_days"] * backtest.DAY
        start = min(start, atr_start)
    return dict(version=1, source_start_ms=info["first"], required_start_ms=start, atr_required=atr_required,
                window=[max(info["first"], start), min(info["last"] + 1, backtest.bounds(last)[-1])])


def pilot_window(settings, cases, info):
    first = date.fromisoformat(settings["first"])
    last = date.fromisoformat(settings["last"])
    start = (first - date(1970, 1, 1)).days * 86_400_000
    end = (last - date(1970, 1, 1)).days * 86_400_000 + 86_400_000
    hour = 3_600_000
    if settings.get("strategy") == VOLUME_PROFILE:
        return volume_profile_history(settings, cases, info)["window"]
    if settings.get("strategy") == ROLLING_PROFILE:
        return [max(info["first"], rolling_profile_warmup_start(cases, start)),
                min(info["last"] + 1, end)]
    lower = start - burst_warmup_hours(start, cases) * hour
    for case in cases:
        if case.get("slope_filter") == "ema200":
            lower = info["first"]
        if case.get("position_exit") == "hourly-atr":
            lower = min(lower, max(info["first"], start - 30 * 24 * hour))
    return [max(info["first"], lower), min(info["last"] + 1, end)]


def dataset_path(dataset, *, root=None):
    root = STORAGE if root is None else root
    path = physical_path(root / dataset).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Pilih file aggTrades yang ada di storage.")
    return path


def list_datasets():
    datasets = []
    for candidate in sorted(STORAGE.glob("**/*-aggTrades-*.parquet")):
        name = candidate.relative_to(STORAGE).as_posix()
        try:
            path = dataset_path(name)
            symbol = infer_instrument([path])
        except (OSError, ValueError):
            continue
        if symbol.endswith(("USDT", "USDC")) and len(symbol) > 4:
            datasets.append(name)
    return datasets


def dataset_info(dataset, *, root=None):
    path = dataset_path(dataset, root=root)
    instrument = infer_instrument([path])
    if not instrument.endswith(("USDT", "USDC")) or len(instrument) <= 4:
        raise ValueError("Dataset harus menyatakan pair USDT atau USDC pada nama file.")
    with pq.ParquetFile(path) as source:
        schema = source.schema_arrow
        if not {"timestamp", "price", "qty", "agg_trade_id"}.issubset(schema.names):
            raise ValueError("Dataset tidak memiliki kolom raw aggTrades yang diperlukan.")
        if not all(pa.types.is_integer(schema.field(name).type) for name in ("timestamp", "agg_trade_id")):
            raise ValueError("Timestamp dan aggTrade ID harus bertipe integer.")
        col = schema.get_field_index("timestamp")
        first, last = None, None
        for index in range(source.num_row_groups):
            group = source.metadata.row_group(index)
            stats = group.column(col).statistics
            if stats is None or not stats.has_min_max:
                raise ValueError("Statistik timestamp Parquet diperlukan untuk replay.")
            first = stats.min if first is None else min(first, stats.min)
            last = stats.max if last is None else max(last, stats.max)
        if first is None or first <= 0 or last < first:
            raise ValueError("Dataset tidak memiliki cakupan timestamp yang valid.")
    return dict(path=str(path), instrument=instrument, quote=instrument[-4:], first=first, last=last,
                aggressor_side="is_buyer_maker" in schema.names)


def is_v31_replay(settings):
    return settings.get("strategy") == VOLUME_PROFILE and "input_mode" in settings


def model_path(settings):
    return {VOLUME_PROFILE: VP_MODEL, VWAP: VWAP_MODEL, ROLLING_PROFILE: ROLLING_MODEL}.get(settings.get("strategy"), MODEL)


def validate_launch(settings, cases, info):
    if settings["mode"] not in ("Observe", "Backtest") or not cases:
        raise ValueError("Pilih mode dan kombinasi yang valid.")
    if not settings.get("first") or not settings.get("last"):
        raise ValueError("Isi periode yang valid.")
    first = date.fromisoformat(settings["first"])
    last = date.fromisoformat(settings["last"])
    if first > last:
        raise ValueError("Tanggal mulai harus sebelum atau sama dengan tanggal akhir.")
    start_ms = (first - date(1970, 1, 1)).days * 86_400_000
    end_ms = (last - date(1970, 1, 1)).days * 86_400_000 + 86_400_000
    strategy = settings.get("strategy", "burst_breakout")
    if strategy == VOLUME_PROFILE:
        from model_development.models.mean_reversion_by_volume_profile.strategy import (
            DEFAULT_PROFILE_WINDOW, PROFILE_WINDOWS, entry_filter_preset, setup_rules, validate_setup_rules,
        )
        from utils.market_session import NY

        if any(case.get("profile_window", DEFAULT_PROFILE_WINDOW) not in PROFILE_WINDOWS for case in cases):
            raise ValueError("Lookback profile tidak dikenal.")
        for case in cases:
            validate_setup_rules(setup_rules(case))
            entry_filter_preset(case)
            from model_development.models.mean_reversion_by_volume_profile.strategy import validate_entry_filters
            validate_entry_filters(case)
        left, right = [pd.Timestamp(info[name], unit="ms", tz="UTC").tz_convert(NY).date()
                       for name in ("first", "last")]
        if not left <= first <= last <= right:
            raise ValueError("Tanggal sesi NY harus berada dalam cakupan dataset.")
        if settings["id_policy"] != "error":
            raise ValueError("Volume Profile mengecualikan sesi dengan data terputus.")
        if settings["mode"] == "Observe" and any(case["boost_condition"] != "none" for case in cases):
            raise ValueError("Observe memakai risiko tetap.")
    elif strategy == ROLLING_PROFILE:
        from model_development.phase_1.observe import load_model

        if settings["id_policy"] != "error":
            raise ValueError("Rolling Volume Profile memerlukan ID kontinu tanpa segmentasi.")
        longest = max(cases, key=lambda case: case["lookback_bars"] * (900_000 if case.get("calculation_timeframe", "1h") == "15m" else 3_600_000))
        left, right = [pd.Timestamp(info[name], unit="ms", tz="UTC").date()
                       for name in ("first", "last")]
        if not left <= first <= last <= right:
            raise ValueError("Tanggal UTC harus berada dalam cakupan dataset; kurang warm-up menunda entry.")
        model = load_model(ROLLING_MODEL, longest)
        for case in cases:
            type(model.config)(**case)
        model.prepare_observation_window(first, last + timedelta(days=1), info["first"], info["last"])
    elif strategy == VWAP:
        from model_development.models.mean_reversion_by_vwap.monthly_sd_reversion import create_observer

        if settings["mode"] == "Backtest" and settings["id_policy"] != "error":
            raise ValueError("Backtest VWAP mensyaratkan ID berurutan.")
        for case in cases:
            model = create_observer(case)
            model.prepare_observation_window(first, last + timedelta(days=1), info["first"], info["last"])
            if model.needs_observation_prints and settings["mode"] != "Observe":
                raise ValueError("Varian ini menggunakan runner Observe raw-print.")
            if settings.get("vwap_segment_source") and not model.needs_observation_prints:
                raise ValueError("Segmentasi ID VWAP hanya berlaku untuk Micro breakout dan Burst flow raw-print.")
            if (model.needs_observation_prints and settings["id_policy"] == "record"
                    and not settings.get("vwap_segment_source")):
                raise ValueError("Aktifkan segmentasi untuk Observe raw-print dengan kebijakan Record.")
    else:
        if settings.get("pilot") and (settings["id_policy"] != "error" or any(
            case.get("mode") != "profile_burst" or case.get("profile_timeframe", "1h") != "1h" for case in cases
        )):
            raise ValueError("Pilot PostgreSQL mendukung Burst Breakout 1H dengan ID kontinu.")
        left, right = [pd.Timestamp(info[name], unit="ms", tz="UTC").date()
                       for name in ("first", "last")]
        if not left <= first <= last <= right:
            raise ValueError(
                f"Tanggal di tab Dataset dan periode harus berada dalam cakupan {left} sampai {right} UTC. "
                "Kekurangan warm-up di awal tidak memblokir Run; kombinasi menunggu sampai siap.")
    needs_aggressor = any(
        case.get("flow_entry_confirmation") or case.get("entry_timing") == "flow"
        or case.get("position_sizing") in INITIATIVE_SIZING_MODES
        or case.get("order_flow_entry", "off") != "off" or case.get("retest_initiative")
        or case.get("burst_flow_confirmation")
        or (case.get("micro_breakout") and case.get("micro_breakout_require_flow", True))
        for case in cases
    )
    if needs_aggressor and not info["aggressor_side"]:
        raise ValueError("Flow confirmation dan initiative sizing memerlukan kolom is_buyer_maker.")
    if settings["venue"] != "binance":
        raise ValueError("Pilih venue sumber sesuai dataset.")
    if not settings["iteration"].strip():
        raise ValueError("Isi ID iterasi riset.")
    if settings["inspection"] not in ("development", "uninspected", "unknown"):
        raise ValueError("Status inspeksi tidak valid.")
    if settings["id_policy"] not in ("error", "record") or (
        settings["id_policy"] == "record" and settings["inspection"] != "development"
    ):
        raise ValueError("Record ID gaps hanya tersedia untuk riset development.")
    if not 0 <= settings["fee_bps"] < 10_000:
        raise ValueError("Fee per sisi harus antara 0 dan 10.000 bps.")
    if settings["mode"] == "Observe":
        if not 0 < settings["quote_risk"] or not math.isfinite(2 * settings["quote_risk"]):
            raise ValueError("Risiko quote Observe harus positif dan finite.")
    else:
        risk = settings["risk_pct"] / 100
        validate_config(Config(settings["initial_equity"], risk, settings["fee_bps"], settings["leverage"]))
        if risk * 1.5 >= 1 and any(case.get("position_sizing") in INITIATIVE_SIZING_MODES for case in cases):
            raise ValueError("Risiko setelah pengali 1,5× harus di bawah 100%.")
        if any(risk * case.get("risk_multiplier", 1) >= 1 for case in cases):
            raise ValueError("Risiko setelah pengali harus di bawah 100%.")


def volume_profile_inputs(settings):
    if settings["mode"] != "Backtest":
        raise ValueError("Runner v31 mendukung Backtest.")
    if settings["input_mode"] == "ledger":
        audit = read_json(VP_ORIGINAL / "audit.json")
        if not audit or audit.get("status") != "passed" or not audit.get("raw_pass_completed"):
            raise ValueError("Audit asli v31 tidak lengkap.")
        paths = [VP_ORIGINAL / name for name in VP_REPLAY_FILES]
        for path in paths:
            if sha256(path.read_bytes()).hexdigest() != (audit.get("outputs") or {}).get(path.name):
                raise ValueError(f"Hash artefak v31 tidak cocok: {path.name}")
        return [VP_ORIGINAL / "audit.json", *paths]
    if settings["input_mode"] != "raw" or set(settings["datasets"]) != set(VP_PAIRS):
        raise ValueError("Pilih masing-masing satu arsip LTCUSDC dan LTCUSDT.")
    paths = []
    for symbol in VP_PAIRS:
        info = dataset_info(settings["datasets"][symbol])
        if info["instrument"] != symbol:
            raise ValueError(f"Dataset untuk {symbol} tidak cocok.")
        paths.append(Path(info["path"]))
    return paths


def model_runs(settings):
    return {VOLUME_PROFILE: VP_RUNS, VWAP: VWAP_MODEL.parent / "runs",
            ROLLING_PROFILE: ROLLING_MODEL.parent / "runs"}.get(settings.get("strategy"), RUNS)


def job_output(job):
    return model_runs(job["settings"]) / job["id"]


def job_directory(job):
    return model_runs(job["settings"]) / ".jobs" / job["id"]


def job_roots():
    return {model_runs({"strategy": strategy}) / ".jobs" for strategy in SWEEP_STRATEGIES}


def run_volume_profile(settings, paths, directory, output):
    from model_development.models.mean_reversion_by_volume_profile import strategy as backtest

    if settings["input_mode"] == "raw":
        backtest.main(["--root", str(ROOT), "--output", str(output),
                       "--ltcusdc-input", str(paths[0]), "--ltcusdt-input", str(paths[1])])
        receipt = read_json(output / "audit.json")
        if not receipt or receipt.get("status") != "passed":
            raise RuntimeError("Runner v31 selesai tanpa audit passed.")
        return

    _, snapshot_path, sessions_path, trades_path, summary_path = paths
    snapshot = read_json(snapshot_path)
    if not snapshot or snapshot["rules"] != backtest.RULES:
        raise ValueError("Konfigurasi asli v31 berbeda dari aturan runner saat ini.")
    print("v31: menghitung ulang 14 skenario per pair dari ledger yang diaudit.", flush=True)
    output.mkdir(parents=True, exist_ok=False)
    _, steps = backtest.reports(pd.read_csv(sessions_path), pd.read_parquet(trades_path), output)
    pd.testing.assert_frame_equal(pd.read_csv(output / "summary.csv"), pd.read_csv(summary_path),
                                  check_dtype=False, rtol=1e-10, atol=1e-12)
    (output / "config_snapshot.json").write_bytes(snapshot_path.read_bytes())
    write_audit = {
        "status": "passed", "raw_pass_completed": False, "replay_source": str(snapshot_path.parent),
        "replay_model_sha256": sha256(VP_MODEL.read_bytes()).hexdigest(),
        "accounting_steps_checked": steps,
        "outputs": {path.name: backtest.sha(path) for path in output.iterdir() if path.is_file()},
    }
    backtest.write_json_atomic(output / "audit.json", write_audit)



def run_volume_profile_sweep(settings, info, cases, output, job, *, resume=False):
    from indicator.trend import true_range
    from indicator.volume_profile import build_basic_volume_profile
    from model_development.models.mean_reversion_by_volume_profile import strategy as backtest
    from model_development.phase_2.lifecycle_output import observation_metrics, observation_periods
    from indicator.research import atr as entry_atr, moving_average as entry_ma, _common as entry_common
    from utils import closed_candle_context

    observe = settings["mode"] == "Observe"
    first, last = (date.fromisoformat(settings[key]) for key in ("first", "last"))
    started = datetime.now(timezone.utc).isoformat()
    execution = {"fee_bps": settings["fee_bps"]}
    if not observe:
        execution.update(initial_equity=settings["initial_equity"], risk_fraction=settings["risk_pct"] / 100,
                         max_leverage=settings["leverage"])
    manifest = dict(run_id=output.name, phase="observation" if observe else "backtest",
                    status="running", created_at=started, jobs=[], settings=settings,
                    source_manifest={info["instrument"]: job["source"]},
                    dependencies={str(Path(module.__file__).resolve()): backtest.sha(module.__file__)
                                  for module in (backtest, sys.modules[__name__], sys.modules[BatchStore.__module__], sys.modules[true_range.__module__],
                                                 sys.modules[build_basic_volume_profile.__module__], entry_atr, entry_ma, entry_common, closed_candle_context)})
    if job.get("research_data"):
        manifest["research_data"] = dict(job["research_data"])
        if "snapshot_cache" in manifest["research_data"]:
            # Cache-hit status varies per attempt; source identity stays pinned.
            manifest["research_data"]["snapshot_cache"] = {
                k: v for k, v in job["research_data"]["snapshot_cache"].items() if k != "reused"}
    symbol = info["instrument"]
    cases = [{"profile_window": backtest.DEFAULT_PROFILE_WINDOW, **case} for case in cases]
    for i, case in enumerate(cases, start=1):
        manifest["jobs"].append(dict(job_id=f"{symbol}_{i:04d}", status="pending", instrument=symbol,
            model_config=dict(case, start_date=str(first), end_date=str(last), target_anchor="POC",
                              position_exit="NY open berikutnya", stop_anchor="Symmetric"),
            execution=execution, model_sha256=job["model_sha"], venue=settings["venue"],
            product="linear_print_proxy", quantity_unit=symbol[:-4], pnl_unit=info["quote"]))
    if observe:
        manifest.update(fixed_risk=settings["quote_risk"], train_months=8, train_step_months=2)
    output.mkdir(parents=True, exist_ok=resume)
    store = BatchStore(output, manifest, resume=resume)
    item = None
    try:
        if all(item["status"] == "complete" for item in manifest["jobs"]):
            finish_volume_profile_sweep(store)
            return
        keys = [(case["profile_window"], case.get("setup_variant"), case["reward_risk"],
                 backtest.setup_rules(case)) for case in cases]
        variants = list(dict.fromkeys(keys))
        include_flow = any(key[3] is not None and key[3].entry_timing == "flow" for key in variants)
        use_atr = any(case.get("tp_atr_band", "off") != "off" for case in cases)
        use_ema = any(case.get("ema_endpoint_filter", False) for case in cases)
        archive = backtest.Archive(paths=[Path(info["path"])], include_flow=include_flow)
        try:
            sessions, bars = backtest.raw_pass(
                archive, output / (f"sessions-rescan-{uuid4().hex[:8]}.jsonl" if resume else "sessions.jsonl"), build_basic_volume_profile, False, variants=variants,
                first_date=first, last_date=last, fee_bps=settings["fee_bps"], hourly_features=use_atr or use_ema)
            hours = bars.attrs.pop("entry_hours", None)
            features = (backtest.entry_filter_features(hours, backtest.bounds(first)[1],
                        atr=use_atr, ema=use_ema) if use_atr or use_ema else None)
            states = backtest.atr_states(bars, true_range)
            candidates = {}
            fields = ("entry_ms", "exit_ms", "entry_agg_trade_id", "exit_agg_trade_id", "entry",
                      "exit_price", "side", "sl", "tp", "risk_price", "net_r", "gross_r", "fee_r",
                      "location", "distance_pct", "session_date", "status")
            for variant, rows in sessions.items():
                if rows.empty:
                    raise ValueError("Tidak ada sesi NY dalam arsip terpilih.")
                trades = rows.loc[rows.status.isin(backtest.ACTIVE)].copy()
                for field in fields:
                    if field not in trades:
                        trades[field] = pd.Series(dtype="float64")
                trades["location"] = trades.location.astype(bool)
                source_start = job.get("volume_profile_history", {}).get("source_start_ms", archive.first_ms)
                candidates[variant], _ = backtest.add_regimes(trades, states, source_start)
            for item, case, key in zip(manifest["jobs"], cases, keys, strict=True):
                if item["status"] == "complete":
                    continue
                item.update(status="running", started_at=datetime.now(timezone.utc).isoformat())
                store.progress(item)
                ident = item["job_id"]
                trades = candidates[key].assign(distance=lambda d: d.distance_pct.ge(case["min_target_distance_pct"] or 0))
                parent = backtest.entry_filter_preset(case)
                selected = backtest.select_trades(trades, parent)
                selected, filter_diagnostics = backtest.apply_entry_filters(selected, case, settings["fee_bps"], features)
                if case.get("retry_failed_candidate", False) or case.get("session_entry_profile", "1x") != "1x":
                    selected, filter_diagnostics = backtest.session_trades(
                        sessions[key], archive, case, settings["fee_bps"], features)
                    selected, _ = backtest.add_regimes(selected, states, source_start)
                if observe:
                    ledger = selected
                    risk = settings["quote_risk"]
                else:
                    ledger = backtest.simulate(selected, "off", case["boost_condition"], case["risk_multiplier"],
                                               base_risk=execution["risk_fraction"], max_notional=execution["max_leverage"])
                    risk = ledger.actual_risk_fraction * ledger.equity_before * execution["initial_equity"]
                ledger = ledger.rename(columns={"entry_ms": "entry_timestamp_ms", "exit_ms": "exit_timestamp_ms",
                    "entry": "entry_price", "sl": "stop", "tp": "target", "status": "exit_reason",
                    "net_r": "net_R", "gross_r": "gross_R"})
                ledger = ledger.assign(portfolio_id=ident, record_type="closed_trade",
                    direction=ledger.side.map({1: "long", -1: "short"}), initial_risk=risk,
                    quantity=risk / ledger.risk_price, net_pnl=risk * ledger.net_R, fees=risk * ledger.fee_r,
                    gross_pnl=risk * ledger.gross_R)
                completed = ledger[["entry_timestamp_ms", "exit_timestamp_ms", "net_pnl", "gross_pnl", "fees", "net_R"]]
                records = completed.rename(columns={"net_pnl": "pnl", "gross_pnl": "gross_pnl_before_costs",
                                                     "net_R": "r"}).to_dict("records")
                metrics = observation_metrics(records)
                account = dict(portfolio_id=ident, submodel_id="volume_profile", metrics=metrics)
                if observe:
                    account["observation_periods"] = observation_periods(records, None, first, last, 8, 2)
                else:
                    returns = ledger.net_trade_return_fraction
                    ret = float((1+returns).prod()-1)
                    ledger["equity_after_exit"] = ledger.equity_after * execution["initial_equity"]
                    quarters = pd.to_datetime(ledger.session_date).dt.to_period("Q")
                    quarterly_r = ledger.groupby(quarters).net_R.sum().reindex(
                        pd.period_range(first, last, freq="Q"), fill_value=0)
                    metrics.update(return_geometric=ret, final_equity=execution["initial_equity"]*(1+ret),
                                   max_drawdown=float(ledger.closed_drawdown_fraction.max()) if len(ledger) else 0.,
                                   positive_quarters=int(quarterly_r.gt(0).sum()), quarters=len(quarterly_r),
                                   positive_quarter_ratio=float(quarterly_r.gt(0).mean()),
                                   median_quarter_r=float(quarterly_r.median()), worst_quarter_r=float(quarterly_r.min()))
                lost_r = -ledger.loc[ledger.net_R.lt(0), "net_R"].sum()
                metrics["profit_factor_r"] = float(ledger.loc[ledger.net_R.gt(0), "net_R"].sum() / lost_r) if lost_r else None
                item["metadata"] = dict(accounts=[account], id_policy=settings["id_policy"],
                    quote_risk=settings.get("quote_risk"), valid_sessions=int(sessions[key].valid_session.sum()),
                    session_count=len(sessions[key]), skipped_sessions=int((~sessions[key].valid_session).sum()),
                    gap_policy="Exclude entire invalid profile or outcome window",
                    fill_policy=case.get("entry_timing", "Observed crossing print, v31"),
                    atr=dict(days=30, quantile=2/3, months=8, step_months=2,
                             missing="normal sizing"),
                    fixed_risk=settings.get("quote_risk"), entry_filters=filter_diagnostics)
                item.update(status="complete", finished_at=datetime.now(timezone.utc).isoformat())
                store.add(item, pa.Table.from_pandas(ledger, preserve_index=False))
                print(f"{ident}: {len(ledger):,} trades", flush=True)
            if not archive.unchanged():
                raise ValueError("Sumber berubah ketika sweep berjalan.")
            finish_volume_profile_sweep(store)
        finally:
            archive.close()
    except BaseException as error:
        record_failure(store,error)
        raise


def finish_volume_profile_sweep(store):
    """Publish a final receipt only after reconciling persisted result shards."""
    store.assemble()
    totals = {}
    with pq.ParquetFile(store.output / "trades.parquet") as saved:
        for batch in saved.iter_batches(columns=["portfolio_id", "net_pnl"], batch_size=4096):
            for row in batch.to_pylist():
                count, pnl = totals.get(row["portfolio_id"], (0, 0.))
                totals[row["portfolio_id"]] = count+1, pnl+row["net_pnl"]
    for completed in store.metadata["jobs"]:
        metrics = completed["metadata"]["accounts"][0]["metrics"]
        count, pnl = totals.get(completed["job_id"], (0, 0.))
        if count != metrics["trade_count"] or not math.isclose(pnl, metrics["net_pnl_after_fees_slippage"], rel_tol=1e-12, abs_tol=1e-8):
            raise ValueError("Saved volume-profile ledger does not reconcile")
    for path, expected in store.metadata["dependencies"].items():
        if sha256(Path(path).read_bytes()).hexdigest() != expected:
            raise ValueError("Research dependency changed before completion")
    store.finish()


def summarize_vwap_observe(output, settings, gui_job):
    from model_development.phase_2.lifecycle_output import observation_metrics, observation_periods

    receipt = read_json(output / "run.json")
    if not receipt or receipt.get("status") != "complete":
        raise ValueError("Runner VWAP Observe belum selesai.")
    receipt.update(phase="observation", train_months=8, train_step_months=2,
                   source_manifest={gui_job["instrument"]: gui_job["source"]})
    for case, job in zip(receipt["grid"], receipt["jobs"], strict=True):
        ident = job["configuration_id"]
        config = dict(job["configuration"])
        window = config.pop("observation_window")
        first = pd.Timestamp(window["effective_start_utc"]).date()
        last = pd.Timestamp(window["effective_end_exclusive_utc"]).date() - timedelta(days=1)
        job.update(job_id=ident, model_config=dict(case, start_date=str(first), end_date=str(last)),
                   model_sha256=gui_job["model_sha"], pnl_unit=job["instrument"][-4:],
                   execution=dict(fee_bps=settings["fee_bps"]), venue=settings["venue"],
                   product="linear_quote_margined", quantity_unit=job["instrument"][:-4])
        records = pq.read_table(output / "trades.parquet", columns=["entry_timestamp_ms", "exit_timestamp_ms",
            "net_pnl", "gross_pnl", "fees", "net_R"], filters=[
                ("configuration_id", "=", ident), ("record_type", "=", "closed_trade"),
            ]).to_pandas().rename(columns={"net_pnl": "pnl", "gross_pnl": "gross_pnl_before_costs",
                                           "net_R": "r"}).to_dict("records")
        job["metadata"] = dict(accounts=[dict(portfolio_id=ident, submodel_id=str(config["sd_levels"][0]),
            metrics=observation_metrics(records), observation_periods=observation_periods(records, None, first, last, 8, 2))],
            fixed_risk=settings["quote_risk"], id_policy=settings["id_policy"], window=job["window"])
    write_json_atomic(output / "run.json", receipt, allow_nan=False)


def make_grid(settings, cases):
    strategy = settings.get("strategy")
    if strategy == VOLUME_PROFILE:
        return {"schema_version": 1, "model_cases": cases, "settings": settings}
    if strategy in (VWAP, ROLLING_PROFILE) and settings["mode"] == "Observe":
        return cases
    grid = {"schema_version": 1, "model_cases": cases}
    if settings["mode"] == "Backtest":
        grid["model"] = {"start_date": [settings["first"]], "end_date": [settings["last"]]}
        grid["execution"] = {"risk_fraction": [settings["risk_pct"] / 100]}
    return grid


def runner_args(settings, info, grid, output):
    symbol, quote = info["instrument"], info["quote"]
    common = [
        "--batch", "--model", str(model_path(settings)), "--grid-file", str(grid), "--input", info["path"],
        "--output", str(output), "--cache-dir", str(output.parent / "cache"), f"--iteration={settings['iteration'].strip()}",
        "--inspection-status", settings["inspection"], "--venue", settings["venue"], "--id-policy", settings["id_policy"],
    ]
    fee = str(settings["fee_bps"])
    if settings["mode"] == "Observe":
        exclusive = date.fromisoformat(settings["last"]) + timedelta(days=1)
        args = [*common, "--start", settings["first"], "--end", str(exclusive),
                "--risk", str(settings["quote_risk"]), "--entry-fee-bps", fee, "--exit-fee-bps", fee]
        if settings.get("strategy") not in (VWAP, ROLLING_PROFILE):
            args.insert(0, "--prepared")
        elif settings.get("strategy") == VWAP and settings["id_policy"] == "record" and settings.get("vwap_segment_source"):
            args.append("--segment-source")
        return "model_development.phase_1.observe", args
    args = [*common, "--product", "linear_quote_margined", "--quantity-unit", symbol[:-len(quote)],
            "--pnl-unit", quote, "--initial-equity", str(settings["initial_equity"]), "--fee-bps", fee,
            "--max-leverage", str(settings["leverage"])]
    return "model_development.phase_2.backtest", args


def read_json(path):
    try:
        return read_json_file(path)
    except FileNotFoundError:
        return None


def save_job(directory, job):
    write_json_atomic(directory / "job.json", job)


def recent_jobs():
    paths = (path for root in job_roots() for path in root.glob("gui_*/job.json"))
    for path in sorted(paths, key=lambda path: path.parent.name, reverse=True):
        job = read_json(path)
        if job:
            yield job


def run_status():
    """Return the latest status and whether a GUI batch can accept a new request."""
    jobs = recent_jobs()
    job = next(jobs, None)
    if job is None:
        return None, False
    for entry in chain([job], jobs):
        if entry["status"] == "queued" and (datetime.now(timezone.utc) - datetime.fromisoformat(entry["created"])).total_seconds() < 45:
            return entry, True
        if entry["status"] == "running":
            active = job_directory(entry).parent / "active.lock"
            if active.is_file():
                try:
                    with exclusive_lock(active):
                        pass
                except RunBusy:
                    return entry, True
    if job["status"] in ACTIVE_STATES:
        return {**job, "status": "interrupted"}, False
    return job, False


def launch_run(settings, cases):
    python = physical_path(ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    if not python.is_file():
        raise ValueError("Buat .venv checkout ini dan instal requirements.txt sebelum Run.")
    pilot = settings.get("pilot")
    if pilot and not ((pilot.get("backend") == "monthly" and
                      settings.get("strategy") in ("burst_breakout", ROLLING_PROFILE, VOLUME_PROFILE)) or
                     (settings.get("strategy") == "burst_breakout" and pilot == PILOT_SOURCE)):
        raise ValueError("Sumber katalog bulanan hanya mendukung Burst dan kedua Volume Profile; "
                         "PostgreSQL pilot hanya mendukung Burst.")
    if is_v31_replay(settings):
        from model_development.models.mean_reversion_by_volume_profile.strategy import scenarios

        paths = volume_profile_inputs(settings)
        cases = [dict(scenario=scenario, parent=parent, condition=condition, multiplier=multiplier)
                 for scenario, parent, condition, multiplier in scenarios()]
        model = VP_MODEL
        instrument = " / ".join(VP_PAIRS)
        resolved_grid = {"strategy": VOLUME_PROFILE, "scenarios": cases}
        total = len(cases) * len(VP_PAIRS)
    else:
        info = pilot_info(pilot) if pilot else dataset_info(settings["dataset"])
        validate_launch(settings, cases, info)
        snapshot_window = pilot_window(settings, cases, info) if pilot else None
        paths = [] if pilot else [Path(info["path"])]
        model = model_path(settings)
        instrument = info["instrument"]
        resolved_grid = make_grid(settings, cases)
        total = len(cases)
    jobs = physical_path(model_runs(settings) / ".jobs")
    with exclusive_lock(jobs / "dispatch.lock"):
        if run_status()[1]:
            raise RunBusy("Satu batch GUI sedang aktif. Tunggu sampai selesai.")
        created = datetime.now(timezone.utc)
        run_id = f"gui_{created:%Y%m%d_%H%M%S_%f}_{uuid4().hex[:8]}"
        directory = jobs / run_id
        directory.mkdir()
        grid = directory / "grid.json"
        grid_text = json.dumps(resolved_grid, indent=2, allow_nan=False)
        grid.write_text(grid_text, encoding="utf-8", newline="\n")
        job = dict(id=run_id, created=created.isoformat(), status="queued", total=total,
                   settings=settings, instrument=instrument, source=source_identity(paths),
                   model_sha=sha256(model.read_bytes()).hexdigest(), grid_sha=sha256(grid_text.encode()).hexdigest())
        if pilot:
            job["snapshot_window_ms"] = snapshot_window
            if pilot.get("backend") == "monthly":
                from utils.dataset_store import local_root, local_window_parts
                parts=local_window_parts(info["parts"],*snapshot_window)
                job["monthly_parts"]=parts
                job["monthly_root"]=str(local_root())
                job["monthly_identity"]=source_identity([local_root()/p["path"] for p in parts])
                if settings.get("strategy") == VOLUME_PROFILE:
                    job["volume_profile_history"] = volume_profile_history(settings, cases, info)
        save_job(directory, job)
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env["PYTHONIOENCODING"] = "utf-8"
        detached = ({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
                    if os.name == "nt" else {"start_new_session": True})
        try:
            with (directory / "worker.log").open("ab") as log:
                subprocess.Popen(
                    [str(python), "-B", "-u",
                     "-m", "model_development.research_run", run_id],
                    cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **detached,
                )
        except OSError as error:
            save_job(directory, {**job, "status": "failed", "error": str(error)})
            raise
    return run_id


def rolling_monthly_snapshot(job, name, *, backend):
    """Pin one validated snapshot for repeated monthly research runs."""
    from model_development import observation_cache
    from utils import dataset_store, export_dataset

    root, parts = Path(job["monthly_root"]), job["monthly_parts"]
    paths = [physical_path(root / part["path"]) for part in parts]
    expected = job["monthly_identity"]
    identity = dict(version=1, backend=backend, parts=parts, sources=expected,
                    window=job["snapshot_window_ms"], pyarrow=pa.__version__,
                    builder=[digest(module.__file__) for module in (dataset_store, export_dataset, observation_cache)])
    if "volume_profile_history" in job:
        if job["volume_profile_history"]["window"] != job["snapshot_window_ms"]:
            raise ValueError("Volume Profile history plan/window mismatch")
        identity["volume_profile_history"] = job["volume_profile_history"]
    key = sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    folder = physical_path(model_runs(job["settings"]) / "cache" / "monthly_snapshots" / key)
    path, receipt = folder / name, folder / "snapshot.json"
    with exclusive_lock(folder / "writer.lock"):
        if source_identity(paths) != expected:
            raise ValueError("Monthly source changed after Run")
        if receipt.exists():
            saved = read_json_file(receipt)
            if (saved["identity"] != identity or not path.is_file()
                    or saved["snapshot"] != source_identity([path])[0]
                    or saved["sha256"] != digest(path)
                    or saved["rows"] != pq.read_metadata(path).num_rows):
                raise ValueError(f"Verified monthly snapshot changed: {path}")
            reused = True
        else:
            pending = folder / (".pending-" + name)
            pending.unlink(missing_ok=True)  # No receipt: this staging name is uncommitted.
            result = dataset_store.local_snapshot(root, parts, *job["snapshot_window_ms"], pending)
            if source_identity(paths) != expected:
                raise ValueError("Monthly source changed during snapshot build")
            replace_file(pending, path)
            saved = dict(identity=identity, **result, sha256=digest(path),
                         snapshot=source_identity([path])[0])
            write_json_atomic(receipt, saved, allow_nan=False)
            reused = False
        if source_identity(paths) != expected:
            raise ValueError("Monthly source changed during snapshot verification")
    print(f"Monthly snapshot {'reused' if reused else 'built'}: {key} ({saved['rows']:,} trades)", flush=True)
    return path, dict(rows=saved["rows"], cache_key=key, reused=reused, sha256=saved["sha256"],
                      **({'event_contract':saved['event_contract']} if 'event_contract' in saved else {}))


def resume_prepared_observe(job, info, grid, output):
    """Recover a prepared GUI sweep using the exact pinned lifecycle and input."""
    from model_development.phase_1.observe import parser as observe_parser
    from model_development.phase_2.batch import run_batch
    from model_development.phase_2.model import parser as lifecycle_parser

    module, argv = runner_args(job["settings"], info, grid, output)
    if module != "model_development.phase_1.observe" or "--prepared" not in argv:
        raise ValueError("Checkpoint resume requires a prepared Observe sweep")
    saved = read_json_file(output / "plan.json")
    if (saved.get("phase") != "observation" or saved.get("batch_layout") != "master"
            or saved.get("storage_format") != "research_checkpoints_v1"
            or saved.get("command", [])[1:] != argv):
        raise ValueError("Resume requires the original prepared Observe command and plan")
    observed = observe_parser().parse_args(argv)
    model_config = json.loads(observed.model_config)
    model_config.update(start_date=observed.start,
                        end_date=str(date.fromisoformat(observed.end) - timedelta(days=1)))
    options = ["--batch", "--resume", "--model", str(observed.model), "--input", str(observed.input[0]),
               "--output", str(output), "--cache-dir", str(observed.cache_dir), "--grid-file", str(grid),
               "--model-config", json.dumps(model_config), "--iteration", observed.iteration,
               "--inspection-status", observed.inspection_status, "--id-policy", observed.id_policy,
               "--fee-bps", str(observed.entry_fee_bps), "--shared-core", str(observed.shared_core)]
    args = lifecycle_parser().parse_args(options)
    args.fixed_risk = observed.risk
    args.train_months = observed.train_months
    args.train_step_months = observed.train_step_months
    args.prepared_grid = read_json_file(grid)
    symbol, quote = info["instrument"], info["quote"]
    args.prepared_grid.setdefault("assets", {}).setdefault(symbol, dict(
        venue=observed.venue, product="linear_quote_margined", quantity_unit=symbol[:-len(quote)], pnl_unit=quote))
    # BatchStore validates the entire plan, including code and source identities,
    # before restoring committed jobs. Only an uncommitted shard can be replaced.
    return run_batch(args)


def worker(run_id, *, resume=False):
    if Path(run_id).name != run_id or not run_id.startswith("gui_"):
        raise ValueError("Invalid GUI run ID.")
    matches = [root / run_id for root in job_roots() if (root / run_id / "job.json").is_file()]
    if len(matches) != 1:
        raise ValueError("GUI run request is missing or ambiguous.")
    directory = physical_path(matches[0])
    job = read_json(directory / "job.json")
    if (not job or job["id"] != run_id or job_directory(job) != directory
            or (not resume and job["status"] != "queued")):
        raise ValueError("GUI run request is missing or already started.")
    try:
        with exclusive_lock(directory.parent / "active.lock"):
            # Lock ownership and a fresh receipt prevent a duplicate invocation of this worker.
            job = read_json(directory / "job.json")
            if not job or (not resume and job["status"] != "queued"):
                return
            settings = job["settings"]
            prepared_resume = (resume and settings.get("strategy", "burst_breakout") == "burst_breakout"
                               and settings["mode"] == "Observe")
            if resume and (job["status"] not in ("failed", "running", "interrupted")
                           or is_v31_replay(settings)
                           or (not prepared_resume and settings.get("strategy") != VOLUME_PROFILE)):
                raise ValueError("--resume supports interrupted checkpointed VP and prepared Burst Observe sweeps")
            if resume and not (job_output(job)/"plan.json").is_file():
                raise ValueError("Legacy attempt has no verified checkpoint plan; preserve it and use a new run")
            job.pop("error", None)
            job.pop("finished_at", None)
            job.update(status="running", started_at=datetime.now(timezone.utc).isoformat())
            save_job(directory, job)
            try:
                settings = job["settings"]
                replay = is_v31_replay(settings)
                pilot = settings.get("pilot")
                grid = directory / "grid.json"
                model = model_path(settings)
                if (sha256(model.read_bytes()).hexdigest() != job["model_sha"]
                        or sha256(grid.read_bytes()).hexdigest() != job["grid_sha"]):
                    raise ValueError("Grid atau strategi berubah sejak Run ditekan.")
                if pilot and prepared_resume:
                    path = directory / f"{pilot['symbol']}-aggTrades-snapshot.parquet"
                    if source_identity([path]) != job["source"]:
                        raise ValueError("Original snapshot missing or changed; cannot resume")
                    info = dataset_info(path, root=directory)
                elif pilot:
                    job["preparing_data"] = True
                    save_job(directory, job)
                    first, last = (pd.Timestamp(ms, unit="ms", tz="UTC").isoformat()
                                   for ms in job["snapshot_window_ms"])
                    name = f"{pilot['symbol']}-aggTrades-snapshot.parquet"
                    path = directory / name
                    if pilot.get("backend") == "monthly":
                        from utils.dataset_store import local_snapshot
                        root=Path(job["monthly_root"])
                        parts=job["monthly_parts"]
                        if source_identity([root/p["path"] for p in parts]) != job["monthly_identity"]:
                            raise ValueError("Monthly source changed after Run")
                        if settings.get("strategy") in (ROLLING_PROFILE, VOLUME_PROFILE):
                            path, snapshot = rolling_monthly_snapshot(job, name, backend=pilot)
                        else:
                            snapshot=local_snapshot(root,parts,*job["snapshot_window_ms"],path)
                    else:
                        snapshot = pilot_cli("snapshot", pilot, "--from", first, "--to", last,
                                             "--include-boundaries", "--output", f"/out/{name}", directory=directory)
                    info = dataset_info(path, root=path.parent)
                    saved_grid = read_json(grid)
                    validate_launch(settings, saved_grid if isinstance(saved_grid,list)
                                    else saved_grid["model_cases"], info)
                    job["source"] = source_identity([path])
                    job["research_data"] = {**pilot, "requested_window_ms": job["snapshot_window_ms"],
                                            "first_ms": info["first"], "last_ms": info["last"],
                                            "rows": snapshot["rows"], "snapshot": job["source"][0]}
                    if "volume_profile_history" in job:
                        job["research_data"]["volume_profile_history"] = job["volume_profile_history"]
                    if 'event_contract' in snapshot:
                        job['research_data']['event_contract']=snapshot['event_contract']
                    if pilot.get("backend") == "monthly":
                        job["research_data"]["parts"]=job["monthly_parts"]
                        if "cache_key" in snapshot:
                            job["research_data"]["snapshot_cache"] = snapshot
                    job.pop("preparing_data")
                    save_job(directory, job)
                elif replay:
                    paths = volume_profile_inputs(settings)
                else:
                    info = dataset_info(settings["dataset"])
                    paths = [Path(info["path"])]
                if not pilot and source_identity(paths) != job["source"]:
                    raise ValueError("Dataset berubah sejak Run ditekan.")
                output = job_output(job)
                if replay:
                    run_volume_profile(settings, paths, directory, output)
                elif settings.get("strategy") == VOLUME_PROFILE:
                    run_volume_profile_sweep(settings, info, read_json(grid)["model_cases"], output, job, resume=resume)
                else:
                    module, args = runner_args(settings, info, grid, output)
                    sys.argv = [str(ROOT / Path(*module.split(".")).with_suffix(".py")), *args]
                    if settings["mode"] == "Observe":
                        from model_development.phase_1.observe import main
                    else:
                        from model_development.phase_2.backtest import main
                    if prepared_resume:
                        resume_prepared_observe(job, info, grid, output)
                    else:
                        main(args)
                    if settings.get("strategy") == VWAP and settings["mode"] == "Observe":
                        summarize_vwap_observe(output, settings, job)
                    receipt = read_json(output / "run.json")
                    if (not receipt or receipt.get("status") != "complete"
                            or not (output / "trades.parquet").is_file()):
                        raise RuntimeError("Runner selesai tanpa status complete pada run.json.")
                    if pilot:
                        write_json_atomic(output / "run.json", {**receipt, "research_data": job["research_data"]})
                job["status"] = "complete"
            except (Exception, SystemExit, KeyboardInterrupt) as error:
                traceback.print_exc()
                job.update(status="failed", error=f"{type(error).__name__}: {error}")
            finally:
                job.pop("preparing_data", None)
                job["finished_at"] = datetime.now(timezone.utc).isoformat()
                try:
                    save_job(directory, job)
                except BaseException as secondary:
                    if job["status"] != "failed":
                        raise
                    report_secondary(secondary,"GUI failure status")
    except RunBusy:
        # Never overwrite a receipt if the same worker was invoked again.
        latest = read_json(directory / "job.json")
        if latest and latest["status"] == "queued":
            save_job(directory, {**job, "status": "failed", "error": "Batch GUI lain sedang aktif."})


if __name__ == "__main__":
    worker(sys.argv[1], resume="--resume" in sys.argv[2:])
