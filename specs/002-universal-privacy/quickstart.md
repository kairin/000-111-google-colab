# Offline privacy validation

These checks use only synthetic files and temporary private roots. They do not access
Google Drive, Colab, a network, a GPU or real credentials.

## Publication scan

1. Create a clean synthetic tree containing source files, a notebook without outputs,
   an archive and an image without metadata.
2. Run the scanner with the repository's configured offline command.
3. Confirm the scan passes and the report contains no private values.
4. Plant one synthetic token, OAuth field, rclone section, email, private path, Drive ID,
   archive member, notebook output and image metadata value at a time.
5. Confirm every scan blocks and reports only the file and category.

## Profile isolation

1. Create two private roots and profiles with the same logical aliases.
2. Stage separate synthetic manifests and results.
3. Attempt cross-profile inventory, result, grant, session and observer access.
4. Confirm every attempt is refused and neither profile's state changes.
5. Remove profile configuration and confirm preparation stops before transfer or runtime
   allocation.

## Local-to-remote package boundary

1. Build a synthetic package from local staged artifacts.
2. Inspect every member and manifest field.
3. Confirm no rclone config, OAuth token, account name, private path or local profile is
   present.
4. Verify a remote fixture accepts only the manifest and artifacts, then performs a
   fresh challenge and readback before use.

## Observer boundary

1. Start a fake run and issue a scoped observer grant.
2. Confirm permitted status reads return redacted counts only.
3. Confirm missing, expired, write-method, unrelated-run and unlisted-path requests are
   refused.
4. Fail the observer and verify the worker result remains unchanged.

## Reproduce from a fresh checkout

Use an isolated Python 3.12 environment with the locked dependencies already
cached. Leave provider credentials and profile configuration absent. Run
`uv sync --offline --frozen` then `.venv/bin/python -B -m pytest tests -q -p no:cacheprovider`.
For a synthetic tree use `.venv/bin/python tools/privacy_scan.py "$FIXTURE_ROOT"`.
Use a metadata-free image for the passing fixture.

For a local release rehearsal use a disposable synthetic Git checkout with a
committed baseline and a candidate archive beneath its root. Run
`.venv/bin/python tools/privacy_scan.py "$FIXTURE_ROOT" --publication --outgoing HEAD --release candidate.zip`.
Check that the index, history and archive are each inspected. Treat nonzero exit,
missing results or changed digests as a hold. Never upload the rehearsal bundle.
Keep diagnostics private. A clean synthetic run says nothing about real history.
