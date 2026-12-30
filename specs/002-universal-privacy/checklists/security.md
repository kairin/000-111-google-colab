# Privacy requirements review checklist

**Purpose**: Review requirement quality before implementation

**Created**: 2026-12-17

**Feature**: [spec.md](../spec.md) and [plan.md](../plan.md)

## Requirement Completeness

- [X] Does the scanner scope include source, notebooks, archives, images, releases and history? [Completeness, Spec FR-001]
- [X] Are local profile, rclone and remote credential boundaries all defined? [Completeness, Spec FR-005–FR-009]
- [X] Are observer failure and expiry requirements included? [Completeness, Spec FR-011–FR-012]

## Requirement Clarity

- [x] Is every supported file type and unknown-type behavior explicit? [Clarity, Plan decisions]
- [X] Are profile ownership and alias rules unambiguous? [Clarity, Spec FR-006–FR-007]
- [X] Can a reviewer identify exactly what a redacted finding may contain? [Clarity, Spec FR-003, FR-010]

## Acceptance Criteria Quality

- [x] Can the 20-operation isolation matrix be reproduced deterministically? [Measurability, SC-003]
- [X] Can package scanning prove zero local credential transfer? [Measurability, SC-004]
- [X] Can observer refusal and failure-isolation results be measured? [Measurability, SC-006–SC-007]

## Scenario and Edge-Case Coverage

- [X] Are tracked ignored files, history, notebook metadata and archive members covered? [Coverage]
- [X] Are missing configuration, expiry, profile switching and unknown file types covered? [Coverage]
- [x] Are scanner crash, unreadable member and partial publication behaviors specified? [Edge Case]

## Dependencies and Governance

- [X] Does the plan preserve local rclone and remote Drive separation? [Consistency]
- [x] Does every implementation task cite a concrete path and acceptance evidence? [Completeness]
- [X] Are real credentials, network, Drive and hosted execution excluded from offline tests? [Security]
