# CrackMamba Short Baseline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Train and evaluate an original CrackMamba short baseline on the fixed 60-case weak-label test pack.

**Architecture:** Generate a bounded nnU-Net trainer that reuses the local original CrackMamba network, then stage the accepted test pack for native nnU-Net inference and normalize outputs for the existing evaluator. A small runner records reproducible commands and timings while keeping training, native prediction, and normalized output directories distinct.

**Tech Stack:** Python, PyTorch, CrackMamba, nnU-Net v2, NumPy, Pillow, unittest, JSON/CSV/Markdown

---

### Task 1: Short CrackMamba trainer

**Files:**
- Modify: `scripts/install_crackmamba_smoke_trainer.py`
- Modify: `tests/test_structure_crack_dataset_pipeline.py`

- [ ] Add a failing test requiring `nnUNetTrainerCrackMambaThesisShort.py`.
- [ ] Require three epochs, one train iteration, one validation iteration, batch size 1, no pretrained weights, and a deterministic 64/8 split.
- [ ] Run the focused test and confirm it fails because the trainer is absent.
- [ ] Extend the installer and run the focused test until it passes.

### Task 2: Evaluation pack adapter

**Files:**
- Create: `scripts/prepare_crackmamba_evaluation_pack.py`
- Create: `tests/test_crackmamba_short_baseline.py`

- [ ] Add a failing integration test that stages an accepted image as `_0000.png`.
- [ ] Require native prediction normalization to `_mask.png`, target/prediction overlay generation, and a 1-case summary.
- [ ] Run the test and confirm failure because the adapter is absent.
- [ ] Implement staging and finalization, then confirm the test passes.

### Task 3: Reproducible runner and direct predictor

**Files:**
- Create: `scripts/run_crackmamba_short_baseline.py`
- Create: `scripts/predict_crackmamba_direct.py`
- Modify: `tests/test_crackmamba_short_baseline.py`

- [ ] Add failing tests for exact train and predict commands and environment paths.
- [ ] Require direct prediction to use fold 0, `checkpoint_best.pth`, deep supervision, and the full-resolution output.
- [ ] Run tests and confirm failure because the runner is absent.
- [ ] Implement command construction, execution, timing, and JSON summary writing.
- [ ] Run the focused tests and confirm they pass.

### Task 4: Real short experiment

**Generated outputs:**
- `crackmamba_workspace/nnUNet_results/.../nnUNetTrainerCrackMambaThesisShort.../fold_0/`
- `output/crackmamba_short_baseline/`
- `output/segmentation_evaluation/crackmamba/`

- [ ] Install the generated short trainer.
- [ ] Run three short epochs with checkpointing enabled.
- [ ] Confirm `checkpoint_best.pth` exists before inference.
- [ ] Stage all 60 accepted inputs and run native nnU-Net prediction.
- [ ] Normalize predictions to 60 masks and 60 overlays.
- [ ] Run the unified evaluator.

### Task 5: Comparison and verification

**Files:**
- Modify: `AGENTS.md`

- [ ] Generate a three-model comparison by passing Tiny U-Net, Standard U-Net, and CrackMamba summaries to `compare_segmentation_models.py`.
- [ ] Record the actual protocol, metrics, runtime, outputs, and weak-label caveat in `AGENTS.md`.
- [ ] Run lightweight tests, CUDA-focused tests, annotation audit, output-count checks, and `git diff --check`.
- [ ] Inspect representative best and worst CrackMamba overlays.
