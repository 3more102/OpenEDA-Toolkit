# OpenEDA Toolkit

**Version 3.5.0 — parallel StageFlow scheduling and execution telemetry**

OpenEDA Toolkit combines transparent built-in analysis with established open-source EDA backends to provide one project format and one CLI from RTL through physical implementation and signoff hooks.


## v3.5 parallel StageFlow scheduling

OpenEDA v3.5 adds deterministic dependency-aware parallel execution to the StageSpec/FlowEngine migration path introduced in v3.4.

```bash
openeda stageflow run examples/v35/project.json \
  --jobs 4 \
  --resource-limit timing=1 \
  --resource-limit analysis=2 \
  --timeline-html build/v35/timeline.html
```

Independent analysis stages may run concurrently after their dependencies are valid, while resource-group limits prevent oversubscription of constrained backend classes. Worker/resource policy is intentionally excluded from cache identity, so changing `--jobs` does not invalidate deterministic analysis outputs. Required failures remain blocking; optional analysis failures remain visible without preventing aggregate/reporting stages from completing.

The execution report now includes scheduler metadata, per-stage worker/timing telemetry and resource groups. See `docs/V35_PARALLEL_STAGEFLOW.md`.


## v3.4 StageFlow project orchestration

OpenEDA v3.4 begins the explicit migration of the large legacy project flow onto the dependency-aware `StageSpec` / `FlowEngine` substrate while preserving the existing project JSON format and the legacy `openeda flow` command.

Inspect the migrated DAG and cache decisions without running it:

```bash
openeda stageflow plan examples/v34/project.json
```

Run the migrated framework-native stages:

```bash
openeda stageflow run examples/v34/project.json
```

For projects with explicit/materialized inputs, v3.4 migrates RTL frontend inspection, built-in STA, constraint coverage, timing-exception audit, design consistency, CDC, and aggregate reporting. A second unchanged run is content-addressed and returns valid stages as `cached`. `--from`, `--to`, `--force`, and `--no-resume` expose the existing FlowEngine boundary/resume semantics.

Migration reports explicitly list `supported_sections`, `deferred_sections`, `fully_migrated`, and `migrated_stage_count`; unsupported legacy sections are never silently treated as executed. See `docs/V34_STAGEFLOW.md`.


## v3.3 release readiness and evidence bundles

Aggregate closure/history policy results, provenance integrity, environment drift evidence, and release artifacts into one explicit readiness verdict:

```bash
openeda closure readiness \
  examples/v33/closure_gate.json \
  examples/v33/history_gate.json \
  examples/v33/manifest_verification.json \
  examples/v33/environment_diff.json \
  --policy examples/v33/readiness_policy.json \
  --artifact examples/v33/release_artifact.txt \
  --bundle-dir build/v33/release_evidence \
  --markdown build/v33/readiness.md \
  -o build/v33/readiness.json \
  --fail-on-not-ready
```

Verify the copied evidence/artifacts later:

```bash
openeda closure readiness-verify build/v33/release_evidence --fail-on-error
```

The bundle records SHA-256 hashes and a deterministic bundle identity. A `READY` verdict means the supplied OpenEDA checks satisfy the selected policy; it is not a digital signature, foundry signoff, or formal proof. See `docs/V33_RELEASE_READINESS.md`.

## v3.2 closure history and CI interoperability

Track stable closure issues across dated snapshots:

```bash
openeda closure history \
  examples/v32/run_2026-08-01.json \
  examples/v32/run_2026-08-08.json \
  examples/v32/run_2026-08-22.json \
  -o build/v32/history.json \
  --html build/v32/history.html
```

The history report records `NEW`, `PERSISTENT`, `RESOLVED`, and `REOPENED` transitions plus first/last seen dates, current issue age, consecutive persistent runs, reopen counts, and current owner/priority. Dates come from each snapshot's `as_of` field, so snapshot cadence bounds temporal precision.

Apply an aging/SLA gate:

