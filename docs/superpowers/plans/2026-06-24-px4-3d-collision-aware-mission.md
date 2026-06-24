# PX4 3D Collision-Aware Bridge Mission Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Export and execute a complete collision-free PX4 bridge mission from ground start through vertical takeoff, 3D A* transit, exterior inspection, safe retreat, goal approach, vertical landing, and disarm.

**Architecture:** Add a shared axis-aligned 3D obstacle model used by waypoint validation and Gazebo scene generation. Expand the complete 2D A* route into phase-labelled 3D waypoints, validate every segment against inflated bridge volumes, then execute those roles through the existing ROS2 Offboard planner with explicit landing completion and disarm behavior.

**Tech Stack:** Python 3.10, NumPy, ROS2 Humble, `px4_msgs`, PX4 SITL, Gazebo Classic 11, `unittest`.

---

## File Structure

- Create `src/mapping/bridge_obstacles.py`: bridge occupied boxes, inflation, point containment, and segment intersection.
- Modify `src/mapping/waypoint_exporter.py`: mission phases, full A* route sampling, bridge inspection corridor, altitude assignment, and collision validation.
- Modify `scripts/generate_bridge_gazebo_scene.py`: consume shared obstacle dimensions and render phase-specific markers and route segments.
- Modify `ros2_ws/src/uav_vision_node/uav_vision_node/inspection_mission.py`: preserve expanded mission roles.
- Modify `ros2_ws/src/uav_vision_node/uav_vision_node/planner.py`: role-aware advancement, completion, landing, and disarm.
- Modify `scripts/export_inspection_waypoints_3d.py`: regenerate validated mission outputs.
- Modify tests listed below to lock down each behavior.

### Task 1: Shared Bridge Obstacle Geometry

**Files:**
- Create: `src/mapping/bridge_obstacles.py`
- Test: `tests/test_bridge_obstacles.py`
- Modify: `scripts/generate_bridge_gazebo_scene.py`

- [ ] **Step 1: Write failing obstacle geometry tests**

```python
from mapping.bridge_obstacles import (
    BRIDGE_CLEARANCE_M,
    bridge_obstacle_boxes,
    inflate_box,
    segment_intersects_box,
)


def test_bridge_obstacles_include_structural_volumes():
    names = {box.name for box in bridge_obstacle_boxes()}
    assert {
        "bridge_deck_slab",
        "box_girder",
        "left_railing",
        "right_railing",
        "pier_left",
        "pier_right",
    }.issubset(names)
    assert BRIDGE_CLEARANCE_M >= 1.55


def test_inflated_box_blocks_crossing_segment():
    girder = next(box for box in bridge_obstacle_boxes() if box.name == "box_girder")
    inflated = inflate_box(girder, BRIDGE_CLEARANCE_M)
    assert segment_intersects_box(
        (25.0, 17.0, 9.0),
        (75.0, 17.0, 9.0),
        inflated,
    )
```

- [ ] **Step 2: Run tests and verify RED**

Run:

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest tests.test_bridge_obstacles -v
```

Expected: import failure for `mapping.bridge_obstacles`.

- [ ] **Step 3: Implement obstacle primitives**

```python
from dataclasses import dataclass


BRIDGE_CLEARANCE_M = 1.55


@dataclass(frozen=True)
class AxisAlignedBox:
    name: str
    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float


def bridge_obstacle_boxes() -> list[AxisAlignedBox]:
    return [
        AxisAlignedBox("bridge_deck_slab", 26.0, 13.5, 10.85, 74.0, 20.5, 11.55),
        AxisAlignedBox("box_girder", 30.0, 15.3, 8.0, 70.0, 18.7, 10.8),
        AxisAlignedBox("left_railing", 26.0, 20.675, 11.5, 74.0, 21.025, 12.6),
        AxisAlignedBox("right_railing", 26.0, 12.975, 11.5, 74.0, 13.325, 12.6),
        AxisAlignedBox("pier_left", 28.4, 15.4, 0.0, 31.6, 18.6, 7.6),
        AxisAlignedBox("pier_right", 68.4, 15.4, 0.0, 71.6, 18.6, 7.6),
    ]


def inflate_box(box: AxisAlignedBox, margin: float) -> AxisAlignedBox:
    return AxisAlignedBox(
        box.name,
        box.min_x - margin,
        box.min_y - margin,
        box.min_z - margin,
        box.max_x + margin,
        box.max_y + margin,
        box.max_z + margin,
    )
```

Implement slab-based segment/AABB intersection using a parametric segment interval for x, y, and z.

- [ ] **Step 4: Replace duplicated major bridge dimensions in scene generation**

Import `bridge_obstacle_boxes()` and use named box centers/sizes for deck, girder, railings, and piers. Keep decorative visuals unchanged.

- [ ] **Step 5: Run focused tests**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest tests.test_bridge_obstacles tests.test_gazebo_bridge_scene -v
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
git add src/mapping/bridge_obstacles.py scripts/generate_bridge_gazebo_scene.py tests/test_bridge_obstacles.py tests/test_gazebo_bridge_scene.py
git commit -m "feat: share bridge collision geometry"
```

