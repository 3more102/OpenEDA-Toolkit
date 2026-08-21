# Liberty Support

OpenEDA 0.3 includes a dependency-free Liberty parser focused on timing data needed by the built-in STA engine.

## Parsed data

- `time_unit`
- cells and pin directions
- `related_pin`
- combinational timing arcs
- rising/falling edge clock-to-Q timing
- setup constraints
- hold constraints
- scalar or table `values(...)` data from cell rise/fall and constraint groups

## Table handling

A Liberty lookup table can contain many values over slew and capacitance axes. The current engine records:

```text
min_delay = minimum value in the parsed rise/fall timing data
max_delay = maximum value in the parsed rise/fall timing data
```

For setup/hold constraints, the largest parsed constraint value is used conservatively.

This gives deterministic early/late timing bounds without requiring a numerical interpolation engine. Axis parsing, slew propagation, load calculation, bilinear interpolation, and conditional arcs are planned next.

## CLI

```bash
PYTHONPATH=src python -m openeda liberty-import examples/mini_cells.lib --show-cells
```

Export the normalized timing model:

```bash
PYTHONPATH=src python -m openeda liberty-import examples/mini_cells.lib -o reports/mini_cells_timing.json
```
