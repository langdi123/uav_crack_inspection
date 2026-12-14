# PX4 SITL Virtual UAV Integration

This note describes the virtual-realistic UAV path for the bridge crack inspection demo.

## Version Status

The `v0.5.5` 47-waypoint PX4 SITL mission was run successfully on 2026-06-24, including takeoff, inspection captures, return, `NAV_LAND`, landing, and disarm.

`v0.6.0` adds dynamic Carrot guidance, contiguous role guidance, AABB safety fallback, invalid/stale odometry handling, a cleaned scene, and a separate display-only visualizer. The current bridge mission has 16 waypoints and four unique inspection targets: one bridge-deck feature followed by three bridge-side features, each visited once before proceeding to the goal. On 2026-06-26, 117 tests ran (116 passed and one Tiny U-Net/PyTorch environment test was skipped), the ROS2 package built successfully, and installation checks passed. The full `v0.6.0` PX4 SITL flight has not yet been manually accepted and must not be described as already run.

## Goal

Use PX4 SITL flight dynamics in simulation while keeping the existing inspection pipeline:

```text
inspection_waypoints_3d.json
-> PX4 Offboard setpoints
-> PX4 SITL virtual UAV dynamics
-> /fmu/out/vehicle_odometry
-> image capture / analysis / 3D defect localization
```

This does not replace the current fallback demo. The stable `bridge_realtime_flight.launch.py`
path still uses the Gazebo `set_entity_state` driver and should be kept for defense backup.

## Environment Check

Run:

```bash
cd /home/gty/Projects/uav_crack_inspection
bash scripts/check_px4_sitl_env.sh
```

The script checks:

- `PX4_AUTOPILOT_DIR`
- `build/px4_sitl_default/bin/px4`
- `MicroXRCEAgent`
- ROS2 Humble setup
- `ros2 topic list` hints for `/fmu/*` topics

## Launch

```bash
cd /home/gty/Projects/uav_crack_inspection
bash scripts/cleanup_gazebo_ros.sh
source /opt/ros/humble/setup.bash
cd ros2_ws
colcon build --packages-select uav_vision_node --symlink-install
source install/setup.bash
cd ..
export PX4_AUTOPILOT_DIR=/home/gty/PX4-Autopilot
bash scripts/check_px4_sitl_env.sh
ros2 launch uav_vision_node bridge_px4_sitl.launch.py
```

The simulator path is Gazebo Classic 11 with PX4's `iris_depth_camera` model embedded in `bridge_inspection_px4.world`. The baseline path was verified for `v0.5.5`; the new `v0.6.0` behavior still requires manual flight acceptance.

Important launch arguments:

```bash
cd /home/gty/Projects/uav_crack_inspection
ros2 launch uav_vision_node bridge_px4_sitl.launch.py \
  px4_root:=/home/gty/PX4-Autopilot \
  px4_model:=iris_depth_camera \
  waypoint_json:=/home/gty/Projects/uav_crack_inspection/output/inspection_waypoints_3d.json \
  capture_dir:=/home/gty/Projects/uav_crack_inspection/output/uav_inspection_captures_px4_sitl
```

- `px4_root`: PX4-Autopilot root containing `build/px4_sitl_default`.
- `px4_model`: Gazebo Classic model suffix; default `iris_depth_camera`.
- `world_path`: bridge PX4 world without the fallback placeholder UAV.
- `waypoint_json`: exported 3D mission.
- `capture_dir`: PX4 camera and analyzer output directory.

Planner parameters set by both main launches include:

```text
dynamic_guidance_enabled=true
guidance_base_lookahead_m=4.0
guidance_minimum_lookahead_m=1.5
guidance_maximum_lookahead_m=8.0
guidance_speed_gain_s=0.45
guidance_curvature_gain_m=3.0
guidance_curvature_sample_m=3.0
guidance_projection_backtrack_m=1.0
guidance_projection_forward_m=18.0
guidance_safe_sample_step_m=0.25
odometry_timeout_s=2.0
```

Dynamic guidance is used only across contiguous `transit`, `retreat`, and `goal_approach` role ranges. Inflated bridge AABBs limit the forward Carrot. If no safe forward progress remains, the published trajectory setpoint holds the current vehicle position.

Invalid NaN/Inf odometry is ignored. Stale odometry older than `odometry_timeout_s` disables dynamic guidance and prevents waypoint advancement until fresh data returns.

## Guidance Topics and Visualizer

```bash
ros2 topic echo /uav/guidance/carrot_ned
ros2 topic echo /uav/guidance/status
```

- `/uav/guidance/carrot_ned`: `[north, east, down, yaw]`.
- `/uav/guidance/status`: JSON with role, route progress, Carrot progress, lookahead, cross-track error, `safety_limited`, and `holding_for_safety`.

`carrot_visualizer` subscribes to both the latest Carrot and vehicle odometry. It arranges eight collision-free cyan segments between the UAV and its currently tracked Carrot. There is no orange sphere and no fixed full-route preview. The node does not publish PX4 trajectory setpoints or commands and cannot control the flight. If either input is invalid or stale, it hides the segments below the world.

The PX4 launch sets `origin_ned=[7.0, 7.0, -0.06]` because PX4 odometry and setpoints are local to the spawn origin, while Gazebo displays world ENU coordinates. The visualizer applies this origin before converting NED to ENU, removing the fixed Carrot-to-world offset. The fallback launch uses a zero origin because its driver already publishes world-referenced NED. The PX4 Iris spawn height is kept near the body collision clearance instead of 0.35 m to avoid a startup drop that can trigger unstable velocity estimates and accelerometer-bias preflight failures.

## Fallback

If PX4 SITL or MicroXRCEAgent is unavailable, run the stable fallback:

```bash
cd /home/gty/Projects/uav_crack_inspection
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
ros2 launch uav_vision_node bridge_realtime_flight.launch.py
```

That fallback keeps the same planner/analyzer outputs and is suitable for a defense demo.

## Manual Acceptance Checklist

1. Run cleanup, source ROS2, build, and source the local install.
2. Start `bridge_px4_sitl.launch.py`.
3. Confirm there is no orange Carrot sphere, fixed route preview, or legacy blue route column.
4. Confirm one cyan line follows from the moving UAV to its currently tracked Carrot without a fixed origin offset.
5. Verify the order deck feature -> side feature 1 -> side feature 2 -> side feature 3 -> goal, with no repeated inspection target.
6. Echo both guidance topics and confirm finite values plus reasonable role/progress changes.
7. Observe full takeoff, inspection, return, `NAV_LAND`, landing, and disarm.
8. Confirm mission-complete logs and captured inspection outputs.

To preserve a log without creating a package:

```bash
cd /home/gty/Projects/uav_crack_inspection
mkdir -p output/logs
ros2 launch uav_vision_node bridge_px4_sitl.launch.py \
  2>&1 | tee output/logs/v0.6.0_px4_sitl_acceptance.log
```

`scripts/package_px4_sitl_demo.py` remains available for an explicitly requested delivery bundle. It is not a default validation step, and routine verification does not require a ZIP.
