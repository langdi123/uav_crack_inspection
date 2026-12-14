"""ROS2/PX4 waypoint executor for UAV crack inspection."""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import rclpy
from px4_msgs.msg import (
    OffboardControlMode,
    TrajectorySetpoint,
    VehicleCommand,
    VehicleCommandAck,
    VehicleOdometry,
    VehicleStatus,
)
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from std_msgs.msg import Float32MultiArray, String

from .project_paths import find_project_root


PROJECT_ROOT = find_project_root(__file__)
sys.path.insert(0, str(PROJECT_ROOT / "src"))
from mapping.bridge_obstacles import inflated_bridge_obstacles

from .inspection_mission import (
    CaptureIndexWriter,
    InspectionMission,
    acceptance_radius_for_role,
    can_advance_waypoint_for_vehicle_state,
    can_unlock_flight_setpoint,
    commanded_waypoint_index_for_vehicle_state,
    cumulative_progress_for_positions,
    continuous_guidance_run_bounds,
    continuous_waypoint_reached_by_progress,
    effective_vehicle_armed_state,
    enu_boxes_to_planner_ned,
    finite_ned_state,
    guidance_command_position,
    hold_ticks_for_role,
    is_timestamp_fresh,
    load_inspection_mission,
    local_position_ned,
    mission_positions_ned,
    save_image_preview_png,
    should_request_offboard_arm,
    uses_continuous_guidance,
)
from .route_guidance import AxisAlignedBox, CarrotController, GuidanceTarget, PolylineRoute


DEFAULT_WAYPOINT_JSON = PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"
DEFAULT_CAPTURE_DIR = PROJECT_ROOT / "output" / "uav_inspection_captures"


