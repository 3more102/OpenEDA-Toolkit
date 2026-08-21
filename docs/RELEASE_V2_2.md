# OpenEDA Toolkit v2.2.0 Release Validation

OpenEDA Toolkit v2.2.0 advances three internal, dependency-free analysis areas:

- Reset-intent/RDC structural synchronized-deassertion evidence.
- Exact SRAM spare-row/spare-column BIRA/BISR planning.
- Generated-clock `-edges`, `-edge_shift`, and `-invert` transforms with phase-aware multi-clock STA roots.

Validation performed for this release:

- Python regression suite: 191/191 tests pass.
- `compileall`: pass.
- Clean extracted source ZIP regression: 191/191 tests pass.
- Wheel build: pass.
- Clean virtual-environment wheel installation: pass.
- Installed `openeda --version`: `2.2.0`.
- Installed-wheel RDC example: ready/pass.
- Installed-wheel SRAM repair example: repairable/pass.
- Installed-wheel generated-clock example: period 11.0 ns, phase offset 3.5 ns, waveform `{0.0 7.5}`.

External Yosys/OpenSTA/OpenROAD/KLayout/Magic/Netgen/Verilator/Icarus executables were unavailable in the packaging environment. No external timing, physical verification, or tapeout/signoff claim is made by this validation.
