# Changelog

## 2.0.1 — consolidated v2 orchestration and analysis release

- Consolidated the v2 analysis branch (constraint coverage, exception audit, design checks, timing correlation, scenarios and Pareto DSE) with the v2 orchestration branch (FlowEngine, backend registry and Project API).
- Consolidated plugin-stage caching and automatic hierarchical capacitance/power accounting into the same release.
- Preserved v1.x configuration compatibility and all prior v2 tests.
- Final regression: 170/170 tests pass from source and from the clean extracted release archive.

## 2.0.0 — constraint coverage, scenario execution and correlation

- Added structural SDC constraint coverage across Liberty sequential data endpoints, clock consumers and non-clock I/O delays, with explicit unconstrained/ambiguous endpoint reporting.
- Added timing-exception auditing for dead, duplicate and structurally over-broad false-path/multicycle selectors.
- Added cross-view design consistency checks across logical netlists, Liberty, LEF, DEF, SPEF and SDC where those views are supplied.
- Added canonical timing normalization and report-to-report correlation with absolute/percentage deltas, path matching, MAE/RMS/max error and configurable slack tolerances.
- Added deterministic mode × corner built-in STA scenario execution with explicit scenario IDs and worst setup/hold scenario summaries.
- Added true multi-objective Pareto ranking with hard constraints, non-dominated fronts and dominated-by provenance for measured DSE results.
- Added CLI commands `constraint-coverage`, `exceptions-report`, `design-check`, `correlate-timing`, `scenarios list/run`, and `dse-pareto`.
- Integrated the new analysis layers into the unified JSON project flow without changing existing v1.x configuration semantics.
- Added an explicit Python plugin API, deterministic plugin dependency ordering, required/optional failure propagation, and content-addressed plugin-stage caching with input-hash invalidation.
- Added automatic hierarchical capacitance/leakage accounting from Liberty input-pin characterization and optional SPEF net capacitance, with flow integration for hierarchical power estimation.
- Added CLI commands `cap-map`, `plugin-info`, and `plugin-run`, plus plugin stages in the unified flow.
- Added a reusable dependency-aware `FlowEngine` with declared inputs/outputs/dependencies, content-addressed resume, downstream invalidation, output-tamper detection, stage-range planning, and explicit unavailable-tool status.
- Added a public `Project` API plus backend registry/descriptor abstractions for Yosys, OpenSTA, and OpenROAD, exposed through `openeda backends list`.
- Added structured orchestration exceptions and an incremental-flow example demonstrating cached second-run behavior.
- Expanded regression coverage from 136 to 170 tests before release packaging.

## 1.9.0 — physical analytics, run database and reproducibility

- Added a dependency-free SQLite QoR run database with `runs record/list/show/compare`, baseline comparison and threshold-based regression gates suitable for CI.
- Added useful LEF and DEF subset parsers covering routing layers/sites/macros/pins/obstructions and DIEAREA/ROWS/COMPONENTS/PINS/NETS/SPECIALNETS/VIAS.
- Added analytical floorplan and placement metrics including die/core geometry, macro area/utilization, whitespace, edge-pin density, HPWL, overlap checks and grid congestion estimates.
- Added explicit non-signoff PDN/IR-drop screening with stripe geometry/resistance and macro-power-connectivity checks.
- Added explicit non-signoff EM current-density screening with per-net limits, margins and severity ranking.
- Added safe engineering-unit conversion for timing, voltage, current, power, capacitance, resistance and physical length units.
- Extended run manifests without breaking the v1 schema identifier: `schema_revision: 2` adds input hashes and completed-artifact SHA-256 integrity records.
- Added a self-contained HTML/SVG flow DAG with PASS/FAIL/WARNING/SKIPPED/UNAVAILABLE stage states.
- Integrated optional `physical_analytics`, `pdn_screen`, `em_screen`, `run_database`, and `flow_graph` stages into the unified project flow.
- Added v1.9 examples, documentation and regression coverage while preserving all v1.8 tests.


## 1.8.0 — auditable CDC closure, iterative ECO rollback and PPA design-space exploration

