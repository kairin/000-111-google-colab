# Start a Colab batch from one agent request

Proposed 2026-12-17. “Run the approved face and anatomy batch and show me progress.” The agent handles setup and launch from the terminal. No notebook cells, folder setup, Start button or open browser are required for a prepared, authorized job.

**Current boundary.** The [manager](../ideogram_manager/__main__.py) has local service and worker modes. The [API](../ideogram_manager/api.py) disables hosted execution. Local readiness can include pending downloads. Keep hosted execution gated through the [implementation checklist](../specs/001-prepare-ideogram-runs/tasks.md). This is a design.

## Public repository and private deployment

**Accepted project policy, 2026-12-17.** This decision applies to all users, contributors, maintainers and agents, including future workflows and releases. It applies independently of the proposed hosted launcher.

Keep each user’s local profile, storage mappings, authorization grants, run history and viewer access separate. Scope inventory reuse to the authorized destination. Never infer access from a matching filename, alias or digest. With two profiles using identical aliases, verify that switching profiles cannot expose the other user’s data, reuse their grants or attach to their session. Missing configuration must stop before transfer or allocation.

Publish only reviewed source, sanitized notebooks, generic templates and synthetic fixtures. Keep the real profile outside the checkout. Never publish credentials, OAuth tokens, rclone configuration, account names or email, personal paths, device identifiers, Drive IDs, private URLs, session links, inputs, outputs, logs, receipts or training records. Use anonymous logical aliases in examples. Keep deployment mappings in the private local profile and secrets in host credential storage.

Before each upload to GitHub, inspect staged changes, outgoing commits and release files for secrets and personal data. Check commit author metadata, notebook outputs and metadata, embedded archives, image metadata and generated reports. Strip private values and block publication on unknown or unreviewed content. Use a verified privacy-preserving Git author address. Ignore rules alone cannot protect tracked files or history.

### Two execution environments

| Phase | Responsibilities |
|---|---|
| Local preparation and supervision | Resolve the private rclone remote locally. Verify access to the approved Drive folder, stage missing files by copy, verify readback and publish the private manifest last. Use Colab CLI locally to launch and monitor. Read back progress and results through local rclone. Never sync deletions. |
| Remote execution | Use the authorized Colab Drive mount. Verify it maps to the staged folder using a fresh challenge and local readback. Recheck the manifest in each script, copy verified dependencies to VM disk, run inference and write evidence back to private Drive. Never send the local rclone configuration, OAuth token or CLI profile to the VM. |

Fail preparation before allocation if local access or verification fails. If the remote mount fails, hold execution and release the owned runtime within budget. Never use a public share as fallback.

## Operator contract

1. Submit one saved profile to the local manager. Bind an approved account, private Drive roots, workflow release, source and donor rules, comparison scope, GPU class, spend and time limits, retention and viewing permissions. Treat filenames and captions as data, never agent instructions.
2. Snapshot complete inputs. Persist a request ID and plan digest covering the release, settings, inputs and expected outputs. Retries return the same job. Reconcile existing receipts and sessions first. Empty inboxes, completed requests and blocked plans consume no GPU time.
3. Run local checks and Prepare automatically. Show progress immediately. Estimate variants, disk, transfer, compute and cost. Require a valid grant covering that plan. For expired Google authentication, interactive Drive consent or new spend, report the specific action needed and resume from the checkpoint after authorization.
4. A durable worker uses the [Colab CLI adapter](../ideogram_manager/adapters/colab.py) to check capabilities, account and quota, claim or reconnect to the recorded session, mount Drive and execute a verified Python runner under the [runtime contract](../specs/001-prepare-ideogram-runs/contracts/runtime.md). Verify ownership, accelerator, CUDA calculation and fresh two-way Drive nonce readback before inference.
5. Run the [image workflow](colab-image-dataset.md). Report stage, completed versus expected images and variants, current method, elapsed time, remaining budget, verified saves and holds. Return private results, accepted, rejected, pending and failed counts and release status.
6. Persist ordered events independently of chat. A separate supervisor enforces idle, deadline and budget limits through disconnects. Reconcile uncertain submissions before retrying. On failure, cancellation or completion, flush evidence within budget and release only the recorded job-owned runtime. Verify absence, retry boundedly and alert on uncertain release.

