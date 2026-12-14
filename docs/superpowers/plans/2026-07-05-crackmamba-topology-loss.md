# CrackMamba Topology Loss Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Train and evaluate a CrackMamba variant with a differentiable soft-clDice continuity loss.

**Architecture:** Implement topology loss as a tested project module and wrap the existing nnU-Net deep-supervision loss only at full resolution. Generate a separate topology trainer and make the existing runner profile-aware so baseline and topology artifacts cannot overwrite one another.

**Tech Stack:** Python, PyTorch, nnU-Net v2, CrackMamba, unittest, NumPy, Pillow

---

### Task 1: Differentiable topology loss

**Files:**
- Create: `src/training/topology_loss.py`
- Create: `tests/test_topology_loss.py`

- [ ] Write failing tests for identical, fragmented, and differentiable masks.
- [ ] Run with `uav_vision` and confirm failure because the module is absent.
- [ ] Implement soft morphology, skeletonization, clDice, and the base-loss wrapper.
- [ ] Run focused tests and confirm they pass.

### Task 2: Generated topology trainer

**Files:**
- Modify: `scripts/install_crackmamba_smoke_trainer.py`
- Modify: `tests/test_structure_crack_dataset_pipeline.py`

- [ ] Add a failing test requiring `nnUNetTrainerCrackMambaTopology.py`.
- [ ] Require inheritance from the controlled trainer and topology weight 0.2 with five iterations.
- [ ] Extend the installer and confirm all trainer tests pass.

### Task 3: Profile-aware runner

**Files:**
- Modify: `scripts/run_crackmamba_short_baseline.py`
- Modify: `scripts/prepare_crackmamba_evaluation_pack.py`
- Modify: `tests/test_crackmamba_short_baseline.py`

- [ ] Add failing tests for distinct baseline/topology commands and paths.
- [ ] Add profile configuration while preserving baseline defaults.
- [ ] Record topology model/trainer names in prediction summaries.
- [ ] Run focused tests and confirm they pass.

### Task 4: Topology experiment

**Generated outputs:**
- `crackmamba_workspace/nnUNet_results/...nnUNetTrainerCrackMambaTopology.../`
- `output/crackmamba_topology/`
- `output/segmentation_evaluation/crackmamba_topology/`

- [ ] Train the topology profile for 160 updates.
- [ ] Retain only its best checkpoint.
- [ ] Generate and normalize 60 predictions.
- [ ] Run unified evaluation.

### Task 5: Four-model comparison and verification

**Files:**
- Modify: `AGENTS.md`

- [ ] Generate the four-model comparison report.
- [ ] Inspect best and worst topology overlays.
- [ ] Record actual protocol, metrics, runtime, and limitations.
- [ ] Run lightweight tests, CUDA tests, annotation audit, output counts, and
  `git diff --check`.
