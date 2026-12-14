"""Display-only Gazebo line from the UAV to the planner guidance carrot."""

from __future__ import annotations

import math
from dataclasses import dataclass

try:
    import rclpy
    from gazebo_msgs.msg import EntityState
    from gazebo_msgs.srv import SetEntityState
    from px4_msgs.msg import VehicleOdometry
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from std_msgs.msg import Float32MultiArray
except ModuleNotFoundError:  # Allow pure helpers to be tested outside ROS.
    rclpy = None
    EntityState = None
    SetEntityState = None
    VehicleOdometry = None
    Float32MultiArray = None
    qos_profile_sensor_data = None
    Node = object


Position3D = tuple[float, float, float]


@dataclass(frozen=True)
class SegmentPose:
    x: float
    y: float
    z: float
    yaw: float
    pitch: float


GuidanceFrame = tuple[SegmentPose, ...]


def ned_position_to_enu(
    north: float,
    east: float,
    down: float,
    origin_ned: Position3D = (0.0, 0.0, 0.0),
) -> Position3D:
    """Convert local/absolute NED to absolute Gazebo ENU coordinates."""
    coordinates = (float(north), float(east), float(down))
    origin = tuple(float(value) for value in origin_ned)
    if len(origin) != 3 or not all(
        math.isfinite(value) for value in (*coordinates, *origin)
    ):
        raise ValueError("NED position must contain only finite values")
    absolute_ned = tuple(value + offset for value, offset in zip(coordinates, origin))
    return absolute_ned[1], absolute_ned[0], -absolute_ned[2]


def build_guidance_line_frame(
    uav_enu: Position3D,
    carrot_enu: Position3D,
    segment_count: int = 8,
) -> GuidanceFrame:
    """Place fixed visual segments evenly along the current guidance vector."""
    if segment_count <= 0:
        raise ValueError("segment_count must be positive")
    values = tuple(float(value) for value in (*uav_enu, *carrot_enu))
    if len(tuple(uav_enu)) != 3 or len(tuple(carrot_enu)) != 3:
        raise ValueError("guidance endpoints must contain three coordinates")
    if not all(math.isfinite(value) for value in values):
        raise ValueError("guidance endpoints must contain only finite values")

    start_x, start_y, start_z = (float(value) for value in uav_enu)
    end_x, end_y, end_z = (float(value) for value in carrot_enu)
    dx = end_x - start_x
    dy = end_y - start_y
    dz = end_z - start_z
    horizontal = math.hypot(dx, dy)
    distance = math.sqrt(dx * dx + dy * dy + dz * dz)
    if distance < 1e-6:
        return hidden_guidance_line_frame(segment_count)

    yaw = math.atan2(dy, dx)
    pitch = math.atan2(-dz, horizontal)
    return tuple(
        SegmentPose(
            x=start_x + dx * ((index + 0.5) / segment_count),
            y=start_y + dy * ((index + 0.5) / segment_count),
            z=start_z + dz * ((index + 0.5) / segment_count),
            yaw=yaw,
            pitch=pitch,
        )
        for index in range(segment_count)
    )


def hidden_guidance_line_frame(
    segment_count: int = 8,
    hidden_z: float = -50.0,
) -> GuidanceFrame:
    if segment_count <= 0 or not math.isfinite(float(hidden_z)):
        raise ValueError("hidden guidance frame configuration is invalid")
    return tuple(
        SegmentPose(float(index), 0.0, float(hidden_z), 0.0, 0.0)
        for index in range(segment_count)
    )


@dataclass
class GuidanceFrameBuffer:
    """Keep one frame active and retain only the newest queued frame."""

    in_flight: bool = False
    pending: GuidanceFrame | None = None

    def offer(self, frame: GuidanceFrame) -> GuidanceFrame | None:
        if self.in_flight:
            self.pending = frame
            return None
        self.in_flight = True
        return frame

    def complete(self) -> GuidanceFrame | None:
        if self.pending is not None:
            frame = self.pending
            self.pending = None
            return frame
        self.in_flight = False
        return None


