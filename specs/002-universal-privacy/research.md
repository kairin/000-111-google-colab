# Research: Universal privacy and account isolation

## Decisions

### Reuse existing private storage boundaries

`ideogram_manager/storage.py` already provides private roots, safe relative paths,
symlink rejection, atomic writes and diagnostic redaction. Extend those contracts only
where the privacy tests identify a gap. A separate storage system would create a second
place for credentials and private paths to leak.

### Scan content, metadata and release boundaries

The current notebook and storage tests cover selected token patterns and host paths. They
do not recursively inspect notebook outputs, metadata, attachments, archive members,
image metadata, tracked history or release bundles. The scanner contract therefore takes
an explicit scope and fails closed for unknown file types. Reports contain file and
category, never the matched value.

### Bind every operation to a profile

Logical aliases are useful for reuse, but alias equality is not identity. Profile-bound
state must include an authorized destination identity and run-scoped ownership before
inventory, grant, session, result or viewer access is allowed. Two synthetic roots with
identical aliases are the minimum offline isolation fixture.

### Keep local rclone out of remote packages

Local preparation resolves and verifies files through rclone. A remote package contains
only approved artifacts and a sanitized manifest. The remote runtime verifies its own
Drive mount with a fresh challenge and independent readback. No local rclone config,
OAuth token or account metadata crosses that boundary.

### Default observer to local and read-only

The local status view is the default. A remote HTTPS observer is optional, count-only by
default, expiring and run-scoped. It has no write methods or arbitrary paths. Its failure
must not affect the worker. This reduces exposure while preserving the user's requested
visibility when explicitly enabled.

## Constraints resolved

- Validation is local and offline. No real Drive, Colab, network, GPU or credentials are
  used.
- The existing public repository policy applies to all users, maintainers and agents.
- Historical notebooks and archives are scanned before publication rather than assumed
  safe because they are old or ignored.
- Credential expiry, missing profiles and unknown content are held before transfer or
  allocation.

## Open implementation questions

No specification-level clarification remains. Planning must choose the exact scanner
libraries already available in the repository or standard-library alternatives, and
must assign one writer per existing module. Those are implementation choices and require
offline tests, not user decisions.