### Task 2: Complete A* Route to 3D Mission Expansion

**Files:**
- Modify: `src/mapping/waypoint_exporter.py`
- Modify: `tests/test_waypoint_3d_export.py`

- [ ] **Step 1: Write failing mission phase and full-path tests**

```python
def test_expands_full_path_into_collision_checked_mission():
    result = SimpleNamespace(
        inspection_targets=targets,
        ordered_targets=[bridge_target, bridge_target],
        path=[
            (7, 63),
            (7, 58),
            (20, 58),
            (28, 54),
            (50, 53),
            (75, 58),
            (92, 63),
        ],
    )
    waypoints = build_inspection_waypoints_3d(result, planner_config, WaypointExportConfig())

    roles = [waypoint.role for waypoint in waypoints]
    assert roles[0:3] == ["ground_start", "takeoff", "transit"]
    assert "inspection" in roles
    assert "retreat" in roles
    assert roles[-3:] == ["goal_approach", "landing", "ground_end"]
    assert sum(role == "transit" for role in roles) >= 2
```

Add assertions:

```python
assert waypoints[0].x_world == waypoints[1].x_world
assert waypoints[0].y_world == waypoints[1].y_world
assert waypoints[0].z_world == 0.35
assert waypoints[1].z_world == 3.0
assert waypoints[-2].x_world == waypoints[-1].x_world
assert waypoints[-2].y_world == waypoints[-1].y_world
assert waypoints[-1].z_world == 0.35
```

- [ ] **Step 2: Run test and verify RED**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest tests.test_waypoint_3d_export -v
```

Expected: current roles remain `takeoff`, `inspection`, `landing`.

- [ ] **Step 3: Extend waypoint export configuration**

Add:

```python
ground_altitude_m: float = 0.35
takeoff_altitude_m: float = 3.0
safe_cruise_altitude_m: float = 16.0
goal_approach_altitude_m: float = 3.0
max_transit_spacing_m: float = 3.0
bridge_corridor_offset_m: float = 3.0
collision_clearance_m: float = 1.55
```

- [ ] **Step 4: Expand route phases**

Build waypoints in this order:

```python
ground_start
takeoff
transit safe-climb waypoint
sampled full-path transit waypoints
inspection waypoints in the exterior bridge corridor
retreat waypoint outside the bridge inflated box
goal_approach
landing
ground_end
```

Map each inspection target occurrence to the nearest location along `result.path`; preserve repeated targets.

- [ ] **Step 5: Add path sampling**

Implement:

```python
def sample_path(points: list[tuple[int, int]], max_spacing: float) -> list[tuple[float, float]]:
    ...
```

Each consecutive sampled pair must be no farther than `max_spacing`.

- [ ] **Step 6: Add 3D segment validation**

For every consecutive world-coordinate pair:

```python
for obstacle in inflated_bridge_obstacles(config.collision_clearance_m):
    if segment_intersects_box(start, end, obstacle):
        raise ValueError(
            f"Mission segment {start_id}->{end_id} intersects inflated obstacle {obstacle.name}"
        )
```

Permit only ground/takeoff vertical segments outside obstacle footprints.

- [ ] **Step 7: Run exporter tests**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest tests.test_waypoint_3d_export tests.test_bridge_obstacles -v
```

Expected: all pass.

- [ ] **Step 8: Commit**

```bash
git add src/mapping/waypoint_exporter.py tests/test_waypoint_3d_export.py
git commit -m "feat: export full collision-aware 3d mission"
```

### Task 3: Mission Visualization and Regenerated Outputs

**Files:**
- Modify: `scripts/generate_bridge_gazebo_scene.py`
- Modify: `scripts/export_inspection_waypoints_3d.py`
- Modify: `tests/test_gazebo_bridge_scene.py`
- Modify: `tests/test_waypoint_3d_export.py`
- Regenerate: `ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world`
- Regenerate: `ros2_ws/src/uav_vision_node/worlds/bridge_inspection_px4.world`
- Regenerate: `output/inspection_waypoints_3d.csv`
- Regenerate: `output/inspection_waypoints_3d.json`

- [ ] **Step 1: Write failing visualization tests**

Require generated world text to contain:

```python
self.assertIn("ground_start_marker", world_text)
self.assertIn("takeoff_marker", world_text)
self.assertIn("transit_route_segments", world_text)
self.assertIn("goal_approach_marker", world_text)
self.assertIn("ground_end_marker", world_text)
```

Parse every route segment and verify it does not intersect an inflated obstacle.

- [ ] **Step 2: Run tests and verify RED**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest tests.test_gazebo_bridge_scene -v
```

Expected: phase markers and transit segment model are missing.

- [ ] **Step 3: Render role-specific markers**

Use:

```text
ground_start: green cylinder
takeoff: green sphere
transit: blue sphere
inspection: orange sphere
retreat: cyan sphere
goal_approach: red sphere
landing: red sphere
ground_end: red cylinder
```

- [ ] **Step 4: Render route segments**

Create cylinders between consecutive waypoints with distinct colors:

```text
takeoff/landing vertical: green/red
transit: blue
inspection: orange
retreat: cyan
```

- [ ] **Step 5: Regenerate outputs**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python scripts/export_inspection_waypoints_3d.py
.venv/bin/python scripts/generate_bridge_gazebo_scene.py
```