```bash
openeda closure history-gate build/v32/history.json \
  --policy examples/v32/history_policy.json \
  -o build/v32/history_gate.json
```

Export closure results to standard CI formats:

```bash
openeda closure export examples/v32/run_2026-08-22.json \
  --sarif build/v32/closure.sarif \
  --junit build/v32/closure.xml \
  --markdown build/v32/closure.md
```

SARIF uses stable OpenEDA issue IDs as partial fingerprints. Waived issues remain visible as accepted suppressions; JUnit represents them as skipped rather than deleting them.

## End-to-end capabilities

- RTL statistics and structural lint
- Verilator lint + Icarus Verilog simulation adapters
- Yosys synthesis and technology mapping
- Yosys formal equivalence checks plus bounded/inductive SystemVerilog assertion proof through the SAT engine
- Structural CDC/RDC screening with SDC clock-domain propagation, 2-flop synchronizer recognition, reset-domain diagnostics, and explicit reset-intent synchronized-deassertion evidence
- Native netlist IR, connectivity graph, cycle/driver validation
- Liberty parsing with slew/load lookup-table interpolation, pin capacitance, transition propagation, setup/hold/recovery/removal, pulse-width/min-period checks, internal-power tables and propagated clocks
- Multi-clock/generated-clock SDC, clock waveforms, divide/multiply/invert/edge-shift generated clocks, clock groups, false/multicycle paths, early/late timing derates, CRPR and stage-based AOCV
- PDK manifests for LEF/Liberty/layers/RCX/DRC/LVS configuration
- open_pdks SKY130A / `sky130_fd_sc_hd` and GF180MCU discovery, validation, corner indexing and workspace generation
- OpenROAD floorplan, hierarchical macro planning, placement blockages, timing repair, CTS, global routing, detailed routing, reports and DEF/OpenDB/netlist output
- QoR-driven incremental ECO planning/execution with OpenROAD `repair_timing`, incremental routing, placement legalization and power recovery
- Global-routing congestion report artifacts for closure/debug workflows
- SPEF parsing/back-annotation including coupling capacitance, analytical early/late SI delay windows, estimated SPEF and optional OpenRCX extraction
- Multi-mode/multi-corner (MMMC) internal timing views and top-N timing paths
- VCD/SAIF activity extraction, hierarchical SAIF scope preservation, per-block first-order power estimation, Liberty power-table inspection and OpenSTA post-layout power reporting
- Multi-voltage power-intent implementation audit with voltage-aware level-shifter checks, power-state-aware isolation checks, retention implementation checks, and explicit UPF subset inventory
- KLayout DEF/LEF → GDS/OASIS stream-out
- Antenna repair/check, density metal fill, PDNSim IR-drop/EM hooks
- KLayout DRC + Magic extraction + Netgen LVS with machine-readable result parsing
- Project quality gates for WNS/TNS, clock skew, power, DRC, antenna, IR drop and LVS
- Structural DFT scan-chain insertion with JSON/Verilog output, stuck-at / two-vector transition / bridging / explicit path-delay ATPG, deterministic scan-compression planning, fault diagnosis and OpenROAD placement-aware DFT plan execution
- IEEE 1149.1 TAP/boundary-register planning with synthesizable integration RTL, March C- MBIST planning/controller skeleton generation, and exact spare-row/spare-column SRAM BIRA/BISR planning
- ASAP7 and IHP SG13G2 OpenROAD-flow-scripts platform discovery/workspace generation in addition to SKY130/GF180
- Reproducible run manifests with config hash, tool discovery and Git revision
- JSON + self-contained HTML QoR reports, run-to-run QoR comparison, JSONL history and multi-run SVG trend dashboard with client-side metric filtering
- Unified cross-analysis closure ledger with stable issue IDs, project-wide auditable waivers, expiry/unused/conflict detection, HTML dashboard, and NEW/RESOLVED/PERSISTENT baseline diff
- SPEF coupling-based SI delay windows plus conservative lumped capacitive noise screening, both explicitly marked analytical/non-signoff
- Dry-run script generation for backend flows



