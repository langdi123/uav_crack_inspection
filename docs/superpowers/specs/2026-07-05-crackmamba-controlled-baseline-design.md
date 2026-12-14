# CrackMamba Controlled Baseline Design

## Goal

Replace the unusable three-update CrackMamba smoke-level result with a
resource-controlled original-model baseline that can support a thesis
comparison before topology-loss changes are introduced.

## Diagnosis

The source images are low-contrast concrete with pores, stains, and texture,
which increases false positives. The dominant failure is nevertheless
undertraining: the prior run used only three optimizer updates, no pretrained
weights, and noisy weak labels. Postprocessing alone would hide this failure
without establishing a valid model baseline.

## Chosen protocol

Keep the existing original CrackMamba architecture, fixed deterministic 64/8
subset, batch size 1, 256×256 input, no pretrained weights, and the same
weak-label test pack. Increase training to:

```text
epochs: 20
training iterations per epoch: 8
validation iterations per epoch: 2
total optimizer updates: 160
```

This remains far below a full nnU-Net schedule but is large enough to test
whether the network learns continuous cracks rather than surface texture.

## Output policy

The new run replaces the previous short checkpoint and CrackMamba predictions
instead of retaining another 920 MB model. Only `checkpoint_best.pth` remains.
Tiny U-Net and Standard U-Net results are preserved.

## Acceptance

- Generated trainer and runner summaries report the controlled protocol.
- Training reaches 20 epochs and writes a best checkpoint.
- Exactly 60 predictions and overlays are regenerated.
- Unified metrics and three-model comparison are regenerated.
- Representative best and worst overlays are visually checked.
- Results remain described as human-spot-checked AI-refined weak-label
  evaluation, not formal human-ground-truth accuracy.
