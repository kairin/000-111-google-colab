# 001 independent baseline audit

18 December 2026 · Verification team · Reconciliation of the [original checklist](../specs/001-prepare-ideogram-runs/tasks.md) against the [constitution](../.specify/memory/constitution.md) and [delivery order](spec-kit-delivery.md).

The working tree at `1d274d2` included concurrent profile, storage, fixture and privacy changes and the expanded task list. This result applies to that checkout. Run `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest tests -p no:cacheprovider -q --tb=no` from the project root. The offline suite returned **403 passed, one live case deselected, one warning**. No hosted, physical storage, image quality or real hardware acceptance is implied.

Verified means the specified baseline behavior has source or synthetic evidence. Stale means the earlier behavior needs revision under current requirements. Unproven means evidence for the complete claim is missing. Test names below refer to modules in tests/contracts or tests/acceptance. Manager paths are relative to ideogram_manager.

## Checked items

| ID | Verdict | Evidence and boundary |
|---|---|---|
| T001 | Verified | pyproject.toml and uv.lock specify Python 3.12 and notebook, API and test dependencies. The environment ran the suite. |
| T002 | Verified | Both package initializers are present. Offline collection imports manager and adapter modules without allocating a runtime. |
| T003 | Verified | tests/conftest.py provides a clock, isolated roots, synthetic credentials and offline guards. |
| T004 | Verified | [Development guide](manager-development.md) covers isolated setup and the nine cases in test_ideogram_notebook.py. |
| T005 | Verified | test_manager_core covers identity, origin, safe errors, replay and conflict. |
| T006 | Verified | test_journal exercises lease, ordering, replay and conflicting receipt cases. |
| T007 | Verified | profiles.py and test_profiles cover validated profiles and immutable identity. Repeat isolation checks under 002. |
| T008 | Verified | storage.py and test_storage exercise private paths and safe persistence. Universal archive privacy remains separate. |
| T009 | Verified | journal.py and test_journal cover transactional leases, ordered import and receipt rejection. |
| T010 | Verified | worker.py and test_journal cover cancellation and deadline enforcement for local operations. Remote ownership remains open. |
| T011 | Verified | api.py and test_manager_core cover authenticated local lifecycle and durable request conflict handling. |
| T012 | Verified | test_local_runs covers allowed actions, unregistered requests and snapshot status. |
| T013 | Verified | test_local_proof parametrizes ten offline rehearsals and exercises tampered injection, partial evidence and local refusal of hosted execution. |
| T014 | Verified | test_inventory covers incremental publication, corrupt copies, collisions and interrupted replacement. |
| T015 | Verified | inventory.py and test_inventory preserve readers and invalidate stale snapshots during replacement. |
| T016 | Verified | tools/build_ideogram.py, notebooks/ideogram.ipynb and test_ideogram_notebook provide chapter and injection checks. |
| T017 | Verified | adapters/providers.py and test_inventory cover authorization, missing tooling, pinned versions and reuse with fakes. |
| T018 | Stale | adapters/rclone.py accepts an explicit root and prefers a reported digest. Independent readback on every required publication needs 003. |
| T019 | Stale | staging.py can publish planned downloads. Such a receipt cannot certify complete staging for allocation. |
| T020 | Verified | notebook.py and test_local_proof exercise injected-copy execution and rejection of changed cells. |
| T021 | Verified | test_comfyui checks graph bindings, output reopening, measured hardware deferral and software failure using fixtures. |
| T022 | Verified | local.py, worker.py and test_manager_flow exercise local actions. T019 limits what Prepare proves. |
| T023 | Stale | ui/readiness.html and test_local_runs support readiness. Separate interactive controls from the optional read-only observer under T075. |
| T038 | Verified | test_resume covers stale evidence, malformed observations and replay admission. Full reconnect remains open. |
| T045 | Verified | test_devices separates encoder and vision discovery, disallows unregistered addresses and checks disconnect behavior. |
| T047 | Verified | adapters/spark.py and test_devices check model capabilities and stale observations using synthetic routes only. |
| T052 | Verified | test_precomputed rejects damaged, incompatible and improperly bound packages. |
| T055 | Verified | compatibility.py and test_precomputed cover tensor checks and fixed-seed review requirements. |
| T056 | Verified | packages.py and test_precomputed cover sealed round trip and manager pin resistance to rewritten receipts. |
| T061 | Verified | test_inventory covers shared aliases, crash invalidation, reverse updates and reader contention. |
| T062 | Verified | test_comfyui and test_manager_flow reject mismatched selected and graph-loaded images. |
| T063 | Verified | test_resume rejects malformed history and receipts without dispatch. |
| T064 | Verified | inventory.py, staging.py and test_inventory enforce alias locks and stale dependent snapshots in the local manager. |
| T065 | Verified | local.py and adapters/comfyui.py check selected input identity before submission. |
| T066 | Verified | resume.py validates observations before indexing. test_resume covers non-mappings and invalid deadlines. |
| T067 | Unproven | [Prior matrix](../specs/001-prepare-ideogram-runs/acceptance.md) and current regressions support the three repairs. Its explicit T060 dependency is still open. Preserve the earlier evidence and rerun integrated verification. |
| T068 | Verified | test_local_runs checks current snapshot identity while historical readiness remains available. |
| T069 | Verified | test_controls, test_runtime and test_resume cover budget boundaries and persisted deadlines after restart. |

