# Automatic hierarchical capacitance mapping

OpenEDA 2.0 can derive the explicit capacitance map used by its hierarchical SAIF power estimator.

The accounting model sums:

1. Liberty input-pin capacitance for instances in each hierarchy scope.
2. Liberty cell leakage power for the same scope.
3. Optional extracted SPEF net capacitance, attributed to the scope of the driving cell (or the root scope for primary-input driven nets).

This is a transparent accounting model for early analysis. It is **not** a replacement for signoff vector-based power, CCS power, power-grid analysis or foundry-qualified models.

## CLI

```bash
openeda cap-map build/netlist.json --lib pdk/stdcells.lib \
  --spef build/pnr/final.spef -o build/cap_map.json
```

The output contains `capacitance_by_scope_f`, `static_power_by_scope_w`, per-cell accounting and totals.

## Unified flow

```json
{
  "power": {
    "enabled": true,
    "saif": "activity.saif",
    "voltage": 1.8,
    "frequency_hz": 100000000,
    "hierarchical": {
      "enabled": true,
      "derive_capacitance": {
        "netlist": "build/netlist.json",
        "liberty": "pdk/stdcells.lib",
        "spef": "build/pnr/final.spef"
      }
    }
  }
}
```

When `effective_capacitance_f` is omitted, the top-level first-order power estimate can use the derived total. When `static_power_w` is omitted, derived Liberty leakage can be used.