## v3.1 closure ownership, triage, and policy gates

Build baseline/current closure ledgers, assign responsibility, classify current issues as NEW/PERSISTENT, and render a triage dashboard:

```bash
openeda closure build examples/v31/baseline_design_check.json -o build/v31/baseline.json
openeda closure build examples/v31/current_design_check.json -o build/v31/current.json
openeda closure triage build/v31/current.json \
  --assignments examples/v31/assignments.json \
  --baseline build/v31/baseline.json \
  --html build/v31/triage.html -o build/v31/triage.json
```

Apply an explicit project/CI closure policy:

```bash
openeda closure gate build/v31/triage.json \
  --policy examples/v31/closure_policy.json \
  -o build/v31/gate.json
```

Assignment overlaps are reported as conflicts rather than silently selecting an owner. Policy gates can limit open/new errors and warnings, unassigned errors, P0/P1 counts, assignment/waiver conflicts, expired waivers, and per-category issue budgets. NEW-issue policy checks require baseline-aware triage. Assignment and policy do not waive findings or change the signoff authority of the underlying analyzer. See `docs/V31_CLOSURE_TRIAGE.md`.


## v3.0 unified closure ledger

Normalize findings from multiple OpenEDA analyzers into one stable project-wide issue ledger:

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

Compare closure state between two runs using stable issue IDs:

```bash
openeda closure diff build/v30/baseline_closure.json \
  build/v30/current_closure.json \
  -o build/v30/closure_diff.json
```

Waived issues remain visible with justification and expiry. Expired/unused waivers are audited, and overlapping active waivers are treated as conflicts rather than silently selected. The closure layer does not upgrade analytical screening into signoff; authority remains with the underlying analyzer/backend. See `docs/V30_CLOSURE_LEDGER.md`.

## v2.9 multi-voltage power intent and UPF inventory

Audit implemented low-power crossings against explicit voltage domains, level-shifter/isolation policies, retention requirements, and power states:

```bash
openeda power-intent-check \
  --netlist examples/v29/low_power_netlist.json \
  --intent examples/v29/power_intent.json \
  --fail-on-error -o build/v29/power_intent.json
```

Inventory the explicitly supported UPF subset while keeping unsupported commands visible:

```bash
openeda upf-info examples/v29/design.upf -o build/v29/upf_inventory.json
```

The structural audit follows functional crossings through explicit interface-cell chains, so a path such as `PD_CORE -> level shifter -> isolation -> PD_AON` is checked as one logical crossing. Voltage differences drive level-shifter requirements, power states drive isolation requirements, and selected state elements are checked against declared retention-cell types. This is an implementation-oriented screening layer, **not full IEEE 1801 semantic elaboration or low-power signoff**. See `docs/V29_POWER_INTENT.md`.

## v2.8 propagated case analysis and formal intent property packs

Inspect how an explicit mode constant propagates through combinational Liberty output functions:

```bash
openeda case-propagate --netlist examples/v28/case_netlist.json \
  --lib examples/v28/case_lib.json --case MODE=0 \
  -o build/v28/case_propagation.json
```

Generate backend-neutral CDC/RDC SystemVerilog Assertions without claiming they were proven:

```bash
openeda formal-intent-pack \
  --cdc-intent examples/v28/cdc_intent.json \
  --rdc-intent examples/v28/rdc_formal_intent.json \
  --domain-clocks examples/v28/domain_clocks.json \
  --bind-top dut -o build/v28/formal_intent
```

The formal pack contains checker modules, a binding template, and a manifest with `proof_executed: false`. Wildcard or insufficiently mapped intent remains unresolved instead of being converted into invented properties. See `docs/V28_CASE_FORMAL_INTENT.md`.

## v2.7 timing waveforms, temporal reset sequencing, and reproducibility bundles

Render an explanatory setup/hold waveform from a timing report:

```bash
openeda timing-waveform examples/v27/timing_report.json \
  --clock-period 10 --setup 0.2 --hold 0.1 --uncertainty 0.05 \
  -o build/v27/timing_waveform.svg --json-output build/v27/timing_waveform.json
```

