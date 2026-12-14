# CrackMamba Final Enhanced Training Design

## Goal

Produce a thesis-final CrackMamba model with broader training coverage and
more optimization while preserving the topology-boundary innovation,
full-resolution mask detail, prior ablations, and fixed-test integrity.

## Alternatives

1. Increase epochs on the same 64 cases: cheapest but repeats narrow weak
   labels and risks overfitting.
2. Use 128 train / 16 validation cases and 480 optimizer updates: selected
   balance of diversity, runtime, and thesis evidence.
3. Train on all 480 cases for thousands of updates: closest to formal
   training, but outside the user-approved low-resource thesis target.

## Protocol

```text
architecture: unchanged CrackMamba
loss: Dice+CE + 0.2 soft-clDice + 0.1 tolerant Boundary F1
input/output resolution: native 256 x 256
train cases: first deterministic 128 training-pool cases
validation cases: next deterministic 16 training-pool cases
batch size: 1
epochs: 30
training iterations per epoch: 16
validation iterations per epoch: 4
optimizer updates: 480
pretrained weights: none
```

The final trainer inherits the validated topology-boundary trainer and changes
only data coverage and schedule. It uses a new trainer name, checkpoint
directory, prediction directory, and evaluation directory.

## Detailed-mask strategy

- Keep native 256 x 256 output rather than enlarging binary masks after
  inference.
- Preserve topology loss for thin centerline continuity.
- Preserve tolerant boundary loss for width and edge alignment.
- Increase unique weak-label exposure and optimizer updates.
- Re-select geometry postprocessing only on the independent 60-case
  `imagesVal/labelsVal` validation split.
- Freeze the selected geometry configuration before one fixed-test
  application.

Raw final-model masks and postprocessed masks must be reported separately.
Previous controlled ablations remain unchanged.

## Acceptance

- Generated final trainer records 128/16 split, 30 epochs, 16/4 iterations,
  and inherited topology-boundary loss.
- Exactly one best checkpoint remains.
- Raw final model produces 60 masks and overlays.
- Independent validation produces 60 predictions and 36 geometry candidates.
- Frozen geometry output produces 60 masks and overlays.
- Unified evaluation reports raw and geometry-final methods without replacing
  any prior result.
- Representative masks are inspected for continuity, small-crack retention,
  pores, circular holes, and texture blobs.
- If enhanced training regresses, prior best remains the primary result.
- No external downloads, Git delivery actions, ROS2, PX4, or packaging.