def rpy_to_quaternion(
    roll: float,
    pitch: float,
    yaw: float,
) -> tuple[float, float, float, float]:
    cy = math.cos(yaw * 0.5)
    sy = math.sin(yaw * 0.5)
    cp = math.cos(pitch * 0.5)
    sp = math.sin(pitch * 0.5)
    cr = math.cos(roll * 0.5)
    sr = math.sin(roll * 0.5)
    return (
        sr * cp * cy - cr * sp * sy,
        cr * sp * cy + sr * cp * sy,
        cr * cp * sy - sr * sp * cy,
        cr * cp * cy + sr * sp * sy,
    )


class CarrotVisualizer(Node):
    def __init__(self) -> None:
        super().__init__("carrot_visualizer")
        self.declare_parameter("segment_prefix", "guidance_line_segment_")
        self.declare_parameter("segment_count", 8)
        self.declare_parameter("update_topic", "/uav/guidance/carrot_ned")
        self.declare_parameter("odometry_topic", "/fmu/out/vehicle_odometry")
        self.declare_parameter("service_name", "/set_entity_state")
        self.declare_parameter("origin_ned", [0.0, 0.0, 0.0])
        self.declare_parameter("update_period_s", 0.25)
        self.declare_parameter("freshness_timeout_s", 2.0)

        self.segment_prefix = str(self.get_parameter("segment_prefix").value)
        self.segment_count = int(self.get_parameter("segment_count").value)
        self.update_topic = str(self.get_parameter("update_topic").value)
        self.odometry_topic = str(self.get_parameter("odometry_topic").value)
        self.service_name = str(self.get_parameter("service_name").value)
        self.origin_ned = tuple(
            float(value) for value in self.get_parameter("origin_ned").value
        )
        self.update_period_s = float(self.get_parameter("update_period_s").value)
        self.freshness_timeout_ns = int(
            float(self.get_parameter("freshness_timeout_s").value) * 1_000_000_000
        )
        if self.segment_count <= 0:
            raise ValueError("segment_count must be positive")
        if len(self.origin_ned) != 3 or not all(
            math.isfinite(value) for value in self.origin_ned
        ):
            raise ValueError("origin_ned must contain three finite coordinates")
        if self.update_period_s <= 0.0 or self.freshness_timeout_ns <= 0:
            raise ValueError("visualizer timing parameters must be positive")

        self.latest_carrot_enu: Position3D | None = None
        self.latest_uav_enu: Position3D | None = None
        self.latest_carrot_time_ns = 0
        self.latest_uav_time_ns = 0
        self.frame_buffer = GuidanceFrameBuffer()
        self.active_frame: GuidanceFrame = ()
        self.active_segment_index = 0
        self.service_unavailable_warned = False
        self.shutting_down = False

        self.client = self.create_client(SetEntityState, self.service_name)
        self.carrot_subscription = self.create_subscription(
            Float32MultiArray,
            self.update_topic,
            self.carrot_callback,
            10,
        )
        self.odometry_subscription = self.create_subscription(
            VehicleOdometry,
            self.odometry_topic,
            self.odometry_callback,
            qos_profile_sensor_data,
        )
        self.update_timer = self.create_timer(
            self.update_period_s,
            self.update_visual_frame,
        )

    def carrot_callback(self, message: Float32MultiArray) -> None:
        try:
            if len(message.data) < 3:
                raise ValueError("guidance carrot requires three coordinates")
            self.latest_carrot_enu = ned_position_to_enu(
                message.data[0],
                message.data[1],
                message.data[2],
                origin_ned=self.origin_ned,
            )
        except (TypeError, ValueError, IndexError) as exc:
            self.get_logger().warn(
                f"Invalid guidance carrot ignored: {exc}",
                throttle_duration_sec=5.0,
            )
            return
        self.latest_carrot_time_ns = self.get_clock().now().nanoseconds

    def odometry_callback(self, message: VehicleOdometry) -> None:
        try:
            if len(message.position) < 3:
                raise ValueError("vehicle odometry requires three coordinates")
            self.latest_uav_enu = ned_position_to_enu(
                message.position[0],
                message.position[1],
                message.position[2],
                origin_ned=self.origin_ned,
            )
        except (TypeError, ValueError, IndexError) as exc:
            self.get_logger().warn(
                f"Invalid visualizer odometry ignored: {exc}",
                throttle_duration_sec=5.0,
            )
            return
        self.latest_uav_time_ns = self.get_clock().now().nanoseconds

    def update_visual_frame(self) -> None:
        now_ns = self.get_clock().now().nanoseconds
        inputs_fresh = (
            self.latest_uav_enu is not None
            and self.latest_carrot_enu is not None
            and now_ns - self.latest_uav_time_ns <= self.freshness_timeout_ns
            and now_ns - self.latest_carrot_time_ns <= self.freshness_timeout_ns
        )
        if inputs_fresh:
            frame = build_guidance_line_frame(
                self.latest_uav_enu,
                self.latest_carrot_enu,
                self.segment_count,
            )
        else:
            frame = hidden_guidance_line_frame(self.segment_count)

        frame_to_send = self.frame_buffer.offer(frame)
        if frame_to_send is None:
            return
        if not self.client.service_is_ready():
            self.frame_buffer.complete()
            if not self.service_unavailable_warned:
                self.get_logger().warn(
                    f"Gazebo service '{self.service_name}' is not ready; guidance line update ignored."
                )
                self.service_unavailable_warned = True
            return
        self.service_unavailable_warned = False
        self._start_frame(frame_to_send)

    def _start_frame(self, frame: GuidanceFrame) -> None:
        self.active_frame = frame
        self.active_segment_index = 0
        self._send_next_segment()

    def _send_next_segment(self) -> None:
        if self.active_segment_index >= len(self.active_frame):
            latest = self.frame_buffer.complete()
            if latest is not None and not self.shutting_down:
                self._start_frame(latest)
            return

        index = self.active_segment_index
        pose = self.active_frame[index]
        request = SetEntityState.Request()
        request.state = EntityState()
        request.state.name = f"{self.segment_prefix}{index + 1:02d}"
        request.state.reference_frame = "world"
        request.state.pose.position.x = pose.x
        request.state.pose.position.y = pose.y
        request.state.pose.position.z = pose.z
        qx, qy, qz, qw = rpy_to_quaternion(0.0, pose.pitch, pose.yaw)
        request.state.pose.orientation.x = qx
        request.state.pose.orientation.y = qy
        request.state.pose.orientation.z = qz
        request.state.pose.orientation.w = qw

        try:
            future = self.client.call_async(request)
            future.add_done_callback(self._handle_segment_response)
        except Exception as exc:  # pragma: no cover - middleware failure
            self.get_logger().warn(f"Gazebo guidance line request failed: {exc}")
            self.active_segment_index += 1
            self._send_next_segment()

    def _handle_segment_response(self, future) -> None:
        try:
            response = future.result()
        except Exception as exc:  # pragma: no cover - middleware failure
            self.get_logger().warn(f"Gazebo guidance line response failed: {exc}")
        else:
            if response is not None and not response.success:
                self.get_logger().warn(
                    "Gazebo rejected guidance line update: "
                    f"{getattr(response, 'status_message', '')}"
                )
        self.active_segment_index += 1
        self._send_next_segment()

    def destroy_node(self):
        self.shutting_down = True
        return super().destroy_node()


def main(args=None) -> None:
    if rclpy is None:
        raise RuntimeError("ROS2 dependencies are required to run carrot_visualizer")
    rclpy.init(args=args)
    node = CarrotVisualizer()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