Audit reset pulse width, synchronized deassertion, and release ordering from an observed VCD trace:

```bash
openeda rdc-temporal examples/v27/reset_trace.vcd \
  --intent examples/v27/reset_temporal_intent.json \
  --fail-on-error -o build/v27/rdc_temporal.json
```

Generate a reproducibility handoff bundle from an environment profile:

```bash
openeda repro-bundle examples/v27/environment_profile.json \
  -o build/v27/repro_bundle
```

The timing waveform is reconstructed explanatory data rather than an event-driven simulation trace. The reset analysis is dynamic VCD evidence and explicitly not formal proof. The reproducibility command emits a Containerfile **skeleton** and records that no image was built. See `docs/V27_TIMING_RDC_REPRO.md`.

## v2.6 distributed SI, path visualization, and environment reproducibility

Run a distributed victim-RC crosstalk transient screen from SPEF:

```bash
openeda distributed-si examples/v26/distributed.spef \
  --net victim --driver-node victim --receiver-node victim:2 \
  --driver-resistance 25 --aggressor-rise 0.05 \
  --duration 0.5 --timestep 0.005 -o build/v26/distributed_si.json
```

Render a machine timing path as standalone SVG:

```bash
openeda timing-path-svg examples/v26/timing_report.json \
  -o build/v26/critical_path.svg
```

Capture and compare the analysis environment:

```bash
openeda env-profile capture -o build/v26/environment.json
openeda env-profile compare baseline.json build/v26/environment.json
```

The distributed transient solver is a linear early-screening model and is explicitly **not signoff SI**. See `docs/V26_DISTRIBUTED_SI_VISUAL_REPRO.md`.

## v2.5 coupling-risk, clock-tree, and resistive IR analysis

Rank directional SPEF aggressor/victim pairs using transparent coupling/activity metrics:

```bash
openeda spef-coupling-rank examples/coupled.spef \
  --activity examples/v25/activity.json --top 10
```

Check explicit clock-tree sink latency, skew, depth and fanout:

```bash
openeda clock-tree-check examples/v25/clock_tree.json \
  --max-skew 0.04 --max-fanout 2 --max-latency 0.20 \
  --fail-on-violation
```

Solve a linear DC resistor network with fixed-voltage sources and static current sinks:

```bash
openeda ir-network examples/v25/ir_network.json \
  --max-drop-percent 3.0 --fail-on-violation
```

All three are analytical screening models. They do not replace signoff crosstalk, CTS extraction, or qualified IR/EM analysis. See `docs/V25_SI_CLOCK_IR.md`.


## v2.4 conditional Liberty timing and temporal CDC traces

Apply SDC case analysis to conditional Liberty `when` arcs/checks:

```bash
openeda sta examples/v24/mux_netlist.json --lib examples/v24/mux.lib \
  --sdc examples/v24/case_analysis.sdc
```

Audit temporal CDC behavior exercised by a VCD trace:

```bash
openeda cdc-temporal examples/v24/protocol_trace.vcd \
  --intent examples/v24/protocols.json --fail-on-error
```

Inspect conditional internal-power arcs in a selected logic mode:

```bash
openeda liberty-power examples/v24/mux.lib --cell MUX2 --pin-value S=0
```

Unknown Liberty conditions are retained conservatively. The CDC temporal checker is dynamic trace evidence, not formal proof; unexercised or X/Z-inconclusive properties remain visible. See `docs/V24_CONDITIONAL_TIMING_TEMPORAL_CDC.md`.


## v2.3 physical-aware AOCV, CDC protocol intent, and LBIST scheduling

Generate a placed-DEF AOCV distance map with explicit coverage:

```bash
openeda aocv-distance-map examples/v23/comb_placed.def -o build/v23/distances.json
```

Use it in STA with a stage/distance-aware AOCV profile:

