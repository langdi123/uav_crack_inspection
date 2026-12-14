# CrackMamba Controlled Baseline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Retrain the original CrackMamba baseline for 160 optimizer updates and regenerate the fixed 60-case comparison.

**Architecture:** Reuse the existing bounded trainer, deterministic split, direct single-process predictor, evaluator, and comparison report. Change only the training schedule and its recorded metadata so any improvement is attributable to additional optimization rather than model or postprocessing changes.

**Tech Stack:** Python, PyTorch, CrackMamba, nnU-Net v2, unittest, JSON/CSV/Markdown

---

### Task 1: Controlled schedule

**Files:**
- Modify: `scripts/install_crackmamba_smoke_trainer.py`
- Modify: `scripts/run_crackmamba_short_baseline.py`
- Modify: `tests/test_structure_crack_dataset_pipeline.py`
- Modify: `tests/test_crackmamba_short_baseline.py`

- [ ] Write failing tests requiring 20 epochs, 8 train iterations, 2 validation iterations, and an early-stop bound of 20.
- [ ] Run focused tests and confirm they fail against the three-update schedule.
- [ ] Update generated trainer and summary metadata.
- [ ] Run focused tests and confirm they pass.

### Task 2: Controlled training

**Generated outputs:**
- `crackmamba_workspace/nnUNet_results/.../fold_0/checkpoint_best.pth`
- `output/crackmamba_short_baseline/training_summary.json`

- [ ] Install the updated trainer.
- [ ] Train from scratch for the controlled schedule.
- [ ] Retain only `checkpoint_best.pth`.

### Task 3: Prediction and evaluation

**Generated outputs:**
- `output/crackmamba_short_baseline/test_predictions/`
- `output/segmentation_evaluation/crackmamba/`
- `output/segmentation_evaluation/model_comparison/`

- [ ] Regenerate 60 direct predictions and overlays.
- [ ] Run the unified evaluator for 60 accepted cases.
- [ ] Regenerate the Tiny/Standard/CrackMamba comparison.
- [ ] Inspect representative best and worst overlays.

### Task 4: Verification and memory

**Files:**
- Modify: `AGENTS.md`

- [ ] Record the actual schedule, runtime, metrics, and output paths.
- [ ] Run lightweight and CUDA-focused tests.
- [ ] Audit annotation status and count generated outputs.
- [ ] Run `git diff --check`.
