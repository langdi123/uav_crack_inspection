"""ROS2/PX4 waypoint executor for UAV crack inspection."""

from __future__ import annotations

import math
import os
from pathlib import Path

import rclpy
from px4_msgs.msg import OffboardControlMode, TrajectorySetpoint, VehicleCommand, VehicleOdometry
from rclpy.node import Node
from sensor_msgs.msg import Image

from .inspection_mission import CaptureIndexWriter, InspectionMission, load_inspection_mission


PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_WAYPOINT_JSON = PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"
DEFAULT_CAPTURE_DIR = PROJECT_ROOT / "output" / "uav_inspection_captures"


class PathPlannerNode(Node):
    def __init__(self):
        super().__init__("uav_inspection_planner")

        self.declare_parameter("waypoint_json", os.environ.get("UAV_INSPECTION_WAYPOINTS", str(DEFAULT_WAYPOINT_JSON)))
        self.declare_parameter("capture_dir", os.environ.get("UAV_INSPECTION_CAPTURE_DIR", str(DEFAULT_CAPTURE_DIR)))
        self.declare_parameter("structure_kind_filter", "bridge")
        self.declare_parameter("waypoint_hold_ticks", 50)
        self.declare_parameter("acceptance_radius_m", 1.2)
        self.declare_parameter("advance_without_odometry", False)
        self.declare_parameter("image_capture_interval_s", 2.0)

        waypoint_json = Path(str(self.get_parameter("waypoint_json").value)).expanduser()
        capture_dir = Path(str(self.get_parameter("capture_dir").value)).expanduser()
        structure_kind_filter = str(self.get_parameter("structure_kind_filter").value).strip() or None
        self.mission: InspectionMission = load_inspection_mission(waypoint_json, structure_kind_filter=structure_kind_filter)
        self.capture_writer = CaptureIndexWriter(capture_dir)

        self.waypoint_hold_ticks = max(1, int(self.get_parameter("waypoint_hold_ticks").value))
        self.acceptance_radius_m = float(self.get_parameter("acceptance_radius_m").value)
        self.advance_without_odometry = parse_bool(self.get_parameter("advance_without_odometry").value)
        self.image_capture_interval_ns = int(float(self.get_parameter("image_capture_interval_s").value) * 1_000_000_000)
        self.last_image_stamp_by_waypoint: dict[str, int] = {}
        self.current_waypoint_index = 0
        self.current_waypoint_ticks = 0
        self.waiting_for_odometry_ticks = 0
        self.offboard_setpoint_counter = 0
        self.latest_position_ned: tuple[float, float, float] | None = None
        self.latest_quaternion: tuple[float, float, float, float] | None = None

        self.offboard_ctrl_mode_pub = self.create_publisher(OffboardControlMode, "/fmu/in/offboard_control_mode", 10)
        self.trajectory_setpoint_pub = self.create_publisher(TrajectorySetpoint, "/fmu/in/trajectory_setpoint", 10)
        self.vehicle_command_pub = self.create_publisher(VehicleCommand, "/fmu/in/vehicle_command", 10)
        self.create_subscription(Image, "/camera/image_raw", self.image_callback, 10)
        self.create_subscription(Image, "/camera/inspection_uav_camera/image_raw", self.image_callback, 10)
        self.create_subscription(VehicleOdometry, "/fmu/out/vehicle_odometry", self.odometry_callback, 10)

        self.timer = self.create_timer(0.1, self.timer_callback)
        filter_label = structure_kind_filter or "all"
        self.get_logger().info(f"Loaded {len(self.mission.waypoints)} UAV inspection waypoints from {waypoint_json} (filter={filter_label})")
        self.get_logger().info(f"Capture index directory: {capture_dir}")

    @property
    def current_waypoint(self):
        return self.mission.waypoints[self.current_waypoint_index]

    def timer_callback(self) -> None:
        timestamp_us = self.now_us()
        self.publish_offboard_control_mode(timestamp_us)
        self.publish_current_setpoint(timestamp_us)
        self.maybe_enable_offboard()
        self.maybe_advance_waypoint()

    def publish_offboard_control_mode(self, timestamp_us: int) -> None:
        msg = OffboardControlMode()
        msg.position = True
        msg.velocity = False
        msg.acceleration = False
        msg.attitude = False
        msg.body_rate = False
        msg.timestamp = timestamp_us
        self.offboard_ctrl_mode_pub.publish(msg)

    def publish_current_setpoint(self, timestamp_us: int) -> None:
        payload = self.mission.to_setpoint_payload(self.current_waypoint, timestamp_us)
        msg = TrajectorySetpoint()
        msg.position = payload["position"]
        msg.yaw = float(payload["yaw"])
        msg.timestamp = timestamp_us
        self.trajectory_setpoint_pub.publish(msg)

    def maybe_enable_offboard(self) -> None:
        if self.offboard_setpoint_counter == 10:
            self.get_logger().info("Switching to PX4 Offboard mode and arming.")
            self.publish_vehicle_command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1.0, 6.0)
            self.publish_vehicle_command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1.0)
        if self.offboard_setpoint_counter < 11:
            self.offboard_setpoint_counter += 1

    def maybe_advance_waypoint(self) -> None:
        if self.current_waypoint_index >= len(self.mission.waypoints) - 1:
            return

        reached = self.current_waypoint_reached()
        if reached or self.advance_without_odometry:
            self.current_waypoint_ticks += 1
        else:
            self.current_waypoint_ticks = 0
            self.log_waiting_for_odometry()

        if self.current_waypoint_ticks >= self.waypoint_hold_ticks:
            old_waypoint = self.current_waypoint
            self.current_waypoint_index += 1
            self.current_waypoint_ticks = 0
            self.waiting_for_odometry_ticks = 0
            self.get_logger().info(f"Advancing from {old_waypoint.waypoint_id} to {self.current_waypoint.waypoint_id}")

    def log_waiting_for_odometry(self) -> None:
        if self.latest_position_ned is not None:
            return
        self.waiting_for_odometry_ticks += 1
        if self.waiting_for_odometry_ticks in (1, 50) or self.waiting_for_odometry_ticks % 200 == 0:
            self.get_logger().warn(
                "Waiting for /fmu/out/vehicle_odometry before advancing waypoints. "
                "For a waypoint demo without PX4 odometry, launch with advance_without_odometry:=true."
            )

    def current_waypoint_reached(self) -> bool:
        if self.latest_position_ned is None:
            return False
        waypoint = self.current_waypoint
        dx = self.latest_position_ned[0] - waypoint.x_ned
        dy = self.latest_position_ned[1] - waypoint.y_ned
        dz = self.latest_position_ned[2] - waypoint.z_ned
        return math.sqrt(dx * dx + dy * dy + dz * dz) <= self.acceptance_radius_m

    def image_callback(self, msg: Image) -> None:
        stamp_ns = stamp_to_ns(msg)
        if not self.should_capture_image(stamp_ns):
            return
        image_path = self.capture_writer.save_image_bytes(
            waypoint_id=self.current_waypoint.waypoint_id,
            stamp_ns=stamp_ns,
            data=bytes(msg.data),
            extension=".raw",
        )
        if self.latest_position_ned is not None and self.latest_quaternion is not None:
            self.capture_writer.record_odometry(
                waypoint_id=self.current_waypoint.waypoint_id,
                stamp_ns=stamp_ns,
                position_ned=self.latest_position_ned,
                quaternion=self.latest_quaternion,
            )
        self.capture_writer.write_index()
        self.get_logger().info(f"Saved camera frame for {self.current_waypoint.waypoint_id}: {image_path}")

    def should_capture_image(self, stamp_ns: int) -> bool:
        if self.current_waypoint.role != "inspection":
            return False
        waypoint_id = self.current_waypoint.waypoint_id
        last_stamp = self.last_image_stamp_by_waypoint.get(waypoint_id)
        if last_stamp is not None and stamp_ns - last_stamp < self.image_capture_interval_ns:
            return False
        self.last_image_stamp_by_waypoint[waypoint_id] = stamp_ns
        return True

    def odometry_callback(self, msg: VehicleOdometry) -> None:
        self.latest_position_ned = tuple(float(value) for value in msg.position[:3])
        self.latest_quaternion = tuple(float(value) for value in msg.q[:4])

    def publish_vehicle_command(self, command, param1=0.0, param2=0.0) -> None:
        msg = VehicleCommand()
        msg.command = command
        msg.param1 = param1
        msg.param2 = param2
        msg.target_system = 1
        msg.target_component = 1
        msg.source_system = 1
        msg.source_component = 1
        msg.from_external = True
        msg.timestamp = self.now_us()
        self.vehicle_command_pub.publish(msg)

    def now_us(self) -> int:
        return int(self.get_clock().now().nanoseconds / 1000)


def stamp_to_ns(msg: Image) -> int:
    stamp = msg.header.stamp
    stamp_ns = int(stamp.sec) * 1_000_000_000 + int(stamp.nanosec)
    return stamp_ns if stamp_ns > 0 else 0


def parse_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def main(args=None):
    rclpy.init(args=args)
    node = PathPlannerNode()
    try:
        rclpy.spin(node)
    finally:
        node.capture_writer.write_index()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
