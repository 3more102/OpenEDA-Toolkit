# OpenEDA Toolkit v2.3.0 release notes

## Added

- Distance-aware AOCV profiles with physical distance bins applied to cell/net early/late derates.
- Placed-DEF HPWL extraction with explicit annotation coverage, omitted-net, and partial-placement reporting.
- Reusable `--aocv-distance-map` input for STA and MMMC configuration support.
- CDC protocol-intent auditing for coherent buses, Gray buses, handshakes, and bundled-data transfers.
- Optional strict protocol coverage so every crossing must belong to exactly one intent.
- Deterministic PRPG/MISR LBIST planning.
- LBIST scan-length/capture-cycle scheduling and total-cycle estimates.
- Synthesizable LBIST controller skeleton with explicit SHIFT and CAPTURE states.

## Compatibility

Existing JSON schema identifiers remain stable where practical. LBIST and AOCV distance reports use `schema_revision: 2` to expose the extended fields without changing the original schema identifier.

## Validation language

The built-in AOCV and CDC protocol engines are analytical/structural early-closure tools. LBIST output is an architecture skeleton. None of these results alone constitute foundry-qualified timing, CDC, DFT, or silicon signoff.
