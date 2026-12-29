# Node parity and rollback assignments

Workflow owns T001–T007 in order after 003 verified staging. Synthetic local fixtures only. Report missing prerequisites, inconsistent inputs or failed checks immediately to the coordinator. Preserve unrelated work.

## Setup
- [X] T001 Create temporary fixtures in tests/acceptance/test_node_parity.py from specs/005-node-parity/contracts/interface.md. Assert profile isolation and no live transport.

## US1 Select a release
- [X] T002 [US1] Add regression cases in tests/acceptance/test_node_parity.py for FR-001 and FR-002. All unknown pins, incompatible locks and unjustified exceptions are held.
- [X] T003 [US1] Implement FR-001 and FR-002 in ideogram_manager/releases.py and pass T002. Compare local changes and reviewed ComfyUI, DA3 and SAM release records on review and every Prepare. Require compatible source, model and schema pins. Prefer built-ins, then built-in compositions, then a minimal owned node with a documented gap. Require owner and exit test for temporary exceptions.

## US2 Verify the reachable graph
- [X] T004 [US2] Add regression cases in tests/acceptance/test_node_parity.py for FR-003 and FR-004. A changed loader blocks every dependent fixture and zero independent branches.
- [X] T005 [US2] Implement FR-003 and FR-004 in ideogram_manager/parity.py and pass T004. Validate reachable graph nodes against both the locked schema and runtime object_info, checking ports, types, required fields and allowed values. Map transitive dependencies and invalidate affected caches, evidence, readiness and grants while preserving unrelated results.

## US3 Recover the last verified release
- [X] T006 [US3] Add regression cases in tests/acceptance/test_node_parity.py for FR-005 and FR-006. Interrupted promotion retains the verified predecessor and all active run digests.
- [X] T007 [US3] Implement FR-005 and FR-006 in ideogram_manager/releases.py and pass T006. Rebuild changed packages through 003 and require fixed-fixture parity and independent readback before activation. Pin active attempts to their original release. Revalidate predecessor bytes before rollback and require fresh authority.

## Acceptance
- [X] T008 Independent reviewer reruns specs/005-node-parity/quickstart.md after T007 and records SC-001 through SC-003 in .local/005-verification.md.
