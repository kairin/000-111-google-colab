# Implementation Plan: Universal privacy and account isolation

**Branch**: `002-universal-privacy` | **Date**: 2026-12-17 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-universal-privacy/spec.md`

## Summary

Add a fail-closed privacy gate around public material, private profile state and the
local-to-remote handoff. Reuse existing private-root, redaction, profile, inventory,
rclone and loopback boundaries. Keep local rclone authorization local and send only an
approved sanitized manifest and artifacts to a remote runtime. Validate offline with
synthetic canaries and isolated profile fixtures.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Existing FastAPI manager, pathlib, nbformat, pytest and
standard-library archive and metadata readers where suitable

**Storage**: Private local filesystem and SQLite manager state, plus synthetic profile
roots in tests

**Testing**: pytest offline fixtures, repository baseline checks and synthetic canaries

**Target Platform**: Linux local manager and authorized Colab runtime boundary

**Project Type**: Local CLI and loopback web service with notebook and remote-runner
artifacts

**Performance Goals**: Scan all declared publication material before release without a
hosted runtime. Refuse missing profile configuration before transfer or allocation.

**Constraints**: Offline validation, fail closed on unknown file types, no real
credentials or personal data in tests, no network, Drive, GPU or paid execution.

**Scale/Scope**: Tracked repository material, notebooks, archives, release bundles,
images and one run-scoped read-only observer per authorized profile.

## Constitution Check

- Privacy and account isolation: PASS. Credentials and personal information remain out
  of public material and profiles do not cross boundaries.
- Local preparation and verified reuse: PASS. rclone remains local and package contents
  are verified before remote use.
- Evidence and testing: PASS. Synthetic canaries, isolated profiles and redacted reports
  provide offline evidence.
- Agent-operated recovery: PASS. Missing configuration, expired authorization and
  observer failure stop or degrade safely without exposing data.
- Spec Kit governance: PASS. This feature remains isolated under its own directory and
  requires independent verification before acceptance.

## Phase 0 and Phase 1 decisions

- The supported scanner registry is explicit and versioned. It covers UTF-8 text,
  JSON/YAML/TOML/INI, Markdown, Python and shell source, notebooks, ZIP/TAR archives,
  common image formats and release manifests. Unknown types are held or blocked.
- Use the exact [fixture matrix and supported formats](contracts/privacy.md#fixture-registry). Test profile switching, traversal and observer writes separately.
- Canaries are deterministic fixed strings generated only in temporary fixtures. Reports
  identify category and safe location, never the canary.
- Historical archives and Git history are scan inputs for publication. No history rewrite
  is performed by this feature.
- Colab CLI credentials remain in approved local or provider credential storage. They
  cannot be included in notebooks, packages, profile JSON, logs or release artifacts.

## Project Structure

```text
ideogram_manager/
├── storage.py
├── profiles.py
├── inventory.py
├── adapters/rclone.py
└── api.py
tools/privacy_scan.py
tests/contracts/test_privacy.py
tests/contracts/test_profiles.py
tests/acceptance/test_privacy_boundaries.py
specs/002-universal-privacy/
├── contracts/
└── checklists/
```

**Structure Decision**: Extend existing manager and test boundaries in place. Add one
small privacy scanner and keep contracts, plans and evidence in this feature directory.
Do not create a second service or move profile state into the public repository.

## Complexity Tracking

No constitution violations. No complexity exception is required.
