# OpenEDA Toolkit

**Version 2.0.1 — constraint coverage, timing-exception audit, cross-view design consistency, timing correlation, deterministic scenario execution, and Pareto DSE**

OpenEDA Toolkit combines transparent built-in analysis with established open-source EDA backends to provide one project format and one CLI from RTL through physical implementation and signoff hooks.

## End-to-end capabilities

- RTL statistics and structural lint
- Verilator lint + Icarus Verilog simulation adapters
- Yosys synthesis and technology mapping
- Yosys formal equivalence checks plus bounded/inductive SystemVerilog assertion proof through the SAT engine
- Structural CDC/RDC screening with SDC clock-domain propagation, 2-flop synchronizer recognition and reset-domain diagnostics
- Native netlist IR, connectivity graph, cycle/driver validation
- Liberty parsing with slew/load lookup-table interpolation, pin capacitance, transition propagation, setup/hold/recovery/removal, pulse-width/min-period checks, internal-power tables and propagated clocks
- Multi-clock/generated-clock SDC, clock waveforms, clock groups, false/multicycle paths, early/late timing derates, CRPR and stage-based AOCV
- PDK manifests for LEF/Liberty/layers/RCX/DRC/LVS configuration
- open_pdks SKY130A / `sky130_fd_sc_hd` and GF180MCU discovery, validation, corner indexing and workspace generation
- OpenROAD floorplan, hierarchical macro planning, placement blockages, timing repair, CTS, global routing, detailed routing, reports and DEF/OpenDB/netlist output
- QoR-driven incremental ECO planning/execution with OpenROAD `repair_timing`, incremental routing, placement legalization and power recovery
- Global-routing congestion report artifacts for closure/debug workflows
- SPEF parsing/back-annotation including coupling capacitance, analytical early/late SI delay windows, estimated SPEF and optional OpenRCX extraction
- Multi-mode/multi-corner (MMMC) internal timing views and top-N timing paths
- VCD/SAIF activity extraction, hierarchical SAIF scope preservation, per-block first-order power estimation, Liberty power-table inspection and OpenSTA post-layout power reporting
- KLayout DEF/LEF → GDS/OASIS stream-out
- Antenna repair/check, density metal fill, PDNSim IR-drop/EM hooks
- KLayout DRC + Magic extraction + Netgen LVS with machine-readable result parsing
- Project quality gates for WNS/TNS, clock skew, power, DRC, antenna, IR drop and LVS
- Structural DFT scan-chain insertion with JSON/Verilog output, stuck-at / two-vector transition / bridging / explicit path-delay ATPG, deterministic scan-compression planning, fault diagnosis and OpenROAD placement-aware DFT plan execution
- IEEE 1149.1 TAP/boundary-register planning with synthesizable integration RTL, plus March C- MBIST planning and controller skeleton generation
- ASAP7 and IHP SG13G2 OpenROAD-flow-scripts platform discovery/workspace generation in addition to SKY130/GF180
- Reproducible run manifests with config hash, tool discovery and Git revision
- JSON + self-contained HTML QoR reports, run-to-run QoR comparison, JSONL history and multi-run SVG trend dashboard with client-side metric filtering
- SPEF coupling-based SI delay windows plus conservative lumped capacitive noise screening, both explicitly marked analytical/non-signoff
- Dry-run script generation for backend flows


## v2.0 constraint/signoff-correlation infrastructure

Audit SDC coverage so unconstrained endpoints and missing I/O delays remain visible:

```bash
openeda constraint-coverage --netlist examples/cdc_netlist.json \
  --lib examples/cdc_lib.json --sdc examples/v20/constraints.sdc
openeda exceptions-report --netlist examples/cdc_netlist.json \
  --lib examples/cdc_lib.json --sdc examples/v20/constraints.sdc
```

Cross-check design views and correlate measured timing reports:

```bash
openeda design-check --netlist examples/cdc_netlist.json \
  --lib examples/cdc_lib.json --sdc examples/v20/constraints.sdc
openeda correlate-timing examples/eco_candidate2.json examples/eco_candidate2.json
```

Run deterministic mode × corner built-in timing scenarios and compute a proper Pareto front:

```bash
openeda scenarios list examples/v20/scenarios.json
openeda scenarios run examples/v20/scenarios.json -o build/v20/scenarios.json
openeda dse-pareto examples/dse_results.json --config examples/v20/pareto.json -o build/v20/pareto.json
```

