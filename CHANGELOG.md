# Changelog

## 3.5.0 — parallel StageFlow scheduling and execution telemetry

- Added `FlowEngine.run_parallel()` with dependency-aware ThreadPool scheduling while preserving content-addressed cache/resume semantics.
- Added StageSpec resource groups and configurable per-group concurrency limits so timing/analysis/backend classes can be constrained independently of global worker count.
- Added `openeda stageflow run --jobs N --resource-limit GROUP=N` plus equivalent project JSON configuration and `Project.stageflow_run()` API parameters.
- Added deterministic parallel fail-fast semantics: already-running independent work completes, required failures block downstream work, and blocked stages remain explicit in the report.
- Hardened optional-stage semantics so failed/unavailable `required=false` stages remain visible but do not incorrectly block required aggregate/reporting stages.
- Added per-stage worker/start/completion/duration telemetry, scheduler summaries and self-contained StageFlow timeline HTML generation.
- Added default StageFlow resource groups for frontend, timing, analysis and reporting stages; scheduling metadata does not alter analysis cache identity.
- Added v3.5 examples, documentation, CLI/Project API coverage, resource-limit tests, true concurrency tests and cache-repeat regression tests.

## 3.4.0 — StageSpec project orchestration migration

- Added `openeda stageflow plan/run` as the first explicit migration path from the large legacy project flow to the dependency-aware `StageSpec` / `FlowEngine` execution substrate.
- Preserved the existing project JSON format and the legacy `openeda flow` command; StageFlow reports unsupported active sections as `deferred` rather than silently pretending they executed.
- Migrated framework-native RTL frontend inspection, built-in STA with explicit/materialized timing inputs, constraint coverage, timing-exception analysis, cross-view design consistency, CDC, and aggregate reporting into declared StageSpec nodes.
- Added content-addressed resume/cache behavior, deterministic downstream invalidation, output-tamper validation, `--from` / `--to` execution boundaries, `--force`, and `--no-resume` through the existing FlowEngine.
- Added migration metadata including `supported_sections`, `deferred_sections`, `fully_migrated`, `migrated_stage_count`, and `legacy_flow_preserved`.
- Added `Project.stageflow_plan()` and `Project.stageflow_run()` public Python APIs plus exported StageFlow compiler APIs.
- Added a self-contained v3.4 project demonstrating seven StageFlow stages; first run executes all stages and the second unchanged run is fully cached.
- Added GitHub Actions StageFlow smoke coverage and dedicated API/CLI/cache/invalidation/migration regressions.
- Corrected FlowEngine final success semantics so `required=False` stages may fail or be unavailable without incorrectly failing the whole flow; reports now summarize blocking versus optional failures.

## 3.3.0 — release readiness, evidence bundles, and integrity verification

- Added `openeda closure readiness` to aggregate closure policy, closure-history policy, run-manifest verification, and environment-drift evidence into one auditable `READY` / `NOT_READY` verdict.
- Added explicit release-readiness policies for required check kinds, required evidence schemas, environment identity, minimum artifact count, and optional-evidence failure behavior.
- Added self-contained evidence bundles that copy supplied evidence/release artifacts and record SHA-256 hashes plus a deterministic bundle identity.
- Added `openeda closure readiness-verify` to re-hash bundle contents, detect missing/tampered evidence or artifacts, and validate the deterministic bundle identity.
- Added Markdown release-readiness summaries, public Python APIs, runnable v3.3 examples, and regression coverage.
- Readiness reports explicitly state that SHA-256 provides integrity only: no digital signature, foundry signoff, formal proof, or external trust authority is claimed.

## 3.2.0 — closure history, aging/SLA gates, and standard CI exports

- Added `openeda closure history` to track stable closure issue IDs across multiple dated ledger/triage snapshots with deterministic `NEW`, `PERSISTENT`, `RESOLVED`, and `REOPENED` transitions.
- Added first/last seen dates, current-episode age, consecutive persistence runs, reopen counts, first-resolution latency, owner/severity/priority change counts, per-run trend summaries, and a standalone HTML history/aging dashboard.
- Added `openeda closure history-gate` with auditable aging/SLA policy limits for issue age, persistence runs, reopen counts, reopened errors, and severity/priority-specific age budgets. Snapshot cadence is explicitly documented as the temporal precision limit.
- Added `openeda closure export` for SARIF 2.1.0, JUnit XML, and Markdown summaries. Stable OpenEDA issue IDs are preserved as SARIF partial fingerprints; waivers remain visible as accepted suppressions and JUnit skipped cases.
- Added GitHub/CI-ready examples and a checked-in GitHub Actions regression workflow covering Python 3.10–3.13 plus v3.2 closure-history/export smoke tests.
- Added public Python APIs and regression coverage while preserving v3.0/v3.1 ledger, waiver, assignment, and policy semantics.


