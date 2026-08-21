from __future__ import annotations

from pathlib import Path
import hashlib
import json
import os
import platform
import subprocess
import sys

from .tools import discover_tools


def _tool_version(exe: str, path: str | None) -> str | None:
    if not path:
        return None
    candidates = ([path, "--version"], [path, "-version"], [path, "-v"])
    for argv in candidates:
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            continue
        text = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()
        if text:
            return text.splitlines()[0][:240]
    return None


def _digest(data: dict) -> str:
    raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def capture_environment_profile(*, openeda_version: str, include_tool_versions: bool = True) -> dict:
    tools = []
    for tool in discover_tools():
        row = tool.to_dict()
        row["version"] = _tool_version(tool.executable, tool.path) if include_tool_versions else None
        tools.append(row)
    core = {
        "schema": "openeda-environment-profile-v1",
        "openeda_version": openeda_version,
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "executable": sys.executable,
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "platform": platform.platform(),
        },
        "tools": tools,
        "selected_environment": {
            "LANG": os.environ.get("LANG"),
            "LC_ALL": os.environ.get("LC_ALL"),
            "TZ": os.environ.get("TZ"),
        },
    }
    core["profile_sha256"] = _digest(core)
    return core


def write_environment_profile(profile: dict, output: str | Path) -> Path:
    out = Path(output); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(profile, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return out


def load_environment_profile(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != "openeda-environment-profile-v1":
        raise ValueError("unsupported environment profile schema")
    return data


def compare_environment_profiles(baseline: dict, current: dict) -> dict:
    changes: list[dict] = []
    for key in ("openeda_version",):
        if baseline.get(key) != current.get(key):
            changes.append({"field": key, "baseline": baseline.get(key), "current": current.get(key)})
    for group in ("python", "platform", "selected_environment"):
        a = baseline.get(group, {}) or {}; b = current.get(group, {}) or {}
        for key in sorted(set(a) | set(b)):
            if a.get(key) != b.get(key):
                changes.append({"field": f"{group}.{key}", "baseline": a.get(key), "current": b.get(key)})
    at = {x.get("executable"): x for x in baseline.get("tools", [])}
    bt = {x.get("executable"): x for x in current.get("tools", [])}
    tool_changes = []
    for exe in sorted(set(at) | set(bt)):
        a = at.get(exe, {}); b = bt.get(exe, {})
        delta = {}
        for key in ("available", "path", "version"):
            if a.get(key) != b.get(key):
                delta[key] = {"baseline": a.get(key), "current": b.get(key)}
        if delta:
            tool_changes.append({"executable": exe, "changes": delta})
    return {
        "schema": "openeda-environment-profile-diff-v1",
        "identical": not changes and not tool_changes,
        "baseline_sha256": baseline.get("profile_sha256"),
        "current_sha256": current.get("profile_sha256"),
        "changes": changes,
        "tool_changes": tool_changes,
    }
