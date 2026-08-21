# Static Timing Analysis Engine

Version 0.3 performs both max/late and min/early propagation over an acyclic combinational timing graph and adds a first sequential timing model.

## Combinational propagation

For a timing edge `u -> v` with maximum delay `dmax` and minimum delay `dmin`:

```text
late(v)  = max(late(v),  late(u)  + dmax)
early(v) = min(early(v), early(u) + dmin)
```

Max required times are propagated backward:

```text
required(u) = min(required(u), required(v) - dmax)
setup_slack = required - late_arrival
```

## Sequential launch

A sequential output becomes a data startpoint at:

```text
Q_late  = launch_clock_late  + clk_to_q_max
Q_early = launch_clock_early + clk_to_q_min
```

## Setup

For a setup check on `D` relative to `CLK`:

```text
required_setup = capture_clock_early + period - setup_time - uncertainty
setup_slack    = required_setup - D_late
```

## Hold

For a hold check:

```text
required_hold = capture_clock_late + hold_time + uncertainty
hold_slack    = D_early - required_hold
```

The engine reports individual setup/hold checks, propagated capture-clock arrivals, worst setup slack, worst hold slack, overall worst slack, and a corresponding critical path.

## Clock propagation

The clock starts at the top-level clock port named by SDC `create_clock` (or `--clock-port`). It propagates through normal combinational timing arcs, so ordinary library buffers/inverters can form a clock network. Clock-to-Q arcs are not inserted as combinational graph edges.

## Current approximations

This is an architectural/educational STA engine, not signoff STA. Current limitations include:
- one clock domain
- no generated clocks
- no false/multicycle path exceptions
- no recovery/removal or pulse-width checks
- no slew/load interpolation yet
- Liberty tables are reduced to conservative min/max envelopes
- no RC/parasitic extraction
- no OCV/AOCV/POCV or MMMC analysis
