# Local staging assignments

Storage owns T001–T007 in order after 001 baseline and 002 acceptance. Use offline fakes only. Escalate contract drift or failed evidence to the coordinator. Each story can be validated at its last task.

## Setup and foundations
- [X] T001 Create two isolated fake roots and a recording fake rclone in tests/contracts/test_staged_package.py. Assert zero calls on missing scope (FR-001).
- [X] T002 Bind snapshot and package identity in ideogram_manager/staging.py to 002 authorization. Reject cross-profile reuse with matching aliases (FR-001).

## US1
- [X] T003 [US1] Add pin, lock, extraction, credential and capacity failure cases and byte-identical rebuild checks in tests/contracts/test_staged_package.py (FR-002, FR-003).
- [X] T004 [US1] Implement deterministic bundles and scoped capacity checks in ideogram_manager/packages.py and integrate exact local acquisition in ideogram_manager/staging.py. Pass T003 (FR-002, FR-003).

## US2
- [X] T005 [US2] Exercise cold, warm, single change, concurrent readers, delayed readback, interrupted promotion and rollback in tests/acceptance/test_staged_run.py (FR-004, FR-005).
- [X] T006 [US2] Extend ideogram_manager/staging.py, ideogram_manager/inventory.py and ideogram_manager/adapters/rclone.py for verified delta, restart reconciliation and private counters. Pass T005 and existing inventory cases (FR-004, FR-005, FR-007).

## US3
- [X] T007 [US3] Test and integrate shared VM-first resolution in ideogram_manager/adapters/resources.py and tests/acceptance/test_staged_run.py. Reject corrupt or incompatible copies and assert zero provider bytes and complete metrics (FR-006, FR-007).

## Verification
- [X] T008 Independent reviewer reruns specs/003-local-staging/quickstart.md after T007 and records SC-001 through SC-003 evidence in .local/003-verification.md.
