# Physical analytics

OpenEDA v1.9 includes useful LEF/DEF subset parsers and early physical-design analytics.

```bash
openeda lef-info examples/v19/mini.lef --full
openeda def-info examples/v19/mini.def --full
openeda physical-analyze --def examples/v19/mini.def --lef examples/v19/mini.lef -o build/physical.json
```

The current subset reads common LEF layers/sites/macros/pins/obstructions and DEF DIEAREA/ROWS/COMPONENTS/PINS/NETS/SPECIALNETS/VIAS. It is intentionally not a complete implementation of every LEF/DEF grammar edge case.

`physical-analyze` reports die geometry, macro area/utilization, whitespace, edge-pin density, HPWL, overlap checks and a bounding-box grid congestion estimate. The congestion map is an analytical early-screening model, not a replacement for OpenROAD global routing.

Early PDN/IR and EM screening:

```bash
openeda pdn-screen examples/v19/pdn.json --max-drop-percent 5 --require-connectivity
openeda em-screen examples/v19/em.json --fail-on-violation
```

These reports always carry `analysis_class=analytical_estimate` and `signoff=false`. PDNSim or foundry-qualified EM/IR analysis is still required for signoff claims.

### PDNSim voltage report

The `pnr-metrics` command reads the explicit `Voltage` (or `Voltage (V)`)
column from `ir_drop.csv`. Instance identifiers and coordinates never count
as voltage samples. A missing or ambiguous voltage header leaves IR drop
unmeasured; finite 0 V measurements remain valid.
