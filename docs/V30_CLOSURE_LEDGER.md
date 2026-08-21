# OpenEDA v3.0 — Unified Closure Ledger

OpenEDA v3.0 introduces a project-wide closure layer above individual analyzers. It does **not** replace the underlying timing, CDC/RDC, low-power, SI, IR, DFT, or physical engines. Instead, it normalizes their machine findings into one auditable issue model.

## Stable issue identity

Every normalized issue receives an `OE-...` identifier derived from analysis schema, category, code and object. Source report file names and ordinary message wording are deliberately excluded when an explicit object exists, so the same logical issue remains persistent across runs.

## Build a ledger

```bash
openeda closure build report1.json report2.json \
  --waivers closure_waivers.json \
  --as-of 2026-08-21 \
  --html closure.html \
  -o closure.json \
  --fail-on-open-error
```

The gate fails only on **unwaived ERROR/FATAL** issues. Warnings remain visible but do not fail the default closure gate.

## Waivers

A closure waiver is explicit and auditable:

```json
{
  "id": "W-001",
  "source": "openeda-design-check-v1",
  "code": "LEF_MACRO_MISSING",
  "object": "MACRO_*",
  "severity": "ERROR",
  "justification": "tracked macro abstract handoff",
  "expires": "2026-09-30"
}
```

Fields support glob matching. `issue_id` can be supplied for an exact one-issue waiver. Expired waivers never close an issue. Unused waivers remain visible. If multiple active waivers match the same issue, OpenEDA reports a **waiver conflict** and leaves the issue open rather than choosing silently.

## Baseline comparison

```bash
openeda closure diff baseline.json current.json
```

The diff classifies stable issue IDs as:

- `new`
- `resolved`
- `persistent`

It also detects waiver-state and severity changes.

## Current adapters

v3.0 includes explicit normalization for common OpenEDA report families including:

- design consistency findings
- CDC protocol findings
- RDC reset-target findings
- constraint coverage
- internal STA negative checks
- clock-tree limit violations
- IR-network drop violations
- generic OpenEDA `findings` / `violations` reports

Additional analyzers can be added without changing the closure ledger schema.

## Scope

The closure ledger is an orchestration/audit layer. An issue being waived or a ledger becoming `ready` does **not** turn an analytical screening engine into foundry signoff. Signoff authority remains with the qualified underlying backend and methodology.
