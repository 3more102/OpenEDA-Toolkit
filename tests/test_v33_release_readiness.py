from __future__ import annotations

import json
from pathlib import Path

import pytest

from openeda.release_readiness import (
    build_release_readiness,
    load_readiness_policy,
    verify_release_readiness_bundle,
)


def _write(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def _closure_gate(path: Path, passed: bool = True) -> Path:
    return _write(path, {"schema": "openeda-closure-policy-v1", "passed": passed, "summary": {"checks": 1, "failed_checks": 0 if passed else 1}})


def _history_gate(path: Path, passed: bool = True) -> Path:
    return _write(path, {"schema": "openeda-closure-history-policy-v1", "passed": passed, "summary": {"checks": 1, "failed_checks": 0 if passed else 1}})


def test_readiness_passes_required_gates_and_artifact(tmp_path: Path):
    closure = _closure_gate(tmp_path / "closure_gate.json")
    history = _history_gate(tmp_path / "history_gate.json")
    artifact = tmp_path / "chip.rpt"
    artifact.write_text("qor\n", encoding="utf-8")
    policy = {"required_checks": ["closure_gate", "history_gate"], "min_artifacts": 1}
    report = build_release_readiness([closure, history], artifact_paths=[artifact], policy=policy, openeda_version="3.3.0")
    assert report["ready"] is True
    assert report["verdict"] == "READY"
    assert report["summary"]["recognized_checks"] == 2
    assert report["authority"]["digital_signature"] is False


def test_failed_supplied_gate_blocks_by_default(tmp_path: Path):
    closure = _closure_gate(tmp_path / "closure_gate.json", passed=False)
    report = build_release_readiness([closure], policy={})
    assert report["ready"] is False
    assert report["summary"]["failed_recognized_checks"] == 1


def test_optional_failed_gate_can_be_ignored_explicitly(tmp_path: Path):
    closure = _closure_gate(tmp_path / "closure_gate.json", passed=False)
    report = build_release_readiness([closure], policy={"fail_on_failed_optional_checks": False})
    assert report["ready"] is True


def test_missing_required_check_fails(tmp_path: Path):
    history = _history_gate(tmp_path / "history_gate.json")
    report = build_release_readiness([history], policy={"required_checks": ["closure_gate", "history_gate"]})
    assert report["ready"] is False
    failed = {x["check"] for x in report["failed"]}
    assert "required:closure_gate" in failed


def test_environment_match_policy(tmp_path: Path):
    env = _write(tmp_path / "envdiff.json", {"schema": "openeda-environment-profile-diff-v1", "identical": False})
    report = build_release_readiness([env], policy={"require_environment_match": True})
    assert report["ready"] is False
    assert any(x["kind"] == "environment_diff" and not x["passed"] for x in report["checks"])


def test_bundle_copy_verify_and_tamper_detection(tmp_path: Path):
    closure = _closure_gate(tmp_path / "closure_gate.json")
    artifact = tmp_path / "result.txt"
    artifact.write_text("original\n", encoding="utf-8")
    bundle = tmp_path / "bundle"
    report = build_release_readiness(
        [closure], artifact_paths=[artifact], policy={"required_checks": ["closure_gate"], "min_artifacts": 1}, bundle_dir=bundle, openeda_version="3.3.0"
    )
    assert report["ready"] is True
    assert (bundle / "release-readiness.json").is_file()
    assert (bundle / "README.md").is_file()
    verify = verify_release_readiness_bundle(bundle)
    assert verify["success"] is True
    copied = bundle / report["artifacts"][0]["bundle_path"]
    copied.write_text("tampered\n", encoding="utf-8")
    verify2 = verify_release_readiness_bundle(bundle)
    assert verify2["success"] is False
    assert verify2["mismatched"]


def test_bundle_identity_is_order_independent(tmp_path: Path):
    a = _closure_gate(tmp_path / "a.json")
    b = _history_gate(tmp_path / "b.json")
    p = {"required_checks": ["closure_gate", "history_gate"]}
    r1 = build_release_readiness([a, b], policy=p, openeda_version="3.3.0")
    r2 = build_release_readiness([b, a], policy=p, openeda_version="3.3.0")
    assert r1["bundle_identity_sha256"] == r2["bundle_identity_sha256"]


def test_required_evidence_schema(tmp_path: Path):
    closure = _closure_gate(tmp_path / "closure.json")
    report = build_release_readiness([closure], policy={"required_evidence_schemas": ["openeda-closure-policy-v1", "openeda-manifest-verification-v1"]})
    assert report["ready"] is False
    assert any(x["check"] == "required_schema:openeda-manifest-verification-v1" and not x["passed"] for x in report["policy_checks"])


def test_policy_validation_rejects_unknown_keys(tmp_path: Path):
    p = _write(tmp_path / "policy.json", {"unknown": 1})
    with pytest.raises(ValueError):
        load_readiness_policy(p)


def test_manifest_verification_recognized(tmp_path: Path):
    m = _write(tmp_path / "manifest_verify.json", {"schema": "openeda-manifest-verification-v1", "success": True, "status": "PASS"})
    r = build_release_readiness([m], policy={"required_checks": ["manifest_verification"]})
    assert r["ready"] is True
    assert r["checks"][0]["kind"] == "manifest_verification"