The constraint/exception analyzers are structural early-closure tools. Timing correlation compares real supplied report values but does not imply signoff unless the reference report was genuinely produced by an appropriate external signoff tool.


OpenEDA v2.0 also adds an explicit Python plugin API with dependency ordering and content-addressed stage caching, plus automatic hierarchical capacitance/leakage accounting from Liberty and optional SPEF:

```bash
openeda plugin-info examples/v20/qor_plugin.py
openeda plugin-run examples/v20/qor_plugin.py --stage summarize --project-dir . --build-dir build/plugin
openeda cap-map examples/v20/hier_netlist.json --lib examples/v20/hier_cells.lib --spef examples/v20/hier.spef -o build/v20/cap_map.json
```

Plugin stages are explicitly selected by path/configuration; they are not auto-discovered from arbitrary project directories. Cache keys include plugin identity, stage configuration, declared inputs and dependency results. Hierarchical capacitance/power mapping is analytical accounting, not signoff power analysis.


For programmatic orchestration, v2.0 exposes `Project`, `FlowContext`, `FlowEngine`, and `StageSpec`. The dependency-aware engine hashes declared inputs, configuration, outputs, and upstream cache keys so unchanged stages resume as cached while input changes invalidate downstream stages. Built-in backend metadata is available through:

```bash
openeda backends list
```

The registry currently describes the built-in Yosys, OpenSTA, and OpenROAD adapters and reports executable availability; it does not imply those executables are installed. See `docs/V20_ORCHESTRATION.md`.

## v1.9 physical analytics and run database

Parse physical formats and run early analytics:

```bash
openeda lef-info examples/v19/mini.lef --full
openeda def-info examples/v19/mini.def --full
openeda physical-analyze --def examples/v19/mini.def --lef examples/v19/mini.lef -o build/physical.json
openeda pdn-screen examples/v19/pdn.json --max-drop-percent 5 --require-connectivity
openeda em-screen examples/v19/em.json --fail-on-violation
```

Track QoR in SQLite and compare regressions:

```bash
openeda runs record build/runs.sqlite build/report.json --label baseline
openeda runs list build/runs.sqlite
openeda runs compare build/runs.sqlite 1 2 --thresholds regression.json
```

Generate a portable flow DAG:

```bash
openeda flow-graph build/report.json -o build/flow_graph.html
```

The LEF/DEF parsers are useful subsets rather than full grammar implementations. Congestion, PDN/IR and EM calculations are analytical early-screening models and are explicitly marked non-signoff. Run manifests preserve the v1 schema identifier for compatibility and add `schema_revision: 2`, input SHA-256 values and completed-artifact SHA-256 values.

## Quick start

```bash
PYTHONPATH=src python -m openeda doctor
PYTHONPATH=src python -m openeda flow examples/full_project.json
```

The bundled full-flow example uses dry-run for synthesis/physical tools, so it validates orchestration even on a machine without Yosys/OpenROAD.

Generate a Yosys synthesis script:

```bash
PYTHONPATH=src python -m openeda synth examples/counter.sv \
  --top counter --liberty examples/mini_cells.lib --dry-run
```

Generate an OpenROAD RTL/netlist-to-routed-layout script from a PDK manifest:

```bash
PYTHONPATH=src python -m openeda pnr \
  --netlist build/synth/netlist.v --top counter \
  --sdc examples/seq_constraints.sdc --pdk examples/full/pdk.json --dry-run
```

Run the internal STA engine:

```bash
PYTHONPATH=src python -m openeda sta examples/seq_netlist.json \
  --lib examples/mini_cells.lib --sdc examples/seq_constraints.sdc \
  --wire-delay 0.01 --wire-delay-min 0.01
```

Run the v1.4 signoff checks / variation features:

```bash
openeda sta examples/signoff_netlist.json \
  --lib examples/signoff_checks.lib --sdc examples/signoff_constraints.sdc

openeda sta examples/crpr_netlist.json \
  --lib examples/mini_cells.lib --sdc examples/crpr_constraints.sdc \
  --crpr --aocv examples/aocv.json
```

Generate stuck-at ATPG patterns and fault coverage:

```bash
openeda atpg examples/comb_netlist.json --min-coverage 100 -o build/atpg.json
```

## v1.5 timing, ATPG and QoR examples

Run coupling-aware internal STA. This is an analytical Miller-factor model for research/early closure, not a substitute for a signoff crosstalk-window engine:

