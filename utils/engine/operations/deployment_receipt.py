"""Assess allowlisted deployment evidence and write one immutable attempt receipt."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[3]
SAFE = re.compile(r"^[A-Za-z0-9_./:@+=, -]{1,500}$")
SHA = re.compile(r"^[0-9a-f]{64}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
IMAGE_ID = re.compile(r"^sha256:[0-9a-f]{64}$")
TEST_COMMAND = re.compile(r"^(?:python -m pytest|pytest)(?: [A-Za-z0-9_./:-]+)+$")
LOG_REF = re.compile(r"^[A-Za-z0-9_./-]{1,200}$")
SERVICE_CONFIGS = {
    "binance-collector": ("golden-goose-live-market", ("utils/engine/deploy/market_feed/burst-binance.json",)),
    "ops-alerts": ("golden-goose-engine-alerts", ("live_trading/deploy/rolling-vp-alerts.live.json",
                                                  "live_trading/deploy/rolling-vp-performance.json")),
}


def safe(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and SAFE.fullmatch(value) and not re.search(
        r"(?i)(secret|token|password|credential|api.key|private.key|listenkey)", value
    ) and not re.search(r"(?i)https?://[^/]*@", value):
        return value
    return None


def status(expected, observed):
    if expected is None or observed is None:
        return "UNVERIFIED"
    return "PASS" if expected == observed else "FAIL"


def safe_test(value):
    return value if isinstance(value, str) and TEST_COMMAND.fullmatch(value) else None


def safe_log_ref(value):
    return value if isinstance(value, str) and LOG_REF.fullmatch(value) else None


def selected_container(raw: dict | list) -> dict:
    """Reduce Docker inspect to non-secret identity and effective-field hashes."""
    item = raw[0] if isinstance(raw, list) and len(raw) == 1 else raw
    if not isinstance(item, dict):
        raise ValueError("Expected one container inspect object")
    config = item.get("Config") or {}
    labels = config.get("Labels") or {}
    entrypoint, args = config.get("Entrypoint") or [], config.get("Cmd") or []
    if not isinstance(entrypoint, list) or not isinstance(args, list):
        raise ValueError("Invalid container command")
    command = entrypoint + args
    if not all(isinstance(x, str) for x in command):
        raise ValueError("Invalid container command")

    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    mounts = [{"destination": x.get("Destination"), "source": x.get("Source"),
               "type": x.get("Type"), "read_only": not x.get("RW", True)}
              for x in item.get("Mounts", [])]
    ports = (item.get("HostConfig") or {}).get("PortBindings") or {}
    return {"service": safe(labels.get("com.docker.compose.service")),
            "container_id": safe(item.get("Id")), "image_id": safe(item.get("Image")),
            "command_sha256": digest(command), "mounts_sha256": digest(mounts),
            "ports_sha256": digest(ports), "armed": "--armed" in command,
            "manage_only": "--manage-only" in command,
            "running": (item.get("State") or {}).get("Running") is True}


def service_configuration_id(service):
    """Hash the ordered public configuration inputs from the published tree."""
    _, paths = SERVICE_CONFIGS[service]
    hashes = [hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in paths]
    return hashlib.sha256("\n".join(hashes).encode()).hexdigest()


def assess(plan: dict, evidence: dict) -> dict:
    checks = {}
    registry = json.loads((ROOT / "live_trading/live_model/release.json").read_text(encoding="utf-8"))["models"]

    def check(name, expected, observed):
        checks[name] = status(expected, observed)

    source = plan.get("source", {})
    proof = evidence.get("source", {})
    for field in ("repository", "remote", "ref"):
        check(f"source_{field}_declared", True, bool(safe(source.get(field))))
    check("approved_repository", "adjopi20/golden-goose-project", source.get("repository"))
    check("approved_remote", "https://github.com/adjopi20/golden-goose-project.git", source.get("remote"))
    check("approved_ref", "refs/heads/main", source.get("ref"))
    commit = source.get("commit")
    check("published_commit", commit if COMMIT.fullmatch(str(commit)) else None,
          proof.get("remote_ref_commit"))
    check("build_commit", commit, proof.get("build_commit"))
    check("build_tree", source.get("tree") if COMMIT.fullmatch(str(source.get("tree"))) else None,
          proof.get("build_tree"))
    check("archive_sha256", source.get("archive_sha256") if SHA.fullmatch(str(source.get("archive_sha256"))) else None,
          proof.get("archive_sha256"))
    check("stage", True, plan.get("stage") in ("preflight", "post"))
    image = evidence.get("image", {})
    check("image_tag", plan.get("image_tag"), image.get("tag"))
    check("image_id_complete", True, bool(IMAGE_ID.fullmatch(str(image.get("inspect_image_id")))))
    if plan.get("repo_digest") is not None:
        check("repo_digest", plan["repo_digest"], image.get("repo_digest"))
    check("built_image_id", image.get("build_image_id"), image.get("inspect_image_id"))
    check("image_source", commit, image.get("build_source_commit"))
    check("image_tree", source.get("tree"), image.get("build_tree"))
    check("build_context_archive", source.get("archive_sha256"), image.get("build_context_archive_sha256"))

    tests = evidence.get("tests")
    if not tests:
        checks["tests"] = "UNVERIFIED"
    else:
        checks["tests"] = ("FAIL" if any(t.get("result") not in (None, "PASS") for t in tests)
                           else "UNVERIFIED" if any(
                               t.get("result") is None or not safe_test(t.get("command"))
                               or not safe_log_ref(t.get("log_ref")) for t in tests
                           ) else "PASS")

    expected_files = plan.get("compose", {}).get("files", [])
    observed_files = evidence.get("compose", {}).get("files")
    check("compose_project", plan.get("compose", {}).get("project"),
          evidence.get("compose", {}).get("project"))
    check("compose_files_ordered", expected_files if expected_files and all(
        safe(x.get("path")) and SHA.fullmatch(str(x.get("sha256"))) for x in expected_files
    ) else None, observed_files)
    check("compose_config_quiet", True, evidence.get("compose", {}).get("config_quiet"))

    targets = plan.get("targets", [])
    check("single_target_attempt", 1, len(targets))
    candidates = {x.get("service"): x for x in evidence.get("candidates", [])}
    running = {x.get("service"): x for x in evidence.get("runtime", [])}
    baseline = {x.get("service"): x for x in evidence.get("baseline", [])}
    additions = [x for x in targets if x.get("kind") == "new_worker"]
    planned_names = {x.get("service") for x in targets + plan.get("preserve", []) if x not in additions}
    check("fleet_scope", planned_names or None, set(baseline) if baseline else None)
    for target in targets:
        name = target["service"]
        candidate = candidates.get(name, {})
        prefix = f"target:{name}:"
        kind = target.get("kind", "model")
        check(prefix + "kind", True, kind in ("model", "new_worker", "service"))
        model_path = registry.get(target.get("model_id"))
        contract = json.loads((ROOT / model_path / "contract.json").read_text(encoding="utf-8")) if model_path else {}
        if kind == "service":
            check(prefix + "known_service", True, name in SERVICE_CONFIGS)
            check(prefix + "service_only", True, not target.get("model_id") and not candidate.get("model_id"))
            check(prefix + "disarmed", False, target.get("armed"))
            check(prefix + "configuration_verified", True, candidate.get("configuration_verified"))
            if name in SERVICE_CONFIGS:
                check(prefix + "project", SERVICE_CONFIGS[name][0], plan.get("compose", {}).get("project"))
                check(prefix + "published_config", service_configuration_id(name), target.get("configuration_id"))
        else:
            check(prefix + "registered_model", True, bool(contract))
            check(prefix + "model_id", target.get("model_id"), candidate.get("model_id"))
            check(prefix + "verify_model", True, candidate.get("verify_model"))
        if kind == "new_worker":
            variant = contract.get("variants", {}).get(target.get("model_id"), {})
            check(prefix + "fresh_service", True, name not in baseline and name not in planned_names)
            check(prefix + "rolling_vp", "mean_reversion_with_rolling_volume_profile", contract.get("model"))
            check(prefix + "project", "golden-goose-hype-burst", plan.get("compose", {}).get("project"))
            check(prefix + "disarmed", False, target.get("armed"))
            check(prefix + "not_manage_only", False, target.get("manage_only"))
            check(prefix + "fresh_journal", True, candidate.get("journal_absent"))
            check(prefix + "journal", variant.get("journal"), candidate.get("journal"))
            check(prefix + "allocation", variant.get("allocation_id"), candidate.get("allocation_id"))
            check(prefix + "variant_config", variant.get("configuration_id"), target.get("configuration_id"))
            check(prefix + "account_group", variant.get("account_group"), candidate.get("account_group"))
            allocation = variant.get("allocation_id", "")
            check(prefix + "service_name", allocation.removeprefix("mr_").rsplit("_", 1)[0].replace("_", "-"), name)
        check(prefix + "reason", True, isinstance(target.get("reason"), str)
              and bool(safe(target["reason"])))
        for field in ("symbol", "allocation_id"):
            if field in contract:
                check(prefix + field, contract[field], candidate.get(field))
        check(prefix + "image", image.get("inspect_image_id"), candidate.get("image_id"))
        check(prefix + "configuration_id", target.get("configuration_id"), candidate.get("configuration_id"))
        check(prefix + "pinned_configuration_id", target.get("configuration_id"), candidate.get("pinned_configuration_id"))
        if kind != "new_worker":
            check(prefix + "baseline_image", target.get("baseline_image_id"),
                  baseline.get(name, {}).get("image_id"))
            check(prefix + "baseline_config", target.get("baseline_configuration_id"),
                  baseline.get(name, {}).get("configuration_id"))
        check(prefix + "armed", target.get("armed"), candidate.get("armed"))
        check(prefix + "manage_only", target.get("manage_only"), candidate.get("manage_only"))
        for field in ("command_sha256", "mounts_sha256", "ports_sha256"):
            check(prefix + field, target.get(field), candidate.get(field))
            if kind != "new_worker":
                check(prefix + "baseline_" + field, target.get("baseline_" + field, target.get(field)),
                      baseline.get(name, {}).get(field))
        policy = candidate.get("policy", {})
        if contract.get("symbol") == "ETHUSDC":
            check(prefix + "eth_base_risk", "0.01", policy.get("base_risk"))
            check(prefix + "eth_multiplier", "1.0", policy.get("initiative_multiplier"))
            check(prefix + "eth_equity_basis", True, policy.get("equity_based"))
        if any(path.endswith(("position_addition.py", "burst_breakout/policy.py"))
               for path in contract.get("dependencies", {})):
            check(prefix + "new_add_disabled", False, policy.get("add_enabled"))
            check(prefix + "old_add_recovery", True, policy.get("old_add_recovery"))
        if plan.get("stage") == "post":
            if kind in ("new_worker", "service"):
                for field in ("command_sha256", "mounts_sha256", "ports_sha256", "armed", "manage_only"):
                    check(prefix + "runtime_" + field, target.get(field), running.get(name, {}).get(field))
            check(prefix + "runtime_image", image.get("inspect_image_id"), running.get(name, {}).get("image_id"))
            check(prefix + "runtime_config", target.get("configuration_id"), running.get(name, {}).get("configuration_id"))
            check(prefix + "runtime_running", True, running.get(name, {}).get("running"))

    for item in plan.get("preserve", []):
        name = item["service"]
        before = baseline.get(name, {})
        check(f"preserve:{name}:image", item.get("image_id"), before.get("image_id"))
        check(f"preserve:{name}:config", item.get("configuration_id"), before.get("configuration_id"))
        if plan.get("stage") == "post":
            after = running.get(name, {})
            for field in ("container_id", "image_id", "configuration_id"):
                check(f"preserve:{name}:{field}_post", before.get(field), after.get(field))

    writer_groups = evidence.get("writer_groups")
    check("one_writer_per_account_symbol", True,
          all(isinstance(group.get("count"), int) and group["count"] == 1
              and safe(group.get("key")) for group in writer_groups)
          and len({group["key"] for group in writer_groups}) == len(writer_groups)
          if writer_groups else None)
    if additions:
        check("rollback_disarmed_only", "stop_disarmed", plan.get("rollback_action"))
        check("rollback_action", plan.get("rollback_action"), evidence.get("rollback", {}).get("action"))
    else:
        check("rollback_image", plan.get("rollback_image_id"),
              evidence.get("rollback", {}).get("target_image_id"))
        check("rollback_state_compatible", True, evidence.get("rollback", {}).get("state_compatible"))
    if plan.get("stage") == "post":
        runtime_checks = evidence.get("runtime_checks")
        checks["runtime_verified"] = ("UNVERIFIED" if not runtime_checks else "FAIL" if any(
            item.get("result") == "FAIL" for item in runtime_checks
        ) else "PASS" if all(item.get("result") == "PASS" and safe(item.get("name"))
                             and safe_log_ref(item.get("log_ref")) for item in runtime_checks)
                              else "UNVERIFIED")

    values = set(checks.values())
    outcome = "FAIL" if "FAIL" in values else "UNVERIFIED" if "UNVERIFIED" in values else "PASS"
    # Only these fields are serialized; raw Docker inspect, compose config, env and
    # arbitrary operator notes never enter the receipt.
    return {
        "schema": "deployment_receipt_v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "stage": safe(plan.get("stage")),
        "repository": safe(source.get("repository")),
        "approved_remote": safe(source.get("remote")),
        "approved_ref": safe(source.get("ref")),
        "source_commit": safe(commit),
        "remote_ref_commit": safe(proof.get("remote_ref_commit")),
        "build_tree": safe(proof.get("build_tree")),
        "archive_sha256": safe(proof.get("archive_sha256")),
        "tests": [{"command": safe_test(x.get("command")), "result": safe(x.get("result")),
                   "log_ref": safe_log_ref(x.get("log_ref"))} for x in tests or []],
        "image": {"tag": safe(image.get("tag")), "id": safe(image.get("inspect_image_id")),
                  "repo_digest": safe(image.get("repo_digest"))},
        "compose": {"project": safe(plan.get("compose", {}).get("project")),
                    "files": [{"path": safe(x.get("path")), "sha256": safe(x.get("sha256"))}
                              for x in expected_files]},
        "targets": [{"service": safe(x.get("service")), "reason": safe(x.get("reason")),
                     "kind": safe(x.get("kind", "model")),
                     "configuration_id": safe(x.get("configuration_id")),
                     "baseline_image_id": safe(x.get("baseline_image_id")),
                     "baseline_configuration_id": safe(x.get("baseline_configuration_id"))}
                    for x in targets],
        "preserve": [{"service": safe(x.get("service")), "image_id": safe(x.get("image_id")),
                      "configuration_id": safe(x.get("configuration_id"))}
                     for x in plan.get("preserve", [])],
        "rollback": {"target_image_id": safe(evidence.get("rollback", {}).get("target_image_id")),
                     "action": safe(evidence.get("rollback", {}).get("action")),
                     "state_compatible": evidence.get("rollback", {}).get("state_compatible")},
        "runtime_checks": [{"name": safe(x.get("name")), "result": safe(x.get("result")),
                            "log_ref": safe_log_ref(x.get("log_ref"))}
                           for x in evidence.get("runtime_checks", [])],
        "checks": checks,
        "outcome": outcome,
    }


def write_receipt(path: Path, receipt: dict) -> None:
    path = path.resolve()
    if path.is_relative_to(ROOT):
        raise ValueError("Receipt must stay outside the source tree")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(receipt, handle, indent=2, sort_keys=True)
        handle.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--select-container", action="store_true")
    parser.add_argument("plan", nargs="?", type=Path)
    parser.add_argument("evidence", nargs="?", type=Path)
    parser.add_argument("receipt", nargs="?", type=Path)
    args = parser.parse_args()
    if args.select_container:
        print(json.dumps(selected_container(json.load(sys.stdin)), sort_keys=True))
        return
    if not all((args.plan, args.evidence, args.receipt)):
        parser.error("PLAN EVIDENCE RECEIPT are required")
    result = assess(json.loads(args.plan.read_text()), json.loads(args.evidence.read_text()))
    write_receipt(args.receipt, result)
    print(result["outcome"])
    raise SystemExit(0 if result["outcome"] == "PASS" else 2)


if __name__ == "__main__":
    main()
