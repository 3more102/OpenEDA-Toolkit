# QoR dashboard

Every unified flow report now contains a compact `qor` section derived from the stage results. It summarizes flow stage status and, when present, timing, ATPG coverage and physical/signoff metrics.

```bash
openeda qor build/report.json
openeda html-report build/report.json -o build/report.html
```

The HTML report renders summary cards before the full stage table and machine JSON. This is a local self-contained report; it does not require a web service.


## Run history

`openeda qor-compare BASE CURRENT` classifies numeric QoR metrics as improved, regressed or unchanged using metric direction semantics. `openeda qor-history HISTORY REPORT --label NAME` appends a JSONL snapshot and compares it with the previous entry.

## Multi-run trend dashboard

OpenEDA 1.6 can render JSONL QoR history into a self-contained HTML/SVG trend dashboard:

```bash
openeda qor-dashboard reports/history.jsonl -o reports/qor_trends.html --title "Nightly QoR"
```

The dashboard discovers numeric nested metrics across the history entries and plots each metric against run order. It is static HTML/SVG and requires no server or JavaScript framework.

## Timing-path explorer

v1.8 adds `timing-dashboard`, a self-contained HTML top-path explorer. It exposes timing summary cards, the critical path, a searchable top-N path table and raw timing JSON without external web dependencies.
