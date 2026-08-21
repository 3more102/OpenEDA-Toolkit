from __future__ import annotations

from pathlib import Path
import json

from .plugins import PluginContext, PluginSpec, discover_plugins, plugin_fingerprint
from .stage_cache import StageCache, build_stage_cache_key


def _toposort(stages: list[dict]) -> list[dict]:
    by_id = {}
    for index, item in enumerate(stages):
        stage_id = str(item.get("id") or f"{item.get('plugin','')}:{item.get('stage','')}:{index}")
        if stage_id in by_id:
            raise ValueError(f"duplicate plugin stage id: {stage_id}")
        clone = dict(item); clone["id"] = stage_id
        by_id[stage_id] = clone
    ordered = []
    temporary: set[str] = set()
    permanent: set[str] = set()

    def visit(stage_id: str) -> None:
        if stage_id in permanent:
            return
        if stage_id in temporary:
            raise ValueError(f"plugin stage dependency cycle includes {stage_id}")
        if stage_id not in by_id:
            raise ValueError(f"unknown plugin stage dependency: {stage_id}")
        temporary.add(stage_id)
        for dep in by_id[stage_id].get("depends_on", []):
            visit(str(dep))
        temporary.remove(stage_id); permanent.add(stage_id); ordered.append(by_id[stage_id])

    for stage_id in by_id:
        visit(stage_id)
    return ordered


def run_plugin_pipeline(*, project_dir: str | Path, build_dir: str | Path, report: dict, config: dict) -> dict:
    project_dir = Path(project_dir).resolve()
    build_dir = Path(build_dir).resolve()
    paths = [str((project_dir / p).resolve()) if not Path(p).is_absolute() else str(Path(p).resolve()) for p in config.get("paths", [])]
    plugins = discover_plugins(paths)
    stages = _toposort(list(config.get("stages", [])))
    cache = StageCache(build_dir / ".openeda_cache" / "plugins")
    results: dict[str, dict] = {}
    overall = True

    for item in stages:
        stage_id = item["id"]
        plugin_name = str(item.get("plugin", ""))
        stage_name = str(item.get("stage", ""))
        if plugin_name not in plugins:
            raise ValueError(f"plugin stage {stage_id} references unloaded plugin {plugin_name!r}")
        plugin: PluginSpec = plugins[plugin_name]
        if stage_name not in plugin.stages:
            raise ValueError(f"plugin {plugin_name} has no stage {stage_name!r}")
        deps = {dep: {k:v for k,v in results[str(dep)].items() if k not in {"cached","cache_key"}} for dep in item.get("depends_on", [])}
        declared_inputs = []
        for value in item.get("inputs", []):
            p = Path(value); declared_inputs.append(str(p if p.is_absolute() else (project_dir / p).resolve()))
        stage_cfg = dict(item.get("config", {}))
        use_cache = bool(item.get("cache", True))
        key, material = build_stage_cache_key(
            namespace=f"plugin:{plugin_name}:{stage_name}:{plugin_fingerprint(plugin)}",
            version=plugin.version,
            config=stage_cfg,
            inputs=declared_inputs,
            dependency_results=deps,
        )
        cached = cache.load(key) if use_cache else None
        if cached is not None:
            result = dict(cached.get("result", {}))
            result.update({"cached": True, "cache_key": key})
        else:
            artifacts_dir = build_dir / "plugins" / plugin_name / stage_name
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            context = PluginContext(project_dir, build_dir, report, stage_name, plugin_name, artifacts_dir)
            raw = plugin.stages[stage_name](context, stage_cfg)
            if raw is None:
                raw = {}
            if not isinstance(raw, dict):
                raise ValueError(f"plugin stage {plugin_name}:{stage_name} must return dict or None")
            result = dict(raw)
            result.setdefault("success", True)
            result.update({
                "backend": f"plugin:{plugin_name}", "plugin": plugin_name, "plugin_version": plugin.version,
                "plugin_api_version": plugin.api_version, "stage": stage_name, "cached": False, "cache_key": key,
            })
            if use_cache:
                cache.store(key, {"schema": "openeda-plugin-cache-v1", "material": material, "result": result})
        required = bool(item.get("required", True))
        if required and not result.get("success", True):
            overall = False
        results[stage_id] = result

    return {
        "schema": "openeda-plugin-pipeline-v1",
        "success": overall,
        "plugins": {name: plugin.to_dict() for name, plugin in sorted(plugins.items())},
        "order": [item["id"] for item in stages],
        "stages": results,
    }
