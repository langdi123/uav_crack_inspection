# Standard U-Net Baseline Design

## Goal

Add a resource-controlled standard U-Net baseline and evaluate it on the same
60-case human-spot-checked weak-label test pack used by Tiny U-Net.

## Chosen approach

Use a four-level U-Net topology with bilinear upsampling and base width 16.
Reuse the existing PNG dataset, BCE+Dice loss, seed handling, training loop
helpers, annotation pack, prediction format, and unified evaluator.

The controlled training protocol is:

```text
train cases: 64
validation cases: 8
epochs: 20
batch size: 2
image size: 128
base channels: 16
optimizer: AdamW
loss: BCEWithLogits + soft Dice
seed: 42
```

This matches the existing Tiny U-Net experiment except for model topology and
width. It is intentionally smaller than a classic base-64 U-Net to keep the
thesis baseline inexpensive and reproducible.

## Components

- `scripts/train_standard_structure_unet.py`: model definition, controlled
  training entry point, checkpoint, metrics, and validation previews.
- `scripts/predict_standard_structure_unet.py`: load the checkpoint and write
  60 original-resolution masks and overlays.
- `scripts/compare_segmentation_models.py`: combine unified evaluation and
  inference summaries into CSV, JSON, and Markdown tables.
- Tests cover model shape, minimal training, direct CLI loading, pack
  prediction, and deterministic comparison output.

## Data flow

```text
Dataset502 train/val weak labels
-> controlled standard U-Net training
-> standard_unet.pt
-> fixed 60-case accepted annotation pack
-> original-resolution predictions
-> existing unified evaluator
-> Tiny U-Net vs standard U-Net comparison
```

## Reporting boundaries

The 60 targets are AI-refined labels accepted by human spot-checking, not
pixel-accurate human ground truth. Metrics are suitable for a thesis-stage
controlled weak-label comparison, not a formal accuracy claim.

## Acceptance

- Training smoke test and prediction integration test pass.
- Direct CLI entry points load project modules.
- One short controlled training run produces a checkpoint and summaries.
- Exactly 60 masks and 60 overlays are generated.
- Unified evaluation reports 60 evaluated cases without missing predictions.
- Comparison output contains Tiny U-Net and standard U-Net under the same
  metric names and records inference speed.
