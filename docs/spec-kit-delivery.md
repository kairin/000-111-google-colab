# Colab team delivery order

Agreed 2026-12-17 following two independent judge reviews. Apply the
[constitution](../.specify/memory/constitution.md), [execution plan](colab-execution-plan.md)
and [image workflow](colab-image-dataset.md). The existing
[001 checklist](../specs/001-prepare-ideogram-runs/tasks.md) remains the source of original IDs.
Cross-reference overlapping work once. Preserve prior evidence and local changes.

| Feature | Responsible team | Implementation prerequisites | Evidence required |
|---|---|---|---|
| 001 Reconcile and finish existing manager | Manager and verification | Constitution | Classify each of the 38 checked items as verified, stale or unproven. Map open work to an owner. Record manifest, resolver and receipt baselines. |
| 002 Universal privacy | Privacy | 001 baseline | Two isolated profiles, no fallback, synthetic leaks rejected, clean public fixtures |
| 003 Local staging | Storage | 001 baseline, 002 | Fake rclone proves delta transfer, mismatch handling, independent readback and recovery |
| 005 Node parity | Workflow | 003 | Pinned schema and graph match, altered node invalidates only dependents, rollback |
| 004 Terminal execution | Runtime | 002, 003, 005 | Fake CLI proves one allocation, mount challenge, resume, observer isolation and owned release |
| 006 Dataset | Data | 001 baseline, 002 | Synthetic inputs, sealed outputs, restart, permission and split isolation |
| 007 Depth and box evaluation | Evaluation | 006 and method registry contract | Complete compatible matrix, exclusions, controls and separate placement and identity verdicts |

001 baseline acceptance unlocks dependent work without waiting for hosted acceptance.
002 planning can overlap reconciliation. 006 can proceed beside 003. Keep 004
observer design independent of launch. Integrate the branches of work in 001
and verify the full offline path before requesting any hosted trial.

## Operating loop

1. Record incoming changes in the pending pool. Judges compare active and planned work,
   identify stale decisions and tests, and pause only affected descendants.
2. Use the repository Spec Kit skills in order for each feature. Specify or reconcile
   existing requirements, clarify, plan, checklist, tasks, analyze, implement, independently
   verify. The bundled default workflow omits required gates. Do not regenerate 001.
   Set SPECIFY_FEATURE_DIRECTORY per process and SPECIFY_FEATURE_NO_PERSIST=1
   to avoid changing another team's active feature. Keep one writer per file.
3. The planning judge decomposes each task and records owner, paths, constraints,
   prerequisites and test. A separate reviewer checks consistency before implementation
   and verifies the outcome. Teams use synthetic local fixtures only for this phase.
   No NAS, real uploads, live allocations, remote credentials or publication.
4. Record feature, stage, task ID, owner, input revisions, result, evidence and next action
   at each handoff in a private local progress record. Keep public evidence sanitized.
   On restart reconcile the record against actual files and active workers before dispatch.
5. Alert the coordinator immediately on a missing permission or dependency, conflicting
   evidence, concurrent writers, stale inputs, two identical failures, or 15 minutes
   without progress outside a known running operation. Include last good checkpoint,
   affected work, attempted checks and the smallest decision needed. Report via the
   coordinator thread or private mailbox. A local log alone is insufficient.
6. Judges reopen clarification, check the constitution, owner decisions and evidence,
   amend affected requirements and rerun dependent stages. Resume automatically from
   the earliest invalidated gate. Escalate genuinely unresolved owner decisions and
   spending or access changes. Keep unrelated work moving. Never self-approve a gate.
7. Continue through the next ready assignment without waiting for another operator prompt.
   Close only with independently verified evidence. Report hosted and real-image checks
   separately as pending until actually authorized and demonstrated.

## Coordinator handoff checks

The coordinator checks the actual task state and expected files at dispatch,
on completion and whenever progress goes quiet. An active thread waiting for
approval is blocked. A sent assignment, a template or an aggregate test pass
does not prove a handoff. Record the next owner and expected evidence before
waiting. A separate monitor flags three minutes without changes for inspection.
Check for a running test or other long operation before applying the 15-minute
stall threshold.

On a block, identify the exact permission or dependency. Continue authorized
work through an available team and prevent duplicate writes by assigning
separate paths. Do not bypass approvals. On every result, inspect the artifact,
route corrections or release the next ready task immediately, and update the
private progress record. Report only decisions requiring the operator, real
blockers and verified milestones. If supervision ends, record the checkpoint
and disclose the coverage gap. A reminder alone cannot restart a stopped worker.
