# One authorized terminal request assignments

Runtime owns T001–T007 in order after 002 privacy, 003 staging and 005 parity. Synthetic local fixtures only. Report missing prerequisites, inconsistent inputs or failed checks immediately to the coordinator. Preserve unrelated work.

## Setup
- [X] T001 Create temporary fixtures in tests/acceptance/test_terminal_execution.py from specs/004-terminal-execution/contracts/interface.md. Assert profile isolation and no live transport.

## US1 Start or reconnect
- [X] T002 [US1] Add regression cases in tests/acceptance/test_terminal_execution.py for FR-001 and FR-002. Double start produces exactly one fake allocation. Empty, completed, stale and unresolved requests produce zero new allocations.
- [X] T003 [US1] Implement FR-001 and FR-002 in ideogram_manager/terminal.py and ideogram_manager/adapters/colab.py and pass T002. Snapshot complete inputs and estimate variants, disk, transfer, compute and spend. Validate profile, grant, plan, staged inventory, CLI capabilities, account, quota and absolute deadline. Persist intent under an exclusive local lock. Reconnect only to the exact owned session. Reconcile unknown allocation before any replacement authorization.

## US2 Execute and recover
- [X] T004 [US2] Add regression cases in tests/acceptance/test_terminal_execution.py for FR-003 and FR-004. Wrong nonce prevents inference. Seven verified items leave thirteen eligible. Fake CLI confirms only the owned session disappears.
- [X] T005 [US2] Implement FR-003 and FR-004 in ideogram_manager/lifecycle.py, ideogram_manager/runtime_runner.py and ideogram_manager/worker.py and pass T004. Require intended accelerator, CUDA computation, fresh two-way mount challenge, verified VM copies and runtime parity before launching the pinned runner. Enforce separate supervisor deadlines, idle bounds and recovery reserve. Persist receipts, reconcile job identities, recover unverified files and confirm targeted release.

## US3 Watch independently
- [X] T006 [US3] Add regression cases in tests/acceptance/test_terminal_execution.py for FR-005 and FR-006. Every unauthorized read, write and unlisted path fails. Viewer outage changes zero worker actions. Reconnect replays missing events once.
- [X] T007 [US3] Implement FR-005 and FR-006 in ideogram_manager/observer.py and ideogram_manager/__main__.py and pass T006. Emit durable ordered redacted events with progress, method, elapsed and remaining budget, verified saves, review counts, holds, heartbeat and release status. Default to local viewing. Require authenticated expiring per-run authorization and scanned content for optional read-only HTTPS. Restrict previews and revoke access.

## Acceptance
- [X] T008 Independent reviewer reruns specs/004-terminal-execution/quickstart.md after T007 and records SC-001 through SC-003 in .local/004-verification.md.
