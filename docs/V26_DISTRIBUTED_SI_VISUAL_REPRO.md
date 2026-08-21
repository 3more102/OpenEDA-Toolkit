# v2.6 distributed SI screening, timing-path SVGs and environment profiles

OpenEDA v2.6 adds three local-analysis/productivity layers while preserving the project's explicit signoff boundary.

## Distributed RC crosstalk transient screening

```bash
openeda distributed-si examples/v26/distributed.spef \
  --net victim --driver-node victim --receiver-node victim:2 \
  --driver-resistance 25 --aggressor-step 1.0 --aggressor-rise 0.05 \
  --duration 0.5 --timestep 0.005 -o build/v26/distributed_si.json
```

The solver uses a linear victim RC network and backward-Euler integration. Coupling capacitors inject current from an ideal common aggressor ramp. It reports the receiver waveform, peak noise and optional threshold crossings. It is an early screening model, not qualified distributed-coupled-RC signoff SI.

## Timing-path visualization

```bash
openeda timing-path-svg examples/v26/timing_report.json \
  -o build/v26/critical_path.svg --path-index 0
```

The standalone SVG shows path order plus per-node arrival/required/slack values when the timing report contains them. Negative-slack nodes are highlighted.

## Reproducible environment profiles

```bash
openeda env-profile capture -o build/v26/environment.json
openeda env-profile compare baseline_environment.json build/v26/environment.json \
  -o build/v26/environment_diff.json
```

Profiles capture the OpenEDA version, Python runtime, operating-system/machine identity, selected locale/timezone settings, tool discovery paths and best-effort tool version strings. The profile has a deterministic SHA-256 digest. The compare command makes environment drift explicit for CI/reproducibility debugging.