## 3.1.0 — closure ownership, priority triage, and policy gates

- Added `openeda closure triage` with auditable cross-analysis ownership rules, deterministic severity/change-based priorities, optional explicit priority overrides, and baseline-aware `NEW` / `PERSISTENT` classification.
- Added conservative assignment conflict handling: multiple matching rules leave the issue unowned and emit an explicit conflict rather than silently selecting a team.
- Added used/unused assignment-rule audit, per-owner and per-priority workload summaries, unassigned-open/error counts, and a self-contained HTML triage dashboard.
- Added `openeda closure gate` with machine-readable project/CI policies for open/new errors and warnings, ownership requirements, P0/P1 budgets, assignment/waiver conflicts, expired waivers and per-category open-issue limits.
- New-issue policy gates now require baseline-aware triage rather than treating untracked issues as zero new issues.
- Added public Python APIs, runnable v3.1 examples, and regression coverage while preserving v3.0 ledger/waiver semantics.


## 3.0.0 — unified cross-analysis closure platform

- Added a project-wide `openeda closure build` ledger that normalizes machine findings from design consistency, CDC protocol, RDC reset intent, constraint coverage, internal STA, clock-tree, IR-network and generic OpenEDA reports into one stable issue schema.
- Added deterministic `OE-...` issue identities designed to persist across run directories and ordinary message wording changes when an explicit design object is available.
- Added auditable project-wide closure waivers with glob matching, exact issue-ID targeting, mandatory justification, optional expiry, used/unused/expired auditing, and conservative overlap handling. Multiple active waivers matching one issue are now reported as a conflict and do not silently close the issue.
- Added closure gating on unwaived ERROR/FATAL findings, while waived findings remain visible in the ledger.
- Added `openeda closure diff` with `NEW`, `RESOLVED`, and `PERSISTENT` issue classification plus waiver/severity-change tracking and optional CI failure on newly introduced errors.
- Added a self-contained closure HTML dashboard and public Python APIs for issue extraction, ledger construction, waiver loading, diffing and HTML generation.
- Added runnable v3.0 examples and documentation. The closure layer explicitly preserves the signoff scope of each underlying analyzer rather than promoting screening results into signoff claims.

## 2.9.0 — multi-voltage power intent and explicit UPF subset inventory

- Added an explicit low-power power-intent JSON model for power domains, nominal voltages, top-level port domains, level-shifter strategies, isolation strategies, retention strategies and named power states.
- Added `openeda power-intent-check` and public Python APIs for structural multi-voltage implementation auditing. Functional crossings are traced through chains of declared interface cell types instead of treating level shifters/isolation cells as ordinary endpoints.
- Added voltage-aware level-shifter requirements, power-state-aware isolation requirements (`source=OFF`, `sink=ON`), evidence of matched interface instances, and deterministic per-crossing PASS/ERROR reporting.
- Added retention implementation checks that match selected state elements and verify their implemented cell types and domain ownership.
- Added domain-overlap, unassigned-domain, incomplete-power-state and empty-retention-selector diagnostics.
- Added `openeda upf-info`, a transparent inventory parser for an explicitly enumerated IEEE 1801/UPF command subset. Unsupported commands remain visible and can fail CI with `--fail-on-unsupported`; the parser does not claim full UPF semantic elaboration.
- Added runnable v2.9 examples, CLI/API regressions, and machine-readable reports that explicitly label the analysis as structural/non-signoff.

## 2.8.0 — propagated case analysis and formal CDC/RDC property packs

- Added Liberty output `function` preservation in JSON/Liberty timing libraries and fixed-point Boolean constant propagation across combinational cells. Explicit `set_case_analysis` values can now propagate through gates/MUX logic before conditional timing/check arcs are evaluated; sequential state is deliberately not inferred.
- Added propagated-net/pin evidence, unresolved function outputs and conservative unknown-policy reporting to STA case-analysis summaries.
- Added public `resolve_case_analysis` API and `openeda case-propagate` for debugging propagated mode constants without running a full timing analysis.
- Added `openeda formal-intent-pack` and public property-pack generation APIs. Exact CDC Gray/handshake/bundled-data intent and temporal reset intent can produce backend-neutral SVA checker modules, optional bind templates and a machine-readable manifest.
- Formal intent packs explicitly record `proof_executed: false`, `proof_status: NOT_RUN`, and `formal_signoff_claimed: false`; wildcard/unmapped intent is reported as unresolved rather than guessed.
- Added reset dependency and minimum synchronized-release-cycle properties, plus runnable v2.8 examples and CLI/API regressions.