class PathPlannerNode(Node):
    def __init__(self):
        super().__init__("uav_inspection_planner")

        self.declare_parameter("waypoint_json", os.environ.get("UAV_INSPECTION_WAYPOINTS", str(DEFAULT_WAYPOINT_JSON)))
        self.declare_parameter("capture_dir", os.environ.get("UAV_INSPECTION_CAPTURE_DIR", str(DEFAULT_CAPTURE_DIR)))
        self.declare_parameter("structure_kind_filter", "bridge")
        self.declare_parameter("waypoint_hold_ticks", 50)
        self.declare_parameter("transit_hold_ticks", 2)
        self.declare_parameter("inspection_hold_ticks", 30)
        self.declare_parameter("phase_hold_ticks", 8)
        self.declare_parameter("ground_hold_ticks", 20)
        self.declare_parameter("acceptance_radius_m", 1.2)
        self.declare_parameter("landing_acceptance_radius_m", 0.6)
        self.declare_parameter("ground_acceptance_radius_m", 0.3)
        self.declare_parameter("advance_without_odometry", False)
        self.declare_parameter("use_first_waypoint_as_local_origin", False)
        self.declare_parameter("image_capture_interval_s", 2.0)
        self.declare_parameter("capture_settle_ticks", 3)
        self.declare_parameter("debug_capture_frames", 3)
        self.declare_parameter("dynamic_guidance_enabled", True)
        self.declare_parameter("guidance_base_lookahead_m", 4.0)
        self.declare_parameter("guidance_minimum_lookahead_m", 1.5)
        self.declare_parameter("guidance_maximum_lookahead_m", 8.0)
        self.declare_parameter("guidance_speed_gain_s", 0.45)
        self.declare_parameter("guidance_curvature_gain_m", 3.0)
        self.declare_parameter("guidance_curvature_sample_m", 3.0)
        self.declare_parameter("guidance_projection_backtrack_m", 1.0)
        self.declare_parameter("guidance_projection_forward_m", 18.0)
        self.declare_parameter("guidance_safe_sample_step_m", 0.25)
        self.declare_parameter("odometry_timeout_s", 1.0)
        self.declare_parameter("initial_offboard_setpoints", 10)
        self.declare_parameter("arm_request_interval_ticks", 20)
        self.declare_parameter("minimum_stable_odometry_ticks", 10)
        self.declare_parameter("maximum_prearm_speed_m_s", 0.8)

        waypoint_json = Path(str(self.get_parameter("waypoint_json").value)).expanduser()
        capture_dir = Path(str(self.get_parameter("capture_dir").value)).expanduser()
        structure_kind_filter = str(self.get_parameter("structure_kind_filter").value).strip() or None
        self.mission: InspectionMission = load_inspection_mission(waypoint_json, structure_kind_filter=structure_kind_filter)
        self.capture_writer = CaptureIndexWriter(capture_dir)

        self.waypoint_hold_ticks = max(1, int(self.get_parameter("waypoint_hold_ticks").value))
        self.transit_hold_ticks = max(1, int(self.get_parameter("transit_hold_ticks").value))
        self.inspection_hold_ticks = max(1, int(self.get_parameter("inspection_hold_ticks").value))
        self.phase_hold_ticks = max(1, int(self.get_parameter("phase_hold_ticks").value))
        self.ground_hold_ticks = max(1, int(self.get_parameter("ground_hold_ticks").value))
        self.acceptance_radius_m = float(self.get_parameter("acceptance_radius_m").value)
        self.landing_acceptance_radius_m = float(self.get_parameter("landing_acceptance_radius_m").value)
        self.ground_acceptance_radius_m = float(self.get_parameter("ground_acceptance_radius_m").value)
        self.advance_without_odometry = parse_bool(self.get_parameter("advance_without_odometry").value)
        self.use_first_waypoint_as_local_origin = parse_bool(
            self.get_parameter("use_first_waypoint_as_local_origin").value
        )
        first_waypoint = self.mission.waypoints[0]
        self.local_origin_ned = (first_waypoint.x_ned, first_waypoint.y_ned, first_waypoint.z_ned)
        self.image_capture_interval_ns = int(float(self.get_parameter("image_capture_interval_s").value) * 1_000_000_000)
        self.capture_settle_ticks = max(0, int(self.get_parameter("capture_settle_ticks").value))
        self.debug_capture_frames = max(0, int(self.get_parameter("debug_capture_frames").value))
        self.debug_capture_count = 0
        self.debug_capture_dir = capture_dir / "debug_frames"
        if self.debug_capture_frames > 0:
            self.debug_capture_dir.mkdir(parents=True, exist_ok=True)
        self.dynamic_guidance_enabled = parse_bool(self.get_parameter("dynamic_guidance_enabled").value)
        self.odometry_timeout_ns = int(
            max(0.0, float(self.get_parameter("odometry_timeout_s").value)) * 1_000_000_000
        )
        self.initial_offboard_setpoints = max(1, int(self.get_parameter("initial_offboard_setpoints").value))
        self.arm_request_interval_ticks = max(1, int(self.get_parameter("arm_request_interval_ticks").value))
        self.minimum_stable_odometry_ticks = max(1, int(self.get_parameter("minimum_stable_odometry_ticks").value))
        self.maximum_prearm_speed_m_s = max(0.0, float(self.get_parameter("maximum_prearm_speed_m_s").value))
        self.guidance_parameters = {
            "base_lookahead_m": float(self.get_parameter("guidance_base_lookahead_m").value),
            "minimum_lookahead_m": float(self.get_parameter("guidance_minimum_lookahead_m").value),
            "maximum_lookahead_m": float(self.get_parameter("guidance_maximum_lookahead_m").value),
            "speed_gain": float(self.get_parameter("guidance_speed_gain_s").value),
            "curvature_gain": float(self.get_parameter("guidance_curvature_gain_m").value),
            "curvature_sample_m": float(self.get_parameter("guidance_curvature_sample_m").value),
            "projection_backtrack_m": float(self.get_parameter("guidance_projection_backtrack_m").value),
            "projection_forward_m": float(self.get_parameter("guidance_projection_forward_m").value),
            "safe_sample_step_m": float(self.get_parameter("guidance_safe_sample_step_m").value),
        }
        self.guidance_obstacles: list[AxisAlignedBox] = enu_boxes_to_planner_ned(
            inflated_bridge_obstacles(),
            self.use_first_waypoint_as_local_origin,
            self.local_origin_ned,
        )
        self.guidance_controller: CarrotController | None = None
        self.guidance_run: tuple[int, int] | None = None
        self.guidance_waypoint_progress_m: dict[int, float] = {}
        self.latest_guidance_target: GuidanceTarget | None = None
        self.last_image_stamp_by_waypoint: dict[str, int] = {}
        self.current_waypoint_index = 0
        self.current_waypoint_ticks = 0
        self.waiting_for_odometry_ticks = 0
        self.offboard_setpoint_counter = 0
        self.latest_position_ned: tuple[float, float, float] | None = None
        self.latest_quaternion: tuple[float, float, float, float] | None = None
        self.latest_velocity_ned: tuple[float, float, float] | None = None
        self.current_speed_m_s = 0.0
        self.latest_odometry_time_ns: int | None = None
        self.last_invalid_odometry_warn_ns: int | None = None
        self.prearm_stable_odometry_ticks = 0
        self.vehicle_armed: bool | None = None
        self.vehicle_nav_state: int | None = None
        self.vehicle_accepts_offboard_setpoints = False
        self.preflight_checks_pass: bool | None = None
        self.waiting_for_arm_ticks = 0
        self.arm_command_sent = False
        self.arm_command_accepted = False
        self.last_command_ack: tuple[int, int, int, int] | None = None
        self.mission_complete = False
        self.disarm_command_sent = False
        self.landing_command_sent = False

        self.offboard_ctrl_mode_pub = self.create_publisher(OffboardControlMode, "/fmu/in/offboard_control_mode", 10)
        self.trajectory_setpoint_pub = self.create_publisher(TrajectorySetpoint, "/fmu/in/trajectory_setpoint", 10)
        self.vehicle_command_pub = self.create_publisher(VehicleCommand, "/fmu/in/vehicle_command", 10)
        self.guidance_carrot_pub = self.create_publisher(Float32MultiArray, "/uav/guidance/carrot_ned", 10)
        self.guidance_status_pub = self.create_publisher(String, "/uav/guidance/status", 10)
        self.create_subscription(Image, "/camera/image_raw", self.image_callback, 10)
        self.create_subscription(Image, "/camera/rgb/image_raw", self.image_callback, 10)
        self.create_subscription(Image, "/camera/inspection_uav_camera/image_raw", self.image_callback, 10)
        self.create_subscription(
            VehicleOdometry,
            "/fmu/out/vehicle_odometry",
            self.odometry_callback,
            qos_profile_sensor_data,
        )
        self.create_subscription(
            VehicleStatus,
            "/fmu/out/vehicle_status",
            self.vehicle_status_callback,
            qos_profile_sensor_data,
        )
        self.create_subscription(
            VehicleCommandAck,
            "/fmu/out/vehicle_command_ack",
            self.vehicle_command_ack_callback,
            qos_profile_sensor_data,
        )

        self.timer = self.create_timer(0.1, self.timer_callback)
        filter_label = structure_kind_filter or "all"
        self.get_logger().info(f"Loaded {len(self.mission.waypoints)} UAV inspection waypoints from {waypoint_json} (filter={filter_label})")
        self.get_logger().info(f"Capture index directory: {capture_dir}")

    @property
    def current_waypoint(self):
        return self.mission.waypoints[self.current_waypoint_index]

    def timer_callback(self) -> None:
        if self.mission_complete:
            return
        if self.current_waypoint.role in {"landing", "ground_end"}:
            self.initiate_landing_if_needed()
            self.maybe_advance_waypoint()
            return
        timestamp_us = self.now_us()
        self.publish_offboard_control_mode(timestamp_us)
        self.publish_current_setpoint(timestamp_us)
        self.update_prearm_stability()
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
        command_waypoint = self.commanded_waypoint()
        payload = self.mission.to_setpoint_payload(command_waypoint, timestamp_us)
        target = self.current_guidance_target()
        published_position = self.target_position_ned(command_waypoint)
        holding_for_safety = False
        if target is not None:
            published_position, holding_for_safety = guidance_command_position(
                target,
                self.latest_position_ned,
                1e-6,
            )
        msg = TrajectorySetpoint()
        msg.position = list(published_position)
        msg.yaw = float(target.yaw_rad) if target is not None else float(payload["yaw"])
        msg.timestamp = timestamp_us
        self.trajectory_setpoint_pub.publish(msg)
        if target is not None:
            self.publish_guidance_telemetry(target, published_position, holding_for_safety)

    def commanded_waypoint(self):
        return self.mission.waypoints[
            commanded_waypoint_index_for_vehicle_state(
                current_index=self.current_waypoint_index,
                vehicle_armed=self.flight_setpoint_unlocked,
                advance_without_odometry=self.advance_without_odometry,
            )
        ]

    @property
    def flight_setpoint_unlocked(self) -> bool:
        return can_unlock_flight_setpoint(
            vehicle_armed=self.vehicle_armed,
            arm_command_sent=self.arm_command_sent,
        )

    @property
    def effective_vehicle_armed(self) -> bool:
        return effective_vehicle_armed_state(
            vehicle_armed=self.vehicle_armed,
            arm_command_accepted=self.arm_command_accepted,
            airborne=self.odometry_indicates_airborne(),
        )

    def odometry_indicates_airborne(self) -> bool:
        if self.latest_position_ned is None:
            return False
        # PX4 local NED uses negative z above the spawn point.  This fallback
        # is only used when /fmu/out/vehicle_status is not bridged to ROS2.
        return float(self.latest_position_ned[2]) < -0.5

    def current_guidance_target(self) -> GuidanceTarget | None:
        if (
            not self.dynamic_guidance_enabled
            or not uses_continuous_guidance(self.current_waypoint.role)
            or not self.odometry_is_fresh()
        ):
            self.latest_guidance_target = None
            return None
        run = continuous_guidance_run_bounds(self.mission.waypoints, self.current_waypoint_index)
        if run != self.guidance_run:
            self.rebuild_guidance_controller(run)
        if self.guidance_controller is None:
            return None
        self.latest_guidance_target = self.guidance_controller.update(
            self.latest_position_ned,
            self.current_speed_m_s,
        )
        return self.latest_guidance_target

    def rebuild_guidance_controller(self, run: tuple[int, int] | None) -> None:
        self.guidance_run = run
        self.guidance_waypoint_progress_m = {}
        self.latest_guidance_target = None
        if run is None:
            self.guidance_controller = None
            return
        start, end = run
        positions = mission_positions_ned(
            self.mission.waypoints[start:end],
            use_first_waypoint_as_local_origin=False,
        )
        if self.use_first_waypoint_as_local_origin:
            positions = [local_position_ned(position, self.local_origin_ned) for position in positions]
        route = PolylineRoute(positions)
        waypoint_progress = cumulative_progress_for_positions(positions)
        self.guidance_waypoint_progress_m = {
            start + offset: progress
            for offset, progress in enumerate(waypoint_progress)
        }
        self.guidance_controller = CarrotController(
            route,
            obstacles=self.guidance_obstacles,
            **self.guidance_parameters,
        )

    def publish_guidance_telemetry(
        self,
        target: GuidanceTarget,
        published_position: tuple[float, float, float],
        holding_for_safety: bool,
    ) -> None:
        carrot = Float32MultiArray()
        carrot.data = [*published_position, float(target.yaw_rad)]
        self.guidance_carrot_pub.publish(carrot)
        status = String()
        status.data = json.dumps(
            {
                "waypoint_id": self.current_waypoint.waypoint_id,
                "role": self.current_waypoint.role,
                "route_progress_m": target.route_progress_m,
                "carrot_progress_m": target.carrot_progress_m,
                "lookahead_m": target.lookahead_m,
                "cross_track_error_m": target.cross_track_error_m,
                "safety_limited": target.safety_limited,
                "holding_for_safety": holding_for_safety,
            },
            separators=(",", ":"),
        )
        self.guidance_status_pub.publish(status)

    def maybe_enable_offboard(self) -> None:
        if should_request_offboard_arm(
            setpoint_counter=self.offboard_setpoint_counter,
            vehicle_armed=self.effective_vehicle_armed,
            preflight_checks_pass=self.preflight_checks_pass,
            stable_odometry_ticks=self.prearm_stable_odometry_ticks,
            initial_setpoints=self.initial_offboard_setpoints,
            minimum_stable_odometry_ticks=self.minimum_stable_odometry_ticks,
            request_interval_ticks=self.arm_request_interval_ticks,
        ):
            self.get_logger().info(
                "Requesting PX4 Offboard mode and arming "
                f"(stable_odometry_ticks={self.prearm_stable_odometry_ticks})."
            )
            self.publish_vehicle_command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1.0, 6.0)
            self.publish_vehicle_command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1.0)
        self.offboard_setpoint_counter += 1

    def maybe_advance_waypoint(self) -> None:
        if not can_advance_waypoint_for_vehicle_state(
            role=self.current_waypoint.role,
            vehicle_armed=self.effective_vehicle_armed,
            advance_without_odometry=self.advance_without_odometry,
        ):
            self.current_waypoint_ticks = 0
            self.log_waiting_for_arm()
            return
        reached = self.current_waypoint_reached()
        if reached or self.advance_without_odometry:
            self.current_waypoint_ticks += 1
        else:
            self.current_waypoint_ticks = 0
            self.log_waiting_for_odometry()

        if self.current_waypoint_ticks >= self.required_hold_ticks():
            if self.current_waypoint_index >= len(self.mission.waypoints) - 1:
                self.complete_mission()
                return
            old_waypoint = self.current_waypoint
            self.current_waypoint_index += 1
            self.current_waypoint_ticks = 0
            self.waiting_for_odometry_ticks = 0
            self.get_logger().info(f"Advancing from {old_waypoint.waypoint_id} to {self.current_waypoint.waypoint_id}")

    def required_hold_ticks(self) -> int:
        if self.current_waypoint.role == "ground_end":
            return self.ground_hold_ticks
        return hold_ticks_for_role(
            self.current_waypoint.role,
            default_ticks=self.waypoint_hold_ticks,
            transit_ticks=self.transit_hold_ticks,
            inspection_ticks=self.inspection_hold_ticks,
            phase_ticks=self.phase_hold_ticks,
        )

    def initiate_landing_if_needed(self) -> None:
        if self.landing_command_sent:
            return
        self.publish_vehicle_command(VehicleCommand.VEHICLE_CMD_NAV_LAND)
        self.landing_command_sent = True
        self.get_logger().info("Goal approach complete; PX4 NAV_LAND command sent.")

    def complete_mission(self) -> None:
        if not self.disarm_command_sent:
            self.publish_vehicle_command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 0.0)
            self.disarm_command_sent = True
        self.mission_complete = True
        self.get_logger().info(
            f"Mission complete at {self.current_waypoint.waypoint_id}; PX4 disarm command sent."
        )

    def log_waiting_for_odometry(self) -> None:
        if self.latest_position_ned is not None:
            return
        self.waiting_for_odometry_ticks += 1
        if self.waiting_for_odometry_ticks in (1, 50) or self.waiting_for_odometry_ticks % 200 == 0:
            self.get_logger().warn(
                "Waiting for /fmu/out/vehicle_odometry before advancing waypoints. "
                "For a waypoint demo without PX4 odometry, launch with advance_without_odometry:=true."
            )

    def log_waiting_for_arm(self) -> None:
        self.waiting_for_arm_ticks += 1
        if self.waiting_for_arm_ticks in (1, 50) or self.waiting_for_arm_ticks % 200 == 0:
            self.get_logger().warn(
                "Waiting for PX4 armed state before advancing flight waypoints. "
                f"stable_odometry_ticks={self.prearm_stable_odometry_ticks}, "
                f"speed={self.current_speed_m_s:.3f} m/s, "
                f"effective_armed={self.effective_vehicle_armed}, "
                f"preflight_checks_pass={self.preflight_checks_pass}, "
                f"nav_state={self.vehicle_nav_state}, "
                f"accepts_offboard_setpoints={self.vehicle_accepts_offboard_setpoints}."
            )

    def current_waypoint_reached(self) -> bool:
        if not self.odometry_is_fresh():
            return False
        target = self.current_target_position_ned()
        dx = self.latest_position_ned[0] - target[0]
        dy = self.latest_position_ned[1] - target[1]
        dz = self.latest_position_ned[2] - target[2]
        radius = acceptance_radius_for_role(
            self.current_waypoint.role,
            default_radius_m=self.acceptance_radius_m,
            landing_radius_m=self.landing_acceptance_radius_m,
            ground_radius_m=self.ground_acceptance_radius_m,
        )
        direct_distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        if direct_distance <= radius:
            return True
        if (
            not self.dynamic_guidance_enabled
            or not uses_continuous_guidance(self.current_waypoint.role)
            or self.guidance_run is None
        ):
            return False
        target_progress = self.guidance_waypoint_progress_m.get(self.current_waypoint_index)
        route_progress = (
            self.latest_guidance_target.route_progress_m
            if self.latest_guidance_target is not None
            else None
        )
        return continuous_waypoint_reached_by_progress(
            self.current_waypoint_index,
            self.guidance_run[1] - 1,
            route_progress,
            target_progress,
            radius,
        )

    def current_target_position_ned(self) -> tuple[float, float, float]:
        return self.target_position_ned(self.current_waypoint)

    def target_position_ned(self, waypoint) -> tuple[float, float, float]:
        position = (waypoint.x_ned, waypoint.y_ned, waypoint.z_ned)
        if not self.use_first_waypoint_as_local_origin:
            return position
        return local_position_ned(position, self.local_origin_ned)

    def image_callback(self, msg: Image) -> None:
        stamp_ns = stamp_to_ns(msg)
        self.save_debug_camera_frame(msg, stamp_ns)
        if not self.should_capture_image(stamp_ns):
            return
        image_path = self.capture_writer.save_image_bytes(
            waypoint_id=self.current_waypoint.waypoint_id,
            stamp_ns=stamp_ns,
            data=bytes(msg.data),
            extension=".raw",
        )
        self.save_camera_preview(image_path, msg)
        if self.latest_position_ned is not None and self.latest_quaternion is not None:
            self.capture_writer.record_odometry(
                waypoint_id=self.current_waypoint.waypoint_id,
                stamp_ns=stamp_ns,
                position_ned=self.latest_position_ned,
                quaternion=self.latest_quaternion,
            )
        self.capture_writer.write_index()
        self.get_logger().info(f"Saved camera frame for {self.current_waypoint.waypoint_id}: {image_path}")

    def save_debug_camera_frame(self, msg: Image, stamp_ns: int) -> None:
        if self.debug_capture_count >= self.debug_capture_frames:
            return
        frame_stamp = stamp_ns or self.now_us() * 1000
        debug_path = self.debug_capture_dir / f"debug_{self.debug_capture_count + 1:02d}_{frame_stamp}.raw"
        debug_path.write_bytes(bytes(msg.data))
        self.save_camera_preview(debug_path, msg)
        self.debug_capture_count += 1
        self.get_logger().info(f"Saved debug camera frame {self.debug_capture_count}/{self.debug_capture_frames}: {debug_path}")

    def save_camera_preview(self, raw_path: Path, msg: Image) -> Path | None:
        try:
            return save_image_preview_png(
                raw_path=raw_path,
                data=bytes(msg.data),
                width=int(msg.width),
                height=int(msg.height),
                encoding=str(msg.encoding),
                step=int(msg.step),
            )
        except Exception as exc:
            self.get_logger().warn(f"Could not save PNG preview for {raw_path}: {exc}")
            return None

    def should_capture_image(self, stamp_ns: int) -> bool:
        if self.current_waypoint.role != "inspection":
            return False
        if not self.advance_without_odometry and not self.current_waypoint_reached():
            return False
        if self.current_waypoint_ticks < self.capture_settle_ticks:
            return False
        waypoint_id = self.current_waypoint.waypoint_id
        last_stamp = self.last_image_stamp_by_waypoint.get(waypoint_id)
        if last_stamp is not None and stamp_ns - last_stamp < self.image_capture_interval_ns:
            return False
        self.last_image_stamp_by_waypoint[waypoint_id] = stamp_ns
        return True

    def odometry_callback(self, msg: VehicleOdometry) -> None:
        if not finite_ned_state(msg.position, msg.velocity, msg.q):
            now_ns = self.get_clock().now().nanoseconds
            if (
                self.last_invalid_odometry_warn_ns is None
                or now_ns - self.last_invalid_odometry_warn_ns >= 5_000_000_000
            ):
                self.get_logger().warn("Invalid PX4 odometry ignored")
                self.last_invalid_odometry_warn_ns = now_ns
            return
        self.latest_position_ned = tuple(float(value) for value in msg.position[:3])
        self.latest_quaternion = tuple(float(value) for value in msg.q[:4])
        self.latest_velocity_ned = tuple(float(value) for value in msg.velocity[:3])
        self.current_speed_m_s = math.sqrt(sum(value * value for value in self.latest_velocity_ned))
        self.latest_odometry_time_ns = self.get_clock().now().nanoseconds

    def update_prearm_stability(self) -> None:
        if (
            self.odometry_is_fresh()
            and self.current_speed_m_s <= self.maximum_prearm_speed_m_s
        ):
            self.prearm_stable_odometry_ticks += 1
        else:
            self.prearm_stable_odometry_ticks = 0

    def vehicle_status_callback(self, msg: VehicleStatus) -> None:
        self.vehicle_armed = msg.arming_state == VehicleStatus.ARMING_STATE_ARMED
        self.vehicle_nav_state = int(msg.nav_state)
        self.vehicle_accepts_offboard_setpoints = bool(getattr(msg, "accepts_offboard_setpoints", False))
        self.preflight_checks_pass = bool(getattr(msg, "pre_flight_checks_pass", False))

    def vehicle_command_ack_callback(self, msg: VehicleCommandAck) -> None:
        ack = (
            int(msg.command),
            int(msg.result),
            int(msg.result_param1),
            int(msg.result_param2),
        )
        if ack == self.last_command_ack:
            return
        self.last_command_ack = ack
        result_name = vehicle_command_result_name(msg.result)
        command_name = vehicle_command_name(msg.command)
        log_message = (
            f"PX4 command ack: {command_name}({int(msg.command)}) -> {result_name}({int(msg.result)}), "
            f"result_param1={int(msg.result_param1)}, result_param2={int(msg.result_param2)}."
        )
        if msg.result == VehicleCommandAck.VEHICLE_CMD_RESULT_ACCEPTED:
            if msg.command == VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM:
                self.arm_command_accepted = True
            self.get_logger().info(log_message)
        else:
            self.get_logger().warn(log_message)

    def odometry_is_fresh(self, now_ns: int | None = None) -> bool:
        current_time_ns = self.get_clock().now().nanoseconds if now_ns is None else now_ns
        return is_timestamp_fresh(
            self.latest_odometry_time_ns,
            current_time_ns,
            self.odometry_timeout_ns,
        )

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
        if command == VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM and param1 > 0.5:
            self.arm_command_sent = True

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