- Added JSON-based CDC/RDC waivers with glob-selectable source/destination domains, cells and classifications. Waived findings remain present with waiver ID/reason; reports track used and unused waiver IDs.
- Added structural reconvergence screening for independently synchronized CDC branches that reconverge downstream. The model is explicitly conservative/structural and is not presented as protocol-aware signoff CDC.
- Added a measured-candidate iterative ECO optimizer that scores setup/hold target violations plus optional power, congestion and DRC terms, accepts only objective improvements and records explicit rollback decisions for regressions.
- Added floorplan/PPA design-space point generation over core utilization, aspect ratio, placement density and clock period plus normalized ranking of measured results with timing feasibility as the first ordering constraint.
- Added `openeda eco-iterate`, `dse-generate`, `dse-rank`, and `timing-dashboard`.
- Added a standalone self-contained HTML timing-path explorer with searchable top-N path table, launch/capture/check metadata, critical-path summary and raw timing JSON.
- Integrated optional `cdc.waivers`, `cdc.reconvergence`, `dse`, `eco_iterative`, and `timing_dashboard` stages into the unified project flow while keeping existing projects backward compatible.
- Expanded regression coverage for waiver auditability, synchronizer reconvergence, ECO accept/rollback logic, DSE ranking, timing dashboards and v1.8 unified-flow orchestration.

## 1.7.0 — CDC/RDC, assertion formal and incremental ECO closure

- Added a dependency-free structural CDC/RDC analyzer that propagates SDC clocks through combinational clock logic, identifies sequential clock domains, traces register-to-register crossings, recognizes direct two-flop synchronizers, flags unsafe combinational crossings and reports ambiguous clock assignments.
- Added reset-domain screening for asynchronous/reset pins identified through Liberty recovery/removal checks and reset-pin naming conventions, including generated-reset and cross-domain reset diagnostics.
- Added `openeda cdc-check` and project-level `cdc` orchestration with machine-readable JSON reports and an optional fail-on-unsafe CI policy. The analyzer is explicitly documented as early structural screening rather than commercial signoff CDC/RDC equivalence.
- Added a Yosys SAT assertion-formal backend and `openeda formal`, supporting bounded `-seq` proofs, assumptions, timeouts and optional temporal induction while preserving the existing formal-equivalence backend.
- Added QoR-driven ECO planning from internal/post-route timing reports, with setup/hold target margins, optional power recovery and OpenROAD Tcl generation.
- Added `openeda eco-plan` plus an `eco_plan` project-flow stage.
- Added an executable OpenROAD ECO backend and `openeda eco-run` for existing OpenDB databases, Liberty/SDC timing context, propagated clocks, `repair_timing`, legalization, incremental global routing and updated ODB/DEF/Verilog outputs.
- OpenROAD global routing now emits a congestion-report artifact alongside route guides for closure/debug tooling.
- Added client-side metric filtering to the self-contained QoR history dashboard.
- Added v1.7 CDC/formal/ECO examples and regression coverage while preserving all v1.6 tests.

## 1.6.0 — path-delay DFT, JTAG/MBIST, SI-noise screening and public platforms

- Added explicit ordered-path delay ATPG with rise/fall path-fault modeling and deterministic full-path sensitization checks. The native model is an early DFT/research engine, not tester-timing or defect-size signoff ATPG.
- Added deterministic XOR scan-compression architecture planning, synthesizable scan codec generation, and fault-dictionary diagnosis ranking. Compression reports explicitly exclude industrial X masking and alias-probability guarantees.
- Added an IEEE 1149.1 TAP state machine, boundary-register planning and synthesizable TAP/boundary-register integration RTL. Optional IDCODE behavior is not claimed or generated.
- Added March C- MBIST planning, cycle estimation and synthesizable single-cycle-read controller skeleton generation, with memory-macro latency/BIRA/BISR requirements called out explicitly.
- Added conservative lumped capacitive SPEF noise screening on top of the existing coupling-aware SI-delay model. It is labeled analytical and is not a distributed coupled-RC/noise-window signoff engine.
- Added self-contained multi-run QoR history dashboards with SVG metric trends.
- Added OpenROAD-flow-scripts discovery/workspace presets for ASAP7 and IHP SG13G2, including platform LEF/Liberty/GDS/routing/PDN/DRC/RCX collateral where available.
- Added unified-flow stages for scan compression, ATPG diagnosis, JTAG, MBIST and QoR-history dashboard generation.
- Added SystemVerilog emitters for scan-compression, JTAG and MBIST integration skeletons.
- Expanded regression coverage across DFT, SI, dashboard, public-platform discovery/workspace generation and v1.6 unified-flow orchestration.

## 1.5.0 — SI-aware parasitics, advanced ATPG, SSTA/LVF and QoR history

