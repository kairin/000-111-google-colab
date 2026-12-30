# Node parity and rollback

Draft · 2026-12-18 · Workflow

## User scenarios and acceptance
### US1 (P1) Select a release
A maintainer reviews a changed node before Prepare. Unreviewed changes hold the affected release.

### US2 (P2) Verify the reachable graph
An operator changes a loader. Only its consumers need fresh tests.

### US3 (P3) Recover the last verified release
A maintainer rolls back after failed verification without changing active work.

## Requirements
- FR-001 Compare local changes and reviewed ComfyUI, DA3 and SAM release records on review and every Prepare. Require compatible source, model and schema pins.
- FR-002 Prefer built-ins, then built-in compositions, then a minimal owned node with a documented gap. Require owner and exit test for temporary exceptions.
- FR-003 Validate reachable graph nodes against both the locked schema and runtime object_info, checking ports, types, required fields and allowed values.
- FR-004 Map transitive dependencies and invalidate affected caches, evidence, readiness and grants while preserving unrelated results.
- FR-005 Rebuild changed packages through 003 and require fixed-fixture parity and independent readback before activation.
- FR-006 Pin active attempts to their original release. Revalidate predecessor bytes before rollback and require fresh authority.

## Clarifications
Use the [release policy](../../docs/colab-execution-plan.md#preparation-and-release-decisions). Fixture parity never certifies live runtime parity. Keep the external bundle and YOLOv9c upgrade held.

## Success criteria
- SC-001 All unknown pins, incompatible locks and unjustified exceptions are held.
- SC-002 A changed loader blocks every dependent fixture and zero independent branches.
- SC-003 Interrupted promotion retains the verified predecessor and all active run digests.