## State inherited by dependent teams

* **Manifest.** [Weight inventory](ideogram-models.json) has 10 records totaling 44,351,837,202 bytes. Its SHA-256 is `d2339efe257444221ea4ac935a4b6fda0e6b3cb5f092a369593035bd9c6d10c8`. The encoder record contains a legacy NAS-labelled location. Treat it as historical metadata. Require a portable approved mapping and reject NAS resolution. This inventory alone cannot establish complete graph, source, environment or input coverage.
* **Resolver.** Local staging validates registered entries, reuses matching aliases and protects active readers. A common resolver for all VM scripts remains unproven. Storage and workflow must test missing dependencies, changed bytes, same-name substitutions and verified VM reuse with zero provider transfers. Keep the separate character-batch policy isolated.
* **Receipts.** staging._publish writes the schema v1 manifest then a receipt binding run, attempt, plan digest and manifest checksum, then records the local snapshot. A crash between remote publication and local commit requires reconciliation. local.py checks the local job and attempt digest before journal import. Require independent readback, matching current snapshot and no deferred entries before allocation. An output receipt must independently attest to each reopened result.

## Open work by accountable owner

| Original IDs | Owner and next evidence |
|---|---|
| T024–T030 | 004 runtime with queue and file owners. Prove grants, named-session ownership, mount challenge, recursive task identity and closed-file accounting. |
| T031–T037 | 004 runtime integrates 003 storage and 005 workflow. Prove refresh, resource checks, runner, reviewed dispatch, persistence, deadlines and controls with a fake CLI. |
| T039–T043 | Recovery lead under 004. Reconcile partial batches, ambiguous history, fallback downloads and release before retry. |
| T044 | Independent verification. Build an opt-in trial harness and keep hosted execution pending authorization. |
| T046, T048–T051 | Distributed execution team. Prove bounded reservations, provenance, restart and matched performance evidence. |
| T053–T054, T057 | Cache team. Isolate dependency keys and reject incompatible reuse before sampling. |
| T058, T077 | 002 privacy. Verify two profiles, synthetic leaks, archive review and publication boundaries. |
| T059 | Manager documentation owner. Align operator guidance with terminal execution, observer isolation and recovery. |
| T060, T076 | Independent verification. Run shared quality checks and integrated synthetic matrix, revisit T067 and report live gates separately. |
| T070 | 005 workflow and release. Pin schemas and methods, invalidate affected evidence and prove rollback. |
| T071 | 006 data with 003 storage. Verify immutable intake, per-original output seals and restart. |
| T072 | 007 evaluation. Cover compatible methods, explicit exclusions, fixed controls and separate placement and identity verdicts. |
| T073 | 006 review. Prove quarantine, permission checks and training split isolation. |
| T074–T075 | 004 runtime and monitoring. Verify one terminal request, replay, view-only HTTPS, disconnect survival and owned release. |

The coordinator can review this baseline independently of hosted trials. Recheck the three stale items and T067 during integration. No checklist or downstream gate was changed by this audit.
