# Phase 9 offline acceptance · 2026-12-15

This record covers the review corrections in [tasks.md](tasks.md). It does not certify hosted execution or complete T060.

The reviewed base is 13dc6be23ff2bbcf2d042c60bc7daf5d62a0cca0 with uncommitted changes. The repaired Python and test tree fingerprint is `59ef38856db5bc05160409cbc30dcbb0baaed35ef9c91aa5515205c6fbee72f8`. Reproduce it from the repository root with the following command.

~~~bash
find ideogram_manager tools tests -name '*.py' -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum
~~~

## Findings and evidence

| Requirement | Reproduced behavior | Offline result |
| --- | --- | --- |
| FR-024 · T061, T064, T068 | Two names shared identical Drive bytes. Updating one bypassed the other reader. The manager also displayed historical success after snapshot invalidation. | Reader protection covers either replacement direction. A single publisher per manager workspace protects the interval between durable invalidation and external promotion. Failed promotion leaves prior readiness stale. The operator view checks the run, attempt and plan digest while preserving history. |
| FR-025 · T062, T065 | A graph loading another photo passed role-only registration. | Every selected photo and reference must match a registered LoadImage binding. Loopback byte count and SHA-256 checks precede prompt submission and memory deferral. Staged identities must agree. Tests include wrong bytes, missing bindings, alternative Drive locations, a held result and a receipt bound to the attempt, selection and plan. |
| FR-026 · T063, T066 | A history or receipt array containing an empty object raised KeyError. | Each now returns a reasoned hold with empty dispatch lists. Mixed valid and malformed inspections cannot trigger partial retries. Journal import rejects malformed rows before storage. Duplicate valid callbacks remain idempotent. |
| SC-009 · T069 | A reviewer questioned two equal observations of elapsed time. | Repeated observations of a shared clock are valid. The controlled clock permits admission before the original deadline and blocks it at and after expiry. Reopening a session preserves the deadline and reserve. No cumulative-budget defect was established. |

## Verification

- `.venv/bin/python -B -m pytest -p no:cacheprovider tests -q --tb=short` passed 373 tests. One live local edit was deselected. Starlette emitted one test-client deprecation warning.
- The focused inventory suite passed 27 tests. The manager and ComfyUI acceptance suites passed 24. Controls, runtime, resume and journal passed 159. These are subsets of the full suite.
- Independent read-only reviewers checked the alias, selection and recovery paths. The integration pass included additional malformed dispatch inputs. The browser smoke run logged in to an isolated loopback workspace and completed a fixture dry run. The generated notebook matched a clean rebuild byte for byte.
- `ruff check ideogram_manager tests tools` and `git diff --check` passed. The workspace baseline reported no failures but counted zero tracked Python files. Explicit Ruff and pytest checks covered the untracked implementation.

## Remaining boundaries

Tests used synthetic storage, inputs, clocks and CLI responses. No real Drive writes, GPU inference, Spark transmission, provider download or paid session was requested. Independent managers using separate local workspaces do not share a publisher lock. Preflight cannot freeze a ComfyUI input folder controlled by another process. Live deadline enforcement, Spark provenance, uncertain delivery, cross-device receipts and hosted recovery still require separate integration evidence. Keep paid controls disabled.

## Integrated offline rehearsal

On 2026-12-18 the local suite passed 667 tests with two live checks deselected and one Starlette test-client deprecation warning. Reproduce from the repository root with the locked environment.

~~~bash
.venv/bin/python -B -m pytest tests -p no:cacheprovider -q --tb=short
ruff check ideogram_manager tests tools
git diff --check
~~~

The shared workspace baseline passed for tracked files. The explicit Ruff and pytest runs included new files. The prior Phase 9 fingerprint describes the earlier checkpoint only.

The [operator rehearsal](../../docs/manager-operations.md#rehearse-a-complete-batch-offline) uses Papermill and nbclient locally. The first run recorded one synthetic allocation, two initial items, two follow-ups, four verified fixture outputs, their inventory and a confirmed simulated stop. Replay returned the same outcome and zero allocations. A lost launch response prevented another launch. Held delivery and unknown release remained distinguishable on replay. A separate inspection reconciled seven verified items and submitted exactly the thirteen remaining prompts once.

| Scope | Evidence and limits |
|---|---|
| Privacy and profiles | Synthetic canaries, isolated export and 20 two-way access cases. Only fixture accounts and local files were used. |
| Staging and parity | Cold, unchanged and changed transfers, independent byte readback, protected aliases, no runtime downloads and VM-only resolution. Reviewed source and model changes invalidate dependent evidence. Rollback preserves active attempts. |
| Runtime and recovery | Fake CLI and clock, dual mount challenges, synthetic calculation, verified output recovery, offline retry, bounded keep-alive and release. The observer ran in process. |
| Home Distributed | Six-item scheduling, limits, held decisions, cache dependencies and fresh encoding fallback. No physical device performance conclusion. |
| Dataset and evaluation | Synthetic intake, restart, sealed evidence, permission withdrawal, split isolation and nine comparison rows per eligible fixture region. Placement and donor identity are evaluated separately. |

T033 retains the hosted notebook guard. T044 has a simulated trial protocol and an explicitly skipped live entrypoint. T075 needs real private HTTPS deployment evidence. T077 needs actual credential-separated transport and release review. The offline checks do not establish publication clearance, real Drive persistence, CLI account readiness, GPU computation, Spark placement, the four-arm benchmark or real-image quality. The synthetic workflow uses injected services and fixed approvals. Production paid execution remains disabled.
