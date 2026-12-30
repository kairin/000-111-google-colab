# Feature Specification: Universal privacy and account isolation

**Feature Branch**: `002-universal-privacy`

**Created**: 2026-12-17

**Status**: Draft

**Input**: Project-wide requirement that public source and releases contain no personal
information or credentials, while each user keeps local rclone and cloud authorization
private and isolated.

## User Scenarios & Testing

### User Story 1 - Publish a clean project (Priority: P1)

As a maintainer, I want publication checks to detect credentials, personal information
and private artifacts before they enter the public repository or release.

**Why this priority**: A public leak can affect every user and cannot be safely repaired
by an ignore rule alone.

**Independent Test**: Run the publication checks against clean fixtures and fixtures with
synthetic credentials, account identifiers, private paths, notebook outputs, archive
members and image metadata. Clean fixtures pass and every planted private value blocks
publication without printing the value.

**Acceptance Scenarios**:

1. **Given** a clean source tree and sanitized notebook, **When** a release check runs,
   **Then** it passes and reports no private findings.
2. **Given** a synthetic token in a tracked notebook output, archive member or image
   metadata, **When** a release check runs, **Then** publication is blocked and the
   report identifies only the file and finding category.
3. **Given** an ignored credential file already tracked by Git, **When** a release check
   runs, **Then** the check still blocks publication.

### User Story 2 - Use an isolated personal profile (Priority: P1)

As a user, I want to configure my own Drive destination and local rclone profile without
depending on a maintainer account or exposing another user's data.

**Why this priority**: Shared aliases and reusable workflows must not cross account or
profile boundaries.

**Independent Test**: Run two synthetic profiles with identical logical aliases and
separate fake storage roots. Verify that each profile can use its own staged inventory,
run history, grant and viewer token, while cross-profile access is refused.

**Acceptance Scenarios**:

1. **Given** a fresh checkout without a local profile, **When** preparation starts,
   **Then** it explains the missing configuration and stops before transfer or runtime
   allocation.
2. **Given** two profiles with the same alias but different roots, **When** profile A
   requests profile B's inventory, results, session or viewer, **Then** access is refused.
3. **Given** profile A has a valid staged manifest, **When** profile B runs preparation,
   **Then** profile B must independently verify its own destination and cannot reuse A's
   grant or session.

### User Story 3 - Keep local and remote credentials separate (Priority: P1)

As an operator, I want local rclone to stage files and the remote runtime to use its own
authorized Drive mount without transferring local credentials.

**Why this priority**: A remote runtime must not become a copy of the local account's
credential store.

**Independent Test**: Build a synthetic preparation package containing a manifest and
staged artifacts, then inspect the package and remote environment fixture for local
rclone configuration, OAuth tokens, account names and private paths.

**Acceptance Scenarios**:

1. **Given** local rclone has access to the approved destination, **When** preparation
   stages a package, **Then** only approved artifacts and a sanitized manifest are sent.
2. **Given** the remote mount is present, **When** the runner verifies it, **Then** it
   proves the approved destination with a fresh challenge and independent readback.
3. **Given** a local credential or profile file is requested as a package input, **When**
   the package is built, **Then** preparation refuses the package.

### User Story 4 - Observe a run safely (Priority: P2)

As an operator, I want optional progress viewing without exposing controls, credentials
or private files.

**Why this priority**: Monitoring is useful, but it must not weaken the privacy boundary.

**Independent Test**: Exercise a synthetic observer with authentication, expiry, allowed
paths and generated status events. Verify that read-only access works and all write,
unlisted-path, expired-token and unauthenticated requests fail.

**Acceptance Scenarios**:

1. **Given** an active observer token, **When** a permitted status request is made,
   **Then** only the configured redacted status is returned.
2. **Given** an expired or missing token, **When** any observer request is made, **Then**
   it is refused.
3. **Given** the observer process fails, **When** a run is active, **Then** the run
   continues and the terminal reports the viewer failure.

### Edge Cases

- A notebook contains a secret in output, metadata, attachments or a compressed member.
- An image contains EXIF account or location metadata.
- A private URL or Drive identifier appears in an error, receipt, filename or log.
- A user changes profiles while a previous session or viewer token is still active.
- A credential expires after local preparation but before remote execution.
- A release contains a file type unknown to the privacy classifier.
- A crash occurs after staging but before the manifest is published.

## Requirements

### Functional Requirements