## 2.7.0 — annotated timing waveforms, temporal reset sequencing, and reproducibility bundles

- Added `openeda timing-waveform` to reconstruct an explanatory setup/hold timing waveform from OpenEDA timing reports, including launch/capture edges, data arrival, required time, slack, setup/hold windows and clock uncertainty. The command emits standalone SVG plus optional machine-readable JSON and explicitly distinguishes the reconstruction from event-driven logic simulation.
- Added a public timing-waveform API with deterministic marker/view metadata suitable for CI artifacts and documentation.
- Added `openeda rdc-temporal` for dynamic VCD evidence of reset assertion width, synchronized deassertion latency in destination clock cycles, optional raw deassert edge alignment, X/Z warnings, and dependency-ordered reset release. Reports explicitly state `formal_proof: false`; unexercised behavior is not promoted to formal proof.
- Added temporal reset-intent JSON loading and public Python APIs.
- Added `openeda repro-bundle` to convert an environment profile into a reproducibility handoff directory containing the captured environment, a toolchain lock, deterministic artifact hashes, a Containerfile skeleton and an optional copied OpenEDA wheel. The bundle records `built_container_image: false` and does not fabricate provisioning of unavailable EDA tools.
- Added runnable v2.7 examples and API/CLI regressions. The full regression reached 267 passing tests before example/version release checks were added.

## 2.6.0 — distributed RC SI screening, path visualization and environment reproducibility

- Added a dependency-free distributed victim-RC transient crosstalk screener with SPEF resistor/ground-cap/coupling-cap topology extraction, backward-Euler integration, receiver waveforms, peak-noise metrics and optional threshold-crossing evidence. The model remains explicitly non-signoff.
- Added `openeda distributed-si` plus public Python APIs for topology parsing and transient screening.
- Added standalone SVG timing-path rendering from built-in/OpenEDA timing JSON, including path order and per-node arrival/required/slack annotation when available.
- Added `openeda timing-path-svg` and public rendering APIs.
- Added reproducible environment profiles containing OpenEDA/Python/platform/tool discovery and best-effort version strings, deterministic SHA-256 profile identity, and machine-readable environment drift comparison.
- Added `openeda env-profile capture/compare` with optional CI fail-on-change behavior.
- Added runnable v2.6 examples and API/CLI regression coverage; the full regression reached 253 passing tests before release packaging.


## 2.5.0 — coupling-risk triage, clock-tree quality and resistive IR-network analysis

- Added directional SPEF aggressor/victim coupling ranking with optional per-net activity weighting, coupling fractions, transparent risk scores, and worst-case incremental R*C delay estimates.
- Added `openeda spef-coupling-rank` with optional top-N filtering, minimum coupling threshold, JSON activity maps, and machine-readable reports.
- Added an explicit clock-tree quality analyzer for additive segment delay, sink latency, skew, path depth, fanout, limit checks, worst sink pair evidence, and CI fail-on-violation behavior.
- Added `openeda clock-tree-check` and public Python clock-tree APIs. The model is topology-based early analysis and does not claim CTS/signoff extraction.
- Added a dependency-free linear DC resistive network solver with multiple fixed-voltage source nodes, static current sinks, branch currents, resistive loss, per-node voltage/drop, disconnected-node detection, and optional drop limits.
- Added `openeda ir-network` and public Python IR-network APIs. The solver is an analytical screening model and not a replacement for qualified PDNSim/foundry IR/EM signoff.
- Added runnable v2.5 examples and dedicated API/CLI regressions. The full regression reached 244 passing tests before version/documentation packaging.

## 2.4.0 — conditional Liberty timing and dynamic temporal CDC evidence

- Added Liberty `when` preservation and three-state Boolean evaluation for combinational timing arcs, clock-to-Q arcs and setup/hold/recovery/removal timing checks.
- Added SDC `set_case_analysis` for explicit ports/pins plus repeatable STA CLI `--case-analysis TARGET=0/1`; conditions proven false are removed while unknown conditions are retained conservatively.
- Added case-analysis evidence to STA/MMMC reports, including normalized assignments and enabled/disabled/unknown conditional timing/check counts.
- Extended Liberty internal-power inspection so conditional `internal_power` arcs can be evaluated with `--pin-value PIN=0/1` using the same conservative unknown policy.
- Added hierarchy-preserving scalar/vector VCD trace parsing for protocol-level temporal checks.
- Added `openeda cdc-temporal` for observed Gray one-bit transitions, request/acknowledge completion/latency/request persistence, and bundled-data setup/hold stability windows.
- Dynamic CDC reports explicitly state `formal_proof: false`; unexercised or X/Z-inconclusive behavior remains WARNING rather than being promoted to PASS.
- Added v2.4 examples and regression coverage; the final local v2.4 regression reached 233 passing tests, including runnable example regressions.

