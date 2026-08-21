# Variation analysis: OCV, AOCV and CRPR

OpenEDA supports three increasingly specific variation mechanisms in its internal STA.

## Global early/late derates

The SDC subset supports global early/late cell and net derates through `set_timing_derate`. These are the v1.3 OCV-style factors.

## Stage-based AOCV

OpenEDA 1.4 adds a stage-count AOCV profile. Index 0 is timing stage 1; paths deeper than the supplied table clamp to the final derate.

```json
{
  "cell": {
    "early": [0.90, 0.94, 0.97, 0.99],
    "late":  [1.12, 1.08, 1.05, 1.03]
  },
  "net": {
    "early": [0.95, 0.97, 0.99],
    "late":  [1.05, 1.03, 1.01]
  }
}
```

```bash
openeda sta netlist.json --lib cells.lib --sdc constraints.sdc \
  --aocv aocv.json
```

Global SDC derates and AOCV factors multiply, allowing a simple process-wide factor plus depth-dependent refinement.

This is **stage-count AOCV**, not distance-based AOCV or statistical POCV. Foundry signoff should use qualified variation models in the external timing backend.

## CRPR

`--crpr` enables common-path pessimism removal for register timing checks. OpenEDA identifies the common prefix of launch/capture propagated clock paths and recovers the early/late pessimism accumulated on that shared section.

```bash
openeda sta netlist.json --lib cells.lib --sdc constraints.sdc --crpr
```

The report includes `crpr_enabled`, per-check `crpr` values when nonzero, and `crpr_recovery_total`.

CRPR is deliberately optional to preserve previous OpenEDA timing numbers unless explicitly requested.
