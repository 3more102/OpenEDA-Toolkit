from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import platform
import subprocess
import sys
from typing import Any

from . import __version__
from .tools import discover_tools


def file_sha256(path: str | Path) -> str:
    h=sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def _git_commit(path: Path) -> str | None:
    try:
        proc = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=2)
        if proc.returncode == 0:
            return proc.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _input_hashes(config_path: Path, cfg: dict) -> dict[str,str]:
    base=config_path.parent; result={str(config_path):file_sha256(config_path)}
    candidates=[]
    candidates.extend(cfg.get("sources",[]) if isinstance(cfg.get("sources"),list) else [])
    for key in ("pdk",):
        if isinstance(cfg.get(key),str): candidates.append(cfg[key])
    # Common constraint/timing/activity inputs nested one level deep.
    for section in ("sta","post_route_sta","power","physical_design","external_sta"):
        obj=cfg.get(section)
        if isinstance(obj,dict):
            for key in ("sdc","library","spef","vcd","saif","netlist"):
                val=obj.get(key)
                if isinstance(val,str): candidates.append(val)
            libs=obj.get("liberties")
            if isinstance(libs,list): candidates.extend(x for x in libs if isinstance(x,str))
    for value in candidates:
        p=Path(value); p=p if p.is_absolute() else (base/p).resolve()
        if p.is_file(): result[str(p)]=file_sha256(p)
    return dict(sorted(result.items()))


def build_run_manifest(config_path: str | Path) -> dict:
    p = Path(config_path).resolve(); raw=p.read_bytes(); cfg=json.loads(raw)
    return {
        "schema": "openeda-run-manifest-v1",
        "schema_revision": 2,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "openeda_version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "config": str(p),
        "config_sha256": sha256(raw).hexdigest(),
        "git_commit": _git_commit(p.parent),
        "tools": [t.to_dict() for t in discover_tools()],
        "input_sha256": _input_hashes(p,cfg),
        "artifact_sha256": {},
    }


def write_run_manifest(config_path: str | Path, output: str | Path) -> Path:
    p = Path(output); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(build_run_manifest(config_path), indent=2) + "\n", encoding="utf-8")
    return p


def _collect_paths(value, found: set[Path]) -> None:
    if isinstance(value,dict):
        for v in value.values(): _collect_paths(v,found)
    elif isinstance(value,list):
        for v in value: _collect_paths(v,found)
    elif isinstance(value,str):
        try: p=Path(value)
        except (TypeError,ValueError): return
        if p.is_file(): found.add(p.resolve())


def finalize_run_manifest(manifest_path: str | Path, report: dict) -> Path:
    p=Path(manifest_path); data=json.loads(p.read_text(encoding="utf-8"))
    found:set[Path]=set(); _collect_paths(report,found)
    # Avoid self-reference and SQLite files that can change after hashing.
    artifacts={str(x):file_sha256(x) for x in sorted(found,key=str) if x.resolve()!=p.resolve() and x.suffix.lower() not in {".sqlite",".db"}}
    data["completed_utc"]=datetime.now(timezone.utc).isoformat(); data["artifact_sha256"]=artifacts
    p.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8"); return p


def _verify_hash_table(table: Any) -> dict[str, Any]:
    if not isinstance(table, dict):
        return {"checked": 0, "matched": 0, "missing": [], "mismatched": [], "invalid_entries": ["hash table is not an object"]}
    missing: list[str] = []
    mismatched: list[dict[str, str]] = []
    invalid: list[str] = []
    matched = 0
    for raw_path, expected in sorted(table.items()):
        if not isinstance(raw_path, str) or not isinstance(expected, str) or len(expected) != 64:
            invalid.append(str(raw_path))
            continue
        p = Path(raw_path)
        if not p.is_file():
            missing.append(raw_path)
            continue
        actual = file_sha256(p)
        if actual != expected:
            mismatched.append({"path": raw_path, "expected": expected, "actual": actual})
        else:
            matched += 1
    return {
        "checked": len(table),
        "matched": matched,
        "missing": missing,
        "mismatched": mismatched,
        "invalid_entries": invalid,
    }


