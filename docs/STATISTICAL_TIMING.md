# Statistical timing / Liberty LVF

OpenEDA v1.5 exposes OpenSTA statistical timing instead of approximating Liberty Variation Format distributions internally.

Supported external modes:

- `scalar` — deterministic STA
- `normal` — normal-distribution SSTA
- `skew_normal` — skew-normal LVF moment-based SSTA

```bash
openeda opensta --netlist final.v --top top --sdc design.sdc \
  --liberty cells_lvf.lib --spef final.spef \
  --ssta-mode skew_normal --ssta-quantile 3 --out-dir build/opensta
```

The generated OpenSTA Tcl includes separate setup/hold path reports, WNS/TNS, timing check types and the `variation` report field when statistical timing is enabled. VCD or SAIF can optionally be loaded for `report_power`.

The same controls are available inside `openeda pnr` and the project flow `physical.statistical_timing` / `external_sta.statistical_timing` sections.
