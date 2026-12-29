# One authorized terminal request

Draft · 2026-12-18 · Runtime

## User scenarios and acceptance
### US1 (P1) Start or reconnect
An operator submits a saved authorized profile twice. Both responses identify one durable job.

### US2 (P2) Execute and recover
A worker loses its connection after seven verified items out of twenty. It resumes outstanding work within budget.

### US3 (P3) Watch independently
A viewer disconnects while work continues. Terminal events remain available for replay.

## Requirements
- FR-001 Snapshot complete inputs and estimate variants, disk, transfer, compute and spend. Validate profile, grant, plan, staged inventory, CLI capabilities, account, quota and absolute deadline.
- FR-002 Persist intent under an exclusive local lock. Reconnect only to the exact owned session. Reconcile unknown allocation before any replacement authorization.
- FR-003 Require intended accelerator, CUDA computation, fresh two-way mount challenge, verified VM copies and runtime parity before launching the pinned runner.
- FR-004 Enforce separate supervisor deadlines, idle bounds and recovery reserve. Persist receipts, reconcile job identities, recover unverified files and confirm targeted release.
- FR-005 Emit durable ordered redacted events with progress, method, elapsed and remaining budget, verified saves, review counts, holds, heartbeat and release status.
- FR-006 Default to local viewing. Require authenticated expiring per-run authorization and scanned content for optional read-only HTTPS. Restrict previews and revoke access.

## Clarifications
Follow the [agent contract](../../docs/colab-execution-plan.md#operator-contract). A prepared request needs no browser. Keep actual hosted execution disabled through offline verification. Observer design has no dependency on launch implementation.

## Success criteria
- SC-001 Double start produces exactly one fake allocation. Empty, completed, stale and unresolved requests produce zero new allocations.
- SC-002 Wrong nonce prevents inference. Seven verified items leave thirteen eligible. Fake CLI confirms only the owned session disappears.
- SC-003 Every unauthorized read, write and unlisted path fails. Viewer outage changes zero worker actions. Reconnect replays missing events once.
