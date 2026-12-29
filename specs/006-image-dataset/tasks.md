# Dataset assignments

Data owns T001–T007 in order once 001 baseline and 002 acceptance pass. Use synthetic local fixtures only. Escalate contract drift or failed acceptance. Test each story before proceeding.

## Foundations
- [X] T001 Define frozen records and injected store contracts in ideogram_manager/dataset/records.py and synthetic fixtures in tests/contracts/test_dataset.py. Reject incomplete lineage and foreign profiles (FR-001, FR-003).

## US1
- [X] T002 [US1] Cover late arrivals, unstable and malformed files, links, duplicate names, missing references and oriented originals in tests/contracts/test_dataset.py (FR-001, FR-002).
- [X] T003 [US1] Implement frozen intake and exact copies in ideogram_manager/dataset/intake.py. Pass T002 and inverse-transform checks (FR-001, FR-002).

## US2
- [X] T004 [US2] Simulate interrupted staging, digest and decode failures, stale descendants and duplicate close events in tests/acceptance/test_dataset_flow.py (FR-003, FR-004).
- [X] T005 [US2] Implement the method registration boundary, file ledger, seal and restart in ideogram_manager/dataset/evidence.py. Pass T004 and verify no premature receipt (FR-003, FR-004).

## US3
- [X] T006 [US3] Implement escaped review and scoped decision import in ideogram_manager/dataset/review.py. Test stale hashes, rubric changes, uncertain results and separate verdicts in tests/contracts/test_dataset.py (FR-005).
- [X] T007 [US3] Implement permission rechecks, connected groups and versioned exports in ideogram_manager/dataset/export.py. Test donor withdrawal, expiry, conflicts and split isolation in tests/acceptance/test_dataset_flow.py (FR-006).

## Verification
- [X] T008 Independent reviewer reruns specs/006-image-dataset/quickstart.md after T007 and records SC-001 through SC-003 evidence in .local/006-verification.md.
