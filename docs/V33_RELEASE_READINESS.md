# OpenEDA v3.3 Release Readiness and Evidence Bundles

v3.3 adds an evidence-driven release-readiness layer above the v3.0-v3.2 closure platform.
It aggregates existing machine-readable gates instead of inventing a new signoff authority.

## Build a readiness verdict

```bash
openeda closure readiness \
  examples/v33/closure_gate.json \
  examples/v33/history_gate.json \
  examples/v33/manifest_verification.json \
  examples/v33/environment_diff.json \
  --policy examples/v33/readiness_policy.json \
  --artifact examples/v33/release_artifact.txt \
  --bundle-dir build/v33/release_evidence \
  --markdown build/v33/readiness.md \
  -o build/v33/readiness.json \
  --fail-on-not-ready
```

Recognized evidence schemas currently include:

- `openeda-closure-policy-v1`
- `openeda-closure-history-policy-v1`
- `openeda-manifest-verification-v1`
- `openeda-environment-profile-diff-v1`

The readiness policy can require specific checks, an identical environment profile, a minimum number of release artifacts, and explicit evidence schemas.

## Evidence bundle integrity

When `--bundle-dir` is supplied, OpenEDA copies the evidence and artifacts into a self-contained directory and records SHA-256 hashes in `release-readiness.json`.

```bash
openeda closure readiness-verify build/v33/release_evidence --fail-on-error
```

Verification re-hashes every copied file and also recomputes the deterministic bundle identity. Missing or modified files fail verification.

## Authority boundary

A `READY` result means that the supplied OpenEDA gates and integrity evidence satisfy the selected policy. It does **not** create a foundry signoff, formal proof, digital signature, or external trust anchor. SHA-256 protects bundle integrity only; authenticity requires an external signing/trust mechanism.
