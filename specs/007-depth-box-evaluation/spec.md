# Controlled depth and box comparison

Draft · 2026-12-18 · Evaluation

## User scenarios and acceptance
### US1 (P1) Admit methods
A curator selects a region and reviews eligible depth and box methods. Unsupported methods remain visible.

### US2 (P2) Compare controlled variants
An analyst requests a full comparison and resumes after a cost-limited chunk.

### US3 (P3) Judge results
A reviewer finds convincing placement but uncertain identity. The example remains excluded.

## Requirements
- FR-001 Require reviewed method pins, compatible loader, supported region, license and fixture result. Preserve explicit exclusions.
- FR-002 Compute each distinct estimator once per identical input and settings. Distinguish estimation and conditioning. Preserve every candidate box in original coordinates.
- FR-003 Enumerate each compatible depth and box pair per eligible region plus no-depth controls. Record incompatible and blocked rows. Freeze baseline settings.
- FR-004 Estimate cost and split into authorized resumable chunks. Preserve intermediate images through 006 and invalidate changed dependencies only.
- FR-005 Measure coverage, geometry, mask boundaries and outside-mask changes against fixed calibrated fixtures. Require human review of uncertain outputs.
- FR-006 Record separate placement, identity, anatomy, region and scene decisions in 006. Reject stale evidence and quarantine nonpassing required criteria.

## Clarifications
Use [comparison rules](../../docs/colab-image-dataset.md#complete-comparison-workflow). Treat listed models as candidates until compatibility and approvals are proven. No synthetic score establishes real quality.

## Success criteria
- SC-001 Every candidate has an eligibility disposition. Duplicate estimator requests compute once. Held methods never run.
- SC-002 Two eligible depths and three compatible box methods yield nine rows per region including three controls. Interrupted work resumes without duplicates or false completion.
- SC-003 A passing placement score cannot satisfy identity. No uncertain, failed or incomplete example is exportable.
