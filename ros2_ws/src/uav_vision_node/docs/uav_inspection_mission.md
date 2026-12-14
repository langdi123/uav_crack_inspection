# UAV Inspection Mission Node

This node executes the 3D waypoint mission exported from `output/inspection_waypoints_3d.json`.

## Topics

Published:

```text
/fmu/in/offboard_control_mode
/fmu/in/trajectory_setpoint
/fmu/in/vehicle_command
/uav/guidance/carrot_ned
/uav/guidance/status
```

Subscribed:

```text
/camera/image_raw
/fmu/out/vehicle_odometry
```

`/uav/guidance/carrot_ned` 发布 `[north, east, down, yaw]`。`/uav/guidance/status` 发布 JSON 字符串，字段包括 `role`、路线/Carrot 进度、前视距离、横向误差、`safety_limited` 和 `holding_for_safety`。

## Default Mission

The launch file defaults to `structure_kind_filter=bridge`. The current bridge demo exports 16 waypoints and uses:

```text
takeoff
-> bridge-deck feature
-> bridge-side feature 1
-> bridge-side feature 2
-> bridge-side feature 3
-> goal approach
-> landing
```

Each of the four bridge features is inspected exactly once. The demo no longer inserts a second visit to the same high-risk point. Generic path-planning data can still carry `revisit_required`, but the explicit bridge mission disables it.

## Preview

```bash
cd /home/gty/Projects/uav_crack_inspection
python3 scripts/export_uav_inspection_mission_preview.py
```

Output:

```text
output/uav_inspection_mission_preview/uav_inspection_mission_preview.csv
output/uav_inspection_mission_preview/uav_inspection_mission_preview.json
```

## Launch

```bash
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select uav_vision_node
source install/setup.bash
ros2 launch uav_vision_node bridge_inspection_mission.launch.py
```

## Realtime Gazebo Flight

Use this launch when you want to see the UAV model move in Gazebo. Stop any older `bridge_inspection_mission.launch.py` process first, otherwise duplicate planner nodes can run at the same time.

```bash
cd /home/gty/Projects/uav_crack_inspection
bash scripts/cleanup_gazebo_ros.sh
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select uav_vision_node
source install/setup.bash
ros2 launch uav_vision_node bridge_realtime_flight.launch.py
```

This starts:

```text
bridge_inspection.world
gazebo_flight_driver
carrot_visualizer
uav_inspection_planner
inspection_analyzer
```

The realtime launch gives Gazebo a startup window before starting mission nodes: `gazebo_flight_driver` starts after about 10 seconds, and `uav_inspection_planner` starts after about 12 seconds. The realtime launch uses the classic `gazebo --verbose` GUI entry point because standalone `gzclient` can exit with code `-6` in this WSL desktop setup. If Gazebo exits, the launch shuts down the realtime flight nodes instead of leaving them waiting for missing Gazebo services.

Do not force `ALSOFT_DRIVERS=null` or an empty `GAZEBO_MODEL_DATABASE_URI` on the GUI entry point; either can make `gazebo` exit before a window appears in this environment.

`gazebo_flight_driver` subscribes to `/fmu/in/trajectory_setpoint`, moves the `inspection_uav` model through Gazebo `/set_entity_state`, and publishes `/fmu/out/vehicle_odometry` so the planner can advance waypoints from real feedback.

Dynamic guidance applies to contiguous `transit`, `retreat`, and `goal_approach` role ranges. The controller projects fresh odometry onto the route, computes a speed/curvature-dependent lookahead, and limits the Carrot against inflated bridge AABBs. If the safe Carrot cannot advance beyond current route progress, the planner publishes the current position as a hold command.

Non-finite position, velocity, or quaternion odometry is ignored. Odometry older than `odometry_timeout_s` is stale and cannot advance the mission or drive dynamic guidance; both main launches currently set the timeout to `2.0` seconds.

`carrot_visualizer` is display-only. It subscribes to `/uav/guidance/carrot_ned` and `/fmu/out/vehicle_odometry`, then arranges eight short Gazebo models as a cyan line from the UAV to its currently tracked Carrot. It does not publish `/fmu/in/trajectory_setpoint`, does not send `VehicleCommand`, and does not control the aircraft.

