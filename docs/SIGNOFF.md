# Physical signoff and quality gates

OpenEDA 1.4 orchestrates implementation/signoff backends and turns their reports into machine-readable flow results.

## OpenROAD closure/finishing outputs

The physical backend can produce:

- detailed setup/hold path reports;
- dedicated setup/hold WNS reports;
- TNS and clock-skew reports;
- recovery/removal, minimum-pulse-width and minimum-period checks;
- maximum slew/capacitance/fanout violation checks;
- area and wire-length reports;
- Liberty-based power reports with VCD, SAIF or fallback input activity;
- antenna repair/check results;
- detailed-route DRC output;
- filler placement and density metal fill;
- OpenRCX SPEF extraction;
- PDNSim IR-drop and optional EM output.

## DRC and LVS

- KLayout executes the configured PDK DRC deck. If an XML report database is produced, OpenEDA counts report items and fails the DRC stage when violations are known to be non-zero.
- Magic can extract an LVS-oriented SPICE netlist from the streamed layout.
- Netgen compares extracted and schematic netlists. OpenEDA requires the explicit unique-match result when report text is available rather than trusting process exit code alone.

## Quality gates

Projects may add:

```json
"quality_gates": {
  "min_setup_slack": 0.0,
  "min_hold_slack": 0.0,
  "min_tns": -0.001,
  "max_clock_skew": 0.15,
  "max_total_power_w": 0.050,
  "max_route_drc": 0,
  "max_antenna_violations": 0,
  "max_ir_drop_percent": 5.0,
  "max_signoff_drc": 0,
  "require_lvs_match": true
}
```

A requested metric that is unavailable fails its gate. This prevents an incomplete signoff run from silently passing acceptance.
