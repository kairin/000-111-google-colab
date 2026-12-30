# Private records

Snapshot binds profile, destination, request, source IDs and revision hashes. Source records include original safe name, size, SHA-256, orientation, dimensions, stability evidence, permitted uses, expiry and reference IDs with hashes. Missing or ambiguous pairing holds that source.

Attempts bind plan digest, attempt ID, expected file IDs and workflow. Artifacts bind stage, method, region, purpose, MIME type, byte count, digest, parent hashes, prompts, conditioning, model and node revisions, seed, sampler, thresholds, transforms and timing. Reuse requires exact agreement of all generation dependencies. Store raw measurements and previews separately.

File states progress from closed through staged to verified or quarantined. A sealed attempt references a verified manifest digest. Failed or rejected evidence remains separate from accepted records. Decisions bind reviewer, rubric revision, criterion, reason, outcome and all reviewed hashes. Exports bind version, component, split, permission revision and selected artifact hashes. Withdrawn or expired permission revokes eligibility and invalidates affected exports.
