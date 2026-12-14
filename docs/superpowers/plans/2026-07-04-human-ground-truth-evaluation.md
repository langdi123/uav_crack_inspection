# Human Ground-Truth Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate a safe manual-annotation pack for Dataset502 test images and provide dependency-light segmentation evaluation with topology and boundary metrics.

**Architecture:** Keep annotation preparation, annotation auditing, reusable metric computation, and prediction evaluation separate. Put all image-metric logic in a ROS-independent `src/evaluation` module and test it with tiny synthetic masks.

**Tech Stack:** Python 3.10, NumPy, Pillow, unittest.

---

### Task 1: Annotation pack preparation

**Files:**
- Create: `scripts/prepare_human_ground_truth_pack.py`
- Test: `tests/test_human_ground_truth_pipeline.py`

- [ ] Write a failing test that creates one Dataset502-style test case and expects the six pack entries, a `pending` manifest row, and preserved draft edits after rerun.
- [ ] Run `.venv/bin/python -m unittest tests.test_human_ground_truth_pipeline.HumanGroundTruthPipelineTest.test_prepares_annotation_pack_and_preserves_drafts -v`; expect import failure.
- [ ] Implement `prepare_annotation_pack(project_root, dataset_dir, output_dir, split="test", overwrite_drafts=False)` using file copies and Pillow overlays.
- [ ] Re-run the focused test; expect pass.

### Task 2: Annotation audit

**Files:**
- Create: `scripts/audit_human_ground_truth.py`
- Modify: `tests/test_human_ground_truth_pipeline.py`

- [ ] Write failing tests for a valid pending mask and invalid verified non-binary/size-mismatched masks.
- [ ] Run the focused audit tests; expect import failure.
- [ ] Implement `audit_annotation_pack(pack_dir, expected_cases=None)` and CSV/JSON/Markdown reports under `audit/`.
- [ ] Re-run the focused audit tests; expect pass.

### Task 3: Segmentation metrics

**Files:**
- Create: `src/evaluation/__init__.py`
- Create: `src/evaluation/segmentation_metrics.py`
- Modify: `tests/test_human_ground_truth_pipeline.py`

- [ ] Write failing tests for identical, disjoint, boundary-tolerant, fragmented, and empty masks.
- [ ] Run the metric tests; expect import failure.
- [ ] Implement binary-mask validation, Zhang-Suen skeletonization, component counting, boundary extraction/dilation, and `compute_segmentation_metrics`.
- [ ] Re-run the metric tests; expect pass.

### Task 4: Verified prediction evaluation

**Files:**
- Create: `scripts/evaluate_segmentation_predictions.py`
- Modify: `tests/test_human_ground_truth_pipeline.py`
- Modify: `AGENTS.md`

- [ ] Write a failing integration test proving only `verified` rows are evaluated and CSV/JSON/Markdown outputs are generated.
- [ ] Run the focused integration test; expect import failure.
- [ ] Implement `evaluate_predictions(pack_dir, prediction_dir, output_dir, source_model, strict=True)`.
- [ ] Re-run the focused test and then the full new test module; expect pass.
- [ ] Generate the real 60-case annotation pack and run its audit; expect 60 valid files and 60 pending annotations.
- [ ] Update `AGENTS.md` with the generated pack location and pending manual-annotation state.
- [ ] Run `git diff --check` and the full lightweight unittest suite; do not stage or commit.
