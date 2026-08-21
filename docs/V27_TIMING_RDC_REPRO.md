# v2.7 timing-waveform, temporal RDC, and reproducibility bundles

OpenEDA v2.7 adds three evidence/communication layers while keeping explicit boundaries between explanatory analysis and signoff/formal proof.

## Annotated timing waveform

`openeda timing-waveform` consumes an OpenEDA timing JSON report and reconstructs a setup/hold-oriented SVG. It can annotate launch and capture edges, arrival and required time, setup and hold windows, uncertainty, and slack. Optional JSON output preserves the same markers for CI/report integration.

This is **not** an event-driven logic waveform. It is an explanatory reconstruction from timing-report metadata plus user-supplied clock/check parameters.

## Temporal reset/RDC evidence

`openeda rdc-temporal` consumes a VCD and explicit reset intent. It checks observed reset pulse width, destination-clock edges between raw and synchronized deassertion, optional edge-alignment requirements for unsynchronized observations, X/Z intervals, and declared reset-release dependencies.

The report contains `formal_proof: false`. A passing VCD demonstrates only the behavior exercised in that trace; it is not an all-state metastability or reset-sequencing proof.

## Reproducibility bundle

`openeda repro-bundle` consumes an `openeda-environment-profile-v1` file and emits:

- `environment-profile.json`
- `toolchain.lock.json`
- `Containerfile`
- `README.md`
- `bundle-manifest.json` with artifact SHA-256 values
- optionally, a supplied OpenEDA wheel under `wheels/`

The Containerfile is a skeleton. The manifest records `built_container_image: false`, and tools that were unavailable in the captured environment remain explicitly unavailable until the user provisions them.
