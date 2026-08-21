# PDK manifest

OpenEDA keeps process-specific files and physical-cell conventions outside project logic through a JSON manifest. Paths may be absolute, relative to the manifest, or contain environment variables such as `$PDK_ROOT`.

```json
{
  "name": "my-pdk",
  "family": "example",
  "variant": "exampleA",
  "standard_cell_library": "example_sc",
  "lefs": ["tech.lef", "stdcells.lef"],
  "liberties": ["stdcells_tt.lib"],
  "timing_corners": {
    "ss": "stdcells_ss.lib",
    "tt": "stdcells_tt.lib",
    "ff": "stdcells_ff.lib"
  },
  "rcx_corners": {
    "min": "rcmin.rules",
    "nom": "rcnom.rules",
    "max": "rcmax.rules"
  },
  "site": "CoreSite",
  "layers": {
    "signal_rc": "M2",
    "clock_rc": "M5",
    "min_routing": "M2",
    "max_routing": "M5",
    "horizontal_pin": "M3",
    "vertical_pin": "M2"
  },
  "rcx_rules": "rcnom.rules",
  "drc_deck": "drc.drc",
  "lvs_setup": "setup.tcl",
  "clock_buffers": ["CLKBUF_X4"],
  "root_clock_buffer": "CLKBUF_X4",
  "macro_layouts": ["stdcells.gds"],
  "pdn_tcl": "pdn.tcl",
  "power_net": "VDD",
  "ground_net": "VSS",
  "power_pin_patterns": ["^VDD$", "^VNW$"],
  "ground_pin_patterns": ["^VSS$", "^VPW$"],
  "tap_cell": "TAP",
  "endcap_cell": "ENDCAP",
  "filler_cells": ["FILL8", "FILL4", "FILL1"],
  "voltage": 1.8
}
```

The extended metadata fields are optional so older manifests remain valid. Process adapters index available timing and RC corners while keeping one selected/default Liberty/RCX view in `liberties` / `rcx_rules`.

```bash
openeda pdk-check pdk.json
openeda pdk-info pdk.json --validate
openeda pdk-corners pdk.json
```