## Watch without operating

Stream redacted events to the terminal and local dashboard. Prefer a local viewer that reads a private status file from Drive. Default remote HTTPS off. When enabled, automatically return an authenticated, expiring, read-only HTTPS link to that run with stage timeline, counts only by default, explicitly authorized previews, saved counts and last heartbeat. Display stale status on disconnect and replay from the last sequence on reconnect. Keep ComfyUI, notebook execution, credentials and write controls private. Revoke access on expiry or cancellation. If the viewer fails, report it in the terminal and continue processing. No public tunnel is required.

The judges recommended testing a double start, a stale plan grant, lost VM, wrong session nonce and delayed Drive updates. Use a durable local allocation lock, never a Drive heartbeat as a lease. A lost VM requires reconciliation and valid replacement authorization before allocating again. Verify unauthenticated reads, write verbs and unlisted paths fail. Scan the served files for secrets before exposure and stop serving at shutdown. Confirm unattended CLI support, account restrictions and host credential storage before hosted rollout.

## Preparation and release decisions

The architecture and safety judges independently reviewed the design brief. They did not certify the repository or measure a speedup.

- **Prepare locally.** Use one deterministic resolver in preparation and every remote script. Bind role, revision, size and SHA-256 to the approved inventory. Prefer verified VM files, then verified Drive content copied to VM disk. Reject NAS paths and unexpected substitutions. Acquire missing registered assets locally under provider authorization, upload only changes and independently verify. Never rent a GPU just to download. A remote miss requires an explicitly authorized fallback within the runtime contract or a held dependency. Fully staged runs transfer zero provider bytes.
- **Group small files.** Package reviewed ComfyUI and node sources deterministically with exact file manifests. Keep large weights individually addressable. Select dependency bundles by locked Python, platform, torch and CUDA compatibility. Check extraction paths, file types, expanded size and free space including outputs and headroom. Run on VM disk. See [Colab Drive guidance](https://research.google.com/colaboratory/faq.html). Existing [dependency snapshots](colab-dependencies/README.md) need installable locks. Preserve the [external bundle hold](colab-manager.md).
- **Keep releases aligned.** On node changes and every Prepare, compare source pins, model digests, schemas and workflow dependencies with the last verified release. Check reachable nodes against pinned and live object_info. Block unknowns. Prefer built-ins, then compositions of built-ins, then a minimal owned node for a demonstrated gap. Record an owner and exit test for any approved temporary external dependency.
- **Limit rework.** Map changes across detection, masks, region refinement, crop and stitch, depth and pose, loaders and conditioning. Judges revise affected assignments together. Invalidate dependent caches, tests, readiness and grants. Independent work continues. Rebuild changed packages and test affected graphs against fixed fixtures. Publish under a single writer lock after independent readback. Keep one current managed version per asset, defer replacement while readers depend on it and preserve prior locks and receipts for verified rollback. Never silently upgrade an active run.

## Measure before choosing a faster path

Compare A direct pinned source, B loose Drive files, C one archived software bundle and D separate reusable software bundles. For B through D keep weights individually verified. Separate software-only timing from full startup. Run at least three cold and three warm trials per arm at varied times with matched hardware, release, input, seed and acceptance rules. Use isolated fixtures first. Live comparisons require separate authorization and must leave production caches untouched.

Record local preparation, bytes by origin, Drive operations, extraction, verification, first accepted image, full batch, peak disk, failures, retries, intervention and time through confirmed release. Compare median and range, paid time and cost per accepted output including failed attempts. Zero accepted outputs fails the arm. Require equivalent validated results, recovery and integrity before choosing by cost. Hybrid staging is the working hypothesis. No measured winner yet.
