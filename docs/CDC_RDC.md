# CDC / RDC Screening

OpenEDA v1.7 includes a structural clock-domain and reset-domain screening engine.

## Inputs

- OpenEDA or Yosys JSON netlist
- Liberty/timing-library model identifying sequential clock/data pins
- SDC clocks and generated-clock targets

## CDC checks

The engine propagates each SDC clock through combinational clock logic, assigns sequential cells to domains, and traces Q-to-D data cones. A direct crossing into a first-stage flop whose Q feeds a second flop in the capture domain is classified as a recognized two-flop synchronizer. Combinational or otherwise unrecognized crossings are reported as unsafe.

Primary asynchronous inputs can optionally be screened as well.

## RDC checks

Reset/control pins are inferred from Liberty recovery/removal checks and reset-like pin names. Direct asynchronous reset ports are reported with synchronized-deassertion guidance; internally generated resets and reset signals created in another clock domain are called out separately.

## Scope

This is transparent structural screening for development and CI. It does not implement protocol intent, reconvergence proof, metastability MTBF calculation, waiver databases, CDC formal proofs, or foundry/tool-specific signoff semantics.

## v1.8 waivers and reconvergence

`cdc-check --waivers waivers.json` keeps matched findings in the output and annotates them with the waiver ID/reason. The report also lists unused waiver IDs so stale constraints can be reviewed. Waivers may target `crossing`, `reset`, or `reconvergence` findings using glob patterns.

Reconvergence screening is enabled by default in the standalone `cdc-check` command and opt-in in project flow (`"reconvergence": true`) for backward compatibility. It flags independently synchronized branches that structurally converge downstream. It is a conservative structural screen, not protocol-aware CDC signoff.

## v2.3 CDC protocol intent

`openeda cdc-protocol` audits coherent-bus, Gray-bus, handshake, and bundled-data declarations against structural crossings. `--require-complete-coverage` rejects uncovered crossings and overlapping intent ownership. Temporal properties remain unproven until formal/dynamic verification is run.

