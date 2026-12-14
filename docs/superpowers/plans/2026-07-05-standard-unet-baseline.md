# Standard U-Net Baseline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Train, infer, evaluate, and compare a resource-controlled standard U-Net baseline on the fixed 60-case weak-label test pack.

**Architecture:** Add a four-level U-Net that reuses the existing Tiny U-Net data and training helpers. Keep prediction and comparison as separate CLI components so checkpoints, masks, unified metrics, and thesis tables remain independently reproducible.

**Tech Stack:** Python, PyTorch, NumPy, Pillow, unittest, CSV/JSON/Markdown

---

### Task 1: Standard U-Net model and trainer

**Files:**
- Create: `scripts/train_standard_structure_unet.py`
- Create: `tests/test_standard_structure_unet.py`

- [ ] Write tests requiring a four-level model with input/output shape equality and a one-batch training checkpoint.
- [ ] Run the focused tests and confirm failure because the module is missing.
- [ ] Implement `StandardStructureUNet` and `train_standard_unet` by reusing existing dataset, loss, epoch, prediction, and device helpers.
- [ ] Run the focused tests and confirm they pass.

### Task 2: Fixed-pack inference

**Files:**
- Create: `scripts/predict_standard_structure_unet.py`
- Modify: `tests/test_standard_structure_unet.py`

- [ ] Add tests for direct `--help` CLI loading and original-resolution pack predictions.
- [ ] Run the focused tests and confirm failure because inference is missing.
- [ ] Implement checkpoint loading and 60-case mask/overlay generation using existing prediction utilities.
- [ ] Run the focused tests and confirm they pass.

### Task 3: Model comparison report

**Files:**
- Create: `scripts/compare_segmentation_models.py`
- Create: `tests/test_segmentation_model_comparison.py`

- [ ] Add a test requiring deterministic CSV, JSON, and Markdown output from two synthetic model summaries.
- [ ] Run the test and confirm failure because comparison is missing.
- [ ] Implement summary loading, metric normalization, ranking, and report writing.
- [ ] Run the focused test and confirm it passes.

### Task 4: Controlled experiment

**Files generated:**
- `output/standard_structure_unet/`
- `output/segmentation_evaluation/standard_unet/`
- `output/segmentation_evaluation/model_comparison/`

- [ ] Train with 64 train cases, 8 validation cases, 20 epochs, 128px images, batch size 2, base width 16, and seed 42.
- [ ] Predict all 60 accepted test cases.
- [ ] Run the existing unified evaluator.
- [ ] Generate the Tiny U-Net versus standard U-Net comparison report.

### Task 5: Project memory and verification

**Files:**
- Modify: `AGENTS.md`

- [ ] Record actual standard U-Net protocol, metrics, paths, and weak-label caveat.
- [ ] Audit the annotation pack.
- [ ] Run the lightweight full test suite and PyTorch-focused tests.
- [ ] Confirm 60 masks and 60 overlays, run `git diff --check`, and inspect representative overlays.
