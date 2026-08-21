# Full ASIC flow

OpenEDA Toolkit 1.4 is an ASIC-oriented EDA flow controller with built-in RTL/netlist/timing/activity analysis and adapters to mature open-source implementation/signoff engines.

## Pipeline

1. **Front end** — source statistics and built-in RTL lint.
2. **Verification** — Verilator lint and Icarus compile/simulation adapters.
3. **Synthesis** — Yosys elaboration, optimization, FF mapping, ABC technology mapping, Verilog and JSON outputs.
4. **DFT/test** — optional structural scan-cell replacement and single/multi-chain stitching, stuck-at ATPG/fault coverage, plus optional OpenROAD scan replacement/placement-aware DFT plan execution.
5. **Formal equivalence** — Yosys equivalence between golden and revised/synthesized designs.
6. **Timing** — table-aware max/min STA with setup/hold/recovery/removal, pulse/min-period checks, multiple/generated clocks, clock groups, false/multicycle paths, early/late derates, CRPR, stage-based AOCV, SPEF, top-N paths and MMMC views.
7. **Physical planning** — floorplan, PDN/tap/endcap insertion, pin placement, macro guidance/manual/automatic placement and placement blockages.
8. **Implementation** — global/detailed placement, timing repair, CTS, global routing, antenna repair, detailed routing and filler placement.
9. **Extraction/finishing** — OpenRCX SPEF, optional metal density fill and PDNSim IR-drop/EM analysis.
10. **Closure reports** — setup/hold WNS, TNS, clock skew, recovery/removal/pulse/min-period and slew/cap/fanout checks, area, route DRC and optional VCD/SAIF-aware Liberty power.
11. **Post-route timing** — OpenEDA can re-run internal STA when Yosys JSON, SDC, Liberty and extracted SPEF are materialized.
12. **Stream-out** — KLayout DEF/LEF import and GDS/OASIS output.
13. **Physical verification** — KLayout DRC, Magic extraction and Netgen LVS with report parsing.
14. **Acceptance** — optional quality gates for timing, power, DRC, antenna, IR drop and LVS.
15. **QoR/reproducibility** — run manifest with config hash/OpenEDA/Git/tool discovery plus machine-readable QoR and self-contained HTML dashboard.

## PDKs

OpenEDA has direct open_pdks discovery/workspace generators for:

- SKY130A with `sky130_fd_sc_hd`;
- GF180MCU with `gf180mcu_fd_sc_mcu7t5v0` by default.

Generic JSON PDK manifests remain available for other processes.

## Scope

OpenEDA is a complete **flow framework and research EDA toolkit**, not a foundry signoff replacement. Tapeout-quality results require a real PDK, qualified timing/power/extraction models and rule decks, plus validated backend versions. The built-in SPEF timing model is lumped RC and does not model crosstalk or distributed coupled-RC effects. The built-in ATPG engine currently covers the single stuck-at model; transition/bridging/path-delay ATPG and industrial test compression/diagnosis remain external or future capabilities.