For PX4 SITL, the visualizer adds the launch parameter `origin_ned=[7.0, 7.0, -0.06]` to both local-NED endpoints before converting them to Gazebo world ENU. The fallback driver uses `origin_ned=[0.0, 0.0, 0.0]`. Invalid or stale input hides the complete line below the world. The PX4 Iris spawn height is kept near the body collision clearance so that the estimator does not see an initial drop as unstable velocity.

The world also defines the default GUI camera `inspection_overview_camera`. It contains no orange Carrot sphere and no fixed route preview. Eight initially hidden display segments become visible only after fresh odometry and Carrot messages are available.

The realtime launch is tuned for visible demo motion:

```text
speed_mps: 12.0
waypoint_hold_ticks: 8
image_capture_interval_s: 1.0
model_update_period_s: 0.1
capture_settle_ticks: 3
dynamic_guidance_enabled: true
odometry_timeout_s: 2.0
```

If the UAV appears stuck, check the terminal first:

```text
Waiting for Gazebo /set_entity_state service
```

means the world is still loading. Once the service is ready, `gazebo_flight_driver` prints each received setpoint and the remaining distance. If Gazebo reports `Address already in use`, run `bash scripts/cleanup_gazebo_ros.sh` before launching again.

If the terminal shows that the planner and `gazebo_flight_driver` are running but no Gazebo window appears, first run:

```bash
cd /home/gty/Projects/uav_crack_inspection
bash scripts/check_gazebo_gui_env.sh
```

This checks `DISPLAY`, WSLg/X11 socket availability, `xdpyinfo` display access, Gazebo executables, stale processes, and whether the installed world launch still uses the stable `gazebo --verbose` GUI entry point. In this project, no picture is usually not a `colcon build` failure; it means the Gazebo GUI process exited or the current terminal session cannot open a display.

When the script reports `No X11 socket found` or `xdpyinfo cannot open DISPLAY=:0`, restart WSLg from Windows PowerShell and then reopen the Ubuntu terminal:

```powershell
wsl --shutdown
```

Repeated `/set_entity_state` timeout warnings mean Gazebo is receiving model-state service requests faster than it can answer them. The realtime driver keeps one pending service future, updates the visual model at 10 Hz, and skips a visual update if the previous request is still pending. The planner saves camera frames only after the UAV has reached an inspection waypoint, then waits `capture_settle_ticks` planner ticks before capture so repeated yaw-only viewpoints can settle before images are written.

The bridge world loads `gazebo_ros_state` as a world plugin. If `/set_entity_state` is missing, regenerate the world and rebuild the package:

```bash
cd /home/gty/Projects/uav_crack_inspection
python3 scripts/generate_bridge_gazebo_scene.py
cd ros2_ws
colcon build --packages-select uav_vision_node
```

By default the node waits for `/fmu/out/vehicle_odometry` before moving to the next waypoint. This is the real PX4 mode.

Monitor dynamic guidance without opening another GUI:

```bash
ros2 topic echo /uav/guidance/carrot_ned
ros2 topic echo /uav/guidance/status
```

The full `v0.6.0` PX4 SITL flight was manually accepted on 2026-07-04. Repeated runs should still verify that there is no orange sphere or fixed route, that one live cyan UAV-to-Carrot line has no fixed endpoint offset, and that four unique inspection visits complete before return, `NAV_LAND`, landing, and disarm.

For a dry-run waypoint demo without PX4 odometry:

```bash
ros2 launch uav_vision_node bridge_inspection_mission.launch.py \
  advance_without_odometry:=true \
  waypoint_hold_ticks:=15
```

Captured camera payloads and pose index are written to:

```text
output/uav_inspection_captures/
├── images/
└── capture_index.csv
```

The image files currently store the raw `sensor_msgs/Image.data` payload with a `.raw` extension. Later steps can add `cv_bridge` conversion to PNG/JPEG when the simulated camera encoding is fixed.

For the current Gazebo camera (`640x480`, `rgb8`), convert raw captures to PNG previews with:

```bash
cd /home/gty/Projects/uav_crack_inspection
python3 scripts/convert_uav_captures_to_png.py
```

Output:

```text
output/uav_inspection_captures/previews/
output/uav_inspection_captures/capture_preview_index.csv
```