```bash
openeda sta examples/seq_netlist.json --lib examples/mini_cells.lib \
  --sdc examples/seq_constraints.sdc --spef examples/coupled.spef --si
```

Run advanced ATPG fault models:

```bash
openeda atpg examples/comb_netlist.json --fault-model transition --min-coverage 90
openeda atpg examples/comb_netlist.json --fault-model bridging \
  --bridge-pair n1,n2 --bridge-pair n2,y --min-coverage 50
```

Generate a standalone OpenSTA LVF/SSTA flow:

```bash
openeda opensta --netlist build/pnr/final.v --top top \
  --sdc constraints.sdc --liberty slow_lvf.lib --spef build/pnr/final.spef \
  --ssta-mode skew_normal --ssta-quantile 3 --out-dir build/opensta --dry-run
```

Track QoR across runs:

```bash
openeda qor-history reports/history.jsonl reports/run1.json --label baseline
openeda qor-compare reports/run1.json reports/run2.json
```

## v1.6 DFT, JTAG, MBIST and dashboard examples

Run explicit path-delay ATPG on an ordered net path:

```bash
openeda atpg examples/comb_netlist.json --fault-model path_delay \
  --path a,n1,n2,y --min-coverage 100
```

Plan scan compression and emit an integration codec:

```bash
openeda scan-compress --chains 16 --input-channels 4 --output-channels 2 \
  --verilog-output build/openeda_scan_codec.sv
```

Create JTAG boundary-scan and MBIST integration artifacts:

```bash
openeda jtag-plan examples/comb_netlist.json \
  --verilog-output build/openeda_jtag_tap.sv -o build/jtag.json
openeda mbist-plan examples/memories.json --verilog-dir build/mbist -o build/mbist.json
```

Screen coupled SPEF for a conservative capacitive noise upper bound and render QoR history trends:

```bash
openeda spef-info examples/coupled.spef --noise-voltage 1.0 --noise-threshold-fraction 0.30
openeda qor-dashboard reports/history.jsonl -o reports/qor_trends.html
```

Generate public-platform workspaces from an OpenROAD-flow-scripts tree:

```bash
openeda asap7-init --root /path/to/OpenROAD-flow-scripts \
  --source rtl/top.sv --top top --clock clk --period 1.0 --out-dir openeda-asap7 --dry-run
openeda ihp-init --root /path/to/OpenROAD-flow-scripts \
  --source rtl/top.sv --top top --clock clk --period 10.0 --out-dir openeda-ihp --dry-run
```

ASAP7 is a predictive academic 7 nm PDK. The IHP open SG13G2 PDK is currently published as a preview; check the upstream PDK status and rule-deck qualification before using either for fabrication decisions.


## v1.7 CDC, formal and ECO closure examples

Screen a synthesized/native netlist for clock- and reset-domain crossings:

```bash
openeda cdc-check examples/cdc_netlist.json \
  --lib examples/cdc_lib.json --sdc examples/cdc_constraints.sdc \
  --fail-on-unsafe -o reports/cdc.json
```

Generate a bounded assertion proof with Yosys SAT without executing the external tool:

```bash
openeda formal examples/formal_counter.sv --top formal_counter \
  --depth 32 --out-dir build/formal --dry-run
```

Plan an ECO from a failing timing report and emit OpenROAD Tcl:

```bash
openeda eco-plan examples/eco_input_report.json \
  --setup-target 0.05 --hold-target 0.02 \
  --tcl build/eco/eco.tcl -o build/eco/eco_plan.json
```

Run the same ECO against an existing OpenDB database when OpenROAD is installed:

```bash
openeda eco-run reports/post_route.json --database build/pnr/final.odb \
  --liberty pdk/cells.lib --sdc constraints.sdc --out-dir build/eco
```

The structural CDC/RDC engine is intended for transparent early screening and CI. It does not claim the reconvergence/protocol/formal completeness of commercial signoff CDC/RDC tools.

## v1.8 closure automation and timing exploration

Apply auditable CDC/RDC waivers while keeping every waived finding visible in the report, and enable structural reconvergence screening:

```bash
openeda cdc-check netlist.json --lib cells.lib --sdc constraints.sdc \
  --waivers cdc_waivers.json --fail-on-unsafe -o reports/cdc.json
```

Generate and rank floorplan/PPA design-space points. DSE ranking prefers timing-feasible points before comparing normalized area, power, wirelength and congestion terms; signoff acceptance remains separate:

