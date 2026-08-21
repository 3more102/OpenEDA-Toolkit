# ASAP7 and IHP SG13G2 public-platform integration

OpenEDA 1.6 can discover platform collateral from an **OpenROAD-flow-scripts** checkout and generate dry-run or executable project workspaces. This complements the existing open_pdks SKY130/GF180 adapters.

## ASAP7

```bash
openeda asap7-detect --root /path/to/OpenROAD-flow-scripts -o asap7.json
openeda asap7-init --root /path/to/OpenROAD-flow-scripts \
  --source rtl/top.sv --top top --clock clk --period 1.0 \
  --out-dir openeda-asap7 --dry-run
```

The preset follows the public ORFS ASAP7 platform collateral, including the `asap7sc7p5t` placement site, M4/M5 IO pin layers, M2-to-M7 routing range, technology/cell LEFs, standard-cell GDS, PDN and KLayout collateral when found. ASAP7 is a predictive 7 nm academic PDK and is not tied to a manufacturing foundry.

## IHP SG13G2

```bash
openeda ihp-detect --root /path/to/OpenROAD-flow-scripts -o ihp.json
openeda ihp-init --root /path/to/OpenROAD-flow-scripts \
  --source rtl/top.sv --top top --clock clk --period 10.0 \
  --out-dir openeda-ihp --dry-run
```

The preset follows the public ORFS `ihp-sg13g2` configuration: `CoreSite`, Metal2/Metal3 IO placement, Metal2-to-Metal5 signal routing, slow/typical/fast Liberty views, 1.2 V digital supply, PDN, fill, RCX and DRC collateral when available. The upstream IHP open PDK currently describes its release as a preview and not yet intended for production.

## Validation model

Discovery never fabricates missing paths: manifests list what was actually found and `pdk-check` validates required artifacts. Use `--dry-run` first to review generated Yosys/OpenROAD/KLayout scripts. PDK revisions and foundry/MPW requirements remain external qualification inputs.

Upstream references:

- OpenROAD-flow-scripts documentation: https://openroad-flow-scripts.readthedocs.io/
- ORFS ASAP7 platform config: https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/master/flow/platforms/asap7
- ORFS IHP SG13G2 platform config: https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/master/flow/platforms/ihp-sg13g2
- IHP Open PDK: https://github.com/IHP-GmbH/IHP-Open-PDK
- ASAP7 paper: https://doi.org/10.1016/j.mejo.2016.04.006
