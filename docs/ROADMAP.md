# OpenEDA Toolkit Roadmap

## Phase 1 — RTL developer tools — DONE
- Source statistics and lint
- Icarus/Verilator/Yosys adapters
- Project manifests and unified CLI

## Phase 2 — Netlist IR and graph — DONE
- Ports, cells, pins, nets
- Connectivity/cycle/driver validation
- JSON/DOT graph export and Yosys JSON import
- Structural Verilog emission

## Phase 3 — Timing foundation — DONE
- Dependency-free Liberty timing parser
- Slew/load lookup tables and interpolation
- Setup/hold/recovery/removal, clock-to-Q, propagated clocks
- Minimum pulse-width and minimum-period clock integrity checks
- SPEF back-annotation and top-N paths
- MMMC timing views
- Multiple/generated clocks and clock waveforms
- Clock groups, false paths and multicycle paths
- Early/late cell/net timing derates
- Optional common-path pessimism removal (CRPR)
- Stage-count AOCV profiles
- Liberty conditional `when` timing/check evaluation with SDC case analysis — DONE
- Combinational Liberty `function` constant propagation for case-analysis pruning — DONE

### Timing still planned
- Generated-clock arbitrary edge lists/phase transforms — DONE
- Distance-aware AOCV from placed DEF HPWL with annotation-coverage reporting — DONE
- Liberty LVF statistical timing through standalone/OpenROAD OpenSTA — DONE
- SPEF coupling-capacitance + analytical Miller SI window — DONE
- Lumped capacitive noise screening — DONE
- Distributed victim-RC transient crosstalk waveform screening — DONE
- Qualified distributed coupled-RC waveform/noise-window signoff SI — NEXT
- CCS/ECSM waveform propagation

## Phase 4 — Power and activity — IN PROGRESS
- VCD activity parser — DONE
- SAIF activity parser — DONE
- First-order `αCV²f` model — DONE
- Liberty internal/leakage power table parsing — DONE
- Conditional Liberty internal-power `when` evaluation — DONE
- OpenSTA/OpenROAD VCD/SAIF-aware `report_power` integration — DONE
- PDNSim IR-drop / EM hooks — DONE
- Hierarchical SAIF scope preservation and explicit per-block power breakdown — DONE
- Automatic netlist-derived per-block capacitance mapping — DONE
- Structural multi-voltage power-domain crossing audit — DONE
- Voltage-aware level-shifter and power-state-aware isolation implementation checks — DONE
- Retention-cell implementation audit — DONE
- Explicit supported-subset UPF command inventory with unsupported-command visibility — DONE
- Full IEEE 1801 semantic elaboration, supply-set propagation and power-aware simulation/signoff integration — NEXT

## Phase 5 — Physical design integration — DONE
- OpenROAD floorplan/placement/CTS/routing/RCX
- Tap/endcap, PDN, filler, antenna and density-fill hooks
- Hierarchical macro placer, guidance/manual macro placement and blockages
- DEF/OpenDB/SPEF/GDS/OASIS outputs
- DRC/LVS and quality-gate orchestration

## Phase 5.5 — PDK integration — IN PROGRESS
- SKY130A / sky130_fd_sc_hd — DONE
- GF180MCU / gf180mcu_fd_sc_mcu7t5v0 — DONE
- Multi-corner timing/RC discovery — DONE
- ASAP7 public ORFS platform discovery/workspace — DONE
- IHP SG13G2 public ORFS platform discovery/workspace — DONE
- More open platforms and revision-qualified presets — NEXT
- PDK-qualified signoff profiles remain process/revision specific

