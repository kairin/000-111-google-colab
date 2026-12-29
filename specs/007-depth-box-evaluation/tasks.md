# Controlled depth and box comparison assignments

Evaluation owns T001–T007 in order after 006 sealed dataset and reviewed method registry contract. Synthetic local fixtures only. Report missing prerequisites, inconsistent inputs or failed checks immediately to the coordinator. Preserve unrelated work.

## Setup
- [X] T001 Create temporary fixtures in tests/acceptance/test_depth_box_evaluation.py from specs/007-depth-box-evaluation/contracts/interface.md. Assert profile isolation and no live transport.

## US1 Admit methods
- [X] T002 [US1] Add regression cases in tests/acceptance/test_depth_box_evaluation.py for FR-001 and FR-002. Every candidate has an eligibility disposition. Duplicate estimator requests compute once. Held methods never run.
- [X] T003 [US1] Implement FR-001 and FR-002 in ideogram_manager/evaluation/methods.py and pass T002. Require reviewed method pins, compatible loader, supported region, license and fixture result. Preserve explicit exclusions. Compute each distinct estimator once per identical input and settings. Distinguish estimation and conditioning. Preserve every candidate box in original coordinates.

## US2 Compare controlled variants
- [X] T004 [US2] Add regression cases in tests/acceptance/test_depth_box_evaluation.py for FR-003 and FR-004. Two eligible depths and three compatible box methods yield nine rows per region including three controls. Interrupted work resumes without duplicates or false completion.
- [X] T005 [US2] Implement FR-003 and FR-004 in ideogram_manager/evaluation/matrix.py and pass T004. Enumerate each compatible depth and box pair per eligible region plus no-depth controls. Record incompatible and blocked rows. Freeze baseline settings. Estimate cost and split into authorized resumable chunks. Preserve intermediate images through 006 and invalidate changed dependencies only.

## US3 Judge results
- [X] T006 [US3] Add regression cases in tests/acceptance/test_depth_box_evaluation.py for FR-005 and FR-006. A passing placement score cannot satisfy identity. No uncertain, failed or incomplete example is exportable.
- [X] T007 [US3] Implement FR-005 and FR-006 in ideogram_manager/evaluation/verdicts.py and pass T006. Measure coverage, geometry, mask boundaries and outside-mask changes against fixed calibrated fixtures. Require human review of uncertain outputs. Record separate placement, identity, anatomy, region and scene decisions in 006. Reject stale evidence and quarantine nonpassing required criteria.

## Acceptance
- [X] T008 Independent reviewer reruns specs/007-depth-box-evaluation/quickstart.md after T007 and records SC-001 through SC-003 in .local/007-verification.md.
