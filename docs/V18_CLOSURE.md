# OpenEDA v1.8 Closure Automation

## CDC/RDC waivers

Waivers are explicit JSON records. A waiver never removes a finding; it annotates the finding with an ID and reason and changes readiness only for that matched finding. The report lists declared, used and unused waiver IDs.

Example:

```json
{
  "waivers": [
    {
      "id": "CDC-001",
      "kind": "crossing",
      "source_cell": "u_cfg_*",
      "destination_cell": "u_sync1",
      "classification": "unsafe",
      "reason": "stable configuration bus while destination domain is active"
    }
  ]
}
```

Waiver matching uses shell-style glob patterns. Supported kinds are `crossing`, `reset`, and `reconvergence`.

Reconvergence screening traces independently synchronized branches into the destination domain and flags structural downstream convergence. This is an early-screening heuristic; protocol coherence, Gray encoding, handshake correctness and metastability MTBF require dedicated analysis.

## Iterative ECO decisions

`eco-iterate` consumes a baseline QoR report followed by measured candidate reports. The objective heavily penalizes setup/hold target misses and can additionally weight power, congestion and DRC. A candidate is accepted only when it improves the objective by more than `min_improvement`; otherwise the decision is `rollback` to the last accepted checkpoint.

This separation is intentional: OpenEDA does not claim an ECO improved QoR until a new measured report exists.

## Design-space exploration

`dse-generate` builds a deterministic Cartesian set of floorplan points. `dse-rank` ranks completed results. Timing-feasible points are always preferred over timing-violating points, then an exploratory normalized score compares area, power, wirelength and congestion.

DSE scores are for exploration, not signoff gates. Use project quality gates for acceptance.

## Timing explorer

`timing-dashboard` writes a standalone HTML file with no external JavaScript dependencies. It shows WNS/setup/hold summaries, critical path, searchable top-N paths, clock/check metadata and the original timing JSON.