def vehicle_command_name(command: int) -> str:
    names = {
        VehicleCommand.VEHICLE_CMD_DO_SET_MODE: "VEHICLE_CMD_DO_SET_MODE",
        VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM: "VEHICLE_CMD_COMPONENT_ARM_DISARM",
        VehicleCommand.VEHICLE_CMD_NAV_LAND: "VEHICLE_CMD_NAV_LAND",
    }
    return names.get(int(command), "VEHICLE_CMD_UNKNOWN")


def vehicle_command_result_name(result: int) -> str:
    names = {
        VehicleCommandAck.VEHICLE_CMD_RESULT_ACCEPTED: "ACCEPTED",
        VehicleCommandAck.VEHICLE_CMD_RESULT_TEMPORARILY_REJECTED: "TEMPORARILY_REJECTED",
        VehicleCommandAck.VEHICLE_CMD_RESULT_DENIED: "DENIED",
        VehicleCommandAck.VEHICLE_CMD_RESULT_UNSUPPORTED: "UNSUPPORTED",
        VehicleCommandAck.VEHICLE_CMD_RESULT_FAILED: "FAILED",
        VehicleCommandAck.VEHICLE_CMD_RESULT_IN_PROGRESS: "IN_PROGRESS",
        VehicleCommandAck.VEHICLE_CMD_RESULT_CANCELLED: "CANCELLED",
        VehicleCommandAck.VEHICLE_CMD_RESULT_COMMAND_LONG_ONLY: "COMMAND_LONG_ONLY",
        VehicleCommandAck.VEHICLE_CMD_RESULT_COMMAND_INT_ONLY: "COMMAND_INT_ONLY",
        VehicleCommandAck.VEHICLE_CMD_RESULT_UNSUPPORTED_MAV_FRAME: "UNSUPPORTED_MAV_FRAME",
    }
    return names.get(int(result), "UNKNOWN")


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
