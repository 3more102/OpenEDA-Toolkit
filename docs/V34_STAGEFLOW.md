# OpenEDA v3.4 StageFlow migration milestone

OpenEDA v3.4 introduces an explicit migration path from the large legacy `openeda flow` implementation to the dependency-aware `StageSpec` / `FlowEngine` execution substrate.

## Why StageFlow exists

The legacy project flow remains supported because it already covers synthesis, physical design, DFT, power, signoff hooks and many optional stages. Replacing that implementation all at once would create unnecessary compatibility risk.

`openeda stageflow` therefore migrates project stages incrementally while preserving the existing project JSON format and keeping `openeda flow` available for sections that are not migrated yet.

## Migrated in v3.4

When their inputs are explicit/materialized in the project configuration, v3.4 compiles these framework-native sections into `StageSpec` nodes:

- RTL `frontend` statistics/lint
- built-in `sta` as stage name `internal_sta`
- `constraint_coverage`
- `exception_analysis`
- `design_check`
- `cdc`
- aggregate `final_report`

Each stage declares its inputs, outputs, configuration slice, dependencies, required/optional status and cache version. The existing `FlowEngine` then provides content-addressed resume, downstream invalidation, output-tamper detection, `--from` / `--to` boundaries and plan/explain behavior.
Optional StageSpecs remain auditable when they fail, but only required failed/unavailable stages block the overall FlowEngine success verdict.

## Commands

Inspect the DAG without running it:

```bash
openeda stageflow plan examples/v34/project.json
```

Run it:

```bash
openeda stageflow run examples/v34/project.json
```

Run only a selected range after dependencies have a valid cache:

```bash
openeda stageflow run examples/v34/project.json --from design_check --to cdc
```

Force selected stages instead of using valid cache entries:

```bash
openeda stageflow run examples/v34/project.json --from internal_sta --to cdc --force
```

Disable resume entirely:

```bash
openeda stageflow run examples/v34/project.json --no-resume
```

## Migration visibility

StageFlow never silently claims that an unsupported legacy project section ran. The plan/run report contains:

- `supported_sections`
- `deferred_sections`
- `fully_migrated`
- `migrated_stage_count`
- `legacy_flow_preserved`

A section that depends on an unmaterialized output of synthesis/DFT is deferred rather than guessed. Use `openeda flow` for deferred sections until they are migrated.

An explicitly disabled legacy section is not treated as a migration gap.

## Cache semantics

The v3.4 path uses the same FlowEngine cache contract introduced in v2:

1. stage configuration is canonicalized and hashed,
2. declared input files are SHA-256 hashed,
3. dependency cache keys are folded into downstream keys,
4. declared outputs are hashed after a successful stage,
5. a cache hit is accepted only if configuration/input/dependency identities still match and outputs still exist with their original hashes.

For the bundled v3.4 example, the first run executes all seven stages and a second unchanged run returns all seven as `cached`.

## Scope and remaining migration

v3.4 is intentionally a migration milestone, not removal of the legacy flow. External-tool and generated-artifact stages such as synthesis, DFT, OpenROAD physical design, signoff orchestration, run database recording and other legacy sections remain on `openeda flow` unless explicitly migrated in a future release.

This architectural migration does not change the signoff scope of the underlying analyses.
