# OpenEDA v2.3 — physical-aware AOCV, CDC protocol intent, and LBIST scheduling

OpenEDA v2.3 strengthens three areas that previously existed only as partial planning layers.

## Distance-aware AOCV

Generate deterministic per-net HPWL annotations from a placed DEF:

```bash
openeda aocv-distance-map examples/v23/comb_placed.def -o build/v23/distances.json
```

The report preserves annotation coverage, omitted nets, partially placed nets, and the maximum HPWL. The map is an early physical-aware variation model, not routed length or foundry signoff AOCV.

Use the DEF directly:

```bash
openeda sta examples/comb_netlist.json \
  --lib examples/timing_lib.json \
  --clock-period 2.0 \
  --aocv examples/v23/aocv_distance.json \
  --aocv-distance-def examples/v23/comb_placed.def
```

Or reuse a previously generated map for deterministic regression runs:

```bash
openeda sta examples/comb_netlist.json \
  --lib examples/timing_lib.json \
  --clock-period 2.0 \
  --aocv examples/v23/aocv_distance.json \
  --aocv-distance-map build/v23/distances.json
```

## CDC protocol intent

Protocol intent can describe coherent buses, Gray-code buses, request/acknowledge handshakes, and bundled-data transfers. The checker correlates those declarations with structural CDC crossings.

```bash
openeda cdc-protocol examples/v23/cdc_handshake_netlist.json \
  --lib examples/cdc_lib.json \
  --sdc examples/cdc_constraints.sdc \
  --intent examples/v23/cdc_handshake_intent.json \
  --require-complete-coverage \
  --fail-on-error
```

`--require-complete-coverage` requires every CDC crossing to belong to exactly one declared protocol intent. Uncovered crossings and overlapping intent ownership remain visible in the JSON report.

The checker does **not** prove temporal properties. Gray one-bit transitions, pulse persistence, request/acknowledge liveness, and bundled-data stability still require formal or dynamic verification.

## LBIST planning and scheduling

Create a deterministic PRPG/MISR plan with explicit scan and capture cost:

```bash
openeda lbist-plan \
  --chains 8 \
  --patterns 1024 \
  --scan-length 128 \
  --capture-cycles 1 \
  --prpg-width 16 \
  --misr-width 16 \
  --verilog-output build/v23/openeda_lbist.sv \
  -o build/v23/lbist.json
```

The report includes shift cycles, capture cycles, total cycles, polynomial taps, seeds, and the ideal random alias-probability bound. The generated SystemVerilog skeleton separates SHIFT and CAPTURE states and exposes `scan_enable` and `capture_enable`.

This remains an architecture/integration model. X-bounding, power-aware pattern scheduling, at-speed clocking, achieved stuck-at/transition coverage, test-point insertion, and production LBIST signoff require design-specific implementation and validation.
