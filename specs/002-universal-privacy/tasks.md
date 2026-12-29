# Tasks: Universal privacy and account isolation

**Input**: Design documents from `specs/002-universal-privacy/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`

## Phase 1: Setup

- [X] T001 [P] Create the supported file-type and privacy-category registry in `tools/privacy_scan.py` with explicit revisions and fail-closed unknown-type handling.
- [X] T002 [P] Add deterministic synthetic canary factories and temporary fixture helpers in `tests/conftest.py` without changing live credential or network defaults.
- [X] T003 Record the scanner, profile and observer contract fixtures in `specs/002-universal-privacy/contracts/privacy.md` and link each to the corresponding requirement.

## Phase 2: Foundational

- [X] T004 [P] Define the scan, finding, package, observer and profile-bound run schemas in `ideogram_manager/privacy.py`, citing `data-model.md` for every constrained field.
- [X] T005 [P] Add generic safe finding and diagnostic serialization in `ideogram_manager/storage.py`, ensuring matched private values never enter reports or logs.
- [X] T006 Add the publication-scope manifest and deterministic digest calculation in `tools/privacy_scan.py`, covering tracked files, notebooks, archives, release bundles and image metadata.
- [X] T007 Add contract tests for supported types, unknown-type blocking, deterministic canaries and redacted findings in `tests/contracts/test_privacy.py`.

**Checkpoint**: The scanner and schemas operate on temporary fixtures only, with no
network, Drive, Colab or real credentials.

## Phase 3: User Story 1 - Publish a clean project (Priority: P1)

**Independent Test**: Clean fixtures pass. Every planted token, account, private path,
private URL, archive, notebook and image-metadata canary blocks without exposing its value.

- [X] T008 [P] [US1] Implement recursive text and structured-file scanning for UTF-8, JSON, YAML, TOML, INI, Markdown, Python and shell in `tools/privacy_scan.py`.
- [X] T009 [P] [US1] Implement notebook source, outputs, metadata and attachments scanning in `tools/privacy_scan.py` and `tests/contracts/test_privacy.py`.
- [X] T010 [P] [US1] Implement safe ZIP and TAR member scanning with traversal, symlink, size and unknown-member holds in `tools/privacy_scan.py`.
- [X] T011 [P] [US1] Implement common image metadata scanning and stripping test fixtures in `tools/privacy_scan.py` and `tests/contracts/test_privacy.py`.
- [X] T012 [US1] Add staged-tree, outgoing-diff and release-bundle gates in `tools/privacy_scan.py` with file-and-category-only reports.
- [X] T013 [US1] Add publication acceptance coverage for tracked ignored secrets, Git history references and unknown file types in `tests/acceptance/test_privacy_boundaries.py`.

**Checkpoint**: Publication is blocked on any supported synthetic canary or unknown
scope, and clean sanitized fixtures pass.

## Phase 4: User Story 2 - Use an isolated personal profile (Priority: P1)

**Independent Test**: Two profiles with identical aliases complete 20 cross-profile
attempts with zero unauthorized reads, writes, resumes, grant reuse, session attachment
or viewer access.

- [X] T014 [P] [US2] Add an opaque profile and destination binding model in `ideogram_manager/privacy.py` and `ideogram_manager/profiles.py` without storing account identifiers in public state.
- [X] T015 [P] [US2] Bind inventory and reader operations to profile and destination identity in `ideogram_manager/inventory.py` and `ideogram_manager/adapters/rclone.py`.
- [X] T016 [US2] Add missing-profile and stale-profile refusal checks before transfer or allocation in `ideogram_manager/staging.py` and `ideogram_manager/local.py`.
- [X] T017 [US2] Add the deterministic 20-operation profile isolation matrix in `tests/contracts/test_profiles.py` and `tests/acceptance/test_privacy_boundaries.py`.
- [X] T018 [US2] Verify profile switching, duplicate aliases, resume, grant, session and result ownership with no cross-profile state changes in `tests/acceptance/test_privacy_boundaries.py`.

**Checkpoint**: Fresh checkout stops before side effects without profile configuration,
and isolated profiles cannot address each other's state.

## Phase 5: User Story 3 - Keep local and remote credentials separate (Priority: P1)

**Independent Test**: A synthetic remote package contains only approved artifacts and a
sanitized manifest, and a remote fixture verifies a fresh destination challenge.

