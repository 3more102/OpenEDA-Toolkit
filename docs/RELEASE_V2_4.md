# OpenEDA Toolkit v2.4.0 release notes

OpenEDA Toolkit v2.4.0 adds logic-mode-aware Liberty timing/power analysis and dynamic CDC protocol evidence from VCD traces.

## Conditional Liberty timing and checks

- Preserves Liberty `when` expressions on combinational timing arcs, clock-to-Q arcs and sequential timing checks.
- Evaluates a dependency-free three-state Boolean subset (`0`, `1`, identifier, `!`/`~`, postfix `'`, AND, XOR, OR, parentheses).
- Disables an arc/check only when its condition is proven false; unknown conditions remain active conservatively.
- Supports SDC `set_case_analysis` on top-level ports and instance pins.
- Exposes normalized assignments plus enabled/disabled/unknown conditional-arc/check counts in reports.
- Propagates case-analysis behavior through single-clock STA and MMMC timing views.

## Conditional internal power

`openeda liberty-power` accepts repeatable `--pin-value PIN=0/1` assignments and applies the same conservative condition evaluator to Liberty `internal_power` groups.

## Dynamic CDC temporal evidence

`openeda cdc-temporal` parses scalar/vector VCD traces while preserving hierarchy and checks observed protocol behavior for:

- Gray-code one-bit transitions;
- request/acknowledge completion, optional maximum latency and request hold;
- bundled-data setup/hold stability around control transfers.

The report explicitly sets `formal_proof: false`. An unexercised property or X/Z-inconclusive trace remains a warning instead of being promoted to proof.

## Validation

- 233/233 Python regression tests pass from the development tree.
- `compileall` passes.
- CLI version/help smoke checks pass.
- Runnable v2.4 STA, temporal-CDC and conditional-power examples are regression tested.

External backend/signoff claims require the corresponding EDA executables and foundry data; this release does not reinterpret internal analytical checks as commercial signoff.
