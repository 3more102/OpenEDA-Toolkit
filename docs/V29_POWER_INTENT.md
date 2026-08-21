# OpenEDA v2.9 Power Intent Audit

OpenEDA v2.9 adds an implementation-oriented low-power structural audit. It is designed to answer a narrow, auditable question: **does the normalized netlist contain the interface and retention structures required by the explicit power intent supplied to OpenEDA?**

It is not a complete IEEE 1801 implementation and does not claim low-power signoff.

## Power-intent JSON

The v1 intent format can describe:

- named power domains and nominal voltages;
- hierarchical instance selectors using shell-style glob patterns;
- an optional default domain and explicit top-level port domains;
- directional level-shifter strategies and accepted implementation cell types;
- directional isolation strategies, accepted cell types and clamp value metadata;
- retention strategies selecting state instances and accepted retention cell types;
- named power states with `ON` / `OFF` domain values.

See `examples/v29/power_intent.json`.

## Crossing model

`power-intent-check` starts at functional primary-input/cell-output sources and follows downstream connectivity. Declared level-shifter and isolation cell types are treated as interface hops rather than final sinks. This allows one crossing to retain evidence for an ordered interface path such as:

```text
PD_CORE / 0.8 V
      |
      v
   LS_UP
      |
      v
    ISO0
      |
      v
PD_AON / 1.0 V
```

When both domain voltages are known and differ beyond the configured tolerance, a matching level-shifter strategy/cell is required. If any named power state has the source domain `OFF` while the sink domain is `ON`, a matching isolation implementation is required. If no power-state table is present, a switchable-to-always-on crossing is conservatively treated as an isolation risk.

## Retention

A retention strategy contains an instance selector and one or more accepted retention cell types. Every selected instance must belong to the declared domain and use an accepted implementation type. This is a structural implementation check; save/restore sequencing and analog retention-supply behavior are outside the model.

## UPF subset inventory

`openeda upf-info` inventories these commands:

- `create_power_domain`
- `create_supply_net`
- `create_supply_port`
- `connect_supply_net`
- `set_domain_supply_net`
- `set_isolation`
- `set_level_shifter`
- `set_retention`
- `add_power_state`

The inventory preserves unsupported commands in the report. `--fail-on-unsupported` can therefore be used as a CI guard against silently exceeding the parser's supported subset.

The inventory parser does **not** elaborate Tcl, nested command substitution, supply sets, power models, complete power-state expressions, or the full IEEE 1801 semantic model.

## CLI

```bash
openeda power-intent-check \
  --netlist examples/v29/low_power_netlist.json \
  --intent examples/v29/power_intent.json \
  --fail-on-error \
  -o build/v29/power_intent.json

openeda upf-info examples/v29/design.upf \
  -o build/v29/upf_inventory.json
```

The audit report explicitly identifies itself as structural multi-voltage implementation analysis and not IEEE 1801/foundry signoff.
