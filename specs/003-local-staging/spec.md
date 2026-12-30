# Local staging for a verified run

Draft · 2026-12-18 · Storage team

## User scenarios and acceptance

### US1 (P1) Prepare a complete private release
An operator selects a reviewed release. Given two profiles with identical aliases, switching profiles must require independent authorization and inventory. Missing configuration, an unapproved dependency or insufficient capacity holds before transfer.

### US2 (P2) Transfer the minimum and recover
An operator repeats Prepare after interruption. Given unchanged content, upload no asset bytes. Given a single changed file, replace only that file after readers release it. A crash between promotion and verification must leave readiness held until reconciliation.

### US3 (P3) Consume the staged copy
Given an empty VM and a verified private copy, every script resolves exactly the pinned inventory to disk. A corrupted or missing object cannot become runnable. No provider access is required on a fully staged run.

## Requirements
- FR-001 Bind the snapshot to 002 profile and destination, release, request, plan digest and expected outputs. Reject ambiguous mappings, unsafe paths, NAS and credentials in packages.
- FR-002 Require complete pins for notebooks, runners, nodes, libraries, models, encoders, workflows, inputs and applicable references. Authorize exact missing local acquisitions and reject unsupported locks and the held external bundle.
- FR-003 Build deterministic reviewed source bundles with file manifests. Keep weights separate. Bound extraction, retries and capacity including temporary copies, expanded bytes, scratch, expected outputs and reserve.
- FR-004 Reuse only independently verified content within scope. Copy deltas locally via rclone, preserve unrelated data, reject unmanaged collisions and serialize promotion against readers.
- FR-005 Persist transfer intent, independently read back bytes, reconcile uncertain writes and publish a verified manifest followed by its completion receipt. Invalidate stale readiness and dependent grants. Preserve rollback evidence.
- FR-006 Use the same resolver locally and at each script entry. Check manifest and compatibility, prefer verified VM files then copy verified mounted files to VM and recheck. Hold on unresolved dependencies.
- FR-007 Record bytes by source, operations, extraction and verification duration, peak disk and failures separately from downstream timings.

## Clarifications
The [execution policy](../../docs/colab-execution-plan.md) supersedes runtime-first acquisition. This offline scope holds remote misses. Feature 004 owns the two-way mount challenge and any separately authorized fallback. Feature 005 owns graph parity. One manager workspace serializes writers. Independent workspaces must not concurrently publish to a shared destination.

## Success criteria
- SC-001 Two isolated synthetic roots leak zero assets or grants. A missing profile causes zero transfers.
- SC-002 Cold, unchanged and single-change trials transfer exactly all, zero and one required asset respectively, excluding changed control records.
- SC-003 Every injected interruption yields a verifiable receipt or a hold. Fully staged VM resolution reads zero provider bytes and runs only verified local copies.
