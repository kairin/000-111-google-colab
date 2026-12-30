# Private evidence per source

Draft · 2026-12-18 · Data team

## User scenarios and acceptance

### US1 (P1) Freeze an approved inbox
A curator submits a mixed inbox. Preserve complete approved originals byte for byte, isolate ambiguous items, and defer later arrivals until a new request.

### US2 (P2) Recover evidence
A worker closes artifacts, disconnects and reopens the attempt. Recover missing evidence without rerunning verified steps. Corrupt, incomplete or rejected outputs remain private and unavailable for training.

### US3 (P3) Review and export
A reviewer inspects original, reference and result after release. A curator exports only consented passing examples. Changed pixels or rubric must invalidate the old decision.

## Requirements
- FR-001 Bind a frozen snapshot to a 002 profile and permitted destination. Accept only decodable, stable inputs with permitted uses. Exclude links, outputs and temporary files. Require explicit pairings when references are needed.
- FR-002 Preserve originals in place and independently verify an exact private copy. Store orientation, dimensions, hash, revision and reversible working transforms. Isolate immutable attempts.
- FR-003 Capture every image-producing stage and raw measurement with full lineage. Separate shared intermediates from variant outputs. Invalidate changed dependencies and their descendants.
- FR-004 Stage each closed artifact immediately, reopen independently, verify bytes and applicable decoding, seal only after complete reconciliation and recover from interrupted writes without losing failure evidence.
- FR-005 Support private visual review, per-criterion decisions and separate placement and identity verdicts. Verify reviewer scope, artifact identity and rubric before import. Separate generated labels from reviewed truth.
- FR-006 Require explicit training permission for source and all references, complete lineage and passing required decisions. Keep related subjects, donors, duplicates and variants in one split. Version exports and honor withdrawal and retention.

## Clarifications
Use the [dataset policy](../../docs/colab-image-dataset.md). Stable revision or producer completion is required. A held source does not block peers. A sealed execution does not imply review approval. 007 supplies method compatibility and calibrated thresholds. No real-image processing or training during this phase.

## Success criteria
- SC-001 Every accepted synthetic input has an unchanged original and independently matching copy. No deferred or unauthorized item enters the snapshot.
- SC-002 Every expected artifact is accounted for after restart. No unverified attempt has a completion receipt.
- SC-003 Zero stale or unapproved records enter export. No connected group crosses splits. Withdrawal prevents further access through the affected export.
