from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from typing import Iterable


def _sha256_file(path: str | Path) -> str:
    h = sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _digest_json(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(raw).hexdigest()


def _safe_name(index: int, path: Path) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", path.name).strip("._") or "evidence"
    return f"{index:03d}-{name}"


def _load_json(path: Path) -> dict:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"readiness evidence must be a JSON object: {path}")
    return raw


def _evidence_check(data: dict, path: Path) -> dict | None:
    schema = str(data.get("schema", ""))
    if schema == "openeda-closure-policy-v1":
        passed = bool(data.get("passed"))
        return {"kind": "closure_gate", "schema": schema, "passed": passed, "reason": "closure policy gate"}
    if schema == "openeda-closure-history-policy-v1":
        passed = bool(data.get("passed"))
        return {"kind": "history_gate", "schema": schema, "passed": passed, "reason": "closure history/aging gate"}
    if schema == "openeda-manifest-verification-v1":
        passed = bool(data.get("success")) and str(data.get("status", "")).upper() == "PASS"
        return {"kind": "manifest_verification", "schema": schema, "passed": passed, "reason": "run-manifest integrity verification"}
    if schema == "openeda-environment-profile-diff-v1":
        passed = bool(data.get("identical"))
        return {"kind": "environment_diff", "schema": schema, "passed": passed, "reason": "environment profile identity"}
    return None


def load_readiness_policy(path: str | Path | None) -> dict:
    if path is None:
        return {}
    raw = _load_json(Path(path))
    allowed = {
        "required_checks",
        "require_environment_match",
        "min_artifacts",
        "fail_on_failed_optional_checks",
        "required_evidence_schemas",
    }
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ValueError(f"unsupported release-readiness policy keys: {unknown}")
    required_checks = raw.get("required_checks", [])
    if isinstance(required_checks, str):
        required_checks = [required_checks]
    valid_checks = {"closure_gate", "history_gate", "manifest_verification", "environment_diff"}
    invalid = sorted(set(str(x) for x in required_checks) - valid_checks)
    if invalid:
        raise ValueError(f"invalid required readiness checks: {invalid}")
    raw["required_checks"] = [str(x) for x in required_checks]
    if "min_artifacts" in raw and int(raw["min_artifacts"]) < 0:
        raise ValueError("min_artifacts must be >= 0")
    schemas = raw.get("required_evidence_schemas", [])
    if isinstance(schemas, str):
        schemas = [schemas]
    raw["required_evidence_schemas"] = [str(x) for x in schemas]
    return raw


