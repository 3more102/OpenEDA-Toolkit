# DFT, scan insertion and ATPG

OpenEDA 1.6 provides native structural DFT, deterministic ATPG/planning utilities, and external OpenROAD DFT integration.

## Native structural scan insertion

A scan-cell specification maps a functional sequential cell to its scan variant and identifies functional D, scan-data and scan-enable pins. OpenEDA replaces matching flops, creates one or more deterministic chains, adds top-level scan ports, validates the transformed netlist, and emits OpenEDA JSON and optional structural Verilog.

```bash
openeda scan-insert netlist.json \
  --spec examples/scan_cell.json \
  --chains 2 \
  -o build/scan_netlist.json \
  --verilog-output build/scan_netlist.v
```

## ATPG / stuck-at coverage

```bash
openeda atpg build/scan_netlist.json \
  --scan-spec examples/scan_cell.json \
  --exclude-input clk --exclude-input rst_n \
  --min-coverage 95 \
  -o build/atpg.json
```

The native ATPG engine treats scan Q values as controllable state and functional D pins as capture observability points. See `ATPG.md` for the fault-model scope.

## OpenROAD DFT integration

The physical backend can use OpenROAD's DFT flow when `openroad_dft` is enabled. The generated script configures DFT, runs `scan_replace` before placement, then emits `report_dft_plan -verbose` and `execute_dft_plan` after global placement so scan architecture/stitching can use placement information.

OpenEDA intentionally does **not** call `scan_opt`: current OpenROAD documentation marks that command as not implemented/no-op. Therefore OpenEDA does not claim a physical scan-reordering optimization that the backend does not currently provide.

The unified project flow can use native scan insertion, OpenROAD DFT, ATPG, or combinations appropriate to the chosen methodology.

## v1.6 DFT extensions

OpenEDA now includes:

- stuck-at, two-vector transition, bridging and explicit ordered path-delay ATPG;
- deterministic XOR scan-compression planning and synthesizable integration codec;
- fault-dictionary diagnosis ranking;
- IEEE 1149.1 TAP/boundary-register planning and synthesizable integration RTL;
- March C- MBIST planning and controller skeleton generation.

See `JTAG_MBIST.md` for command examples and scope boundaries.

## Remaining DFT scope

OpenEDA includes deterministic PRPG/MISR LBIST architecture planning, a synthesizable shift/capture sequencer skeleton, and logical SRAM BIRA/BISR planning. Production EDT/X-masking, STIL/WGL tester export, X-bounding, at-speed LBIST qualification, layout-derived bridge extraction, path-delay tester timing, BSDL/board ATPG, macro-specific fuse encoding, and industrial X-aware fault simulation remain outside the built-in engine. Dedicated commercial or qualified open backends should be used where those capabilities are required.

## v2.3 LBIST architecture planning

`openeda lbist-plan` creates a deterministic PRPG/MISR plan, reports scan/capture/total cycles, and can emit a synthesizable SHIFT/CAPTURE controller skeleton. It is not production LBIST signoff and does not model X-bounding, at-speed clock implementation, achieved fault coverage, or test-power constraints.

