"""Offline production-boundary and deployment-evidence guards."""

import hashlib
import json
from pathlib import Path

import pytest

from utils.engine.operations.deployment_receipt import assess, selected_container, service_configuration_id, write_receipt
from utils.engine.operations.install_host_boundary import install, reviewed_rule


COMMIT = "a" * 40
TREE = "b" * 40
ARCHIVE = "c" * 64
IMAGE = "sha256:" + "d" * 64
OLD_IMAGE = "sha256:" + "1" * 64
CONFIG = "e" * 64
HASH = "f" * 64


def fixture():
    target = dict(service="eth-quiet-stable", model_id="quiet_breakout_ethusdc_stable",
                  reason="reviewed fix", configuration_id=CONFIG,
                  baseline_image_id=OLD_IMAGE, baseline_configuration_id=CONFIG,
                  armed=True, manage_only=False, command_sha256=HASH,
                  mounts_sha256=HASH, ports_sha256=HASH)
    plan = dict(stage="preflight", source=dict(repository="adjopi20/golden-goose-project",
                remote="https://github.com/adjopi20/golden-goose-project.git",
                ref="refs/heads/main", commit=COMMIT, tree=TREE,
                archive_sha256=ARCHIVE), image_tag="golden-goose/portfolio:reviewed",
                compose=dict(project="golden-goose-engines",
                             files=[dict(path="live_trading/deploy/hype-burst.compose.yaml", sha256=HASH)]),
                targets=[target], rollback_image_id=OLD_IMAGE,
                preserve=[dict(service="hype-quiet-stable", image_id=OLD_IMAGE,
                                                 configuration_id=CONFIG)])
    candidate = dict(service=target["service"], model_id=target["model_id"], image_id=IMAGE,
                     symbol="ETHUSDC", allocation_id="quiet_breakout_ethusdc_stable",
                     configuration_id=CONFIG,
                     pinned_configuration_id=CONFIG, verify_model=True, armed=True,
                     manage_only=False, command_sha256=HASH, mounts_sha256=HASH,
                     ports_sha256=HASH, policy=dict(base_risk="0.01", initiative_multiplier="1.0",
                                                    equity_based=True, add_enabled=False,
                                                    old_add_recovery=True))
    evidence = dict(source=dict(remote_ref_commit=COMMIT, build_commit=COMMIT,
                                build_tree=TREE, archive_sha256=ARCHIVE),
                    image=dict(tag=plan["image_tag"], build_image_id=IMAGE,
                               inspect_image_id=IMAGE, build_source_commit=COMMIT,
                               build_tree=TREE, build_context_archive_sha256=ARCHIVE,
                               repo_digest=None),
                    tests=[dict(command="python -m pytest tests/test_quiet_live_execution.py",
                                result="PASS", log_ref="reports/conformance.log")],
                    compose=dict(project=plan["compose"]["project"],
                                 files=plan["compose"]["files"], config_quiet=True),
                    candidates=[candidate], baseline=[dict(service="eth-quiet-stable",
                                                       container_id="old-eth", image_id=OLD_IMAGE,
                                                       configuration_id=CONFIG,
                                                       command_sha256=HASH, mounts_sha256=HASH,
                                                       ports_sha256=HASH),
                                                  dict(service="hype-quiet-stable",
                                                       container_id="old-container", image_id=OLD_IMAGE,
                                                       configuration_id=CONFIG)],
                    writer_groups=[dict(key="opaque-account-symbol-hash", count=1)],
                    rollback=dict(target_image_id=OLD_IMAGE, state_compatible=True))
    return plan, evidence


