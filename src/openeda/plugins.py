from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Callable, Any
import hashlib
import importlib.util
import json

PLUGIN_API_VERSION = "1"


@dataclass(frozen=True)
class PluginContext:
    project_dir: Path
    build_dir: Path
    report: dict
    stage_name: str
    plugin_name: str
    artifacts_dir: Path

    def resolve(self, value: str | Path) -> Path:
        path = Path(value)
        return path if path.is_absolute() else (self.project_dir / path).resolve()


@dataclass
class PluginSpec:
    name: str
    version: str
    stages: dict[str, Callable[[PluginContext, dict], dict]]
    api_version: str = PLUGIN_API_VERSION
    description: str = ""
    source: str | None = None
    module: ModuleType | None = field(default=None, repr=False)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "api_version": self.api_version,
            "description": self.description,
            "stages": sorted(self.stages),
            "source": self.source,
        }


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_plugin(path: str | Path) -> PluginSpec:
    """Load an explicitly selected local Python plugin.

    Plugins are executable Python code. OpenEDA never discovers or imports arbitrary
    directories implicitly; a project/CLI must name the plugin file explicitly.
    """
    source = Path(path).resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    module_name = f"openeda_plugin_{hashlib.sha256(str(source).encode()).hexdigest()[:12]}"
    module_spec = importlib.util.spec_from_file_location(module_name, source)
    if module_spec is None or module_spec.loader is None:
        raise ValueError(f"cannot load plugin module: {source}")
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    raw: Any = getattr(module, "OPENEDA_PLUGIN", None)
    if callable(raw):
        raw = raw()
    if not isinstance(raw, dict):
        raise ValueError(f"plugin {source} must define OPENEDA_PLUGIN as a dict or zero-argument callable")
    name = str(raw.get("name", "")).strip()
    version = str(raw.get("version", "")).strip()
    api_version = str(raw.get("api_version", PLUGIN_API_VERSION)).strip()
    stages = raw.get("stages", {})
    if not name or not version:
        raise ValueError(f"plugin {source} requires non-empty name and version")
    if api_version != PLUGIN_API_VERSION:
        raise ValueError(f"plugin {name} uses API {api_version}; OpenEDA supports API {PLUGIN_API_VERSION}")
    if not isinstance(stages, dict) or not stages:
        raise ValueError(f"plugin {name} must declare at least one stage")
    bad = [stage for stage, fn in stages.items() if not isinstance(stage, str) or not stage or not callable(fn)]
    if bad:
        raise ValueError(f"plugin {name} has invalid stages: {bad}")
    return PluginSpec(
        name=name,
        version=version,
        api_version=api_version,
        description=str(raw.get("description", "")),
        stages=dict(stages),
        source=str(source),
        module=module,
    )


def plugin_fingerprint(plugin: PluginSpec) -> str:
    payload = {
        "api_version": plugin.api_version,
        "name": plugin.name,
        "version": plugin.version,
        "stages": sorted(plugin.stages),
        "source_sha256": _sha256(Path(plugin.source)) if plugin.source else None,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def discover_plugins(paths: list[str | Path]) -> dict[str, PluginSpec]:
    result: dict[str, PluginSpec] = {}
    for path in paths:
        plugin = load_plugin(path)
        if plugin.name in result:
            raise ValueError(f"duplicate plugin name: {plugin.name}")
        result[plugin.name] = plugin
    return result
