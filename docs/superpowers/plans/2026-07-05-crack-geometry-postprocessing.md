# Crack Geometry Postprocessing Implementation Plan

> **For agentic workers:** Execute inline using test-driven development.
> Do not commit because the user explicitly prohibited Git delivery actions.

**Goal:** Add validation-selected crack-geometry filtering and compare cleaned
topology-boundary predictions with untouched raw predictions.

**Architecture:** A dependency-light evaluation module extracts reusable
component geometry and applies an immutable filter configuration. Separate
scripts select a configuration on Dataset502 validation predictions and apply
the frozen configuration to the fixed test pack.

**Tech Stack:** Python, NumPy, Pillow, existing segmentation metrics, unittest.

---

### Task 1: Component geometry

**Files:**
- Create: `src/evaluation/crack_geometry_postprocessing.py`
- Create: `tests/test_crack_geometry_postprocessing.py`

- [ ] Write failing tests for retaining a thin diagonal crack, retaining a
  branching crack, removing a small blob, and removing a compact circular
  component.
- [ ] Run the new test module and confirm imports fail because the geometry
  module does not exist.
- [ ] Implement immutable `GeometryFilterConfig` and `ComponentGeometry`,
  eight-connected component extraction, covariance axes, skeleton audit
  length, covariance-axis mean width, and component decisions.
- [ ] Run tests and confirm all synthetic morphology cases pass.

### Task 2: Validation selection

**Files:**
- Create: `scripts/select_crack_geometry_filter.py`
- Modify: `tests/test_crack_geometry_postprocessing.py`

- [ ] Write a failing test that creates synthetic validation masks and checks
  the candidate count, recall constraint, selected configuration, CSV, and
  JSON outputs.
- [ ] Implement the fixed 36-candidate grid and validation-only selection.
- [ ] Compute candidate Dice, precision, recall, removed pixels, and case
  count without touching test data.
- [ ] Run the test and confirm deterministic selection.

### Task 3: Batch application

**Files:**
- Create: `scripts/postprocess_crack_predictions.py`
- Modify: `tests/test_crack_geometry_postprocessing.py`

- [ ] Write a failing end-to-end test for normalized cleaned masks, overlays,
  component audit CSV, and prediction summary.
- [ ] Implement loading the frozen JSON configuration, filtering every
  `*_mask.png`, preserving case IDs, and generating red-prediction/blue-target
  overlays.
- [ ] Record source model, postprocessor name, selected validation artifact,
  component counts, and runtime.
- [ ] Run the batch test and confirm raw source masks are unchanged.

### Task 4: Validation prediction and selection

**Files generated:**
- `output/crackmamba_topology_boundary_geometry/validation_predictions/`
- `output/crackmamba_topology_boundary_geometry/selection/`

- [ ] Run the frozen topology-boundary checkpoint on all 60 `imagesVal`
  images.
- [ ] Verify 60 native masks match the 60 `labelsVal` targets.
- [ ] Run the 36-candidate selector and save `selected_config.json`,
  `candidate_metrics.csv`, and `selection_summary.json`.
- [ ] Inspect the chosen thresholds and validation raw-versus-cleaned metrics.

### Task 5: Frozen test application and evaluation

**Files generated:**
- `output/crackmamba_topology_boundary_geometry/test_predictions/`
- `output/segmentation_evaluation/crackmamba_topology_boundary_geometry/`
- `output/segmentation_evaluation/model_comparison/`

- [ ] Apply the frozen validation configuration to the untouched 60 raw test
  masks.
- [ ] Run unified evaluation once on the cleaned test masks.
- [ ] Add the postprocessed method to the comparison without replacing raw
  CrackMamba topology-boundary metrics.
- [ ] Inspect `bridge_deck_0273_7049_52` plus the best and worst cleaned cases.

### Task 6: Documentation and verification

**Files:**
- Modify: `AGENTS.md`

- [ ] Record the selected configuration, validation protocol, test metrics,
  improvement or regression, output paths, and raw/cleaned distinction.
- [ ] Run the full lightweight unittest suite.
- [ ] Re-run the 60-case annotation audit.
- [ ] Verify 60 validation masks, 36 candidates, 60 cleaned test masks,
  60 overlays, 60 evaluation rows, zero missing cases, and unchanged raw mask
  hashes.
- [ ] Run `git diff --check`; do not commit, push, publish, package, or run
  ROS2/PX4.