```bash
openeda sta examples/comb_netlist.json --lib examples/timing_lib.json \
  --clock-period 2.0 --aocv examples/v23/aocv_distance.json \
  --aocv-distance-map build/v23/distances.json
```

Audit CDC transfers against explicit protocol intent and require complete ownership:

```bash
openeda cdc-protocol examples/v23/cdc_handshake_netlist.json \
  --lib examples/cdc_lib.json --sdc examples/cdc_constraints.sdc \
  --intent examples/v23/cdc_handshake_intent.json \
  --require-complete-coverage --fail-on-error
```

Plan LBIST with real scan/capture cycle accounting and emit an integration skeleton:

```bash
openeda lbist-plan --chains 8 --patterns 1024 --scan-length 128 \
  --capture-cycles 1 --prpg-width 16 --misr-width 16 \
  --verilog-output build/v23/openeda_lbist.sv -o build/v23/lbist.json
```

These are early-closure/integration models. Distance-aware AOCV is not foundry signoff variation analysis, CDC protocol intent does not prove temporal protocol properties, and the LBIST wrapper does not replace production DFT qualification. See `docs/V23_PHYSICAL_CDC_LBIST.md`.


## v2.2 reset intent, memory repair, and generated-clock transforms

Audit reset-domain intent and require structurally recognized synchronous deassertion:

```bash
openeda rdc-check examples/v22/rdc_netlist.json \
  --lib examples/v22/rdc_lib.json \
  --sdc examples/v22/rdc.sdc \
  --intent examples/v22/reset_intent.json \
  --fail-on-unsafe \
  -o build/v22/rdc.json
```

The RDC intent engine traces only explicitly declared reset pass-through cell types, discovers same-domain Q-to-D synchronizer chains whose stages share the raw asynchronous reset, and classifies target reset pins as synchronized, direct asynchronous, or unproven. Its evidence is structural and intentionally does **not** claim formal/signoff RDC proof.

Plan SRAM repair from measured failure coordinates using an exact deterministic spare-row/spare-column search:

```bash
openeda memory-repair examples/v22/memory_failures.json \
  --fail-on-unrepairable \
  -o build/v22/memory_repair.json
```

The result contains the selected bad rows/columns, logical spare assignments, unrepaired failures when redundancy is insufficient, coverage, and a deterministic SHA-256 repair signature. Fuse encoding and physical redundancy mux implementation remain memory-macro specific.

Generated clocks now accept standard explicit edge transforms in addition to divide/multiply ratios:

```tcl
create_clock -name src -period 10 -waveform {1 4} [get_ports clk]
create_generated_clock -name g -source [get_clocks src] \
  -edges {2 3 4} -edge_shift {0.5 1.0 1.5} [get_pins u_div/CLK]
```

`-invert` is also supported for ratio-generated clocks. The parser resolves generated period, duty cycle, and phase offset and the domain-aware internal STA engine applies the phase offset at the generated clock root.


## v2.1 explainable closure and provenance integrity

Explain why an incremental `FlowEngine` stage will run or reuse cache:

```python
from openeda import FlowEngine

# engine is constructed from your StageSpec graph
print(engine.explain())
```

The explanation distinguishes changed declared inputs, changed stage configuration, changed dependency cache keys, output tampering/missing outputs, forced execution, disabled resume, and valid cache reuse.

Verify or compare reproducible run manifests:

```bash
openeda manifest verify build/run_manifest.json
openeda manifest diff baseline/run_manifest.json current/run_manifest.json
```

Audit structural ECO/netlist changes before or alongside a real formal-equivalence run:

```bash
openeda netlist-diff baseline.json current.json -o build/netlist_diff.json
```

Scale built-in MMMC scenario analysis while preserving deterministic output order:

```bash
openeda scenarios run examples/v20/scenarios.json --jobs 4
openeda scenarios run examples/v20/scenarios.json --mode functional --corner slow
```

`netlist-diff` is a structural comparison, not proof of logical equivalence. Scenario parallelism applies to the built-in analytical STA engine and does not imply external signoff execution.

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
