# Inspection Closed Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and run a reproducible offline pipeline that selects four stable PX4 SITL captures and produces Final CrackMamba masks, geometry-cleaned masks, pixel measurements, 3D projections, and a bridge defect report.

**Architecture:** A new `scripts/run_inspection_closed_loop.py` owns orchestration and run-state recording while reusing the existing predictor, geometry filter, measurement core, projector, and report generator. CUDA inference runs as a controlled `uav_vision` subprocess; unit tests inject lightweight stage functions and never require PyTorch.

**Tech Stack:** Python 3.10, Pillow, NumPy, CSV/JSON, existing CrackMamba/nnU-Net CUDA environment, `unittest`.

---

### Task 1: Stable capture selection

**Files:**
- Create: `scripts/run_inspection_closed_loop.py`
- Create: `tests/test_inspection_closed_loop.py`

- [ ] **Step 1: Write the failing stable-selection test**

```python
def test_selects_latest_valid_capture_per_waypoint(self):
    rows = [
        capture("wp_005_01", "100", valid_raw_1),
        capture("wp_005_01", "200", valid_raw_2),
        capture("wp_007_01", "300", valid_raw_3),
    ]
    selected = select_stable_captures(
        rows,
        image_width=4,
        image_height=3,
        expected_waypoints=2,
    )
    self.assertEqual(
        [(item.waypoint_id, item.stamp_ns) for item in selected],
        [("wp_005_01", 200), ("wp_007_01", 300)],
    )
```

Add separate tests proving that short RAW files, missing files, non-numeric timestamps, and non-finite pose values are rejected, and that an expected-waypoint mismatch raises `ValueError`.

- [ ] **Step 2: Run the test and verify RED**

Run:

```bash
.venv/bin/python -m unittest tests.test_inspection_closed_loop -v
```

Expected: import failure because `scripts.run_inspection_closed_loop` does not exist.

- [ ] **Step 3: Implement the capture record and selector**

Implement these public interfaces:

```python
@dataclass(frozen=True)
class SelectedCapture:
    waypoint_id: str
    stamp_ns: int
    image_path: Path
    position_ned: tuple[float, float, float]
    quaternion_wxyz: tuple[float, float, float, float]

def read_capture_index(path: Path) -> list[dict[str, str]]: ...

def select_stable_captures(
    rows: list[dict[str, str]],
    image_width: int,
    image_height: int,
    expected_waypoints: int,
) -> list[SelectedCapture]: ...

def stage_selected_captures(
    captures: list[SelectedCapture],
    output_dir: Path,
    image_width: int,
    image_height: int,
) -> tuple[Path, Path]: ...
```

`stage_selected_captures` writes `input/<case_id>_0000.png`, `pack/images/<case_id>.png`, `pack/annotation_manifest.csv`, and `selected_captures.csv`. The case ID is `<waypoint_id>_<stamp_ns>`.

- [ ] **Step 4: Run the focused tests and verify GREEN**

Run:

```bash
.venv/bin/python -m unittest tests.test_inspection_closed_loop -v
```

Expected: all capture-selection tests pass.

- [ ] **Step 5: Do not commit**

The repository instructions and user request prohibit Git commits for this task.

### Task 2: Pipeline orchestration and failure state

**Files:**
- Modify: `scripts/run_inspection_closed_loop.py`
- Modify: `tests/test_inspection_closed_loop.py`

- [ ] **Step 1: Write failing orchestration tests**

```python
def test_runs_stages_in_order_and_writes_completed_summary(self):
    calls = []
    stages = PipelineStages(
        infer=lambda context: calls.append("infer") or {"cases": 2},
        postprocess=lambda context: calls.append("postprocess") or {"cases": 2},
        quantify=lambda context: calls.append("quantify") or {"cases": 2},
        project=lambda context: calls.append("project") or {"point_count": 3},
        report=lambda context: calls.append("report") or {"defect_count": 1},
    )
    summary = run_closed_loop(config, stages=stages)
    self.assertEqual(
        calls,
        ["infer", "postprocess", "quantify", "project", "report"],
    )
    self.assertEqual(summary["status"], "completed")

def test_stops_after_failed_stage_and_records_error(self):
    stages = PipelineStages(
        infer=lambda context: {"cases": 2},
        postprocess=lambda context: (_ for _ in ()).throw(RuntimeError("bad mask")),
        quantify=must_not_run,
        project=must_not_run,
        report=must_not_run,
    )
    with self.assertRaisesRegex(RuntimeError, "bad mask"):
        run_closed_loop(config, stages=stages)
    summary = json.loads((output_dir / "pipeline_summary.json").read_text())
    self.assertEqual(summary["status"], "failed")
    self.assertEqual(summary["failed_stage"], "postprocess")
```

- [ ] **Step 2: Run the tests and verify RED**

Run:

```bash
.venv/bin/python -m unittest tests.test_inspection_closed_loop -v
```

Expected: missing `PipelineStages`, `ClosedLoopConfig`, or `run_closed_loop`.

- [ ] **Step 3: Implement orchestration**

Add:

```python
@dataclass(frozen=True)
class ClosedLoopConfig:
    capture_dir: Path
    output_dir: Path
    image_width: int = 848
    image_height: int = 480
    expected_waypoints: int = 4

@dataclass(frozen=True)
class PipelineStages:
    infer: Callable[[PipelineContext], dict[str, object]]
    postprocess: Callable[[PipelineContext], dict[str, object]]
    quantify: Callable[[PipelineContext], dict[str, object]]
    project: Callable[[PipelineContext], dict[str, object]]
    report: Callable[[PipelineContext], dict[str, object]]

def run_closed_loop(
    config: ClosedLoopConfig,
    stages: PipelineStages | None = None,
) -> dict[str, object]: ...
```

Initialize every stage as `pending`, mark the active stage `running`, then `completed`. On exceptions mark the active stage `failed`, write the exception type and message, persist `pipeline_summary.json`, and re-raise.

- [ ] **Step 4: Run tests and verify GREEN**

Run:

```bash
.venv/bin/python -m unittest tests.test_inspection_closed_loop -v
```

Expected: orchestration success and failure tests pass.

- [ ] **Step 5: Do not commit**

No Git action.

### Task 3: Production inference, postprocessing, quantification, projection, and reporting

**Files:**
- Modify: `scripts/run_inspection_closed_loop.py`
- Modify: `tests/test_inspection_closed_loop.py`

- [ ] **Step 1: Write failing adapter tests**

Test command construction without launching CUDA:

```python
command = build_inference_command(context)
self.assertEqual(
    command[0],
    "/home/gty/miniconda3/envs/uav_vision/bin/python",
)
self.assertIn("scripts/predict_crackmamba_direct.py", command)
self.assertIn("nnUNetTrainerCrackMambaFinal__nnUNetPlans__2d", command)
```

Test quantification from a temporary cleaned mask:

```python
summary = quantify_cleaned_predictions(context)
self.assertEqual(summary["cases"], 1)
self.assertEqual(summary["calibration_required_cases"], 1)
self.assertTrue((analysis_dir / "inspection_analysis_metrics.csv").is_file())
self.assertTrue((analysis_dir / "skeletons" / f"{case_id}_skeleton.png").is_file())
```

- [ ] **Step 2: Run tests and verify RED**

Run:

```bash
.venv/bin/python -m unittest tests.test_inspection_closed_loop -v
```

Expected: production adapter functions are undefined.

- [ ] **Step 3: Implement the production adapters**

Implement:

```python
def run_final_inference(context: PipelineContext) -> dict[str, object]: ...
def run_geometry_postprocessing(context: PipelineContext) -> dict[str, object]: ...
def quantify_cleaned_predictions(context: PipelineContext) -> dict[str, object]: ...
def run_projection(context: PipelineContext) -> dict[str, object]: ...
def run_report(context: PipelineContext) -> dict[str, object]: ...
```

Inference invokes:

```bash
/home/gty/miniconda3/envs/uav_vision/bin/python \
  scripts/predict_crackmamba_direct.py \
  --input-dir output/inspection_closed_loop/input \
  --output-dir output/inspection_closed_loop/native_predictions \
  --model-dir crackmamba_workspace/nnUNet_results/Dataset502_SDNETStructureCrackSample/nnUNetTrainerCrackMambaFinal__nnUNetPlans__2d \
  --checkpoint-name checkpoint_best.pth \
  --device cuda
```

Normalize native `<case_id>.png` files to `raw_predictions/<case_id>_mask.png`. Geometry postprocessing calls `postprocess_predictions` with the generated pack and `output/crackmamba_final_geometry/selection/selected_config.json`.

Quantification calls `measure_crack_mask`, writes `analysis/measurements.csv`, `analysis/measurements.json`, masks, skeletons, overlays, and a projection-compatible `inspection_analysis_metrics.csv` containing selected NED position and quaternion fields. Physical fields remain empty and `grade_status=calibration_required`.

Projection calls `project_analysis_to_3d`; reporting calls `generate_bridge_defect_report`.

- [ ] **Step 4: Run focused tests and verify GREEN**

Run:

```bash
.venv/bin/python -m unittest tests.test_inspection_closed_loop -v
```

Expected: selection, orchestration, command, quantification, and failure tests all pass.

- [ ] **Step 5: Do not commit**

No Git action.

### Task 4: Actual four-frame run and documentation

**Files:**
- Modify: `AGENTS.md`
- Generate: `output/inspection_closed_loop/`

- [ ] **Step 1: Run the real pipeline**

Run:

```bash
/home/gty/miniconda3/envs/uav_vision/bin/python \
  scripts/run_inspection_closed_loop.py \
  --capture-dir output/uav_inspection_captures_px4_sitl \
  --output-dir output/inspection_closed_loop \
  --expected-waypoints 4
```

Expected: four stable captures selected, four Final CrackMamba predictions and geometry-cleaned masks produced, followed by four measurements, projection assets, and report assets.

- [ ] **Step 2: Verify generated facts**

Run:

```bash
.venv/bin/python -m unittest tests.test_inspection_closed_loop -v
.venv/bin/python -m unittest discover -s tests -v
git diff --check
```

Inspect `pipeline_summary.json` and assert:

```text
status=completed
selected_capture_count=4
inference.cases=4
postprocess.cases=4
quantification.cases=4
```

- [ ] **Step 3: Update project memory**

Record exact output paths, selected frames, model checkpoint, geometry configuration, measurement status, 3D point count, defect count, test totals, and the fact that PX4/Gazebo was not rerun.

- [ ] **Step 4: Do not commit**

No Git action.
