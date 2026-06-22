# UAV Inspection Mission Node

This node executes the 3D waypoint mission exported from `output/inspection_waypoints_3d.json`.

## Topics

Published:

```text
/fmu/in/offboard_control_mode
/fmu/in/trajectory_setpoint
/fmu/in/vehicle_command
```

Subscribed:

```text
/camera/image_raw
/fmu/out/vehicle_odometry
```

## Default Mission

The launch file defaults to `structure_kind_filter=bridge`, so the bridge scene uses:

```text
takeoff -> bridge inspection waypoints -> landing
```

The full waypoint file still contains slope waypoints. Use an empty `structure_kind_filter` to execute all structures, or use `slope` for slope-only inspection.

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
uav_inspection_planner
```

`gazebo_flight_driver` subscribes to `/fmu/in/trajectory_setpoint`, moves the `inspection_uav` model through Gazebo `/set_entity_state`, and publishes `/fmu/out/vehicle_odometry` so the planner can advance waypoints from real feedback.

The bridge world loads `gazebo_ros_state` as a world plugin. If `/set_entity_state` is missing, regenerate the world and rebuild the package:

```bash
cd /home/gty/Projects/uav_crack_inspection
python3 scripts/generate_bridge_gazebo_scene.py
cd ros2_ws
colcon build --packages-select uav_vision_node
```

By default the node waits for `/fmu/out/vehicle_odometry` before moving to the next waypoint. This is the real PX4 mode.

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
