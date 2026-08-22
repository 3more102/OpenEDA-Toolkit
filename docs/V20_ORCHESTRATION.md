# OpenEDA v2 orchestration core

`FlowEngine` is the v2 execution substrate. It is deliberately independent of Yosys, OpenSTA, OpenROAD, KLayout, or any other particular backend.

## Stage contract

A `StageSpec` declares:

- `name`
- `dependencies`
- `inputs(context)`
- `outputs(context)`
- `config(context)` for the stage-specific cache slice
- `tool_requirements`
- `required`
- `cache_version`
- `runner(context)`

The engine validates the dependency graph before execution and rejects unknown dependencies and cycles.

## Cache and invalidation

The stage cache key is a SHA-256 digest of:

1. stage identity and cache-version tag,
2. canonical JSON of the stage configuration slice,
3. SHA-256 values of declared input files,
4. dependency cache keys,
5. declared tool requirements.

After a successful run, declared output files are SHA-256 hashed. A future cache hit is accepted only if the prior stage passed, the cache key still matches, every declared output exists, and every output hash still matches. Therefore manual output tampering also causes a rerun.

Because dependency cache keys are included in a downstream stage key, an upstream input/configuration change invalidates the downstream stage even if its own direct inputs did not change.

## Resume and boundaries

Python API:

```python
result = engine.run(resume=True)
result = engine.run(force=True)
result = engine.run(from_stage="placement")
result = engine.run(to_stage="sta")
result = engine.run(from_stage="placement", to_stage="sta")
```

When execution starts from a middle stage, dependencies outside the selected range must already have a valid cache record and intact declared outputs. Otherwise the engine raises `FlowDependencyError` rather than silently using stale artifacts.

## Tool availability

A stage may declare executable names in `tool_requirements`. Missing tools produce `unavailable`; required unavailable stages fail the flow, while optional ones can be recorded without blocking unrelated work.
The final engine report now also summarizes `blocking_failures` and `optional_failures`; optional failures remain visible but do not make the flow unsuccessful.

This does not turn dry-run script generation into tool execution. External-tool status must still distinguish real execution from dry-run and unavailable states.

## Backend registry

The built-in registry currently exposes:

- `yosys` — synthesis
- `opensta` — STA / post-route STA
- `openroad` — physical design

Inspect it with:

```bash
openeda backends list
```

Installed Python distributions may expose additional `BackendAdapter` objects through the `openeda.backends` entry-point group. Plugin loading is opt-in in the current alpha.

## Compatibility status

The legacy `openeda flow project.json` implementation remains intentionally preserved for backward compatibility. Beginning in v3.4, `openeda stageflow plan/run` compiles a first set of framework-native project sections into real `StageSpec` runners: frontend inspection, explicit-input built-in STA, constraint coverage, timing-exception analysis, design consistency, CDC, and aggregate reporting.

The migration is intentionally incremental. Active project sections that are not yet migrated are listed as `deferred` in the StageFlow migration report and remain available through `openeda flow`; they are not silently treated as executed. See `docs/V34_STAGEFLOW.md`.
