# Signal Integrity in OpenEDA v1.5

OpenEDA parses SPEF ground capacitance, coupling capacitance and resistance. `--si` converts each net into an early/late RC delay window using configurable Miller coupling factors.

This is intentionally an **analytical early-closure model**, not a signoff crosstalk-noise-window engine. It is useful for ranking coupling-sensitive nets, experimenting with early/late aggressor assumptions and feeding the internal STA engine before a qualified signoff SI solution is available.

```bash
openeda spef-info design.spef --show-nets --si-delays
openeda sta netlist.json --lib cells.lib --sdc design.sdc \
  --spef design.spef --si --si-early-coupling-factor 0 --si-late-coupling-factor 2
```

The report records the coupling model and total parsed ground/coupling capacitance so downstream QoR tools can distinguish SI-aware runs from ordinary SPEF runs.

## v1.6 capacitive-noise screening

`openeda spef-info --noise-voltage VDD` estimates a conservative lumped capacitive charge-sharing upper bound for each victim net from parsed SPEF coupling capacitance:

`Vnoise ≈ VDD × Ccoupling / (Cground + Ccoupling + Cextra_load)`

A configurable receiver-threshold fraction classifies screening violations. This is intentionally a **screening** model: it does not calculate aggressor/victim alignment windows, distributed RC waveforms, cell input noise immunity, CCS-noise/ECSM behavior, glitch propagation or signoff crosstalk delay.

```bash
openeda spef-info examples/coupled.spef \
  --noise-voltage 1.0 --noise-threshold-fraction 0.30
```
