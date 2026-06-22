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

        self.model_name = str(self.get_parameter("model_name").value)
        self.speed_mps = float(self.get_parameter("speed_mps").value)
        self.timer_period_s = float(self.get_parameter("timer_period_s").value)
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
        self.get_logger().info(f"Gazebo flight driver controlling model '{self.model_name}'")

    def setpoint_callback(self, msg: TrajectorySetpoint) -> None:
        self.target = NedState(
            x=float(msg.position[0]),
            y=float(msg.position[1]),
            z=float(msg.position[2]),
            yaw=float(msg.yaw),
        )

    def timer_callback(self) -> None:
        self.step_toward_target()
        self.publish_odometry()
        self.update_gazebo_model()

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

    def update_gazebo_model(self) -> None:
        if not self.set_entity_state_client.wait_for_service(timeout_sec=0.2):
            if not self.service_warned:
                self.get_logger().warn("Waiting for Gazebo /set_entity_state service.")
                self.service_warned = True
            return
        if not self.service_ready_logged:
            self.get_logger().info("Connected to Gazebo /set_entity_state service; realtime model updates enabled.")
            self.service_ready_logged = True

        request = SetEntityState.Request()
        request.state = EntityState()
        request.state.name = self.model_name
        request.state.reference_frame = "world"
        world_x, world_y, world_z = ned_to_gazebo_enu(self.state)
        request.state.pose.position.x = world_x
        request.state.pose.position.y = world_y
        request.state.pose.position.z = world_z
        request.state.pose.orientation = quaternion_msg(*yaw_to_quaternion(self.state.yaw))
        self.set_entity_state_client.call_async(request)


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
