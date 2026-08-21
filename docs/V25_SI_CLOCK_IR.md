# v2.5: SI coupling triage, clock-tree quality, and resistive IR analysis

OpenEDA v2.5 adds three transparent early-closure analyzers. They are deterministic engineering screens designed for CI, architecture studies, and pre-signoff triage. None of them should be interpreted as foundry-qualified signoff.

## Directional SPEF coupling ranking

`openeda spef-coupling-rank` reads explicit SPEF coupling capacitors and expands every physical pair into two directional victim/aggressor rows. For each direction it reports the coupling fraction seen by the victim, optional aggressor/victim activity, and a simple incremental delay estimate:

`Delta t ~= R_victim * C_coupling`

The reported risk score is deliberately simple and auditable:

`risk = victim_coupling_fraction * aggressor_activity`

This ranks nets for inspection. It does not solve alignment windows, distributed RC waveforms, CCS/ECSM noise, or receiver nonlinearities.

```bash
openeda spef-coupling-rank examples/coupled.spef \
  --activity examples/v25/activity.json --top 10 \
  -o build/v25/coupling.json
```

## Clock-tree quality

`openeda clock-tree-check` consumes an explicit JSON clock topology. Each non-source node names its parent and an additive segment delay. Nodes may be marked as sinks; otherwise leaf nodes are treated as sinks.

The analyzer calculates:

- source-to-sink latency;
- path depth;
- minimum/maximum sink latency;
- sink skew;
- per-node fanout;
- worst fanout node;
- optional max-skew, max-fanout, and max-latency violations.

```bash
openeda clock-tree-check examples/v25/clock_tree.json \
  --max-skew 0.04 --max-fanout 2 --max-latency 0.20 \
  --fail-on-violation
```

The input is an extracted/planned topology abstraction. OpenEDA does not claim this is a replacement for real CTS, propagated-clock extraction, or signoff clock analysis.

## Linear resistive IR network

`openeda ir-network` solves a DC resistor network in pure Python using nodal analysis. The input contains fixed-voltage source nodes, current sinks, and resistor branches. Positive `current_a` is interpreted as current drawn from the node by the local load.

The report includes:

- solved node voltages;
- voltage drop and drop percentage;
- worst-voltage node;
- branch currents;
- resistor loss;
- disconnected/floating-node detection;
- optional max-drop violation gating.

```bash
openeda ir-network examples/v25/ir_network.json \
  --max-drop-percent 3.0 --fail-on-violation \
  -o build/v25/ir.json
```

This is a linear static resistor model. It excludes package effects, inductance, dynamic droop, vector current waveforms, voltage-dependent loads, temperature iteration, via arrays unless explicitly represented, and electromigration qualification.
