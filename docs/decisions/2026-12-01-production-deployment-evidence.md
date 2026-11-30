# Production rule and deployment evidence

## Decision

Install the reviewed production boundary in the actual Codex operator profile,
preserving unrelated instructions and honoring an existing override. Keep
application implementation on the laptop. For each deployment attempt, record
one allowlisted JSON receipt outside the source tree that checks the exact
published commit, archive input, built image ID, model pin, configuration,
target scope, tests and rollback compatibility. `FAIL` or `UNVERIFIED` blocks
a new replacement.

## Reason

The repository rule existed, but host-profile placement and the link from
published source to running image were not demonstrated in one reviewable
record. A revision label or old server checkout does not establish build input.

## Scope and limits

Reuse the existing model registry, engine pin, conformance tests and Compose
services. The receipt is an operational audit trail, not an independent
attestation. It does not change strategy, execution, journals, permissions,
or production state. A registry, CI pipeline, daemon and second policy
registry were rejected as unnecessary for this gap.
