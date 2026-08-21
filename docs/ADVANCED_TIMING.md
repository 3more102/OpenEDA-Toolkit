# Advanced timing in OpenEDA 1.4

OpenEDA's internal STA is intended for transparent analysis, CI checks, research, and flow orchestration. Foundry signoff should still be cross-checked with OpenSTA/OpenROAD using PDK-qualified Liberty, SDC and extraction/variation models.

## Liberty table timing

The Liberty subset keeps two-dimensional lookup tables rather than collapsing them to one number. Supported axes include input transition and total output net capacitance. Delay, transition, setup/hold/recovery/removal constraints and internal-power tables use interpolation with edge clamping. Pin capacitances are accumulated into output loads.

## Sequential and clock-integrity checks

In addition to setup/hold, OpenEDA 1.4 parses and analyzes:

- recovery;
- removal;
- `min_pulse_width_high`;
- `min_pulse_width_low`;
- `minimum_period`.

`create_clock -waveform {rise fall}` is used for pulse-width analysis. If a waveform is absent, the lightweight internal engine uses a 50% duty-cycle assumption.

```bash
openeda sta examples/signoff_netlist.json \
  --lib examples/signoff_checks.lib \
  --sdc examples/signoff_constraints.sdc
```

The bundled signoff example intentionally contains a pulse-width violation so regression tests verify violation detection.

## Multi-clock and generated-clock SDC

The built-in constraint model supports:

- multiple `create_clock` commands;
- `create_generated_clock` with `-source` and `-divide_by` / `-multiply_by`;
- per-clock uncertainty;
- clock-associated input/output delays;
- asynchronous/logically-exclusive/physically-exclusive `set_clock_groups`;
- `set_false_path`;
- setup/hold `set_multicycle_path`;
- global early/late cell and net `set_timing_derate` values.

The multi-clock engine propagates data by launch domain and evaluates each launch/capture pair independently. Recovery/removal and clock-integrity checks are also included per capture domain.

## CRPR and AOCV

`--crpr` enables common-path pessimism removal on register checks. `--aocv FILE.json` applies stage-count early/late cell/net variation factors. See `VARIATION.md`.

```bash
openeda sta examples/crpr_netlist.json \
  --lib examples/mini_cells.lib \
  --sdc examples/crpr_constraints.sdc \
  --crpr --aocv examples/aocv.json
```

## SPEF back-annotation

`openeda spef-info` reads common `*D_NET`, `*CAP`, `*RES`, name-map and unit constructs. The built-in RC model reduces each extracted net to a conservative lumped `R × C` delay. It is useful for post-route back-annotation and regression but is not a distributed coupled-RC/crosstalk signoff solver.

## MMMC

A timing view selects a Liberty model, analysis mode, optional SPEF and scaling factors. OpenEDA runs each view independently and reports the worst setup and hold views. Advanced SDC, CRPR and AOCV can be shared across views.

```json
{
  "netlist": "netlist.json",
  "sdc": "constraints.sdc",
  "crpr": true,
  "aocv": "aocv.json",
  "max_paths": 20,
  "corners": [
    {"name":"ss_setup","mode":"setup","library":"ss.lib","spef":"rcmax.spef"},
    {"name":"ff_hold","mode":"hold","library":"ff.lib","spef":"rcmin.spef"}
  ]
}
```

## Remaining built-in STA limits

The internal engine does not model distributed coupled-RC crosstalk/SI, statistical POCV, CCS/ECSM waveform propagation, voltage-temperature interpolation between arbitrary libraries, or full Tcl/SDC semantics. Those remain external signoff-backend responsibilities.

## v2.3 distance-aware AOCV

`openeda aocv-distance-map <placed.def>` derives per-net HPWL annotations and reports physical annotation coverage. `openeda sta` accepts either `--aocv-distance-def` or a reusable `--aocv-distance-map`. The model is deterministic early screening and is not foundry-qualified AOCV/POCV signoff.

