# Tiny U-Net Test Evaluation Design

## Goal

Use the existing `tiny_unet.pt` checkpoint to predict all 60 fixed Dataset502 test images and evaluate them against the user-accepted AI-refined weak labels without retraining.

## Label status

Add `human_spot_checked` between `ai_reviewed` and pixel-accurate `verified`.

- `human_spot_checked`: user accepted the AI-refined weak-label overview.
- `verified`: reserved for masks corrected and confirmed at pixel level.
- Weak-label evaluation may use both statuses.
- `formal_ready` remains false unless every case is pixel-accurate `verified`.
- `evaluation_ready` is true when every case is either `human_spot_checked` or `verified`.

## Inference

Create `scripts/predict_tiny_structure_unet.py`:

- Load `output/tiny_structure_unet/tiny_unet.pt`.
- Recreate `TinyStructureUNet` with checkpoint `base_channels`.
- Use checkpoint `image_size`.
- Read the 60 annotation-pack images in manifest order.
- Run inference at the training resolution.
- Resize binary masks back to each original image size with nearest-neighbour interpolation.
- Save `<case_id>_mask.png` and `<case_id>_overlay.png`.
- Write a JSON summary with model, device, threshold, case count, and paths.

Default output:

```text
output/tiny_structure_unet/test_predictions/
```

## Evaluation

Extend the existing evaluator to accept `human_spot_checked` weak labels and report their quality explicitly. Generate:

```text
output/segmentation_evaluation/tiny_unet/
  per_case_metrics.csv
  summary.json
  summary.md
```

The report must not call the labels pixel-accurate human ground truth.

## Constraints

- No retraining.
- No downloads.
- Use the existing `uav_vision` Python environment.
- Do not commit, publish, or package.
