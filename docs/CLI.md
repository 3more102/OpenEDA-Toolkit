# CLI reference

- `openeda doctor` — environment/backend readiness.
- `openeda stats RTL.sv` / `lint RTL.sv` — RTL statistics and built-in lint.
- `openeda synth ...` — generate/run Yosys technology synthesis.
- `openeda equiv ...` — formal equivalence through Yosys.
- `openeda netlist ...` / `yosys-import ...` — netlist IR and graph tools.
- `openeda scan-insert ...` — structural multi-chain DFT scan insertion and optional Verilog output.
- `openeda atpg ...` — stuck-at, transition, bridging or explicit path-delay ATPG/fault coverage, including full-scan abstraction.
- `openeda liberty-import ...` — Liberty timing/power-model import.
- `openeda liberty-power ...` — inspect interpolated cell internal/leakage power characterization.
- `openeda sdc-check ...` — parse advanced SDC and optionally validate referenced objects.
- `openeda sta ...` — max/min table-aware STA with multi/generated clocks, recovery/removal, pulse/min-period checks, exceptions, CRPR, AOCV, SPEF and top-N paths.
- `openeda spef-info ...` — inspect SPEF parasitics, SI delay windows and optional conservative capacitive-noise screening.
- `openeda mmmc CONFIG.json` — multi-mode/multi-corner internal STA.
- `openeda vcd-info ...` / `saif-info ...` — activity-file inspection.
- `openeda power ...` — VCD/SAIF-assisted first-order power estimate.
- `openeda pnr ...` — OpenROAD floorplan/macro-place/place/CTS/route/RCX/DFT/finishing/power flow.
- `openeda pnr-metrics DIR` — parse timing, area, power, DRC, antenna and IR reports.
- `openeda streamout ...` — DEF/LEF to GDS/OASIS via KLayout.
- `openeda pdk-info ...` / `pdk-check ...` / `pdk-corners ...` — inspect technology manifests.
- `openeda sky130-detect ...` / `sky130-init ...` — open_pdks SKY130 integration.
- `openeda gf180-detect ...` / `gf180-init ...` — open_pdks GF180MCU integration.
- `openeda asap7-detect ...` / `asap7-init ...` — OpenROAD-flow-scripts ASAP7 platform discovery/workspace generation.
- `openeda ihp-detect ...` / `ihp-init ...` — OpenROAD-flow-scripts IHP SG13G2 platform discovery/workspace generation.
- `openeda magic-extract ...` — layout extraction for LVS.
- `openeda qor REPORT.json` — compact quality-of-results summary.
- `openeda html-report ...` — render the JSON flow report as a self-contained QoR dashboard.
- `openeda flow project.json` — execute the unified flow and create `run_manifest.json`.

Backend-heavy commands retain dry-run/script-generation modes so configuration can be reviewed before external tools are installed.


### v1.5 commands

- `openeda opensta`: standalone OpenSTA deterministic or LVF/SSTA timing driver.
- `openeda hier-power`: hierarchical SAIF activity/power breakdown using explicit scope capacitances.
- `openeda qor-compare`: compare QoR reports.
- `openeda qor-history`: append/compare JSONL QoR history.
- `openeda sta --si`: analytical coupling-aware SPEF timing window.
- `openeda atpg --fault-model transition|bridging`: advanced ATPG models.


### v1.6 commands

- `openeda scan-compress`: deterministic XOR scan-compression plan and optional SystemVerilog codec.
- `openeda fault-diagnose`: rank candidate faults from failing ATPG pattern indices.
- `openeda jtag-plan`: IEEE 1149.1 TAP/boundary-register architecture plan and optional integration RTL.
- `openeda tap-walk`: evaluate a TMS bit sequence through the 16-state TAP FSM.
- `openeda mbist-plan`: March C- memory-BIST plan, cycle estimate and optional controller skeletons.
- `openeda qor-dashboard`: render JSONL QoR history as a self-contained SVG/HTML trend dashboard.
- `openeda atpg --fault-model path_delay --path ...`: explicit ordered path-delay sensitization.
- `openeda spef-info --noise-voltage ...`: conservative lumped capacitive SI-noise screening.

## v1.7 closure commands

- `cdc-check NETLIST --lib LIB --sdc CONSTRAINTS` — structural CDC/RDC screening and 2-flop synchronizer recognition.
- `formal SOURCES... --top TOP` — generate/run Yosys SAT assertion proofs; use `--induction` for temporal induction.
- `eco-plan REPORT` — derive QoR-driven setup/hold/power recovery actions and optionally emit OpenROAD Tcl.
- `eco-run REPORT --database FINAL.odb --liberty CELLS.lib --sdc CONSTRAINTS` — execute the ECO plan in an existing OpenROAD database; `--dry-run` generates the exact Tcl without invoking OpenROAD.

## v1.8 closure automation

```bash
openeda cdc-check netlist.json --lib cells.lib --sdc constraints.sdc --waivers waivers.json
openeda eco-iterate baseline.json eco1.json eco2.json --setup-target 0 --hold-target 0
openeda dse-generate --utilizations 0.45,0.55,0.65 --aspect-ratios 0.8,1.0,1.2 -o manifest.json
openeda dse-rank measured_results.json --timing-target 0 -o ranking.json
openeda timing-dashboard run_report.json -o timing.html
```

## v2.3 commands

- `openeda aocv-distance-map <placed.def> [-o map.json]`
- `openeda sta ... --aocv profile.json --aocv-distance-map map.json`
- `openeda cdc-protocol ... --intent protocols.json [--require-complete-coverage] [--fail-on-error]`
- `openeda lbist-plan --chains N --patterns N --scan-length N --capture-cycles N [--verilog-output file.sv]`


## v2.5 early SI/clock/power-grid analysis

- `openeda spef-coupling-rank SPEF [--activity activity.json] [--top N]` — rank directional aggressor/victim coupling risk; analytical, non-signoff.
- `openeda clock-tree-check SPEC [--max-skew NS] [--max-fanout N] [--max-latency NS]` — explicit topology sink-latency/skew/fanout screening; not CTS signoff.
- `openeda ir-network SPEC [--max-drop-percent PCT]` — linear resistive DC nodal solve with static current sinks; not signoff IR/EM.
