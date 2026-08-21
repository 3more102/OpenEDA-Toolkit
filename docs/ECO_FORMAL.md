# ECO Timing Closure and Assertion Formal

## ECO planning

`openeda eco-plan` consumes an OpenEDA flow/QoR report and proposes setup repair, hold repair, routability repair, incremental routing and optional power recovery actions. It can emit an OpenROAD Tcl fragment for review.

The OpenROAD ECO backend uses an existing ODB plus Liberty and SDC timing context. It enables propagated clocks, performs requested `repair_timing` operations, legalizes placement, brackets topology changes with incremental global routing, and writes updated ODB/DEF/Verilog artifacts.

The generated flow intentionally delegates cell sizing, buffering, cloning and hold buffering to OpenROAD rather than duplicating those physical algorithms internally.

## Assertion formal

`openeda formal` generates a Yosys SAT proof script from SystemVerilog sources containing assertions/assumptions. Bounded proofs use `sat -verify -prove-asserts -seq N`; induction mode uses temporal induction with a configurable maximum step count.

Dry-run mode writes the exact proof script without requiring Yosys.

## v1.8 measured iterative ECO optimization

`eco-iterate` evaluates a baseline followed by measured ECO candidate reports. Timing-target misses dominate the objective; optional power, congestion and DRC weights can break ties or steer closure. A candidate that does not improve the objective is explicitly marked `rollback`, preserving the previous accepted checkpoint in the decision history. OpenEDA does not infer improvement from an ECO script alone.
