#!/usr/bin/env bash
set -euo pipefail

patterns=(
  "bridge_realtime_flight.launch.py"
  "bridge_px4_sitl.launch.py"
  "bridge_inspection_mission.launch.py"
  "bridge_inspection_world.launch.py"
  "uav_vision_node/lib/uav_vision_node/gazebo_flight_driver"
  "uav_vision_node/lib/uav_vision_node/planner"
  "uav_vision_node/lib/uav_vision_node/inspection_analyzer"
  "gazebo_flight_driver"
  "inspection_analyzer"
  "MicroXRCEAgent"
  "px4 -i 0"
  "gzserver"
  "gzclient"
  "gazebo --verbose"
)

echo "Cleaning stale Gazebo/ROS2 inspection processes..."
for pattern in "${patterns[@]}"; do
  if pgrep -f "$pattern" >/dev/null 2>&1; then
    echo "  stopping: $pattern"
    pkill -f "$pattern" || true
  fi
done

sleep 0.5

if pgrep -f "gzserver|gzclient|gazebo_flight_driver|inspection_analyzer|MicroXRCEAgent|px4 -i 0|uav_vision_node/lib/uav_vision_node/planner|uav_vision_node/lib/uav_vision_node/inspection_analyzer" >/dev/null 2>&1; then
  echo "Some Gazebo/ROS2 processes are still running; forcing cleanup..."
  pkill -9 -f "gzserver|gzclient|gazebo_flight_driver|inspection_analyzer|MicroXRCEAgent|px4 -i 0|uav_vision_node/lib/uav_vision_node/planner|uav_vision_node/lib/uav_vision_node/inspection_analyzer" || true
  sleep 0.5
fi

if pgrep -f "gzserver|gzclient|gazebo_flight_driver|inspection_analyzer|MicroXRCEAgent|px4 -i 0|uav_vision_node/lib/uav_vision_node/planner|uav_vision_node/lib/uav_vision_node/inspection_analyzer" >/dev/null 2>&1; then
  echo "Some Gazebo/ROS2 processes are still running after forced cleanup:"
  pgrep -af "gzserver|gzclient|gazebo_flight_driver|inspection_analyzer|MicroXRCEAgent|px4 -i 0|uav_vision_node/lib/uav_vision_node/planner|uav_vision_node/lib/uav_vision_node/inspection_analyzer" || true
  exit 1
fi

echo "Gazebo/ROS2 inspection processes are clean."
