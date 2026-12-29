# Data model: Universal privacy and account isolation

## Profile

The private identity that owns storage and execution state.

| Field | Constraint |
|---|---|
| `profile_id` | Opaque, stable within private local state, never a public account identifier |
| `destination_id` | Opaque identity for the authorized Drive destination |
| `rclone_remote_alias` | Local-only mapping, never serialized into remote packages or public reports |
| `config_revision` | Monotonic revision used for stale-plan detection |

## PublicationScan

One deterministic scan over a declared scope.

| Field | Constraint |
|---|---|
| `scan_id` | Opaque local identifier |
| `scope_digest` | Digest of the exact file list and scanner policy |
| `scanner_revision` | Pinned scanner and rule-set revision |
| `status` | `passed`, `blocked` or `held` |
| `findings` | File-scoped category and safe location only, never matched content |

## Finding

| Field | Constraint |
|---|---|
| `relative_path` | Safe path relative to the scanned root, no absolute host path |
| `category` | Controlled category such as `credential`, `account`, `private_path`, `private_url`, `image_metadata` or `unknown_type` |
| `severity` | `block` or `hold` |
| `redacted_locator` | Non-secret location such as notebook cell or archive member |

## RemotePackage

| Field | Constraint |
|---|---|
| `manifest_digest` | Digest of approved file list, revisions, sizes and hashes |
| `artifact_ids` | Profile-independent content IDs only |
| `profile_binding` | Opaque run/profile binding verified locally and remotely |
| `credential_transfer` | Always `false` |

## ObserverGrant

| Field | Constraint |
|---|---|
| `run_id` | One profile-bound run only |
| `token_digest` | Digest only, never the token itself in evidence |
| `scope` | Redacted status and permitted previews only |
| `expires_at` | Required expiry |
| `write_access` | Always `false` |

## ProfileBoundRun

| Field | Constraint |
|---|---|
| `run_id` | Opaque run identity |
| `profile_id` | Exact owning profile |
| `plan_digest` | Immutable approved plan identity |
| `destination_id` | Destination verified before transfer or allocation |
| `grant_id` | Optional until hosted execution, never reusable across profiles |
| `session_id` | Optional runtime identity, owned and run-scoped |