Expected: validated waypoint JSON and both world files are rewritten.

- [ ] **Step 6: Run tests**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest tests.test_waypoint_3d_export tests.test_gazebo_bridge_scene -v
```

- [ ] **Step 7: Commit**

```bash
git add scripts/export_inspection_waypoints_3d.py scripts/generate_bridge_gazebo_scene.py tests/test_gazebo_bridge_scene.py tests/test_waypoint_3d_export.py ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world ros2_ws/src/uav_vision_node/worlds/bridge_inspection_px4.world
git commit -m "feat: visualize collision-aware mission phases"
```

### Task 4: PX4 Role-Aware Landing and Disarm

**Files:**
- Modify: `ros2_ws/src/uav_vision_node/uav_vision_node/inspection_mission.py`
- Modify: `ros2_ws/src/uav_vision_node/uav_vision_node/planner.py`
- Modify: `tests/test_uav_inspection_mission.py`

- [ ] **Step 1: Write failing role-order and disarm tests**

Add a mission fixture containing all roles and assert they load unchanged.

Require planner source to contain:

```python
VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM
self.mission_complete
self.disarm_sent
if self.current_waypoint.role == "ground_end"
```

Add a pure helper test:

```python
def test_ground_end_requires_low_altitude_before_disarm():
    assert ground_end_reached((0.1, 0.1, -0.38), radius_m=0.6)
    assert not ground_end_reached((0.1, 0.1, -2.0), radius_m=0.6)
```

- [ ] **Step 2: Run tests and verify RED**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest tests.test_uav_inspection_mission -v
```

- [ ] **Step 3: Add mission completion state**

Initialize:

```python
self.mission_complete = False
self.disarm_sent = False
```

When `ground_end` is reached:

```python
self.publish_vehicle_command(
    VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM,
    0.0,
)
self.disarm_sent = True
self.mission_complete = True
```

Continue publishing the final setpoint briefly until disarm has been sent; stop waypoint advancement afterward.

- [ ] **Step 4: Make capture logic inspection-only**

Retain:

```python
if self.current_waypoint.role != "inspection":
    return False
```

Ensure transit, retreat, landing, and ground endpoints do not create analysis frames.

- [ ] **Step 5: Run ROS mission tests**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest tests.test_uav_inspection_mission tests.test_px4_sitl_package -v
```

- [ ] **Step 6: Rebuild ROS2 package**

```bash
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select uav_vision_node --symlink-install
```

- [ ] **Step 7: Commit**

```bash
git add ros2_ws/src/uav_vision_node/uav_vision_node/inspection_mission.py ros2_ws/src/uav_vision_node/uav_vision_node/planner.py tests/test_uav_inspection_mission.py
git commit -m "feat: complete PX4 landing and disarm sequence"
```

### Task 5: End-to-End Runtime Verification

**Files:**
- Modify if required by evidence: `ros2_ws/src/uav_vision_node/launch/bridge_px4_sitl.launch.py`
- Modify: `ros2_ws/src/uav_vision_node/docs/px4_sitl_integration.md`
- Modify: `scripts/package_px4_sitl_demo.py`

- [ ] **Step 1: Run full automated suite**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
```

Expected: all available tests pass; PyTorch-only test may remain skipped in `.venv`.

- [ ] **Step 2: Build ROS2 package**

```bash
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select uav_vision_node --symlink-install
```

- [ ] **Step 3: Launch PX4 mission**

```bash
cd /home/gty/Projects/uav_crack_inspection
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
export PX4_AUTOPILOT_DIR=/home/gty/PX4-Autopilot
ros2 launch uav_vision_node bridge_px4_sitl.launch.py
```

- [ ] **Step 4: Verify runtime evidence**

Confirm logs include, in order:

```text
Armed by external command
Takeoff detected
Advancing from ground_start
Advancing through transit
Advancing through inspection
Advancing through retreat
Advancing through goal_approach
Advancing through landing
Mission complete
Disarmed by external command
```

Inspect `/model_states` or `/fmu/out/vehicle_odometry` samples and verify no position lies inside an inflated bridge obstacle.

- [ ] **Step 5: Update documentation and package**

Document the exact `cd`-prefixed commands, role sequence, collision clearance, and fallback command. Regenerate:

```bash
cd /home/gty/Projects/uav_crack_inspection
python3 scripts/package_px4_sitl_demo.py
```

- [ ] **Step 6: Final verification**

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select uav_vision_node --symlink-install
```

- [ ] **Step 7: Commit**

```bash
git add ros2_ws/src/uav_vision_node/docs/px4_sitl_integration.md scripts/package_px4_sitl_demo.py
git commit -m "docs: package collision-aware PX4 bridge mission"
```