```bash
openeda dse-generate --utilizations 0.45,0.55,0.65 \
  --aspect-ratios 0.8,1.0,1.2 --densities 0.55,0.65 -o build/dse/manifest.json
openeda dse-rank examples/dse_results.json --timing-target 0.0 -o build/dse/ranking.json
```

Evaluate measured ECO attempts with explicit accept/rollback decisions:

```bash
openeda eco-iterate reports/baseline.json reports/eco1.json reports/eco2.json \
  --setup-target 0.0 --hold-target 0.0 -o build/eco/iterations.json
```

Create a self-contained interactive timing-path explorer from any OpenEDA flow/STA report containing `top_paths`:

```bash
openeda timing-dashboard reports/run.json -o reports/timing.html
```

The iterative ECO optimizer only accepts measured candidates that improve its configured objective and explicitly records rollback decisions. It does not infer that an unmeasured physical edit improved silicon QoR.

## SKY130 quick start

With an open_pdks-compatible installation:

```bash
export PDK_ROOT=/usr/share/pdk
openeda sky130-detect
openeda sky130-init --source rtl/top.sv --top top --clock clk --period 10 --out-dir openeda-sky130
openeda flow openeda-sky130/project.json
```

To validate configuration without executing Yosys/OpenROAD/KLayout:

```bash
openeda sky130-init --source rtl/top.sv --top top --clock clk --period 10 --out-dir openeda-sky130 --dry-run
openeda flow openeda-sky130/project.json
```

See `docs/SKY130.md`.


## GF180MCU quick start

With an open_pdks-compatible installation:

```bash
export PDK_ROOT=/usr/share/pdk
openeda gf180-detect
openeda gf180-init --source rtl/top.sv --top top --clock clk --period 20 --out-dir openeda-gf180
openeda flow openeda-gf180/project.json
```

See `docs/GF180.md`.

Run standalone MMMC timing:

```bash
openeda mmmc examples/mmmc_project.json -o reports/mmmc.json
openeda spef-info examples/sample.spef --show-nets --delays
```

## Project layout

```text
src/openeda/
  backends/          Yosys + OpenROAD + standalone OpenSTA adapters
  netlist/           native IR + graph + Yosys import
  sta/               Liberty + timing library + STA engine
  cli.py             unified CLI
  flow.py            complete project orchestrator
  verification.py    Icarus / Verilator
  equivalence.py     formal equivalence
  formal.py          bounded/inductive assertion proof generation/execution
  cdc.py             structural CDC/RDC domain-crossing analysis
  eco.py             QoR-driven ECO planning
  backends/eco.py    OpenROAD incremental ECO session backend
  pdk.py             PDK manifest + validation
  sky130.py          SKY130/open_pdks discovery + workspace generation
  gf180.py           GF180MCU/open_pdks discovery + workspace generation
  dft.py             structural scan-chain insertion
  atpg.py            stuck-at / transition / bridging / path-delay ATPG
  advanced_dft.py    scan compression, diagnosis, JTAG and MBIST planning/RTL
  platforms.py       ASAP7/IHP public-platform discovery + workspace generation
  dashboard.py       multi-run QoR history trend dashboard
  power.py           VCD/SAIF activity/power
  gds.py             DEF/LEF stream-out
  signoff.py         DRC/LVS hooks and result validation
  spef.py            SPEF parasitic parser/back-annotation
  mmmc.py            multi-corner timing aggregator
  quality.py         project acceptance gates
  provenance.py      reproducible run manifests
  reports.py         QoR summary + HTML dashboard + comparison/history
  metrics.py         report parsers
```

## Install / test

```bash
python -m pip install -e . --no-build-isolation
openeda --version
PYTHONPATH=src python -m pytest -q
```

## Scope

OpenEDA is a **complete EDA flow controller and research toolkit**, not a foundry signoff replacement. Tapeout-quality results require a real PDK, qualified timing/extraction models and rule decks, and validated versions of the external implementation/signoff tools.

See `docs/FULL_FLOW.md`, `docs/ADVANCED_TIMING.md`, `docs/VARIATION.md`, `docs/DFT.md`, `docs/ATPG.md`, `docs/JTAG_MBIST.md`, `docs/POWER.md`, `docs/QOR.md`, `docs/PUBLIC_PLATFORMS.md`, `docs/SKY130.md`, `docs/GF180.md`, `docs/PDK_MANIFEST.md`, and `docs/CLI.md`.
