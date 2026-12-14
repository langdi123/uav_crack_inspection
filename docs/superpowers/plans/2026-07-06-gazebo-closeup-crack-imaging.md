# Gazebo Close-up Crack Imaging Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate and validate a PX4/Gazebo bridge scene whose four inspection captures contain close-up, surface-attached, branched cracks instead of sky-dominated bridge silhouettes.

**Architecture:** Keep the existing mission and scene generators as sources of truth. Add a project-owned pitched-camera PX4 model, deterministic surface crack segments, corrected inspection coordinates, and a static geometry preview; then regenerate, build, and run the existing PX4 and offline analysis chains.

**Tech Stack:** Python 3.10, SDF 1.5/1.7, ROS2 Humble launch, Gazebo Classic 11, PX4 SITL, Pillow, `unittest`.

---

### Task 1: Correct inspection viewpoints

**Files:**
- Modify: `src/mapping/waypoint_exporter.py`
- Modify: `tests/test_waypoint_3d_export.py`

- [ ] Write a failing test asserting the four feature tuples are:

```python
(
    ("桥面特征点", 35.0, 10.0, 14.0),
    ("桥侧特征点1", 35.0, 10.0, 10.2),
    ("桥侧特征点2", 50.0, 10.0, 10.2),
    ("桥侧特征点3", 65.0, 10.0, 10.2),
)
```

- [ ] Run:

```bash
.venv/bin/python -m unittest tests.test_waypoint_3d_export -v
```

Expected: coordinate assertion fails against the old `y=17/z=16` and `z=13.5` values.

- [ ] Change only `WaypointExportConfig.bridge_feature_points`, regenerate JSON/CSV, and rerun the focused test.

### Task 2: Add the fixed-pitch PX4 camera model

**Files:**
- Create: `ros2_ws/src/uav_vision_node/models/iris_inspection_camera/model.config`
- Create: `ros2_ws/src/uav_vision_node/models/iris_inspection_camera/model.sdf`
- Modify: `ros2_ws/src/uav_vision_node/setup.py`
- Modify: `ros2_ws/src/uav_vision_node/launch/bridge_px4_sitl.launch.py`
- Modify: `tests/test_gazebo_bridge_scene.py`
- Modify: `tests/test_px4_sitl_package.py`

- [ ] Add failing assertions for:

```text
model://iris
model://depth_camera
0.1 0 -0.05 0 0.3491 0
models/iris_inspection_camera
GAZEBO_MODEL_PATH
```

- [ ] Run focused tests and observe missing model/install/path failures.

- [ ] Add the SDF model, install its files through `setup.py`, prepend the installed package models path after sourcing PX4 Gazebo setup, and rerun tests.

### Task 3: Generate surface-attached branched cracks

**Files:**
- Modify: `scripts/generate_bridge_gazebo_scene.py`
- Modify: `tests/test_gazebo_bridge_scene.py`

- [ ] Add failing tests for a public `bridge_crack_layouts()` description:

```python
layouts = bridge_crack_layouts()
self.assertEqual(len(layouts), 4)
self.assertTrue(all(len(layout["segments"]) >= 5 for layout in layouts))
self.assertEqual(layouts[0]["surface"], "deck")
self.assertTrue(all(layout["surface"] == "web" for layout in layouts[1:]))
```

Assert deck `z=11.56`, web `y=15.27`, widths `0.025–0.045`, and world include `model://iris_inspection_camera`.

- [ ] Verify RED, implement deterministic deck `x-y` and web `x-z` segment builders, and verify GREEN.

### Task 4: Generate static preview assets

**Files:**
- Create: `scripts/generate_closeup_imaging_preview.py`
- Create: `tests/test_closeup_imaging_preview.py`
- Generate: `output/gazebo_closeup_imaging/`

- [ ] Test `generate_closeup_preview()` using temporary output and assert:

```text
target_geometry.json
camera_frustum_preview.png
crack_layout_preview.png
verification_summary.json
targets_in_view=4
```

- [ ] Verify RED, implement the projection/diagram generator using Pillow, verify GREEN, and run it on the real waypoint/layout data.

### Task 5: Regenerate, build, and dynamically validate

**Files:**
- Regenerate waypoint/world/docs assets.
- Modify: `AGENTS.md`
- Generate: `output/uav_inspection_captures_px4_closeup/`
- Generate: `output/inspection_closed_loop_closeup/`

- [ ] Run generation:

```bash
.venv/bin/python scripts/export_inspection_waypoints_3d.py
.venv/bin/python scripts/generate_bridge_gazebo_scene.py
.venv/bin/python scripts/generate_closeup_imaging_preview.py
```

- [ ] Run all tests, `git diff --check`, and ROS2 package build.

- [ ] Launch PX4 SITL with the independent capture directory, monitor until land/disarm, and clean processes.

- [ ] Run the offline closed loop on the new captures.

- [ ] Record exact capture count, mask quality results, outputs, commands, and any remaining dynamic limitation in `AGENTS.md`. Do not commit or publish.