def test_host_override_backup_and_idempotence(tmp_path):
    home = tmp_path / "custom-codex-home"
    home.mkdir()
    (home / "AGENTS.md").write_text("ordinary global rule\n")
    override = home / "AGENTS.override.md"
    override.write_text("other operator rule\n")
    source = tmp_path / "reviewed.md"
    source.write_text("```markdown\nThe laptop is the sole upstream.\nNever edit production source.\n```\n")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    target, backup = install(home, source, digest)
    assert target == override and backup.read_text() == "other operator rule\n"
    assert "other operator rule" in target.read_text()
    assert (home / "AGENTS.md").read_text() == "ordinary global rule\n"
    assert install(home, source, digest) == (override, None)
    assert target.read_text().count("The laptop is the sole upstream.") == 1
    with pytest.raises(ValueError, match="digest"):
        install(home, source, "0" * 64)


def test_host_default_profile_preserves_existing_rule(tmp_path):
    home = tmp_path / "profile"
    home.mkdir()
    agents = home / "AGENTS.md"
    agents.write_text("Keep audit notes.\n")
    source = tmp_path / "reviewed.md"
    source.write_text("```markdown\nThe laptop is the sole upstream.\n```\n")
    target, backup = install(home, source, hashlib.sha256(source.read_bytes()).hexdigest())
    assert target == agents
    assert backup.read_text() == "Keep audit notes.\n"
    assert agents.read_text().endswith("Keep audit notes.\n")


def test_reviewed_repository_document_is_installable(tmp_path):
    source = (Path(__file__).resolve().parents[1]
              / "docs/operations/PRODUCTION_HOST_BOUNDARY.md")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    rule = reviewed_rule(source, digest)
    assert "Never edit application source" in rule
    home = tmp_path / "actual-doc-profile"
    home.mkdir()
    target, _ = install(home, source, digest)
    assert rule in target.read_text(encoding="utf-8")
    assert install(home, source, digest) == (target, None)


def test_local_image_without_repo_digest_and_mixed_fleet_pass():
    plan, evidence = fixture()
    result = assess(plan, evidence)
    assert result["outcome"] == "PASS"
    assert result["image"]["repo_digest"] is None
    assert result["checks"]["preserve:hype-quiet-stable:image"] == "PASS"


@pytest.mark.parametrize("service,project", [
    ("binance-collector", "golden-goose-live-market"),
    ("ops-alerts", "golden-goose-engine-alerts"),
])
def test_service_replacement_pins_both_configurations_and_mounts(service, project):
    plan, evidence = fixture()
    plan["compose"]["project"] = evidence["compose"]["project"] = project
    target, candidate = plan["targets"][0], evidence["candidates"][0]
    old = evidence["baseline"][0]
    config = service_configuration_id(service)
    target.update(kind="service", service=service, model_id=None, armed=False, configuration_id=config,
                  baseline_mounts_sha256=HASH, mounts_sha256=CONFIG)
    candidate.update(service=service, model_id=None, armed=False, configuration_id=config,
                     pinned_configuration_id=config, mounts_sha256=CONFIG, configuration_verified=True)
    old.update(service=service)
    assert assess(plan, evidence)["outcome"] == "PASS"
    old["mounts_sha256"] = CONFIG
    assert assess(plan, evidence)["outcome"] == "FAIL"
    old["mounts_sha256"] = HASH
    target["configuration_id"] = candidate["configuration_id"] = candidate["pinned_configuration_id"] = CONFIG
    assert assess(plan, evidence)["outcome"] == "FAIL"


def test_new_disarmed_worker_requires_fresh_journal_and_pinned_variant():
    plan, evidence = fixture()
    plan["compose"]["project"] = evidence["compose"]["project"] = "golden-goose-hype-burst"
    model = "mr_rolling_vp_btc_1_btcusdc"
    path = Path(__file__).resolve().parents[1] / "live_trading/live_model/mean_reversion_with_rolling_volume_profile"
    variant = json.loads((path / "btcusdc/contract.json").read_bytes())["variants"][model]
    cfg = variant["configuration_id"]
    target, candidate = plan["targets"][0], evidence["candidates"][0]
    target.update(kind="new_worker", service="rolling-vp-btc-1", model_id=model, armed=False, configuration_id=cfg)
    candidate.update(service=target["service"], model_id=model, armed=False, configuration_id=cfg,
                     pinned_configuration_id=cfg, journal=variant["journal"], journal_absent=True,
                     account_group=variant["account_group"], symbol="BTCUSDC", allocation_id=model)
    evidence["baseline"].pop(0)
    plan["rollback_action"] = evidence["rollback"]["action"] = "stop_disarmed"
    assert assess(plan, evidence)["outcome"] == "PASS"
    for field, invalid in (("journal_absent", False), ("account_group", "burst"), ("armed", True)):
        value = candidate[field]
        candidate[field] = invalid
        assert assess(plan, evidence)["outcome"] == "FAIL"
        candidate[field] = value
    evidence["baseline"].append(dict(service=target["service"]))
    assert assess(plan, evidence)["outcome"] == "FAIL"


