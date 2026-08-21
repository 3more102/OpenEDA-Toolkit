from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import platform
import subprocess
import sys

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
