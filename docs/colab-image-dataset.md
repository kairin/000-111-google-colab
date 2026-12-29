# One evidence folder per original

Proposed extension to the [agent launch plan](colab-execution-plan.md). One request processes a frozen snapshot of the approved inbox. New arrivals wait for the next snapshot. Review can happen after GPU release.

## Intake and storage

Accept only complete, decodable inputs with a producer completion marker or verified stable revision. Exclude outputs, temporary files and links outside the root. Record private source ID, revision, original name, byte hash, dimensions, orientation, permitted uses and donor/reference pairing. Hold ambiguous people or missing references individually. Never infer a donor from directory order. Preserve the input in place and independently verify an exact copy in its private results folder.

    results/<source-id>-<hash>/
      original/<original-name>
      source.json
      runs/<plan-digest>/<attempt>/
        workflow.json
        shared/<method-and-input-digest>/
        variants/<depth>/<box>/<region>/<seed>/
        review.html
        decisions.json
        manifest.json
        receipt.json

Use safe path components and immutable attempts. Record reference IDs and hashes, transforms, model and node revisions, prompts, seed, sampler, conditioning, thresholds, timings, parent artifacts and checksums. Link repeated content without losing source provenance. Keep raw measurements alongside visual previews. Name each image by stage, method, region and purpose, for example 04-sam31-face-02-mask-overlay.png.

## Complete comparison workflow

1. Decode an oriented working copy at source aspect ratio. Record reversible crop, resize and padding transforms. Save the working image, subject previews and caption. Keep reference identity separate from target pose and scene.
2. At release review and Prepare, compare the pinned registry with local node changes and reviewed [ComfyUI](https://github.com/Comfy-Org/ComfyUI/releases), [DA3](https://github.com/ByteDance-Seed/Depth-Anything-3) and [SAM](https://github.com/facebookresearch/sam3) releases. Record method, role, version, license, model hash, schema, supported regions, compatibility, fixture result and exclusion reason. Judges approve new pins after offline and runtime tests. Never fetch moving latest revisions during execution.
3. Run every applicable approved estimator once per identical input and settings. The [candidate inventory](ideogram-models.json) includes Depth Anything V2 ViT-L, DA3 mono large and nested giant large, and Depth Pro 2 L and H. Treat the focal helper as a dependency. Save raw maps, scale convention, normalized previews and edge overlays. Keep downstream depth conditioning separate from estimation.
4. Compare direct detections and boxes derived from masks or landmarks. Evaluate SAM 3.1 mask bounds, RT-DETR for supported classes, SDPose face boxes and confident pose or landmark bounds where available. Include existing detector baselines only under approved exceptions. Keep the held YOLOv9c upgrade excluded. These are candidates pending loader and region checks. Save all boxes, scores, class IDs, keypoints, masks and overlays in original coordinates. Flag missing, ambiguous, clipped or overlapping subjects.
5. Enumerate every compatible depth × box pair by region plus a no-depth control. List blocked and incompatible rows explicitly. Estimate cost before launch and split into resumable chunks within the grant. Never silently sample a subset or mark partial coverage complete. Hold seed, source, reference, caption, sampler and resolution constant. Compare pose, landmarks, strength, caption and aspect ratio separately against a fixed baseline.
6. For each eligible face, hand or body region, save the selection, refined mask, padded crop, aligned reference, conditioning previews, generated patch, blend mask, stitched result, outside-mask difference and final comparison. Capture every other image-producing step too. Cache only when input hashes, upstream transforms, settings, code and weights match. Invalidate descendants when a dependency changes.
7. Transfer each closed artifact immediately to private Drive staging. Independently reopen and verify bytes and image decoding before publication. Journal per-file receipts, publish the manifest and write completion last after expected files reconcile. Preserve failures and rejected examples. On restart verify receipts, quarantine mismatches and retry only missing or invalid work. Distinguish execution completion from quality approval.

## Quality and training

Use calibrated fixture thresholds per method and region. Show the original, donor and output together with each criterion in the HTML review. Record Yes, No, Unsure or Not applicable, reason, reviewer, rubric version and artifact hashes. Import only matching decisions. Changed pixels or criteria require fresh review.

| Check | Passing evidence |
|---|---|
| Depth and placement | Correct foreground order, framing, head direction and pose. This says nothing about identity. |
| Region selection | Intended person and region covered, adjacent people and protected features excluded. |
| Face swap | Intended donor resemblance, target expression and gaze preserved where requested, consistent hairline, lighting and boundaries. |
| Anatomy | Plausible joints, proportions, visible finger count, occlusion and continuity across the blend. |
| Scene | No unintended change outside the allowed edit and feather area, verified by difference map and inspection. |

Automate geometry, coverage and preservation checks. Hold uncertain results for review without blocking other sources. Keep generated labels separate from reviewed ground truth. Export only explicitly training-authorized originals and references with verified lineage and passing required decisions. Keep rejected, unknown and incomplete examples private and excluded. Group related subjects, donors, duplicates and variants in one dataset split before export. Version the export manifest, honor retention and withdrawal, and never start training as part of intake. No method guarantees a perfect swap.
