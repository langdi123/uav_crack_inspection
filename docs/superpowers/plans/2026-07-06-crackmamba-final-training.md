# CrackMamba Final Enhanced Training Implementation Plan

> **For agentic workers:** Execute inline using test-driven development.
> Do not commit because the user explicitly prohibited Git delivery actions.

**Goal:** Add, train, evaluate, and visually inspect a 128/16-case,
480-update topology-boundary CrackMamba final profile.

**Architecture:** Generate a final trainer that inherits the existing
topology-boundary loss trainer and overrides only schedule and deterministic
split. Reuse the profile-aware runner, direct predictor, validation-selected
geometry filter, and unified evaluator with isolated output paths.

**Tech Stack:** Python, PyTorch/CUDA, nnU-Net v2, CrackMamba, NumPy, Pillow,
unittest.

---

### Task 1: Final trainer

**Files:**
- Modify: `tests/test_structure_crack_dataset_pipeline.py`
- Modify: `scripts/install_crackmamba_smoke_trainer.py`

- [ ] Add a failing installer test for
  `nnUNetTrainerCrackMambaFinal.py`.
- [ ] Assert inherited topology-boundary trainer, batch 1, 30 epochs, 16/4
  iterations, 128/16 deterministic split, and 144-case minimum.
- [ ] Generate the final trainer with exactly those values.
- [ ] Run installer regression tests.

### Task 2: Final runner profile

**Files:**
- Modify: `tests/test_crackmamba_short_baseline.py`
- Modify: `scripts/run_crackmamba_short_baseline.py`

- [ ] Add failing assertions for profile `final`, model
  `CrackMambaTopologyBoundaryFinal`, trainer
  `nnUNetTrainerCrackMambaFinal`, and output `crackmamba_final`.
- [ ] Make `training_protocol(profile)` return the original 64/8/160 protocol
  for old profiles and 128/16/480 for final.
- [ ] Ensure training summary uses the selected profile protocol.
- [ ] Run runner tests and confirm old commands and summaries are unchanged.

### Task 3: CUDA preflight and training

**Files generated:**
- `third_party/CrackMamba/nnunetv2/training/nnUNetTrainer/nnUNetTrainerCrackMambaFinal.py`
- `output/crackmamba_final/training_summary.json`

- [ ] Install and import the final trainer.
- [ ] Run one CUDA topology-boundary forward/backward check.
- [ ] Train the final profile for 480 optimizer updates.
- [ ] Retain only `checkpoint_best.pth`.

### Task 4: Raw final inference and evaluation

**Files generated:**
- `output/crackmamba_final/test_predictions/`
- `output/segmentation_evaluation/crackmamba_final/`

- [ ] Predict the unchanged 60-case weak-label test pack.
- [ ] Evaluate all unified segmentation metrics.
- [ ] Compare raw final metrics with controlled topology-boundary raw metrics.

### Task 5: Final validation geometry selection

**Files generated:**
- `output/crackmamba_final_geometry/validation_predictions/`
- `output/crackmamba_final_geometry/selection/`
- `output/crackmamba_final_geometry/test_predictions/`
- `output/segmentation_evaluation/crackmamba_final_geometry/`

- [ ] Predict all 60 independent `imagesVal` cases with the final checkpoint.
- [ ] Select from the fixed 36 geometry candidates under recall tolerance
  0.03.
- [ ] Freeze and apply the chosen configuration to raw final test masks while
  verifying raw hashes remain unchanged.
- [ ] Evaluate the 60 cleaned outputs.

### Task 6: Comparison, inspection, and verification

**Files:**
- Modify generated: `output/segmentation_evaluation/model_comparison/`
- Modify: `AGENTS.md`

- [ ] Add raw final and geometry-final methods without deleting prior rows.
- [ ] Inspect `bridge_deck_0273_7049_52`, best, and worst overlays.
- [ ] Record protocol, metrics, mask-quality interpretation, and limitations.
- [ ] Run the full lightweight suite and CUDA-focused tests.
- [ ] Audit 60 labels and verify prediction/evaluation/checkpoint counts.
- [ ] Run `git diff --check`; do not commit, push, publish, package, or run
  ROS2/PX4.
