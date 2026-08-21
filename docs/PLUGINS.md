# OpenEDA plugin API

OpenEDA 2.0 adds an explicit local Python plugin API for project-specific analysis, quality gates and artifact generation.

Plugins are **executable Python code**. OpenEDA never scans arbitrary directories or auto-imports plugins. A plugin file must be named explicitly in the CLI or project JSON.

## Contract

A plugin exposes `OPENEDA_PLUGIN` as a dictionary (or zero-argument callable returning one):

```python
def audit(ctx, cfg):
    out = ctx.artifacts_dir / "audit.txt"
    out.write_text("ok\n")
    return {"success": True, "artifact": str(out)}

OPENEDA_PLUGIN = {
    "name": "my_plugin",
    "version": "1.0.0",
    "api_version": "1",
    "description": "project-specific checks",
    "stages": {"audit": audit},
}
```

Each stage receives:

- `ctx.project_dir`
- `ctx.build_dir`
- `ctx.report` — current OpenEDA flow report
- `ctx.stage_name`
- `ctx.plugin_name`
- `ctx.artifacts_dir`
- `ctx.resolve(path)`

A stage returns a JSON-serializable dictionary. `success` defaults to `true` if omitted.

## Project integration

```json
{
  "plugins": {
    "paths": ["plugins/company_rules.py"],
    "stages": [
      {
        "id": "company_gate",
        "plugin": "company_rules",
        "stage": "audit",
        "depends_on": [],
        "inputs": ["constraints/top.sdc"],
        "config": {"limit": 3},
        "cache": true,
        "required": true
      }
    ]
  }
}
```

Stage dependencies are topologically sorted and dependency cycles are rejected.

## Content-addressed cache

Plugin stages can be cached under `build/.openeda_cache/plugins`. The cache key includes:

- plugin source SHA-256
- plugin name/version/API
- stage configuration
- declared input file hashes
- functional dependency-stage results

Changing any declared input or plugin source invalidates the cache. `cached` and `cache_key` metadata are deliberately excluded from downstream functional dependency hashing.

## CLI

```bash
openeda plugin-info examples/v20/qor_plugin.py
openeda plugin-run examples/v20/qor_plugin.py --stage audit --build-dir build/plugin
```

Use `--no-cache` when debugging plugin code or intentionally forcing re-execution.