@pytest.mark.parametrize("mutation", [
    lambda p, e: e["source"].update(remote_ref_commit="0" * 40),
    lambda p, e: e["source"].update(archive_sha256="0" * 64),
    lambda p, e: e["image"].update(inspect_image_id="sha256:wrong"),
    lambda p, e: e["tests"][0].update(result="FAIL"),
    lambda p, e: e["candidates"][0].update(configuration_id="0" * 64),
    lambda p, e: e["baseline"][1].update(image_id="sha256:changed"),
    lambda p, e: e["baseline"][0].update(mounts_sha256="0" * 64),
    lambda p, e: e["writer_groups"][0].update(count=2),
    lambda p, e: e["candidates"][0]["policy"].update(initiative_multiplier="1.5"),
    lambda p, e: e["candidates"][0]["policy"].update(add_enabled=True),
])
def test_identity_policy_or_test_mismatch_fails(mutation):
    plan, evidence = fixture()
    mutation(plan, evidence)
    assert assess(plan, evidence)["outcome"] == "FAIL"


def test_post_rollout_non_target_recreation_detected():
    plan, evidence = fixture()
    plan["stage"] = "post"
    evidence["runtime_checks"] = [dict(name="heartbeat_healthy", result="PASS",
                                       log_ref="reports/runtime.log")]
    evidence["runtime"] = [dict(service="eth-quiet-stable", image_id=IMAGE,
                                configuration_id=CONFIG, running=True),
                           dict(service="hype-quiet-stable", container_id="new-container",
                                image_id=OLD_IMAGE, configuration_id=CONFIG, running=True)]
    result = assess(plan, evidence)
    assert result["checks"]["preserve:hype-quiet-stable:container_id_post"] == "FAIL"


def test_missing_evidence_is_unverified_and_raw_secrets_not_serialized(tmp_path):
    plan, evidence = fixture()
    evidence["candidates"][0].pop("pinned_configuration_id")
    evidence["image"]["raw_inspect"] = {"Env": ["API_KEY=private"]}
    evidence["raw_compose_config"] = "secret=private"
    evidence["tests"][0]["raw_log"] = "password=private"
    receipt = assess(plan, evidence)
    assert receipt["outcome"] == "UNVERIFIED"
    output = tmp_path / "attempt-01.json"
    write_receipt(output, receipt)
    assert "private" not in output.read_text()
    with pytest.raises(FileExistsError):
        write_receipt(output, receipt)


def test_fake_docker_inspect_selects_only_safe_fields():
    raw = [{"Id": "container-id", "Image": IMAGE,
            "Config": {"Image": "portfolio:reviewed", "Env": ["API_KEY=private"],
                       "Labels": {"com.docker.compose.service": "eth-quiet-stable"},
                       "Entrypoint": ["python"], "Cmd": ["--armed"]},
            "Mounts": [{"Source": "/private/account-secrets", "Destination": "/run/secrets",
                        "Type": "bind", "RW": False}],
            "HostConfig": {"PortBindings": {}}, "State": {"Running": True}}]
    selected = selected_container(raw)
    assert selected["armed"] and not selected["manage_only"]
    assert selected["image_id"] == IMAGE
    assert "private" not in json.dumps(selected)
    assert "Env" not in selected and "Mounts" not in selected