def build_release_readiness(
    evidence_paths: Iterable[str | Path],
    *,
    artifact_paths: Iterable[str | Path] = (),
    policy: dict | None = None,
    bundle_dir: str | Path | None = None,
    openeda_version: str | None = None,
) -> dict:
    """Build an auditable release-readiness verdict from OpenEDA evidence reports.

    Readiness is evidence-driven rather than authority-upgrading: a PASS here means
    the supplied OpenEDA gates/integrity checks satisfy the selected policy. It is
    not a foundry signoff, formal proof, or digital signature.
    """
    policy = dict(policy or {})
    evidence_files = [Path(x).resolve() for x in evidence_paths]
    artifact_files = [Path(x).resolve() for x in artifact_paths]
    if not evidence_files:
        raise ValueError("release readiness requires at least one evidence JSON report")

    for p in evidence_files + artifact_files:
        if not p.is_file():
            raise FileNotFoundError(str(p))

    evidence_rows: list[dict] = []
    checks: list[dict] = []
    schemas: set[str] = set()
    for path in evidence_files:
        data = _load_json(path)
        schema = str(data.get("schema", ""))
        if schema:
            schemas.add(schema)
        row = {
            "original_path": str(path),
            "size_bytes": path.stat().st_size,
            "sha256": _sha256_file(path),
            "schema": schema or None,
        }
        check = _evidence_check(data, path)
        if check:
            check = {**check, "path": str(path)}
            checks.append(check)
            row["check_kind"] = check["kind"]
            row["check_passed"] = check["passed"]
        evidence_rows.append(row)

    artifact_rows = [
        {
            "original_path": str(path),
            "size_bytes": path.stat().st_size,
            "sha256": _sha256_file(path),
        }
        for path in artifact_files
    ]

    by_kind: dict[str, list[dict]] = {}
    for check in checks:
        by_kind.setdefault(str(check["kind"]), []).append(check)

    policy_checks: list[dict] = []
    required = list(policy.get("required_checks", []))
    if policy.get("require_environment_match") and "environment_diff" not in required:
        required.append("environment_diff")
    for kind in required:
        rows = by_kind.get(kind, [])
        passed = bool(rows) and all(bool(x.get("passed")) for x in rows)
        policy_checks.append({
            "check": f"required:{kind}",
            "passed": passed,
            "actual": len(rows),
            "reason": "present and passing" if passed else ("missing" if not rows else "one or more supplied checks failed"),
        })

    min_artifacts = int(policy.get("min_artifacts", 0))
    if min_artifacts:
        policy_checks.append({
            "check": "min_artifacts",
            "passed": len(artifact_rows) >= min_artifacts,
            "actual": len(artifact_rows),
            "limit": min_artifacts,
        })

    for schema in policy.get("required_evidence_schemas", []):
        policy_checks.append({
            "check": f"required_schema:{schema}",
            "passed": schema in schemas,
            "actual": schema in schemas,
        })

    fail_optional = bool(policy.get("fail_on_failed_optional_checks", True))
    if fail_optional:
        for check in checks:
            if check["kind"] not in required and not bool(check.get("passed")):
                policy_checks.append({
                    "check": f"optional_failed:{check['kind']}",
                    "passed": False,
                    "path": check["path"],
                })

    failed = [x for x in policy_checks if not bool(x.get("passed"))]
    supplied_failed = [x for x in checks if not bool(x.get("passed"))]
    ready = not failed and (not fail_optional or not supplied_failed)

    identity_core = {
        "openeda_version": openeda_version,
        "policy": policy,
        "evidence": sorted(
            ({"sha256": x["sha256"], "schema": x.get("schema"), "check_kind": x.get("check_kind")} for x in evidence_rows),
            key=lambda x: (str(x.get("schema")), x["sha256"]),
        ),
        "artifacts": sorted(({"sha256": x["sha256"], "size_bytes": x["size_bytes"]} for x in artifact_rows), key=lambda x: x["sha256"]),
        "verdict": "READY" if ready else "NOT_READY",
    }

    report = {
        "schema": "openeda-release-readiness-v1",
        "schema_revision": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "openeda_version": openeda_version,
        "verdict": "READY" if ready else "NOT_READY",
        "ready": ready,
        "summary": {
            "evidence_files": len(evidence_rows),
            "recognized_checks": len(checks),
            "failed_recognized_checks": len(supplied_failed),
            "policy_checks": len(policy_checks),
            "failed_policy_checks": len(failed),
            "artifacts": len(artifact_rows),
        },
        "policy": policy,
        "checks": checks,
        "policy_checks": policy_checks,
        "failed": failed,
        "evidence": evidence_rows,
        "artifacts": artifact_rows,
        "bundle_identity_sha256": _digest_json(identity_core),
        "authority": {
            "integrity_model": "SHA-256 evidence/artifact hashing",
            "digital_signature": False,
            "foundry_signoff_claimed": False,
            "formal_proof_claimed": False,
        },
        "model": "release readiness aggregates supplied OpenEDA gates and integrity evidence; it does not upgrade the authority of underlying analyses",
    }

    if bundle_dir is not None:
        out = Path(bundle_dir).resolve()
        if out.exists():
            shutil.rmtree(out)
        evidence_dir = out / "evidence"
        artifact_dir = out / "artifacts"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        artifact_dir.mkdir(parents=True, exist_ok=True)

        for idx, (path, row) in enumerate(zip(evidence_files, report["evidence"]), start=1):
            rel = Path("evidence") / _safe_name(idx, path)
            shutil.copy2(path, out / rel)
            row["bundle_path"] = rel.as_posix()
        for idx, (path, row) in enumerate(zip(artifact_files, report["artifacts"]), start=1):
            rel = Path("artifacts") / _safe_name(idx, path)
            shutil.copy2(path, out / rel)
            row["bundle_path"] = rel.as_posix()

        manifest_path = out / "release-readiness.json"
        manifest_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        write_release_readiness_markdown(report, out / "README.md")
        report["bundle_dir"] = str(out)
        report["bundle_manifest"] = str(manifest_path)
    return report


