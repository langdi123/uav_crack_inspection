# CrackMamba Topology-Boundary Loss Design

## Goal

Add a crack-specific topology-boundary dual constraint to the controlled
CrackMamba experiment. The method must improve the thesis contribution beyond
changing the backbone while keeping the experiment small, reproducible, and
directly comparable with the original and topology-only variants.

## Method

Use the existing nnU-Net Dice+CE deep-supervision loss as the base:

```text
total loss = existing Dice+CE deep-supervision loss
           + 0.2 * soft-clDice loss
           + 0.1 * tolerant soft-boundary F1 loss
```

The topology term uses five soft-skeleton iterations. The boundary term:

1. converts foreground probabilities into a differentiable morphological
   boundary;
2. extracts the binary target boundary with the same operator;
3. dilates both boundaries by a two-pixel tolerance;
4. computes soft boundary precision and recall;
5. returns one minus their harmonic mean.

Topology and boundary terms apply only to the full-resolution output. Lower
deep-supervision levels retain the original loss because downsampled crack
boundaries are not reliable.

## Thesis contribution

The defensible contribution is not that boundary loss or clDice is new by
itself. It is the crack-specific coupling of:

- centerline continuity for long, thin defects;
- tolerance-aware boundary alignment for variable crack width;
- full-resolution-only supervision to avoid low-resolution boundary
  distortion;
- a controlled three-stage ablation on one CrackMamba backbone.

The thesis must describe this as a project method improvement and validate it
experimentally, not claim that it is the first such method in the literature.

## Controlled experiment

- Same CrackMamba architecture and no pretrained weights.
- Same deterministic 64 train / 8 validation split.
- Same batch size 1.
- Same 20 epochs, 8 training iterations and 2 validation iterations per
  epoch: 160 optimizer updates.
- Same fixed 60-case human-spot-checked AI-refined weak-label test pack.
- Separate trainer, checkpoint, prediction, evaluation, and report paths.
- Existing original and topology-only outputs remain unchanged.

## Components

- Extend `src/training/topology_loss.py` with differentiable boundary
  extraction, tolerant boundary F1 loss, and a dual-constraint wrapper.
- Generate `nnUNetTrainerCrackMambaTopologyBoundary` from the local installer.
- Add a `topology_boundary` profile to the controlled runner.
- Add the fifth model to the unified comparison report.
- Record actual metric changes and failure cases in `AGENTS.md`.

## Acceptance

- Unit tests show aligned boundaries score better than shifted or spurious
  boundaries and all gradients are finite.
- The generated trainer uses topology weight 0.2, boundary weight 0.1,
  five skeleton iterations, and two-pixel boundary tolerance.
- Training produces exactly one retained best checkpoint.
- Prediction and evaluation contain exactly 60 cases with no missing output.
- The comparison reports Dice, IoU, Precision, Recall, clDice, Boundary F1,
  connectivity, and inference time for all five models.
- Innovation claims remain limited to facts demonstrated by code and
  controlled ablation.

## Resource and delivery constraints

- Use only local code, data, and installed environments.
- Do not download papers, weights, datasets, or dependencies.
- Do not run ROS2/PX4 because flight code is out of scope.
- Do not commit, push, publish, package, or tag.
