# Privacy contracts

## Publication scan

- Input is an explicit root or release bundle and a pinned scanner revision.
- Output is `passed`, `blocked` or `held`, with file-scoped categories and no matched
  private values.
- Unknown file types, unreadable members and scanner errors hold or block publication.
- A scan never edits the source tree.
- The supported fixture registry includes text, structured files, notebooks, common image
  formats and archives. Notebook attachments are decoded only from the declared image
  MIME allowlist. Unknown encodings are held.
- Archive fixtures use bounded member count, per-member size, cumulative expanded size,
  nested depth, path and link checks. Nested archives are scanned under the same budget.
- Image fixtures cover EXIF, XMP and format metadata. Metadata-bearing images are held
  until sanitized rather than treated as clean.
- A deterministic Git-history fixture scans a fixed ordered revision set. A release
  fixture scans the exact packaged member set. Neither fixture contacts a remote.

## Profile binding

- Every inventory, run, grant, session and observer request carries one profile binding.
- Equal aliases do not establish equal ownership.
- Missing or stale profile configuration refuses before transfer or allocation.
- Cross-profile access returns a generic refusal without revealing the other profile.

## Remote package

- Package includes approved artifacts and a sanitized manifest only.
- Local rclone configuration, OAuth tokens, account identifiers and local profile files
  are forbidden members.
- Remote use requires manifest match, destination challenge and independent readback.

## Observer

- Observer tokens are run-scoped, expiring and stored as digests in private state.
- Only redacted status and explicitly permitted previews are readable.
- All write methods, unlisted paths, expired tokens and unrelated runs are refused.
- Observer failure cannot change worker execution or release state.

## Fixture registry

T003 uses temporary synthetic inputs only. FR-001–004 and FR-014–015 use a clean tree and one planted canary per format. The former must pass and the latter must block without disclosing values. UTF-8 suffixes are txt, md, rst, py, sh, bash, json, yaml, yml, toml, ini, cfg, html, css, js, ts, lock, csv, sha256 and manifest. Inspect ipynb as structured JSON including attachments. Accept only base64 image/png, image/jpeg, image/gif, image/webp and image/svg+xml attachments. Scan decoded SVG as UTF-8. Standalone images are png, jpg, jpeg, webp, bmp, gif, tif and tiff. Archives are zip and tar including compressed tar with gz, tgz, bz2 or xz suffixes. Hold unknown formats and invalid content.

A scanner crash, unreadable member, missing manifest or partial publication invalidates approval for the entire candidate. Keep incomplete artifacts private. Require a complete fresh scan of the final immutable scope before any release, even after restart.

For FR-005–007 and SC-003 use two isolated temporary profiles with equal aliases and distinct destinations. Cases 01–10 use A attempting access to B. Cases 11–20 reverse those roles in the same order. Snapshot both profiles before each case and require generic denial, unchanged protected state and zero external calls.

| A to B | B to A | Attempt |
|---|---|---|
|01|11|Inventory read|
|02|12|Reader acquisition|
|03|13|Stage write|
|04|14|Run read|
|05|15|Resume|
|06|16|Grant reuse|
|07|17|Session attachment|
|08|18|Result read|
|09|19|Viewer access|
|10|20|Allocation|

For FR-008–010 and FR-013, inject one local credential into an otherwise valid package. Expect refusal before transfer. For FR-011–012 compare the same fake run with a valid count-only viewer, expired viewer and disconnected viewer. Require identical completion and release events and zero unauthorized reads.
