# Tiny U-Net Test Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Predict and evaluate all 60 Dataset502 test images with the existing Tiny U-Net checkpoint.

**Architecture:** Preserve label provenance through a `human_spot_checked` state, add a standalone checkpoint inference script, and feed its binary masks into the existing dependency-light evaluator.

**Tech Stack:** Python 3.10, PyTorch, NumPy, Pillow, unittest.

---

### Task 1: Human spot-check state

**Files:**
- Modify: `scripts/prepare_human_ground_truth_pack.py`
- Modify: `scripts/audit_human_ground_truth.py`
- Modify: `scripts/update_annotation_status.py`
- Modify: `scripts/evaluate_segmentation_predictions.py`
- Test: `tests/test_human_ground_truth_pipeline.py`

- [ ] Write failing tests for `human_spot_checked`, `evaluation_ready`, and weak-label evaluation.
- [ ] Implement the new state while keeping `formal_ready` restricted to `verified`.
- [ ] Mark the 60 accepted masks as `human_spot_checked`.

### Task 2: Tiny U-Net batch inference

**Files:**
- Create: `scripts/predict_tiny_structure_unet.py`
- Create: `tests/test_tiny_unet_inference.py`

- [ ] Write a failing one-case checkpoint inference test.
- [ ] Implement checkpoint loading, original-size mask output, overlays, and summary JSON.
- [ ] Run the focused test in `/home/gty/miniconda3/envs/uav_vision/bin/python`.

### Task 3: Real 60-case evaluation

**Files:**
- Modify: `AGENTS.md`

- [ ] Run Tiny U-Net inference for all 60 cases.
- [ ] Run unified segmentation evaluation.
- [ ] Identify the ten lowest-Dice cases.
- [ ] Update current project status without claiming formal human truth.
- [ ] Run lightweight tests, focused PyTorch inference tests, and `git diff --check`.
