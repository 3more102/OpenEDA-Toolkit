# OpenEDA v3.5 Parallel StageFlow

OpenEDA v3.5 extends the v3.4 `StageSpec` / `FlowEngine` migration with deterministic dependency-aware parallel execution.

## Run with parallel workers

```bash
openeda stageflow run examples/v35/project.json --jobs 4
```

Independent stages are eligible to run concurrently only after all declared dependencies are valid. The aggregate `final_report` remains dependency ordered.

## Resource groups

StageFlow assigns default resource groups:

- `internal_sta` → `timing`
- `constraint_coverage`, `exception_analysis`, `design_check`, `cdc` → `analysis`
- `frontend` → `frontend`
- `final_report` → `report`

Limit group concurrency from the CLI:

```bash
openeda stageflow run examples/v35/project.json \
  --jobs 4 \
  --resource-limit timing=1 \
  --resource-limit analysis=2
```

Or persist limits in project JSON:

```json
{
  "stageflow": {
    "jobs": 4,
    "resource_limits": {
      "timing": 1,
      "analysis": 2
    }
  }
}
```

`stage_resources` can override a stage's group without changing that stage's cache identity. Scheduling policy is orchestration metadata; it does not change deterministic analysis results.

## Timeline telemetry

Generate a standalone HTML execution timeline:

```bash
openeda stageflow run examples/v35/project.json \
  --jobs 4 \
  --timeline-html build/v35/timeline.html
```

The timeline records stage status, worker, resource group, start/completion timestamps and duration. It is orchestration telemetry, not silicon timing data.

## Failure semantics

- A required stage failure remains blocking.
- Downstream stages depending on a failed required stage are marked `blocked` in parallel mode.
- An optional (`required=false`) failed/unavailable stage remains visible but does not fail the whole flow and does not prevent an aggregate/reporting stage from continuing.
- Already-running independent stages are allowed to complete before fail-fast stops new scheduling after a required failure.

## Cache behavior

Parallel execution preserves v3.4 content-addressed cache semantics. An unchanged second run returns valid stages as `cached`, regardless of worker count or resource-limit changes.