- Added SPEF coupling-capacitance parsing, ground/coupling capacitance accounting, coupling summaries and analytical early/late SI delay windows with configurable Miller factors.
- Added two-vector transition ATPG for slow-to-rise/slow-to-fall faults and wired-AND/wired-OR bridging-fault ATPG with explicit or bounded candidate pairs.
- Added hierarchical SAIF scope preservation and explicit per-scope capacitance/static-power breakdown without inventing block capacitances.
- Added QoR run comparison, improvement/regression classification and append-only JSONL history.
- Added OpenROAD/OpenSTA SSTA controls for `scalar`, `normal` and `skew_normal` modes plus configurable statistical quantile.
- Added a standalone OpenSTA backend and `openeda opensta` command for Liberty/Verilog/SDC/SPEF timing, LVF/SSTA, VCD/SAIF power and dedicated setup/hold/WNS/TNS/check-type reports.
- Added optional `external_sta` project-flow stage that can consume routed Verilog/SPEF automatically.
- Kept the internal coupling model explicitly analytical; OpenEDA delegates Liberty LVF statistical propagation to OpenSTA instead of pretending to be a foundry signoff statistical engine.
- Expanded regression coverage for SI, advanced ATPG, hierarchical power, QoR history and external OpenSTA orchestration.

## 1.4.0 — ATPG, signoff timing checks, variation and QoR

- Added deterministic single stuck-at SA0/SA1 ATPG and fault simulation with fault dropping, coverage reporting, primitive Boolean inference, explicit logic-library models, full-scan controllability/observability abstraction and flow-level minimum-coverage gates.
- Added `openeda atpg` plus repeatable primary-input exclusions for clocks/resets/test controls.
- Added Liberty recovery/removal timing checks, `min_pulse_width_high/low`, `minimum_period`, and SDC `create_clock -waveform {rise fall}` parsing.
- Extended both single-clock and domain-aware multi-clock STA with recovery/removal and clock-integrity checks.
- Added optional common-path pessimism removal (CRPR) with per-check recovered pessimism reporting.
- Added stage-count AOCV early/late cell/net profiles that compose with global SDC timing derates.
- Added SAIF parsing/activity-factor estimation and current OpenSTA/OpenROAD `read_vcd` / `read_saif` power-activity script generation.
- Added OpenROAD DFT script integration using `set_dft_config`, `scan_replace`, post-global-placement `report_dft_plan -verbose` and `execute_dft_plan`; intentionally avoids the currently non-operative `scan_opt`.
- Added OpenROAD recovery/removal/min-pulse-width/min-period signoff report generation.
- Added machine-readable QoR summaries, `openeda qor`, and summary cards in the self-contained HTML report.
- Fixed a DFT-only OpenROAD script-generation bug that referenced physical outputs before they existed, and removed a duplicate ground-global-connection command.
- Added signoff timing, ATPG, SAIF, CRPR/AOCV, OpenROAD DFT and QoR regression coverage.

## 1.3.0 — multi-clock closure, DFT, power and GF180

- Added multi-clock/generated-clock SDC modeling with per-clock uncertainty and clock-associated I/O delays.
- Added asynchronous/logically-exclusive/physically-exclusive clock groups, false paths and setup/hold multicycle paths.
- Added domain-aware multi-clock STA and early/late cell/net OCV-style timing derates while preserving the single-clock API.
- Added `openeda sdc-check` object validation and advanced constraints reporting.
- Added Liberty leakage/internal-power parsing plus slew/load power-table interpolation and `openeda liberty-power`.
- Added OpenSTA/OpenROAD VCD-aware `report_power`, parsed internal/switching/leakage/total Watts and a `max_total_power_w` quality gate.
- Added dedicated OpenROAD WNS setup/hold, TNS, clock-skew and slew/cap/fanout closure reports plus TNS/skew quality gates.
- Added structural DFT scan-cell replacement, deterministic single/multi-chain stitching, `openeda scan-insert`, flow integration, and structural Verilog emission.
- Added current OpenROAD hierarchical macro planning commands: macro halo, guidance regions, manual placement, `rtl_macro_placer`, channel blocking and placement blockages.
- Generalized power/ground pin patterns and tap/endcap handling in PDK manifests and the physical backend.
- Added open_pdks-compatible GF180MCU discovery/workspace generation with timing/RC corner indexing, 7T/9T PDN profiles and `gf180-detect` / `gf180-init`.
- Expanded documentation and regression tests for advanced SDC, multi-clock STA, DFT, Liberty power, macro planning and GF180MCU.

