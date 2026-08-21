# Architecture

## Layers

- `verilog.py` — dependency-light RTL source inspection
- `lint.py` — built-in fast lint rules
- `tools.py` — discovery and subprocess adapter layer
- `netlist/model.py` — canonical ports/nets/cells/cell-type IR
- `netlist/graph.py` — directed graph and export
- `netlist/yosys.py` — Yosys JSON bridge
- `sdc.py` — supported timing-constraint subset
- `sta/library.py` — normalized timing arcs/checks
- `sta/liberty.py` — Liberty parser and timing normalization
- `sta/engine.py` — max/min data timing, clock propagation, setup/hold checks
- `cdc.py` — structural clock/reset-domain crossing screening
- `formal.py` — assertion-formal Yosys SAT backend
- `eco.py` / `backends/eco.py` — QoR-driven incremental closure planning/execution
- `flow.py` — project-level orchestration
- `cli.py` — user interface

## Data flow

```text
RTL ----------> built-in lint/statistics
 |
 +--> Yosys --> Yosys JSON --> OpenEDA Netlist IR ----+
                                                       |
Liberty .lib --> Liberty parser --> Timing Library ----+--> Timing Graph --> STA report
                                                       |
SDC ---------------------------------------------------+
```

## Timing graph boundary

The graph contains only combinational timing edges and nets. Sequential clock-to-Q arcs create launch startpoints, while setup/hold constraints become endpoint checks. This prevents a register from appearing as a combinational D-to-Q edge and keeps cycle detection meaningful.

Clock propagation reuses the same combinational graph but starts only from the selected top-level clock port. Data propagation starts from non-clock input ports plus sequential Q launch points.

## Extension direction

The timing layer includes Liberty lookup-table interpolation, transition/load propagation, timing exceptions, multiple clocks/corners, generated-clock edge/phase transforms, CRPR/AOCV, SPEF annotation, and top-N path reporting. Power and physical-design engines remain separate consumers of the same netlist IR.
