# OpenEDA v3.1 — Closure Triage and Policy Gates

v3.1 extends the v3.0 normalized closure ledger with auditable ownership, deterministic priority, baseline-aware triage, and explicit CI/project policy gates.

## Ownership and priority

Create baseline and current ledgers, then triage the current run:

```bash
openeda closure build examples/v31/baseline_design_check.json -o build/v31/baseline.json
openeda closure build examples/v31/current_design_check.json -o build/v31/current.json
openeda closure triage build/v31/current.json \
  --assignments examples/v31/assignments.json \
  --baseline build/v31/baseline.json \
  --html build/v31/triage.html \
  -o build/v31/triage.json
```

Assignment rules use the same conservative glob-matching philosophy as closure waivers but they **do not waive or close issues**. A rule can select by source, category, code, object, issue ID and severity, then assign an owner and optional priority.

If more than one rule matches the same issue, OpenEDA records an `assignment_conflict` and leaves the issue unowned instead of choosing a team silently.

Without an explicit priority override, priority is deterministic from severity and change state. New issues receive a small score increase; waived issues remain visible but are de-prioritized.

## NEW / PERSISTENT

Supplying `--baseline` classifies every current issue as `NEW` or `PERSISTENT`. Without a baseline, the issue is `UNTRACKED`. Policy checks involving `max_new_errors` or `max_new_warnings` require baseline-aware triage so a missing baseline cannot produce a misleading zero-new-issue result.

## Closure policy gate

```bash
openeda closure gate build/v31/triage.json \
  --policy examples/v31/closure_policy.json \
  -o build/v31/gate.json
```

Supported policy controls include limits for open errors/warnings, new errors/warnings, unassigned open errors, assignment/waiver conflicts, expired waivers, open P0/P1 issues, ownership requirements by severity, and per-category open-issue budgets.

`closure gate` exits non-zero when the policy fails, which makes it directly usable in CI. `--report-only` keeps the exit code zero while still emitting the failed checks.

The triage/gate layer is project governance and closure orchestration. It does not change the technical authority or signoff status of the underlying analyzer that produced an issue.
