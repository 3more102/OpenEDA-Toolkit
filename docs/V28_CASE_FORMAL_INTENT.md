# OpenEDA Toolkit v2.8 — Case propagation and formal intent packs

## Combinational case propagation

OpenEDA preserves Liberty output `function` expressions and evaluates them with the same three-state Boolean semantics used for conditional `when` arcs. Explicit case values seed a fixed-point propagation across combinational cells. Known output constants become downstream net constants, enabling additional conditional arcs/checks to be proven enabled or disabled.

The implementation is intentionally conservative: sequential cells are propagation boundaries, unsupported/unknown functions remain unresolved, and unknown conditional arcs remain active.

## Formal intent packs

`openeda formal-intent-pack` converts exact CDC protocol intent and temporal reset intent into backend-neutral SVA checker modules plus an optional `bind` template. It currently emits Gray one-bit-transition safety, handshake request persistence, bundled-data stability, reset no-early-release, minimum synchronized-release-cycle, and reset-dependency properties when the required exact signals/clocks are available.

Property generation is not proof execution. Every manifest records `proof_executed: false`, `proof_status: NOT_RUN`, and `formal_signoff_claimed: false`. Wildcards, missing clock mappings, and protocol contracts that do not contain enough temporal information are reported as unresolved rather than guessed.
