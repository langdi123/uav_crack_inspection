# PX4 Close-up Domain and ROI Optimization Implementation Plan

> **For agentic workers:** Execute inline with test-driven development. Do not
> commit, push, package, or publish because the repository instructions forbid
> Git delivery unless explicitly requested.

**Goal:** Remove simulation-only visual contamination, center the four crack
targets, and restrict CrackMamba inference to an auditable structure-surface ROI.

**Architecture:** Scene generation separates fallback presentation visuals from
the clean PX4 capture world. Waypoint generation supplies surface-specific
heights. The closed-loop runner crops a normalized ROI before inference and
restores every prediction to full-image coordinates before existing
postprocessing, quantification, and projection.

**Tech Stack:** Python 3.10, Pillow, NumPy, unittest, ROS2 Humble, Gazebo Classic.

---

### Task 1: Clean PX4 capture world

**Files:**
- Modify: `tests/test_gazebo_bridge_scene.py`
- Modify: `scripts/generate_bridge_gazebo_scene.py`

- [ ] Add a failing assertion that fallback world contains target visuals while
  PX4 world excludes them.
- [ ] Run the focused test and confirm failure.
- [ ] Make `build_world_sdf` include target visuals only for fallback.
- [ ] Regenerate worlds and confirm the focused test passes.

### Task 2: Center target geometry

**Files:**
- Modify: `tests/test_waypoint_3d_export.py`
- Modify: `tests/test_closeup_imaging_preview.py`
- Modify: `src/mapping/waypoint_exporter.py`

- [ ] Add failing assertions for deck height `15.0 m`, web height `11.3 m`,
  four unique points, and in-view geometry.
- [ ] Run focused tests and confirm failure.
- [ ] Update `bridge_feature_points`.
- [ ] Regenerate waypoints and static preview; confirm focused tests pass.

### Task 3: Add full-coordinate ROI inference

**Files:**
- Modify: `tests/test_inspection_closed_loop.py`
- Modify: `scripts/run_inspection_closed_loop.py`

- [ ] Add failing tests for normalized ROI bounds, staged crop dimensions,
  transform audit columns, and full-frame mask restoration.
- [ ] Run focused tests and confirm failure.
- [ ] Add ROI configuration and crop staging.
- [ ] Restore native predictions into a full-frame black mask at ROI bounds.
- [ ] Confirm focused tests pass.

### Task 4: Regenerate and verify

**Files:**
- Regenerate: `output/inspection_waypoints_3d.csv`
- Regenerate: `output/inspection_waypoints_3d.json`
- Regenerate: `ros2_ws/src/uav_vision_node/worlds/*.world`
- Regenerate: `output/gazebo_closeup_imaging/*`
- Update: `AGENTS.md`

- [ ] Run generators.
- [ ] Run all lightweight tests.
- [ ] Run `git diff --check`.
- [ ] Build `uav_vision_node`.
- [ ] Validate both world SDF files and the custom camera model.
- [ ] Run the existing 12-image capture set into a new ROI output directory.
- [ ] Record automated results honestly; leave dynamic framing for a new PX4 run.

### Task 5: Prevent ROI-induced false acceptance

**Files:**
- Modify: `tests/test_inspection_closed_loop.py`
- Modify: `scripts/run_inspection_closed_loop.py`

- [ ] Add a failing test for an abnormally long skeleton that passes the area
  gate.
- [ ] Add normalized skeleton length to measurements and quality decisions.
- [ ] Keep `max_foreground_ratio=0.05`; set the topology gate default to `0.80`.
- [ ] Re-run the old capture set and confirm obvious long-edge predictions remain
  review-only.
