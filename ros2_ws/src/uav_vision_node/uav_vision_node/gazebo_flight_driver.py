"""Lightweight Gazebo flight driver for visual waypoint execution."""

from __future__ import annotations

import math
from dataclasses import dataclass

import rclpy
from gazebo_msgs.msg import EntityState
from gazebo_msgs.srv import SetEntityState
from geometry_msgs.msg import Quaternion
from px4_msgs.msg import TrajectorySetpoint, VehicleOdometry
from rclpy.node import Node


@dataclass
class NedState:
    x: float
    y: float
    z: float
    yaw: float


class GazeboFlightDriver(Node):
    def __init__(self):
        super().__init__("gazebo_flight_driver")
        self.declare_parameter("model_name", "inspection_uav")
        self.declare_parameter("initial_x_ned", 7.0)
        self.declare_parameter("initial_y_ned", 7.0)
        self.declare_parameter("initial_z_ned", -2.5)
        self.declare_parameter("speed_mps", 6.0)
        self.declare_parameter("timer_period_s", 0.05)
        self.declare_parameter("model_update_period_s", 0.1)

        self.model_name = str(self.get_parameter("model_name").value)
        self.speed_mps = float(self.get_parameter("speed_mps").value)
        self.timer_period_s = float(self.get_parameter("timer_period_s").value)
        self.model_update_period_ns = int(float(self.get_parameter("model_update_period_s").value) * 1_000_000_000)
        self.state = NedState(
            x=float(self.get_parameter("initial_x_ned").value),
            y=float(self.get_parameter("initial_y_ned").value),
            z=float(self.get_parameter("initial_z_ned").value),
            yaw=0.0,
        )
        self.target = NedState(self.state.x, self.state.y, self.state.z, self.state.yaw)

        self.odom_pub = self.create_publisher(VehicleOdometry, "/fmu/out/vehicle_odometry", 10)
        self.create_subscription(TrajectorySetpoint, "/fmu/in/trajectory_setpoint", self.setpoint_callback, 10)
        self.set_entity_state_client = self.create_client(SetEntityState, "/set_entity_state")
        self.timer = self.create_timer(self.timer_period_s, self.timer_callback)
        self.service_warned = False
        self.service_ready_logged = False
        self.target_update_count = 0
        self.last_target_signature: tuple[float, float, float, float] | None = None
        self.last_motion_log_time_ns = 0
        self.last_model_update_time_ns = 0
        self.pending_set_entity_future = None
        self.last_service_backlog_log_time_ns = 0
        self.get_logger().info(f"Gazebo flight driver controlling model '{self.model_name}'")

    def setpoint_callback(self, msg: TrajectorySetpoint) -> None:
        self.target = NedState(
            x=float(msg.position[0]),
            y=float(msg.position[1]),
            z=float(msg.position[2]),
            yaw=float(msg.yaw),
        )
        signature = (round(self.target.x, 3), round(self.target.y, 3), round(self.target.z, 3), round(self.target.yaw, 3))
        if signature != self.last_target_signature:
            self.target_update_count += 1
            self.last_target_signature = signature
            self.get_logger().info(
                "Received setpoint "
                f"#{self.target_update_count}: "
                f"NED=({self.target.x:.2f}, {self.target.y:.2f}, {self.target.z:.2f}), "
                f"yaw={math.degrees(self.target.yaw):.1f} deg"
            )

    def timer_callback(self) -> None:
        if not self.gazebo_service_ready():
            return
        self.step_toward_target()
        self.publish_odometry()
        self.update_gazebo_model()
        self.log_motion_progress()

    def step_toward_target(self) -> None:
        dx = self.target.x - self.state.x
        dy = self.target.y - self.state.y
        dz = self.target.z - self.state.z
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        max_step = max(0.01, self.speed_mps * self.timer_period_s)
        if distance <= max_step:
            self.state.x = self.target.x
            self.state.y = self.target.y
            self.state.z = self.target.z
        elif distance > 0:
            scale = max_step / distance
            self.state.x += dx * scale
            self.state.y += dy * scale
            self.state.z += dz * scale
        self.state.yaw = self.target.yaw

    def distance_to_target(self) -> float:
        dx = self.target.x - self.state.x
        dy = self.target.y - self.state.y
        dz = self.target.z - self.state.z
        return math.sqrt(dx * dx + dy * dy + dz * dz)

    def log_motion_progress(self) -> None:
        now_ns = self.get_clock().now().nanoseconds
        if now_ns - self.last_motion_log_time_ns < 1_000_000_000:
            return
        remaining = self.distance_to_target()
        if remaining <= 0.05:
            return
        self.last_motion_log_time_ns = now_ns
        self.get_logger().info(
            f"Flying toward current setpoint; remaining {remaining:.2f} m "
            f"at {self.speed_mps:.1f} m/s"
        )

    def publish_odometry(self) -> None:
        msg = VehicleOdometry()
        msg.timestamp = int(self.get_clock().now().nanoseconds / 1000)
        msg.pose_frame = VehicleOdometry.POSE_FRAME_NED
        msg.position = [self.state.x, self.state.y, self.state.z]
        qw, qx, qy, qz = yaw_to_quaternion(self.state.yaw)
        msg.q = [qw, qx, qy, qz]
        msg.velocity_frame = VehicleOdometry.VELOCITY_FRAME_NED
        msg.velocity = [0.0, 0.0, 0.0]
        msg.angular_velocity = [0.0, 0.0, 0.0]
        self.odom_pub.publish(msg)

    def gazebo_service_ready(self) -> bool:
        if not self.set_entity_state_client.wait_for_service(timeout_sec=0.0):
            if not self.service_warned:
                self.get_logger().warn("Waiting for Gazebo /set_entity_state service.")
                self.service_warned = True
            return False
        if not self.service_ready_logged:
            self.get_logger().info("Connected to Gazebo /set_entity_state service; realtime model updates enabled.")
            self.service_ready_logged = True

        return True

    def update_gazebo_model(self) -> None:
        now_ns = self.get_clock().now().nanoseconds
        if now_ns - self.last_model_update_time_ns < self.model_update_period_ns:
            return
        if self.pending_set_entity_future is not None and not self.pending_set_entity_future.done():
            if now_ns - self.last_service_backlog_log_time_ns > 2_000_000_000:
                self.last_service_backlog_log_time_ns = now_ns
                self.get_logger().warn("Skipping Gazebo model update while previous /set_entity_state request is pending.")
            return

        request = SetEntityState.Request()
        request.state = EntityState()
        request.state.name = self.model_name
        request.state.reference_frame = "world"
        world_x, world_y, world_z = ned_to_gazebo_enu(self.state)
        request.state.pose.position.x = world_x
        request.state.pose.position.y = world_y
        request.state.pose.position.z = world_z
        request.state.pose.orientation = quaternion_msg(*yaw_to_quaternion(self.state.yaw))
        self.last_model_update_time_ns = now_ns
        self.pending_set_entity_future = self.set_entity_state_client.call_async(request)
        self.pending_set_entity_future.add_done_callback(self.handle_set_entity_state_response)

    def handle_set_entity_state_response(self, future) -> None:
        try:
            response = future.result()
        except Exception as exc:  # pragma: no cover - depends on ROS middleware timing
            self.get_logger().warn(f"Gazebo /set_entity_state request failed: {exc}")
            return
        if response is not None and not response.success:
            self.get_logger().warn(f"Gazebo rejected /set_entity_state update: {response.status_message}")


def ned_to_gazebo_enu(state: NedState) -> tuple[float, float, float]:
    return state.y, state.x, -state.z


def yaw_to_quaternion(yaw: float) -> tuple[float, float, float, float]:
    half = yaw / 2.0
    return math.cos(half), 0.0, 0.0, math.sin(half)


def quaternion_msg(qw: float, qx: float, qy: float, qz: float) -> Quaternion:
    msg = Quaternion()
    msg.w = qw
    msg.x = qx
    msg.y = qy
    msg.z = qz
    return msg


def main(args=None):
    rclpy.init(args=args)
    node = GazeboFlightDriver()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
