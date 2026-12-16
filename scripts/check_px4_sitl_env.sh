#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
PX4_AUTOPILOT_DIR="${PX4_AUTOPILOT_DIR:-$HOME/PX4-Autopilot}"
PX4_BIN="$PX4_AUTOPILOT_DIR/build/px4_sitl_default/bin/px4"
PX4_CLASSIC_MODEL="$PX4_AUTOPILOT_DIR/Tools/simulation/gazebo-classic/sitl_gazebo-classic/models/iris_depth_camera/iris_depth_camera.sdf"

if [[ -f "/opt/ros/humble/setup.bash" ]]; then
  set +u
  source /opt/ros/humble/setup.bash
  set -u
fi

echo "PX4 SITL environment check"
echo "PX4_AUTOPILOT_DIR=$PX4_AUTOPILOT_DIR"

missing=0

check_command() {
  local command_name="$1"
  if command -v "$command_name" >/dev/null 2>&1; then
    echo "  ok: $command_name -> $(command -v "$command_name")"
  else
    echo "  missing: $command_name"
    missing=1
  fi
}

check_command ros2
check_command MicroXRCEAgent
check_command bash
check_command gazebo

if [[ -x "$PX4_BIN" ]]; then
  echo "  ok: PX4 binary -> $PX4_BIN"
else
  echo "  missing: PX4 binary -> $PX4_BIN"
  echo "  hint: build PX4 with 'make px4_sitl' inside PX4_AUTOPILOT_DIR"
  missing=1
fi

if [[ -f "$PX4_CLASSIC_MODEL" ]]; then
  echo "  ok: Gazebo Classic PX4 model -> $PX4_CLASSIC_MODEL"
else
  echo "  missing: Gazebo Classic PX4 model -> $PX4_CLASSIC_MODEL"
  missing=1
fi

if [[ -f "/opt/ros/humble/setup.bash" ]]; then
  echo "  ok: ROS2 Humble setup -> /opt/ros/humble/setup.bash"
else
  echo "  missing: /opt/ros/humble/setup.bash"
  missing=1
fi

echo
echo "Expected launch command:"
printf '  cd %q\n' "$PROJECT_ROOT"
echo "  source /opt/ros/humble/setup.bash"
echo "  source ros2_ws/install/setup.bash"
printf '  ros2 launch uav_vision_node bridge_px4_sitl.launch.py %q %q %q %q\n' \
  "px4_root:=$PX4_AUTOPILOT_DIR" \
  "waypoint_json:=$PROJECT_ROOT/output/inspection_waypoints_3d.json" \
  "capture_dir:=$PROJECT_ROOT/output/uav_inspection_captures_px4_sitl" \
  "experiment_dir:=$PROJECT_ROOT/output/flight_execution_minimal/run_01"
echo
echo "After launch, inspect the PX4/ROS2 bridge with:"
echo "  ros2 topic list | grep fmu"
echo "  ros2 topic echo /fmu/out/vehicle_odometry --once"
echo
echo "Fallback demo if PX4 SITL is unavailable:"
printf '  cd %q\n' "$PROJECT_ROOT"
echo "  source /opt/ros/humble/setup.bash"
echo "  source ros2_ws/install/setup.bash"
printf '  ros2 launch uav_vision_node bridge_realtime_flight.launch.py %q %q\n' \
  "waypoint_json:=$PROJECT_ROOT/output/inspection_waypoints_3d.json" \
  "capture_dir:=$PROJECT_ROOT/output/uav_inspection_captures"

exit "$missing"
