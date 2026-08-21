# Power analysis

OpenEDA provides three power-oriented layers.

1. **Fast first-order model** — `openeda power` uses effective switched capacitance, voltage, frequency and an activity factor (`αCV²f`) plus an optional static term.
2. **Liberty characterization inspection** — `openeda liberty-power` evaluates parsed internal-power lookup tables and leakage values at a requested input slew/output load.
3. **Implementation power report** — the OpenROAD/OpenSTA backend can read VCD or SAIF activity and run `report_power` using mapped Liberty cells and timing/parasitic context.

Activity inspection:

```bash
openeda vcd-info activity.vcd --frequency 100000000
openeda saif-info activity.saif --frequency 100000000
```

First-order estimate using activity from either file:

```bash
openeda power --voltage 1.8 --frequency 100000000 \
  --capacitance 20e-12 --saif activity.saif --use-activity-file
```

Project physical configuration:

```json
"power_analysis": {
  "enabled": true,
  "saif": "activity.saif"
}
```

or use `vcd`, or fallback `input_activity`/`input_duty` values.

Current OpenSTA exposes `read_vcd` and `read_saif`; OpenEDA generates those commands for backend activity import, followed by `report_power`.

The parsed physical metric can contain internal, switching, leakage and total power in Watts. A project can enforce `max_total_power_w` in `quality_gates`.

Power accuracy depends on Liberty power models, switching-activity coverage, parasitics, clock activity and backend setup. The simple built-in model is for early exploration, not signoff.


## Hierarchical SAIF power

The SAIF parser preserves INSTANCE hierarchy. `openeda hier-power` combines switching activity with an explicit user-supplied capacitance map per hierarchy scope. OpenEDA does not fabricate block capacitance values when they are unavailable.