## Phase 6 — DFT — IN PROGRESS
- Structural scan-cell replacement and multi-chain stitching — DONE
- Structural Verilog export — DONE
- Single stuck-at ATPG/fault simulation/coverage — DONE
- OpenROAD scan replacement and placement-aware DFT plan execution — DONE
- Transition and bridging ATPG — DONE
- Explicit ordered path-delay ATPG — DONE
- Deterministic scan-compression planning + RTL — DONE
- Fault-dictionary diagnosis ranking — DONE
- JTAG TAP/boundary-register planning + RTL — DONE
- March C- MBIST planning + controller skeleton — DONE
- Deterministic PRPG/MISR LBIST planning + synthesizable shift/capture sequencer — DONE
- Production EDT/X-masking, industrial tester formats, X-bounding and at-speed LBIST qualification — NEXT
- Logical SRAM spare-row/spare-column BIRA/BISR planning — DONE
- Macro-qualified MBIST and foundry-specific repair/fuse encoding — NEXT

## Phase 7 — Product layer — IN PROGRESS
- Self-contained single-run QoR HTML dashboard — DONE
- Multi-run QoR history SVG/HTML trend dashboard — DONE
- Machine-readable QoR summary and CLI — DONE
- Plugin API — DONE
- Run-to-run QoR comparison and JSONL history — DONE
- Persistent run database / query service — DONE
- Timing-path SVG visualization — DONE
- Annotated timing-waveform SVG/JSON visualization — DONE
- Full interactive waveform viewer — FUTURE
- Flow cache explainability / invalidation reasons — DONE
- Run-manifest integrity verification/diff — DONE
- Structural netlist ECO diff — DONE
- Deterministic parallel/filterable scenario execution — DONE
- Reproducible environment/tool profiles and drift comparison — DONE
- Reproducibility bundle + Containerfile/profile generation — DONE
- Unified cross-analysis closure ledger with stable issue identity — DONE
- Project-wide auditable waiver expiry/usage/conflict tracking — DONE
- Closure baseline diff (NEW/RESOLVED/PERSISTENT) + HTML dashboard — DONE
- Automated container image build/publish with qualified external EDA provisioning — FUTURE
- Cross-analysis ownership/assignment workflow with auditable rules and policy gates — DONE
- Multi-run closure history with issue aging, persistence and reopen tracking — DONE
- Closure aging/SLA policy gates — DONE
- SARIF 2.1.0, JUnit XML and Markdown closure exports for CI interoperability — DONE
- Evidence-driven release-readiness verdicts with policy-required closure/history/integrity/environment checks — DONE
- Self-contained SHA-256 release evidence bundles + tamper/missing-file verification — DONE
- StageSpec/FlowEngine migration path for frontend, built-in STA, constraint coverage, exception audit, design check and CDC — DONE (v3.4)
- Dependency-aware parallel StageFlow scheduler with resource-group concurrency limits and execution timeline telemetry — DONE (v3.5)
- Remaining legacy unified-flow stages migrated to StageSpec runners — IN PROGRESS
- Cryptographically signed release attestations with external trust roots — FUTURE
- External issue-tracker synchronization — FUTURE

## Phase 8 — CDC, formal and ECO closure — IN PROGRESS
- Structural multi-clock CDC tracing — DONE
- Direct 2-flop synchronizer recognition — DONE
- Structural reset-domain diagnostics — DONE
- Yosys bounded/inductive assertion proofs — DONE
- QoR-driven OpenROAD incremental ECO planning/execution — DONE
- Global-route congestion artifacts — DONE
- CDC protocol-intent structural audit + reconvergence analysis — DONE
- VCD dynamic temporal audit for Gray/handshake/bundled-data behavior — DONE
- Backend-neutral CDC/RDC formal property-pack generation from exact intent — DONE
- Qualified execution/proof of generated temporal protocol properties with supported formal backends — NEXT
- ECO iterative objective optimizer and automatic rollback — DONE
- RDC reset-tree intent model and structural synchronized-deassertion evidence — DONE
- VCD temporal reset pulse/synchronized-deassertion/dependency sequencing audit — DONE
- Formal protocol-aware RDC proof and all-state reset-sequencing properties — NEXT