## 1.2.0 — advanced timing and signoff closure

- Added Liberty slew/load lookup-table parsing and bilinear interpolation for cell delay, transition, and setup/hold constraints.
- Added pin-capacitance and transition propagation in the built-in STA engine.
- Added top-N timing path reporting in addition to the single critical path.
- Added SPEF parsing and conservative per-net RC back-annotation for pre/post-route timing studies.
- Added MMMC timing views with per-view Liberty, mode, wire-delay scaling, SPEF scaling, and worst setup/hold corner selection.
- Added `openeda spef-info`, `openeda mmmc`, `openeda pdk-corners`, and `openeda pnr-metrics` commands.
- Added automatic post-route internal STA orchestration when Yosys JSON, Liberty, SDC, and extracted SPEF are materialized.
- Added OpenROAD antenna repair/check hooks, metal density fill, PDNSim IR-drop and optional EM output.
- Added OpenROAD timing/area/DRC/antenna/IR report parsers.
- KLayout DRC and Netgen LVS stages now parse reports and can fail signoff on known violations/mismatches instead of relying only on process exit codes.
- Added project quality gates for setup/hold slack, routed/signoff DRC, antenna violations, IR-drop percentage, and LVS match.
- Added run provenance manifests containing the project hash, OpenEDA version, Git revision, Python/platform and discovered tools.
- Extended PDK manifests with timing/RC corner maps; SKY130 discovery now indexes all available standard-cell Liberty corners.
- Added advanced MMMC/SPEF examples and regression coverage.

## 1.1.0 — SKY130-ready flow

- Added open_pdks-compatible SKY130A discovery through `PDK_ROOT`, `PDKPATH`, and common PDK locations.
- Added `sky130_fd_sc_hd` preset with public OpenROAD sky130hd placement/routing/PDN defaults.
- Added `openeda sky130-detect`, `openeda sky130-init`, and `openeda pdk-check`.
- Added concrete PDK validation before synthesis/physical stages.
- PDK Liberty now feeds synthesis automatically when synthesis does not override it.
- Extended PDK manifests with process/library metadata, power/ground nets, tap/filler cells, GDS/SPICE/Verilog views, and KLayout technology metadata.
- Added OpenROAD global power connection, tapcell insertion, PDNGen, filler placement, and optional density-fill hooks.
- Added generation of runnable SKY130 workspaces and dry-run workspaces.
- Added SKY130 discovery/workspace regression tests.

## 1.0.0

- Added unified RTL-to-physical-design flow controller.
- Added technology-aware Yosys synthesis backend.
- Added Yosys formal equivalence backend.
- Added PDK manifest abstraction.
- Added OpenROAD floorplan/place/CTS/route/RC extraction script generation and execution.
- Added PDK-specific PDN Tcl hook support.
- Added VCD activity parsing and first-order power estimation.
- Added KLayout DEF/LEF stream-out to GDS/OASIS.
- Added KLayout DRC and Netgen LVS hooks.
- Added JSON and HTML reports plus `doctor`, `synth`, `pnr`, `equiv`, `power`, `streamout`, and `pdk-info` CLI commands.
- Preserved v0.2/v0.3 netlist, Liberty, SDC and STA workflows.

## 0.3.0

- Added a dependency-free Liberty `.lib` parser.
- Added normalized Liberty combinational and clock-to-Q timing arcs.
- Added setup and hold timing-check models.
- Added max/min delay envelopes for Liberty table values.
- Added min/early data propagation alongside max/late propagation.
- Added propagated clock arrival through combinational clock logic.
- Added sequential clock-to-Q launch timing.
- Added setup and hold slack analysis.
- Added clock uncertainty support in SDC and STA.
- Added separate worst setup, worst hold, and overall worst slack reporting.
- Added Liberty import/export CLI support.
- Added Phase 3 sequential netlist, Liberty, SDC, and flow examples.
- Expanded the regression suite for Liberty and sequential STA.

## 0.2.0

- Added native OpenEDA netlist IR.
- Added directed connectivity graph with cycle detection and topological order.
- Added JSON and Graphviz DOT graph export.
- Added Yosys JSON importer.
- Added scalar timing-library model.
- Added combinational STA with arrival, required, slack, timing pass/fail, and critical path.
- Added single-clock SDC subset for clock/input/output delays.
- Integrated STA into project flows.

## 0.1.0

- Initial RTL statistics, lint, tool discovery, external adapters, flow runner, reports, and tests.
