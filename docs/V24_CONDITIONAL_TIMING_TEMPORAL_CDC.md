# v2.4 — Conditional Liberty timing and dynamic temporal CDC

OpenEDA v2.4 adds mode-aware Liberty timing/power evaluation plus trace-based temporal evidence for selected CDC protocols.

## Conditional Liberty timing

Liberty `timing()` groups may contain `when` Boolean predicates. OpenEDA now preserves those predicates instead of merging differently conditioned arcs into an unconditional envelope.

Supported practical Boolean syntax includes identifiers, `0`/`1`, prefix `!`/`~`, postfix `'`, AND (`&`, `*`, `&&`), XOR (`^`), OR (`|`, `+`, `||`) and parentheses.

Case analysis can come from SDC:

```tcl
set_case_analysis 0 [get_ports S]
set_case_analysis 1 [get_pins u_mux/S]
```

or directly from the CLI:

```bash
openeda sta examples/v24/mux_netlist.json \
  --lib examples/v24/mux.lib --clock-period 3 \
  --case-analysis S=0
```

A conditional arc is removed only when its predicate is **proven false**. If a referenced pin is unknown, OpenEDA retains the arc conservatively and reports it as `unknown` in the case-analysis summary. This avoids optimistic timing claims.

The same `when` evaluator is applied to conditional setup/hold/recovery/removal checks and to Liberty internal-power arcs:

```bash
openeda liberty-power examples/v24/mux.lib --cell MUX2 --pin-value S=0
```

The built-in engine propagates case constants directly from explicitly constrained top-level ports to their connected nets, and accepts explicit instance/pin case assignments. It does not yet perform arbitrary Boolean constant propagation through cell `function` expressions.

## Dynamic CDC temporal audit

Structural CDC intent answers questions such as “is this control crossing synchronized?” but cannot prove temporal behavior. v2.4 adds a VCD trace checker:

```bash
openeda cdc-temporal examples/v24/protocol_trace.vcd \
  --intent examples/v24/protocols.json \
  --fail-on-error
```

It checks behavior that actually occurred in the supplied simulation trace:

- **Gray bus:** every fully known observed transition changes at most one bit.
- **Handshake:** each observed request receives an acknowledge; optional `max_latency_ns` is enforced; request persistence until acknowledge is checked by default.
- **Bundled data:** payload changes are rejected inside configured `data_setup_ns` / `data_hold_ns` windows around control rising edges.

Unexercised properties and X/Z data remain visible as warnings. The report explicitly records `formal_proof: false`. A passing trace therefore means the supplied simulation exercised no violation; it is not an all-state formal proof.

## Machine-readable evidence

STA reports include a `case_analysis` object with normalized assignments and enabled/disabled/unknown conditional-arc/check counts. CDC temporal reports use schema `openeda-cdc-temporal-v1` and include protocol-level findings, transaction timing, violations, matched trace signals and explicit limitations.
