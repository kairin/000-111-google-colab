# Operating the local manager

**Hosted execution remains disabled.** The project has no production hosted entrypoint. A local rehearsal, simulated release or passing notebook check cannot establish Drive persistence, model compatibility, GPU availability or image quality.

## Prepare locally

Follow the [workbench setup](manager-development.md#run-the-local-workbench) with a disposable private root for fixture validation. Run the offline targeting, recovery and acceptance checks before considering any hosted trial.

~~~bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/contracts/test_runtime.py tests/acceptance/test_recovery.py tests/acceptance/test_batch.py tests/acceptance/test_hosted.py -q
~~~

The hosted protocol uses a temporary folder and synthetic data. Selecting the live test explicitly still skips until a separately reviewed production adapter exists. These checks incur no Colab charges.

## Register an isolated destination

Use a fresh owner-only directory outside the checkout for each profile. Set directory permissions to 0700 and private files to 0600. Before starting either process, create a private `privacy-profile.json` with this structure. Replace the synthetic identifiers with independent opaque identifiers and use your approved local alias and private folder.

~~~json
{
  "binding": {
    "profile_id": "synthetic_profile_01",
    "destination_id": "synthetic_destination_01",
    "rclone_remote_alias": "fixture",
    "config_revision": 1
  },
  "drive_root": "fixture:Isolated"
}
~~~

Both IDs must contain 16–128 letters, digits, underscores or hyphens. Copy the complete binding object into each registered `manifest.binding` and the exact destination into `manifest.drive_root` in [inputs.json](manager-development.md#register-a-local-proof). Use the same root for the server and worker. Keep provider credentials and rclone configuration in approved local credential storage. Never include them in the notebook or release bundle.

A missing, changed or conflicting binding blocks access. Restore the original authorized configuration to reconcile prior work. Use a separate root when changing accounts or revisions. Preserve the original journal. Prepare may submit a local prompt and transfer files. Review permissions, input hashes, dependency revisions and destination before starting. Rebuild stale readiness after a notebook, model or graph change.

## Future paid trial

Before each authorized trial, inspect the current account balance and selected accelerator rate. Estimate units from the hourly rate and the authorized maximum duration including startup, transfer, verification and shutdown. Allow time for recovery within that limit. Treat a running or unconfirmed session as a possible ongoing charge. An unknown rate, balance, ownership or deadline blocks launch.

Require an isolated test destination, consent, verified staging and a fresh grant covering the exact run, plan, destination and budget. Keep the local manager online and home inference disconnected. Verify the mount through a fresh challenge and independent local readback. Confirm zero provider downloads for staged assets. Reopen the single authorized preview before approving a small batch. Stop new submissions before the recovery reserve begins.

## Recovery and release

- If a launch or prompt response is lost, preserve the original request and reconcile its recorded session, job and prompt IDs before retrying. An uncertain action stays held.
- If Drive fails, inspect the recovery inventory and hashes. Keep verified local copies on persistent storage. The configured worker retries pending deliveries when idle. Resolve unrecovered files separately. Restore delivery without allocating another GPU.
- If a job is held, inspect the reason and refresh the affected evidence. For a disputed visual plan use the local Devices page to approve a corrected caption or cancel the item. An interrupted submission requires reconciliation.
- Confirm only the recorded owned session was released by independently inspecting a fresh session listing. Preserve unrelated sessions. A disconnected viewer or successful stop return alone cannot confirm release.
- From a second Drive reader after release, reopen all revisions, intermediate files, reports and receipts. Compare the full file list, sizes and SHA-256 hashes with the sealed inventory. Keep release status and delivery status separate until both are verified. Record actual usage and sanitized acceptance evidence privately.

## Rehearse a complete batch offline

From the repository root, use a fresh private fixture workspace. Keep this
directory separate from registered profiles and real Drive destinations.

~~~bash
demo_root=$(mktemp -d)
.venv/bin/python -B -m ideogram_manager rehearse --root "$demo_root"
.venv/bin/python -B -m ideogram_manager rehearse --root "$demo_root"
~~~

The first command parameterizes and runs the local notebook. A simulated CLI
then checks the staged fixture, processes two initial items and two approved
follow-ups, verifies their four files and inventory, and confirms simulated
shutdown. The allocation counter refers only to the fake CLI. The second
command returns the saved result with zero new allocations. A hold remains
visible after replay, even if shutdown succeeded. Retain the workspace to
inspect the private journal and executed notebook. Use a new empty workspace
for a separate rehearsal.

The local workbench also provides a rehearsal page at `/batch`. Use the
local login token and run a worker against the same fixture root. Refresh
after processing to inspect execution, delivery and release separately.
The rehearsal accepts no custom workflow, real account or paid grant.
No provider transfer, accelerator, endpoint or production identity is tested.