- **FR-001**: The project MUST provide a publication check covering tracked files,
  staged changes, notebook source and outputs, notebook metadata and attachments,
  archive members, release bundles and image metadata.
- **FR-002**: The publication check MUST detect synthetic and configured patterns for
  OAuth tokens, provider tokens, rclone configuration, API keys, passwords, account
  names, email addresses, private paths, private URLs, Drive identifiers and session
  links.
- **FR-003**: The publication check MUST fail closed for unknown or unscanned file types
  and MUST identify the file and category without printing the private value.
- **FR-004**: Ignore rules MUST NOT be treated as proof that tracked files, Git history,
  notebook outputs or release contents are safe.
- **FR-005**: A fresh checkout MUST work without a maintainer profile, account or storage
  mapping. Missing user configuration MUST stop preparation before transfer or runtime
  allocation.
- **FR-006**: Each profile MUST bind an authorized storage destination, run history,
  grants, sessions and viewer access to an unambiguous private profile identity.
- **FR-007**: Identical logical aliases across profiles MUST NOT permit cross-profile
  reads, writes, resumes, viewer access, grant reuse or session attachment.
- **FR-008**: Local rclone credentials, OAuth tokens, account identifiers and private
  profile files MUST remain on the local host and MUST NOT enter a remote package,
  notebook, diagnostic, release or public report.
- **FR-009**: Remote execution MUST verify its authorized Drive destination with a fresh
  challenge and independent readback before using staged inputs or writing results.
- **FR-010**: The system MUST use sanitized logical identifiers in shared diagnostics and
  MUST keep private mappings in local state with restrictive permissions.
- **FR-011**: Optional progress viewing MUST default to local status or count-only data,
  require expiring authentication when enabled remotely and expose no write controls,
  credentials, unlisted paths or unrelated runs.
- **FR-012**: Viewer failure, disconnect or expiry MUST NOT stop an active run or grant
  access to another run.
- **FR-013**: Private originals, references, generated images, training records, logs,
  receipts and run history MUST remain outside public source, diagnostics and releases
  unless explicitly sanitized and authorized.
- **FR-014**: The system MUST provide synthetic canaries proving that each publication,
  profile-isolation and credential-boundary check can fail when a private value is
  introduced.
- **FR-015**: Evidence MUST record the check version, scanned scope, file revision and
  result category without retaining the detected private value.

## Success Criteria

- **SC-001**: A clean fixture tree, notebook set, archive and release bundle passes with
  zero privacy findings.
- **SC-002**: Every planted synthetic canary across the supported private-data classes
  blocks publication with no canary value present in the report.
- **SC-003**: Two isolated profiles with identical aliases produce zero cross-profile
  reads, writes, grant reuse, session attachment or viewer access across at least 20
  attempted operations.
- **SC-004**: A package inspection finds zero local credential or account files in every
  approved remote package fixture.
- **SC-005**: Missing profile configuration blocks before any transfer or allocation in
  100% of tested fresh-checkout runs.
- **SC-006**: The observer refuses 100% of unauthenticated, expired, write-method and
  unlisted-path requests while allowing only the configured redacted status view.
- **SC-007**: A viewer failure leaves the run's completion and release result unchanged
  in all recovery fixtures.
- **SC-008**: A sanitized fresh checkout can prepare synthetic fixtures without any
  maintainer account, personal path, private image or secret.

## Key Entities

- **Profile**: A user's private configuration and authorized storage identity.
- **Publication scan**: A versioned scan of a source, staged tree or release scope.
- **Finding**: A file-scoped private-data category and redacted location.
- **Remote package**: The verified manifest and artifacts sent to a remote runtime.
- **Observer grant**: An expiring, read-only permission for one run's redacted status.
- **Profile-bound run**: A run whose inventory, grants, session and outputs belong to one
  profile and cannot be addressed through another profile's aliases.

## Assumptions

- Users configure their own authorized rclone remote outside the repository.
- The remote runtime uses its own approved Drive authorization or mount mechanism.
- Privacy checks run before publication and before any hosted allocation.
- Real credentials, personal images and live Drive or Colab access are excluded from
  offline acceptance tests.
- Historical archives remain subject to the same publication scan before release.

## Out of Scope

- Rotating or revoking real credentials.
- Cleaning an already published Git history without an explicit incident procedure.
- Choosing a cloud provider or implementing a new identity provider.
- Evaluating image quality or model compatibility.
