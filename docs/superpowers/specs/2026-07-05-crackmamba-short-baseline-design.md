# CrackMamba Short Baseline Design

## Goal

Produce an original CrackMamba baseline checkpoint and evaluate it against the
same fixed 60-case human-spot-checked weak-label pack used by Tiny U-Net and
Standard U-Net.

## Constraints

- Use only the existing local CrackMamba checkout, CUDA environment, nnU-Net
  workspace, and preprocessed Dataset502.
- Do not download pretrained weights or dependencies.
- Keep training short because one historical batch-1 smoke epoch took about
  61 seconds.
- Do not add topology or boundary losses in this baseline.
- Do not describe weak-label metrics as formal human-ground-truth accuracy.

## Chosen approach

Generate an `nnUNetTrainerCrackMambaThesisShort` class from the existing
installer. It reuses the original CrackMamba architecture with pretrained
weights disabled, batch size 1, three epochs, one training iteration and one
validation iteration per epoch, and a deterministic 64/8 subset. Checkpointing
remains enabled so nnU-Net writes best and final checkpoints.

Use fold 0 and `checkpoint_best.pth`. The upstream nnU-Net Predictor crashes
with this CrackMamba/CUDA combination, so prediction keeps nnU-Net plans,
normalization, resampling, checkpoint format, and shape restoration but runs
one full 256×256 patch at a time in the main process. Deep supervision stays
enabled and only the full-resolution output is retained.

## Components

- Extend `scripts/install_crackmamba_smoke_trainer.py` to generate the short
  thesis trainer alongside the existing smoke trainers.
- Add `scripts/prepare_crackmamba_evaluation_pack.py` to stage accepted PNGs
  as nnU-Net `_0000.png` inputs and convert native prediction PNGs into the
  project mask/overlay convention.
- Add `scripts/run_crackmamba_short_baseline.py` to define reproducible train
  and predict commands, execute them when requested, time each phase, and
  write JSON summaries.
- Add `scripts/predict_crackmamba_direct.py` for single-process prediction
  without nnU-Net multiprocessing or Predictor state management.
- Reuse `scripts/evaluate_segmentation_predictions.py`.
- Extend the model comparison invocation to include CrackMamba without
  changing prior Tiny/Standard results.

## Data flow

```text
existing preprocessed Dataset502
-> CrackMamba short trainer (64/8, 3 epochs, batch 1)
-> checkpoint_best.pth
-> fixed 60 accepted images staged as *_0000.png
-> single-process nnU-Net preprocessing + CrackMamba forward
-> *_mask.png + *_overlay.png
-> unified weak-label evaluator
-> Tiny / Standard / CrackMamba comparison
```

## Failure handling

- Refuse to train if local workspace, plans, or CrackMamba checkout is absent.
- Refuse prediction when the best checkpoint is absent.
- Refuse finalization if any accepted case lacks a direct prediction.
- Keep native nnU-Net outputs separate from normalized project outputs.
- Record command, elapsed time, checkpoint, and case count in summaries.

## Acceptance

- Installer tests prove the generated trainer has the fixed resource limits
  and deterministic 64/8 split.
- Pack tests prove 60-compatible staging and mask/overlay normalization.
- Runner tests prove exact local environment and direct command construction.
- Real short training writes `checkpoint_best.pth`.
- Real prediction yields exactly 60 masks and 60 overlays.
- Unified evaluation reports 60 evaluated and 0 missing.
- Three-model CSV/JSON/Markdown comparison is generated.
