# OpenEDA v3.0 closure example

Build a baseline ledger:

```bash
openeda closure build examples/v30/baseline_design_check.json \
  --as-of 2026-08-21 -o build/v30/baseline_closure.json
```

Build the current ledger with a time-bounded waiver and an HTML dashboard:

```bash
openeda closure build \
  examples/v30/current_design_check.json \
  examples/v30/current_cdc_protocol.json \
  --waivers examples/v30/closure_waivers.json \
  --as-of 2026-08-21 \
  --html build/v30/closure.html \
  -o build/v30/current_closure.json \
  --fail-on-open-error
```

The LEF error remains visible but waived. The two remaining open findings are warnings,
so the closure gate is ready.

Compare runs:

```bash
openeda closure diff build/v30/baseline_closure.json \
  build/v30/current_closure.json \
  -o build/v30/closure_diff.json
```
