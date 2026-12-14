# Engineering Quantification and Output Cleanup Implementation Plan

> **For agentic workers:** Execute inline using test-driven development.
> Do not commit because the user prohibited Git delivery actions.

**Goal:** Quantify all Final geometry masks with explicit calibration and
grading guards, generate thesis assets, and safely remove obsolete visual
outputs.

**Architecture:** A dependency-light core module computes pixel and calibrated
measurements. A batch script joins masks with the accepted test manifest and
creates CSV/JSON/Markdown/overlay assets. Cleanup runs only after verification
against a fixed allowlist rooted under `output/`.

**Tech Stack:** Python, NumPy, Pillow, unittest.

---

### Task 1: Engineering measurement core

**Files:**
- Create: `src/core/crack_engineering_quantification.py`
- Create: `tests/test_crack_engineering_quantification.py`

- [ ] Add failing tests for weighted skeleton length, scale conversion,
  uncertainty bounds, grading, insufficient resolution, and missing
  calibration.
- [ ] Implement calibration, grade profile, measurement result, chamfer width,
  and guarded classification.
- [ ] Run the focused test module to green.

### Task 2: Batch report

**Files:**
- Create: `scripts/quantify_final_crack_masks.py`
- Modify: `tests/test_crack_engineering_quantification.py`

- [ ] Add a failing temporary-pack test for CSV, JSON, Markdown, overlays,
  templates, and pending-calibration status.
- [ ] Implement batch mask loading, accepted-manifest joining, reports, and
  explicit blank physical fields.
- [ ] Ensure optional calibration and grade JSON files activate physical
  outputs only when complete.
- [ ] Run the batch test and core regression tests.

### Task 3: Final mask quantification

**Files generated:**
- `output/engineering_quantification/`

- [ ] Quantify all 60
  `output/crackmamba_final_geometry/test_predictions/*_mask.png`.
- [ ] Verify 60 rows, overlays, pixel measurements, and pending calibration.
- [ ] Inspect representative report entries.

### Task 4: Safe output cleanup

**Files generated:**
- `output/cleanup_manifest.json`

- [ ] Resolve the fixed obsolete allowlist and verify every path is under the
  project `output/` directory.
- [ ] Record existing paths and byte sizes before deletion.
- [ ] Delete only approved obsolete paths using PowerShell native filesystem
  operations.
- [ ] Record deleted and retained canonical assets.

### Task 5: Project memory and verification

**Files:**
- Modify: `AGENTS.md`

- [ ] Record measurement capability, calibration/standard blockers, output
  paths, and cleanup scope.
- [ ] Run the full lightweight test suite.
- [ ] Re-audit 60 labels.
- [ ] Verify Final raw/geometry predictions, evaluations, engineering rows,
  overlays, and retained flight/planning/3D assets.
- [ ] Verify obsolete allowlist paths are absent.
- [ ] Run `git diff --check`; do not run Git delivery actions.
