from __future__ import annotations

from pathlib import Path
import hashlib
import json
from typing import Iterable


def file_sha256(path: str | Path) -> str:
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_stage_cache_key(*, namespace: str, version: str, config: dict, inputs: Iterable[str | Path] = (), dependency_results: dict | None = None) -> tuple[str, dict]:
    input_hashes = {}
    for value in inputs:
        p = Path(value).resolve()
        input_hashes[str(p)] = file_sha256(p) if p.is_file() else None
    material = {
        "namespace": namespace,
        "version": version,
        "config": config,
        "inputs": input_hashes,
        "dependencies": dependency_results or {},
    }
    raw = json.dumps(material, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(raw).hexdigest(), material


class StageCache:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def path_for(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def load(self, key: str) -> dict | None:
        path = self.path_for(key)
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        return data if isinstance(data, dict) else None

    def store(self, key: str, value: dict) -> Path:
        path = self.path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
        return path