- [X] T019 [P] [US3] Define package allowlist and credential-deny rules for rclone config, OAuth tokens, account data, profile files and private paths in `ideogram_manager/privacy.py`.
- [X] T020 [US3] Enforce package inspection and manifest binding before remote execution in `ideogram_manager/staging.py` and `ideogram_manager/adapters/colab.py`.
- [X] T021 [US3] Add local-to-remote package boundary tests proving local rclone credentials and Colab CLI credential material never transfer in `tests/contracts/test_privacy.py`.
- [X] T022 [US3] Add fresh Drive challenge and independent readback fixtures to `tests/acceptance/test_privacy_boundaries.py` without contacting Drive.
- [X] T023 [US3] Document approved local and provider credential storage boundaries in `specs/002-universal-privacy/contracts/privacy.md` and `docs/colab-execution-plan.md` only if the existing text is incomplete.

**Checkpoint**: Package and remote fixtures reject credential material and mismatched
destinations before any simulated execution.

## Phase 6: User Story 4 - Observe a run safely (Priority: P2)

**Independent Test**: Only an authenticated, unexpired, run-scoped redacted status view
works. Writes, unrelated runs, unlisted paths and expired tokens fail.

- [X] T024 [P] [US4] Define observer grant scope, expiry and token-digest persistence in `ideogram_manager/privacy.py` and `ideogram_manager/api.py`.
- [X] T025 [US4] Implement count-only redacted observer responses and deny write methods, unrelated runs and unlisted paths in `ideogram_manager/api.py`.
- [X] T026 [US4] Add observer authentication, expiry, cross-run denial and failure-isolation tests in `tests/contracts/test_privacy.py` and `tests/acceptance/test_privacy_boundaries.py`.

**Checkpoint**: Observer failure cannot change worker state, and no observer response
contains credentials, private paths or account identifiers.

## Phase 7: Polish and independent verification

- [X] T027 [P] Add fresh-checkout and release-scan instructions to `specs/002-universal-privacy/quickstart.md` and the requirements checklist.
- [X] T028 Run the full offline project suite and privacy quickstart, recording command output and scanner revision in `.local/002-privacy-verification.md`.
- [X] T029 Have an independent reviewer run Spec Kit analyze against `spec.md`, `plan.md`, `contracts/` and `tasks.md`, then record unresolved gaps in `.local/002-analysis.md` without editing implementation files.

## Dependencies and execution order

- Setup T001–T003 can proceed in parallel.
- Foundational T004–T007 depend on setup and block user stories.
- US1 and US2 can proceed in parallel after T007.
- US3 depends on T014–T016 and the package contract.
- US4 can begin after T004 and the observer contract, independently of package work.
- T027–T029 depend on all intended stories and remain offline.

## Implementation strategy

Deliver US1 as the MVP because it protects publication for every future feature. Add US2
before any multi-user or hosted work. Add US3 before remote execution. Add US4 only with
the same privacy gates and keep local status as the default. No task authorizes real
credentials, network, Drive, Colab, GPU allocation or publication.

## Verification mapping

Each task requires the following evidence in addition to its named files. Record the test IDs and outcome per task in `.local/002-privacy-verification.md`.

| Tasks | Evidence |
|---|---|
| T001–T003 | Compare the registry and deterministic fixture outputs to contracts/privacy.md, including unknown-type refusal |
| T004–T007 | tests/contracts/test_privacy.py and tests/contracts/test_privacy_schemas.py prove schema rejection, safe reporting and repeatable scope digests |
| T008–T013 | tests/contracts/test_privacy.py and tests/acceptance/test_privacy_boundaries.py prove clean acceptance, canary rejection, crash recovery and complete release scope |
| T014–T018 | tests/acceptance/test_privacy_boundaries.py proves all 20 denied operations and missing-profile refusal |
| T019–T023 | tests/contracts/test_privacy.py and tests/acceptance/test_privacy_boundaries.py prove package isolation and challenge mismatch refusal |
| T024–T026 | tests/acceptance/test_privacy_boundaries.py proves observer expiry, refusal and unchanged release |
| T027–T029 | Reproduce quickstart.md from clean synthetic fixtures, attach suite counts and independent gap disposition in .local/002-analysis.md |