def verify_run_manifest(manifest_path: str | Path, *, verify_inputs: bool = True, verify_artifacts: bool = True) -> dict[str, Any]:
    p = Path(manifest_path).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("schema") != "openeda-run-manifest-v1":
        raise ValueError(f"unsupported run manifest schema: {data.get('schema')!r}")

    config = data.get("config")
    config_result: dict[str, Any] = {"checked": False}
    if isinstance(config, str) and isinstance(data.get("config_sha256"), str):
        cp = Path(config)
        config_result = {"checked": True, "path": config, "exists": cp.is_file(), "match": False}
        if cp.is_file():
            actual = file_sha256(cp)
            config_result.update({"actual": actual, "expected": data["config_sha256"], "match": actual == data["config_sha256"]})

    inputs = _verify_hash_table(data.get("input_sha256", {})) if verify_inputs else {"skipped": True}
    artifacts = _verify_hash_table(data.get("artifact_sha256", {})) if verify_artifacts else {"skipped": True}

    failures = []
    if config_result.get("checked") and not config_result.get("match"):
        failures.append("config")
    for name, result in (("inputs", inputs), ("artifacts", artifacts)):
        if result.get("skipped"):
            continue
        if result.get("missing") or result.get("mismatched") or result.get("invalid_entries"):
            failures.append(name)

    return {
        "schema": "openeda-manifest-verification-v1",
        "manifest": str(p),
        "status": "PASS" if not failures else "FAIL",
        "success": not failures,
        "failed_sections": failures,
        "config": config_result,
        "inputs": inputs,
        "artifacts": artifacts,
    }


def _diff_hash_tables(before: Any, after: Any) -> dict[str, Any]:
    b = before if isinstance(before, dict) else {}
    a = after if isinstance(after, dict) else {}
    bkeys, akeys = set(b), set(a)
    return {
        "added": sorted(akeys - bkeys),
        "removed": sorted(bkeys - akeys),
        "changed": [
            {"path": key, "baseline": b[key], "current": a[key]}
            for key in sorted(bkeys & akeys) if b[key] != a[key]
        ],
        "unchanged": sum(1 for key in bkeys & akeys if b[key] == a[key]),
    }


def _tool_index(tools: Any) -> dict[str, Any]:
    result: dict[str, Any] = {}
    if not isinstance(tools, list):
        return result
    for row in tools:
        if isinstance(row, dict) and isinstance(row.get("name"), str):
            result[row["name"]] = row
    return result


def diff_run_manifests(baseline_path: str | Path, current_path: str | Path) -> dict[str, Any]:
    bp = Path(baseline_path).resolve(); cp = Path(current_path).resolve()
    b = json.loads(bp.read_text(encoding="utf-8")); c = json.loads(cp.read_text(encoding="utf-8"))
    for label, data in (("baseline", b), ("current", c)):
        if data.get("schema") != "openeda-run-manifest-v1":
            raise ValueError(f"{label} has unsupported run manifest schema: {data.get('schema')!r}")

    btools, ctools = _tool_index(b.get("tools")), _tool_index(c.get("tools"))
    tool_names = sorted(set(btools) | set(ctools))
    tool_changes = [
        {"name": name, "baseline": btools.get(name), "current": ctools.get(name)}
        for name in tool_names if btools.get(name) != ctools.get(name)
    ]
    inputs = _diff_hash_tables(b.get("input_sha256"), c.get("input_sha256"))
    artifacts = _diff_hash_tables(b.get("artifact_sha256"), c.get("artifact_sha256"))
    metadata_changes = {
        key: {"baseline": b.get(key), "current": c.get(key)}
        for key in ("openeda_version", "python", "platform", "git_commit", "config_sha256")
        if b.get(key) != c.get(key)
    }
    changed = bool(metadata_changes or tool_changes or inputs["added"] or inputs["removed"] or inputs["changed"] or artifacts["added"] or artifacts["removed"] or artifacts["changed"])
    return {
        "schema": "openeda-manifest-diff-v1",
        "baseline": str(bp),
        "current": str(cp),
        "changed": changed,
        "metadata_changes": metadata_changes,
        "tool_changes": tool_changes,
        "inputs": inputs,
        "artifacts": artifacts,
    }