## 2.3.0 — physical-aware AOCV, CDC protocol intent, and LBIST scheduling

- Added distance-aware AOCV derate bins and placed-DEF HPWL extraction for physical-aware early/late variation screening.
- Added annotation coverage reporting so omitted and partially placed DEF nets remain explicit rather than silently disappearing.
- Added reusable `--aocv-distance-map` input for STA and corresponding MMMC configuration support.
- Added structural CDC protocol-intent auditing for coherent buses, Gray buses, request/acknowledge handshakes, and bundled-data transfers.
- Added strict CDC intent coverage checks for uncovered crossings and overlapping protocol ownership while preserving temporal proof limitations.
- Added deterministic PRPG/MISR LBIST planning with primitive-polynomial defaults, seeds, ideal alias-bound reporting, and synthesizable integration RTL.
- Extended LBIST planning with explicit scan length, capture cycles, shift/capture/total cycle estimates, and a SHIFT/CAPTURE sequencer skeleton exposing `scan_enable` and `capture_enable`.
- Preserved existing LBIST and AOCV distance schema identifiers with `schema_revision: 2` for backward-compatible machine-readable evolution.
- Expanded regression coverage from 191 tests in v2.2 to 216 tests before v2.3 release packaging.

## 2.2.0 — reset-intent closure, SRAM repair planning and generated-clock transforms

- Added explicit reset-intent JSON modeling with source port/net/pin selection, active polarity metadata, destination-domain/cell filters, declared reset-tree pass-through cell types, and configurable minimum synchronizer depth.
- Added structural synchronized-deassertion evidence that recognizes same-domain Q-to-D reset synchronizer chains sharing the declared raw asynchronous reset and classifies target reset pins as synchronized, direct asynchronous, or unproven.
- Added `openeda rdc-check` with machine-readable `openeda-rdc-intent-v1` reports and optional fail-on-unsafe behavior. The analysis is deliberately structural and does not claim commercial/formal RDC signoff.
- Added exact deterministic SRAM spare-row/spare-column repair allocation from measured failure coordinates, including best-partial coverage when redundancy is insufficient, logical row/column fuse assignments, and deterministic repair signatures.
- Added `openeda memory-repair` with batch summaries and optional fail-on-unrepairable CI gating. Physical fuse encodings and macro-specific redundancy mux implementation remain outside the generic model.
- Extended generated-clock SDC support with `-edges`, `-edge_shift`, and `-invert`, resolving generated period, duty cycle, and phase offset from the source waveform.
- Applied generated-clock phase offsets at the domain-aware internal STA clock root so phase-transformed capture clocks affect required-time calculations.
- Added public Python APIs for reset-intent/RDC and memory-repair planning plus runnable v2.2 examples.
- Expanded regression coverage from 179 to 191 tests before release packaging.

## 2.1.0 — explainable incremental closure and provenance integrity

- Added FlowEngine cache/invalidation explainability with explicit reasons for first-run execution, changed inputs, changed configuration, changed upstream dependency keys, forced execution, disabled resume, and missing/tampered outputs.
- Extended flow state records with configuration digests, cache-version metadata, and declared tool requirements while preserving compatibility with existing v2 state files.
- Added `openeda manifest verify` to re-hash recorded project configuration, inputs, and artifacts and detect missing or modified files.
- Added `openeda manifest diff` to compare environment metadata, tool discovery, input hashes, and artifact hashes across two runs.
- Added `openeda netlist-diff` for structural ECO/debug comparison of logical netlists, including added/removed/changed ports and cells, cell-type substitutions, pin-connection changes, and net-set changes. The command is explicitly not a substitute for formal equivalence.
- Upgraded scenario execution to deterministic v2 reports with optional `--jobs` parallel workers, repeatable mode/corner filters, and a mode × corner timing matrix while preserving deterministic result ordering.
- Corrected roadmap entries that still marked plugin API, run database, automatic hierarchical capacitance mapping, and iterative ECO rollback as future work even though they shipped in v2.0/v2.0.1.
- Added v2.1 documentation/examples and expanded regression coverage from 170 to 179 tests.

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
