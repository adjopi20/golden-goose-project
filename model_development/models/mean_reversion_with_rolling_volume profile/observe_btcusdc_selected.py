"""Run only the two selected BTCUSDC Observe cases using the pinned ITER-017 source."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4


MODEL = Path(__file__).resolve().parent
ROOT = MODEL.parents[2]
RUNS = MODEL / "runs"
CONTRACT = ROOT / "live_trading/live_model/mean_reversion_with_rolling_volume_profile/btcusdc/contract.json"
SNAPSHOT = ROOT / ("tmp/cache/observe/monthly_snapshots/"
                   "eeedb76d76e1c2a4bbac430f48f2d72b8f3fc6d2c135d368998f264a0125e99b/"
                   "BTCUSDC-aggTrades-snapshot.parquet")


def checked_bytes(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")
    return data


def main():
    package = json.loads(CONTRACT.read_bytes())
    research = package["research"]
    grid = json.loads(checked_bytes(ROOT / research["grid"], research["grid_sha256"]))
    variants = sorted(package["variants"].values(), key=lambda v: v["grid_position"])
    if [v["grid_position"] for v in variants] != [1, 2]:
        raise ValueError("Expected BTCUSDC checkpoint positions 1 and 2")
    cases = [grid[v["grid_position"] - 1] for v in variants]
    for case, variant in zip(cases, variants):
        config = CONTRACT.parent / variant["model_config"]
        if case != json.loads(checked_bytes(config, package["model_files"][variant["model_config"]])):
            raise ValueError(f"Checkpoint grid mismatch: {config}")

    source = (MODEL / "strategy.py").relative_to(ROOT).as_posix()
    strategy = subprocess.check_output(["git", "show", f"{research['source_commit']}:{source}"], cwd=ROOT)
    if hashlib.sha256(strategy).hexdigest() != research["strategy_sha256"]:
        raise ValueError("Wrong ITER-017 source")
    with SNAPSHOT.open("rb") as data:
        if hashlib.file_digest(data, "sha256").hexdigest() != research["snapshot_sha256"]:
            raise ValueError("Wrong BTCUSDC snapshot")

    run_id = f"checkpoint_002_btcusdc_selected_{uuid4().hex[:12]}"
    inputs = RUNS / "inputs" / run_id / MODEL.name
    inputs.mkdir(parents=True, exist_ok=False)
    (inputs / "strategy.py").write_bytes(strategy)
    (inputs / "grid.json").write_text(json.dumps(cases, indent=2), encoding="utf-8")
    output = RUNS / run_id
    print(f"Observe output: {output}", flush=True)
    subprocess.run([
        sys.executable, "-B", "-m", "model_development.phase_1.observe", "--batch",
        "--model", str(inputs / "strategy.py"), "--grid-file", str(inputs / "grid.json"),
        "--input", str(SNAPSHOT), "--output", str(output), "--cache-dir", str(RUNS / "cache"),
        "--start", "2024-02-01", "--end", "2026-11-30", "--venue", "binance", "--id-policy", "error",
        "--risk", "1.0", "--entry-fee-bps", "4.0", "--exit-fee-bps", "4.0",
        "--iteration", "ITER-017", "--checkpoint", "CHECKPOINT-002", "--inspection-status", "development",
    ], cwd=ROOT, check=True)
    result = json.loads((output / "run.json").read_bytes())
    if result["status"] != "complete" or len(result["jobs"]) != len(variants):
        raise ValueError(f"Incomplete Observe receipt: {output}")
    for job, variant in zip(result["jobs"], variants):
        count = job["counts"]["closed_trades"]
        print(variant["display_name"], job["configuration_id"], count, "closed trades")
        if (job["configuration_id"] != variant["configuration_id"]
                or count != variant["closed_trades"]):
            raise ValueError(f"Checkpoint mismatch: {output}")


if __name__ == "__main__":
    main()
