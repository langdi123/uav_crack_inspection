# CrackMamba Topology-Boundary Loss Implementation Plan

> **For agentic workers:** Execute inline with test-driven development. Do not
> create commits because the user explicitly prohibited Git delivery actions.

**Goal:** Implement and evaluate a full-resolution topology-boundary dual
constraint for the controlled CrackMamba thesis experiment.

**Architecture:** Extend the existing loss module with a tolerant
morphological boundary F1 objective, wrap the unchanged nnU-Net base loss with
topology and boundary terms, then expose it through a generated trainer and an
isolated runner profile. Reuse the fixed 60-case evaluation protocol.

**Tech Stack:** Python, PyTorch, nnU-Net v2, CrackMamba, unittest.

---

### Task 1: Boundary objective

**Files:**
- Modify: `src/training/topology_loss.py`
- Modify: `tests/test_topology_loss.py`

- [ ] Add a failing test where a perfectly aligned thin crack has lower
  tolerant boundary loss than a shifted crack.
- [ ] Run the CUDA-environment test and confirm failure because
  `tolerant_boundary_f1_loss` is absent.
- [ ] Implement foreground probability conversion, soft morphological
  boundary extraction, two-pixel tolerance dilation, and soft Boundary F1.
- [ ] Add a failing gradient test for `TopologyBoundaryAwareLoss`.
- [ ] Implement the wrapper with topology weight `0.2`, boundary weight `0.1`,
  skeleton iterations `5`, and boundary tolerance `2`.
- [ ] Run `tests.test_topology_loss` and confirm all tests pass.

### Task 2: Generated trainer

**Files:**
- Modify: `scripts/install_crackmamba_smoke_trainer.py`
- Modify: `tests/test_structure_crack_dataset_pipeline.py`

- [ ] Add a failing installer test for
  `nnUNetTrainerCrackMambaTopologyBoundary.py`.
- [ ] Generate a trainer inheriting the controlled thesis-short trainer and
  returning `TopologyBoundaryAwareLoss(super()._build_loss(), ...)`.
- [ ] Run the installer test and inspect the generated trainer imports and
  constants.

### Task 3: Isolated experiment profile

**Files:**
- Modify: `scripts/run_crackmamba_short_baseline.py`
- Modify: `tests/test_crackmamba_short_baseline.py`

- [ ] Add failing command/path assertions for profile
  `topology_boundary`.
- [ ] Add model `CrackMambaTopologyBoundary`, trainer
  `nnUNetTrainerCrackMambaTopologyBoundary`, and output directory
  `output/crackmamba_topology_boundary`.
- [ ] Run runner tests and confirm baseline and topology profiles remain
  unchanged.

### Task 4: Preflight and controlled training

**Files:**
- Generate:
  `third_party/CrackMamba/nnunetv2/training/nnUNetTrainer/nnUNetTrainerCrackMambaTopologyBoundary.py`
- Generate: `output/crackmamba_topology_boundary/training_summary.json`

- [ ] Install the generated trainer.
- [ ] Import the trainer in the `uav_vision` environment.
- [ ] Run one CUDA forward/backward pass and verify finite loss and gradients.
- [ ] Train `topology_boundary` for the unchanged 160 optimizer updates.
- [ ] Retain only `checkpoint_best.pth`.

### Task 5: Prediction, evaluation, and ablation

**Files:**
- Generate: `output/crackmamba_topology_boundary/test_predictions/`
- Generate:
  `output/segmentation_evaluation/crackmamba_topology_boundary/`
- Modify generated report:
  `output/segmentation_evaluation/model_comparison/`

- [ ] Predict the fixed 60 accepted cases.
- [ ] Run unified evaluation with source model
  `CrackMambaTopologyBoundary`.
- [ ] Compare Tiny U-Net, Standard U-Net, original CrackMamba,
  CrackMamba+Topology, and CrackMamba+Topology+Boundary.
- [ ] Inspect best and worst overlays, especially circular holes, shadows, and
  low-contrast cracks.
- [ ] Report actual trade-offs without requiring the new method to win.

### Task 6: Project memory and verification

**Files:**
- Modify: `AGENTS.md`

- [ ] Record protocol, metrics, output paths, interpretation, and remaining
  limits.
- [ ] Run the complete lightweight unittest suite.
- [ ] Run PyTorch/CUDA loss and runner tests.
- [ ] Audit all 60 weak-label cases.
- [ ] Verify 60 masks, 60 overlays, 60 metric rows, zero missing predictions,
  one checkpoint, and `git diff --check`.
- [ ] Do not run Git commit/push, packaging, release, ROS2, or PX4.
