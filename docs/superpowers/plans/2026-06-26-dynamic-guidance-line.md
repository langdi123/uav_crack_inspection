# Dynamic Guidance Line Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Display only a live cyan line from the UAV to its currently tracked Carrot, with no orange ball and no fixed route preview.

**Architecture:** Add eight collision-free Gazebo line-segment models and extend the display-only visualizer to combine fresh odometry and Carrot data into bounded segment poses. Update segments sequentially through `/set_entity_state`; hide them when inputs are stale.

**Tech Stack:** Python 3.10, ROS2 Humble, Gazebo Classic 11, `gazebo_msgs/SetEntityState`, `px4_msgs/VehicleOdometry`, `unittest`.

---

### Task 1: Define dynamic line geometry

**Files:**
- Modify: `tests/test_uav_inspection_mission.py`
- Modify: `ros2_ws/src/uav_vision_node/uav_vision_node/carrot_visualizer.py`

- [ ] Write failing tests for evenly spaced ENU segment poses, yaw/pitch orientation, finite-value rejection, and hiding positions.
- [ ] Run the focused tests and confirm failure because the geometry helper does not exist.
- [ ] Add a pure `build_guidance_line_frame` helper returning eight segment poses.
- [ ] Run the focused tests and confirm they pass.

### Task 2: Drive the line from UAV odometry and Carrot

**Files:**
- Modify: `tests/test_uav_inspection_mission.py`
- Modify: `ros2_ws/src/uav_vision_node/uav_vision_node/carrot_visualizer.py`

- [ ] Write failing source/behavior tests for the odometry subscription, freshness timeout, sequential request queue, and absence of flight-control publishers.
- [ ] Run the tests and confirm the new expectations fail.
- [ ] Store the latest finite odometry and Carrot, apply `origin_ned`, generate frames on a timer, and send one Gazebo request at a time.
- [ ] Hide all segments when either input is stale.
- [ ] Run the focused tests and confirm they pass.

### Task 3: Replace static visuals in both worlds

**Files:**
- Modify: `tests/test_gazebo_bridge_scene.py`
- Modify: `scripts/generate_bridge_gazebo_scene.py`
- Regenerate: `ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world`
- Regenerate: `ros2_ws/src/uav_vision_node/worlds/bridge_inspection_px4.world`

- [ ] Change scene tests to require eight `guidance_line_segment_*` models and reject `nav_carrot` plus `inspection_route_preview`.
- [ ] Run the scene tests and confirm they fail against the existing worlds.
- [ ] Generate eight hidden, dynamic, collision-free cyan segment models and remove the old ball and fixed preview.
- [ ] Regenerate both worlds and confirm the scene tests pass.

### Task 4: Launch, docs, and verification

**Files:**
- Modify: `ros2_ws/src/uav_vision_node/launch/bridge_px4_sitl.launch.py`
- Modify: `ros2_ws/src/uav_vision_node/launch/bridge_realtime_flight.launch.py`
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `ros2_ws/src/uav_vision_node/docs/bridge_gazebo_scene.md`
- Modify: `ros2_ws/src/uav_vision_node/docs/uav_inspection_mission.md`
- Modify: `ros2_ws/src/uav_vision_node/docs/px4_sitl_integration.md`

- [ ] Update launch tests and parameters for segment prefix/count, odometry topic, timer rate, and freshness timeout.
- [ ] Update generated and hand-written documentation to describe only the dynamic UAV-to-Carrot line.
- [ ] Run `python -m unittest discover -s tests -v`.
- [ ] Build `uav_vision_node` with `colcon build --packages-select uav_vision_node --symlink-install`.
- [ ] Inspect installed worlds and launches, then run `git diff --check`.
- [ ] Do not commit and do not package a ZIP.
