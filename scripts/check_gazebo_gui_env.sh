#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="/home/gty/Projects/uav_crack_inspection"
ROS_WS="$PROJECT_ROOT/ros2_ws"
WORLD_LAUNCH="$ROS_WS/install/uav_vision_node/share/uav_vision_node/launch/bridge_inspection_world.launch.py"
warn_count=0

warn() {
  warn_count=$((warn_count + 1))
  echo "[WARN] $*"
}

ok() {
  echo "[ OK ] $*"
}

info() {
  echo "[INFO] $*"
}

echo "Checking Gazebo GUI environment for UAV bridge inspection..."

if ! command -v ros2 >/dev/null 2>&1 && [[ -f "/opt/ros/humble/setup.bash" ]]; then
  # Source ROS only for this preflight shell so ros2 launch checks reflect a normal user run.
  # shellcheck disable=SC1091
  set +u
  source /opt/ros/humble/setup.bash
  set -u
  info "Sourced /opt/ros/humble/setup.bash for ROS2 command checks."
fi

if [[ -n "${DISPLAY:-}" ]]; then
  ok "DISPLAY=${DISPLAY}"
else
  warn "DISPLAY is empty. Gazebo GUI cannot open a window without an X/WSLg display."
fi

if [[ -d "/mnt/wslg" ]]; then
  ok "WSLg runtime directory exists: /mnt/wslg"
else
  info "No /mnt/wslg directory detected. If you use an external X server, make sure it is running."
fi

display_number="${DISPLAY:-:0}"
display_number="${display_number#localhost}"
display_number="${display_number#127.0.0.1}"
display_number="${display_number#:}"
display_number="${display_number%%.*}"
display_number="${display_number:-0}"
x11_socket="/tmp/.X11-unix/X${display_number}"
wslg_x11_socket="/mnt/wslg/.X11-unix/X${display_number}"

if [[ -S "$x11_socket" ]]; then
  ok "X11 socket is present: $x11_socket"
elif [[ -S "$wslg_x11_socket" ]]; then
  ok "WSLg X11 socket is present: $wslg_x11_socket"
else
  warn "No X11 socket found for DISPLAY=${DISPLAY:-unset}. Expected $x11_socket or $wslg_x11_socket."
fi

if [[ -d "/mnt/wslg/runtime-dir" && "${XDG_RUNTIME_DIR:-}" != "/mnt/wslg/runtime-dir" ]]; then
  info "XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-unset}; WSLg runtime is /mnt/wslg/runtime-dir."
fi

if command -v xdpyinfo >/dev/null 2>&1; then
  if timeout 3 xdpyinfo >/tmp/uav_xdpyinfo.out 2>/tmp/uav_xdpyinfo.err; then
    ok "xdpyinfo can open DISPLAY=${DISPLAY:-unset}."
  else
    warn "xdpyinfo cannot open DISPLAY=${DISPLAY:-unset}."
    sed -n '1,5p' /tmp/uav_xdpyinfo.err || true
  fi
  rm -f /tmp/uav_xdpyinfo.out /tmp/uav_xdpyinfo.err
else
  info "xdpyinfo is not installed; skipping active X display check."
fi

for command_name in gazebo gzserver gzclient ros2 colcon; do
  if command -v "$command_name" >/dev/null 2>&1; then
    ok "$command_name -> $(command -v "$command_name")"
  else
    warn "$command_name is not found in PATH."
  fi
done

echo
info "Stale Gazebo/ROS2 inspection processes:"
if pgrep -af "bridge_realtime_flight.launch.py|bridge_inspection_world.launch.py|gazebo --verbose|gzserver|gzclient|gazebo_flight_driver|uav_vision_node/lib/uav_vision_node/planner" >/tmp/uav_gazebo_processes.txt 2>/dev/null; then
  cat /tmp/uav_gazebo_processes.txt
  info "If these are from an older run, clean them with: bash scripts/cleanup_gazebo_ros.sh"
else
  ok "No stale Gazebo/ROS2 inspection processes found."
fi
rm -f /tmp/uav_gazebo_processes.txt

echo
if [[ -f "$WORLD_LAUNCH" ]]; then
  ok "Installed world launch found: $WORLD_LAUNCH"
  if grep -q '"gazebo"' "$WORLD_LAUNCH" && ! grep -q '"gzclient"' "$WORLD_LAUNCH"; then
    ok "World launch uses the classic gazebo GUI entry point."
  else
    warn "World launch does not look like the stable gazebo GUI entry point. Rebuild uav_vision_node."
  fi
else
  warn "Installed world launch is missing. Build first: cd ros2_ws && colcon build --packages-select uav_vision_node"
fi

echo
if [[ "$warn_count" -eq 0 ]]; then
  ok "Gazebo GUI preflight passed."
else
  warn "$warn_count issue(s) found."
  if [[ -d "/mnt/wslg" ]]; then
    echo "If the warning is about DISPLAY/X11, restart WSLg from Windows PowerShell:"
    echo "  wsl --shutdown"
    echo "Then reopen the Ubuntu terminal and run this check again."
  fi
  echo "Recommended recovery:"
  echo "  cd $PROJECT_ROOT"
  echo "  bash scripts/cleanup_gazebo_ros.sh"
  echo "  cd $ROS_WS"
  echo "  source /opt/ros/humble/setup.bash"
  echo "  colcon build --packages-select uav_vision_node"
  echo "  source install/setup.bash"
  echo "  ros2 launch uav_vision_node bridge_realtime_flight.launch.py"
  exit 1
fi