def write_release_readiness_markdown(report: dict, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    summary = report.get("summary", {}) if isinstance(report.get("summary"), dict) else {}
    lines = [
        "# OpenEDA Release Readiness",
        "",
        f"**Verdict:** {report.get('verdict', 'UNKNOWN')}",
        "",
        f"- Evidence files: {summary.get('evidence_files', 0)}",
        f"- Recognized checks: {summary.get('recognized_checks', 0)}",
        f"- Failed recognized checks: {summary.get('failed_recognized_checks', 0)}",
        f"- Policy checks: {summary.get('policy_checks', 0)}",
        f"- Failed policy checks: {summary.get('failed_policy_checks', 0)}",
        f"- Artifacts: {summary.get('artifacts', 0)}",
        f"- Bundle identity SHA-256: `{report.get('bundle_identity_sha256', '')}`",
        "",
        "## Checks",
        "",
        "| Kind | Result | Evidence |",
        "|---|---|---|",
    ]
    for check in report.get("checks", []):
        result = "PASS" if check.get("passed") else "FAIL"
        lines.append(f"| {check.get('kind','')} | {result} | `{check.get('path','')}` |")
    if not report.get("checks"):
        lines.append("| — | — | No recognized gate reports supplied |")
    lines.extend([
        "",
        "## Authority",
        "",
        "This bundle uses SHA-256 for integrity. It is **not digitally signed**, and a READY verdict does **not** constitute foundry signoff or formal proof.",
        "",
    ])
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def verify_release_readiness_bundle(bundle_dir: str | Path) -> dict:
    root = Path(bundle_dir).resolve()
    manifest_path = root / "release-readiness.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(str(manifest_path))
    report = _load_json(manifest_path)
    if report.get("schema") != "openeda-release-readiness-v1":
        raise ValueError("unsupported release readiness manifest schema")

    checked = 0
    matched = 0
    missing: list[str] = []
    mismatched: list[dict] = []
    for section in ("evidence", "artifacts"):
        for row in report.get(section, []):
            if not isinstance(row, dict):
                continue
            rel = row.get("bundle_path")
            expected = row.get("sha256")
            if not isinstance(rel, str) or not isinstance(expected, str):
                continue
            checked += 1
            path = root / rel
            if not path.is_file():
                missing.append(rel)
                continue
            actual = _sha256_file(path)
            if actual != expected:
                mismatched.append({"path": rel, "expected": expected, "actual": actual})
            else:
                matched += 1

    identity_core = {
        "openeda_version": report.get("openeda_version"),
        "policy": report.get("policy", {}),
        "evidence": sorted(
            ({"sha256": x.get("sha256"), "schema": x.get("schema"), "check_kind": x.get("check_kind")} for x in report.get("evidence", []) if isinstance(x, dict)),
            key=lambda x: (str(x.get("schema")), str(x.get("sha256"))),
        ),
        "artifacts": sorted(
            ({"sha256": x.get("sha256"), "size_bytes": x.get("size_bytes")} for x in report.get("artifacts", []) if isinstance(x, dict)),
            key=lambda x: str(x.get("sha256")),
        ),
        "verdict": report.get("verdict"),
    }
    expected_identity = report.get("bundle_identity_sha256")
    actual_identity = _digest_json(identity_core)
    identity_match = isinstance(expected_identity, str) and expected_identity == actual_identity
    success = not missing and not mismatched and identity_match
    return {
        "schema": "openeda-release-readiness-verification-v1",
        "bundle": str(root),
        "success": success,
        "status": "PASS" if success else "FAIL",
        "checked": checked,
        "matched": matched,
        "missing": missing,
        "mismatched": mismatched,
        "identity": {
            "expected": expected_identity,
            "actual": actual_identity,
            "match": identity_match,
        },
        "authority": "integrity verification only; no digital signature or external trust anchor",
    }
