# CrackMamba Topology Loss Design

## Goal

Add a differentiable crack-continuity objective to CrackMamba and produce a
fair topology-loss ablation against the controlled original baseline.

## Chosen loss

Use soft-clDice on the full-resolution output:

```text
total loss = existing nnU-Net Dice+CE deep-supervision loss
           + 0.2 * soft-clDice loss
```

Soft skeletonization uses five differentiable erosion/opening iterations.
Only the full-resolution output receives the topology term; lower-resolution
deep-supervision outputs retain the existing loss. This limits runtime while
targeting crack continuity directly.

## Experiment control

- Same original CrackMamba architecture.
- Same deterministic 64 train / 8 validation cases.
- Same batch size 1 and no pretrained weights.
- Same 20 epochs, 8 training iterations and 2 validation iterations per
  epoch: 160 optimizer updates.
- Same direct single-process inference and fixed 60-case weak-label test pack.
- New trainer and output directories preserve the original baseline.

## Components

- `src/training/topology_loss.py`: soft morphology, skeletonization, clDice,
  and wrapper around the existing nnU-Net loss.
- Generated `nnUNetTrainerCrackMambaTopology`: inherits the controlled
  baseline trainer and changes only `_build_loss`.
- Profile-aware CrackMamba runner: baseline and topology use separate trainer,
  result, prediction, and summary paths.
- Four-model comparison: Tiny U-Net, Standard U-Net, original CrackMamba, and
  topology CrackMamba.

## Acceptance

- Unit tests show identical continuous masks have near-zero topology loss,
  fragmented predictions score worse, and gradients remain finite.
- Generated trainer imports the topology wrapper with weight 0.2 and five
  iterations.
- Topology training produces one best checkpoint.
- Exactly 60 masks and overlays are evaluated with zero missing predictions.
- Comparison and AGENTS record actual results without claiming formal
  human-ground-truth accuracy.
