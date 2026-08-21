# Backend installation model

The built-in Python analysis runs without third-party Python dependencies. A real RTL-to-GDS run additionally needs the selected external backends in `PATH`.

Recommended backend roles:

- **Yosys** — synthesis, technology mapping, equivalence.
- **Verilator / Icarus Verilog** — RTL lint/simulation.
- **OpenROAD** — floorplanning, placement, timing repair, CTS, routing, extraction.
- **KLayout** — DEF/LEF stream-out, layout viewing and DRC decks.
- **Netgen** — LVS when the selected PDK provides a compatible setup.

Run:

```bash
openeda doctor
```

to see exactly which executables are visible to OpenEDA.

On systems where OpenROAD is not installed natively, use a supported Linux environment/container and keep the OpenEDA project directory mounted into it. Dry-run mode remains useful on any platform for generating and reviewing backend scripts.
