<!--
Sync Impact Report
Version change: template → 1.0.0
Modified principles: placeholders replaced with five initial principles.
Added sections: Security and Privacy; Development Workflow and Spec Kit lifecycle.
Removed sections: none.
Follow-up TODOs: none. Feature implementation remains deferred to Spec Kit.
-->

# Google Colab Workflow Constitution

## Core Principles

### I. Privacy and Account Isolation

Credentials, OAuth tokens, rclone configuration, account identifiers, personal
information, private images, outputs, logs and access links MUST remain outside
the public repository and public diagnostics. Each user MUST use an isolated
local profile and authorized storage destination. Missing or ambiguous profiles
MUST stop preparation before transfer or runtime allocation.

### II. Local Preparation and Verified Reuse

Local preparation MUST resolve and verify the complete dependency inventory before
paid execution. Local rclone MUST stage only missing or changed files and verify
destination readback. The remote runtime MUST use the staged inventory and copy
verified dependencies to VM disk before processing. A fully staged run MUST NOT
download provider files from the GPU runtime. NAS paths and unverified
substitutions are prohibited.

### III. Built-in-First and Reproducible Releases

Implementations MUST prefer built-in nodes, then compositions of built-ins, then
a minimal owned node for a demonstrated gap. Every dependency MUST have a pinned
revision, role, size, digest, schema and compatibility record. Changes MUST
identify affected workflows, invalidate dependent evidence and grants, and keep
a verified rollback release. Active runs MUST NOT be silently upgraded.

### IV. Evidence, Testing and Dataset Integrity

Every image-producing step MUST save its output with its source, configuration,
method, seed, model and node revisions, transforms, checksums and acceptance
decision. Originals MUST remain unchanged. Depth, detection, mask, anatomy and
face-swap comparisons MUST use fixed inputs and explicit controls. Uncertain,
failed and rejected results MUST remain quarantined and excluded from training.
Tests MUST cover contracts, recovery, privacy, dependency compatibility and
representative end-to-end behavior without requiring paid services.

### V. Agent-Operated Execution and Recovery

A prepared job MUST be startable through one typed terminal request to the local
agent. The agent MUST prepare, validate, launch or reconnect, monitor, save and
release only the recorded job-owned runtime. Durable events and idempotent
request identifiers MUST survive chat or viewer disconnects. A read-only HTTPS
observer is optional and must never control execution. Stalls, missing
authorization, unclear requirements and failed acceptance checks MUST be
announced to the coordinator, who routes clarification or a revised task before
work resumes.

## Security and Privacy

Public artifacts MUST contain only reviewed source, sanitized notebooks, generic
templates and synthetic fixtures. Before publication, staged changes, history,
notebook metadata, archives, image metadata and release bundles MUST be scanned
for secrets and personal data. Local rclone credentials MUST never be transferred
to Colab. Remote Drive mounts MUST be verified with a fresh challenge and
independent local readback. Public tunnels are not a fallback for private data.

## Development Workflow

All material changes MUST follow the Spec Kit lifecycle. The pending pool first
captures the request. Judges then clarify requirements, map dependencies and
decompose the work into bounded assignments. The sequence is specify, clarify,
plan, checklist, tasks, analyze, implement and independent verification.

Assignments MUST name one owner, files or interfaces in scope, dependencies,
permissions, acceptance evidence and a stall condition. Teams MUST stop and
announce a stall when a dependency, capability, authorization or requirement is
missing. They may continue through a clarification loop when judges provide a
resolved interpretation. Independent assignments continue while affected work
is paused. Completed work is not accepted until judges review evidence against
the relevant acceptance criteria.

## Governance

This constitution governs all users, contributors, maintainers and automated
agents, across every workflow and release. It takes precedence over local
convenience or an earlier plan. Amendments require a documented rationale,
judge review, updated affected specifications and acceptance criteria, plus a
version increment. A major version removes or redefines a principle, a minor
version adds or materially expands governance, and a patch version clarifies
wording without changing obligations.

Every implementation review MUST check privacy, account isolation, local
preparation, dependency pinning, recovery, evidence completeness and cost gates.
The project MUST retain a clear record of deferred work, blockers and unresolved
decisions. No team may claim hosted or quality success from a design review
alone.

**Version**: 1.0.0 | **Ratified**: 2026-12-17 | **Last Amended**: 2026-12-17
