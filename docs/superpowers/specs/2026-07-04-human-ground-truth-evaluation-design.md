# Human Ground-Truth Evaluation Design

## Goal

Prepare the fixed 60-case Dataset502 test split for manual PNG mask correction, validate the corrected masks, and evaluate segmentation predictions with topology-aware metrics without adding external dependencies.

## Annotation pack

Default output:

```text
data/datasets/structure_crack/human_ground_truth/Dataset502_test/
```

Contents:

```text
images/                 original test images
pseudo_masks/           immutable pseudo-label references
reference_overlays/     red pseudo-mask overlays
masks_draft/            editable mask copies
annotation_manifest.csv annotation state and paths
README.md               editing instructions
audit/                   validation reports
```

Every row starts as `pending`. A copied pseudo mask remains a draft and cannot be used as human ground truth until its manifest state is explicitly changed to `verified`.

Re-running the preparation script preserves edited drafts and existing annotation states unless an explicit overwrite option is supplied.

## Validation

The audit checks:

- Unique case IDs and allowed states.
- Required files and exact image/mask dimensions.
- Grayscale PNG masks containing only `0` and `255`.
- Non-empty masks for this crack-only test split.
- Whether every `verified` mask is structurally valid.

Reports include per-case CSV plus JSON and Markdown summaries. Pending masks are valid work-in-progress but do not count as completed human truth.

## Metrics

Pure NumPy code computes:

- Dice.
- IoU.
- Precision.
- Recall.
- clDice using prediction and target skeletons.
- Boundary F1 with configurable pixel tolerance.
- Prediction and target component counts.
- Absolute component-count error.
- A normalized connectivity score.

Both-empty masks score `1.0`; one-empty masks score `0.0` for overlap, topology, and boundary metrics.

## Prediction evaluation

Predictions use:

```text
<case_id>_mask.png
```

Only `verified` manifest rows are evaluated. Outputs:

```text
per_case_metrics.csv
summary.json
summary.md
```

Missing predictions or invalid verified masks make strict evaluation fail instead of silently producing an incomplete formal result.

## Constraints

- Use only Python standard library, NumPy, and Pillow already present in the project.
- Do not download tools or data.
- Do not train models or use the GPU.
- Do not commit, push, publish, or package.
- Preserve existing quantification scripts for backward compatibility.
