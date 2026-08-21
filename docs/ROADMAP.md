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

### Timing still planned
- Generated-clock arbitrary edge lists/phase transforms
- Distance-aware AOCV — NEXT
- Liberty LVF statistical timing through standalone/OpenROAD OpenSTA — DONE
- SPEF coupling-capacitance + analytical Miller SI window — DONE
- Lumped capacitive noise screening — DONE
- Distributed coupled-RC waveform/noise-window signoff SI — NEXT
- CCS/ECSM waveform propagation

## Phase 4 — Power and activity — IN PROGRESS
- VCD activity parser — DONE
- SAIF activity parser — DONE
- First-order `αCV²f` model — DONE
- Liberty internal/leakage power table parsing — DONE
- OpenSTA/OpenROAD VCD/SAIF-aware `report_power` integration — DONE
- PDNSim IR-drop / EM hooks — DONE
- Hierarchical SAIF scope preservation and explicit per-block power breakdown — DONE
- Automatic netlist-derived per-block capacitance mapping — NEXT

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
- Production EDT/X-masking, tester formats and LBIST — NEXT
- Memory repair/BIRA/BISR and macro-qualified MBIST — NEXT

## Phase 7 — Product layer — IN PROGRESS
- Self-contained single-run QoR HTML dashboard — DONE
- Multi-run QoR history SVG/HTML trend dashboard — DONE
- Machine-readable QoR summary and CLI — DONE
- Plugin API — NEXT
- Run-to-run QoR comparison and JSONL history — DONE
- Persistent run database / query service — NEXT
- Waveform/timing-path visualization — FUTURE
- Reproducible environment/container profiles — FUTURE

## Phase 8 — CDC, formal and ECO closure — IN PROGRESS
- Structural multi-clock CDC tracing — DONE
- Direct 2-flop synchronizer recognition — DONE
- Structural reset-domain diagnostics — DONE
- Yosys bounded/inductive assertion proofs — DONE
- QoR-driven OpenROAD incremental ECO planning/execution — DONE
- Global-route congestion artifacts — DONE
- CDC protocol/reconvergence/formal proof engine — NEXT
- ECO iterative objective optimizer and automatic rollback — NEXT
- RDC synchronized-deassertion proof and reset-tree intent model — NEXT
