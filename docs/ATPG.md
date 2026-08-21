# ATPG and fault coverage

OpenEDA provides a dependency-free deterministic ATPG/fault-simulation engine for the native netlist IR. It supports stuck-at, transition, bridging and explicit ordered path-delay models for architecture, education and early DFT closure.

The engine evaluates a good circuit and each remaining faulty circuit, performs fault dropping as patterns detect new faults, and reports detected/undetected faults plus compact selected patterns.

```bash
openeda atpg examples/comb_netlist.json \
  --min-coverage 100 \
  -o build/atpg.json
```

For mapped libraries whose Boolean behavior cannot be inferred from common primitive names, supply a logic model:

```json
{
  "cells": {
    "AOI21_X1": {
      "outputs": {"Y": "~((A & B) | C)"}
    }
  }
}
```

```bash
openeda atpg mapped.json --logic-lib logic.json
```

## Full-scan mode

When `--scan-spec` is supplied, scan-cell Q outputs are modeled as controllable pseudo-inputs and functional D pins as observable capture points. This gives a combinational full-scan ATPG abstraction.

Clocks, resets, test enables, or other non-functional primary inputs can be removed from the ATPG search space with repeatable `--exclude-input` options.

The unified flow accepts:

```json
"atpg": {
  "enabled": true,
  "netlist": "build/scan/netlist.json",
  "scan_spec": "scan_cell.json",
  "exclude_inputs": ["clk", "rst_n"],
  "min_coverage": 95.0
}
```

The stage fails the flow if the requested minimum coverage for the selected fault model is not met.

## Advanced fault models

`--fault-model transition` uses launch/capture vector pairs and models slow-to-rise / slow-to-fall faults. `--fault-model bridging` models wired-AND / wired-OR shorts. Explicit physical candidate pairs are preferred; automatic pair enumeration is bounded and is a research convenience, not layout-aware extraction.

`--fault-model path_delay` requires one or more explicit ordered net paths:

```bash
openeda atpg netlist.json --fault-model path_delay \
  --path a,n1,n2,y --path b,n3,y --min-coverage 100
```

A path fault is detected only when the requested source transition occurs, each path net toggles, and an injected local transition fault at every listed path point propagates to an observable endpoint. This is a deterministic path-sensitization model; it does not model tester edge placement, defect-size distribution, on-chip clock-controller behavior or production path-delay pattern constraints.

## Diagnosis and compression

`openeda fault-diagnose` ranks candidate faults using the pattern/fault detection dictionary stored in an ATPG report. `openeda scan-compress` creates a deterministic XOR decompressor/compactor architecture and can emit synthesizable SystemVerilog. See `JTAG_MBIST.md`.

## Scope

The native engine intentionally remains analytical. Industrial X-aware ATPG, dynamic compaction at commercial scale, cell-aware defects, layout-aware bridge extraction, tester formats, power-aware pattern fill and production diagnosis require specialized backends.
