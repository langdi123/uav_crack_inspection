"""Record a minimal reproducible PX4 inspection-flight experiment."""

from __future__ import annotations

import csv
import json
import math
import os
import sys
from pathlib import Path

import rclpy
from px4_msgs.msg import TrajectorySetpoint, VehicleOdometry, VehicleStatus
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from std_msgs.msg import String

from .inspection_mission import (
    acceptance_radius_for_role,
    enu_boxes_to_planner_ned,
    load_inspection_mission,
    local_position_ned,
    mission_positions_ned,
)
from .project_paths import find_project_root
from .route_guidance import PolylineRoute, point_inside_box


PROJECT_ROOT = find_project_root(__file__)
sys.path.insert(0, str(PROJECT_ROOT / "src"))
from mapping.bridge_obstacles import inflated_bridge_obstacles  # noqa: E402


class FlightExperimentRecorder(Node):
    fieldnames = [
        "timestamp_ns", "x_ned", "y_ned", "z_ned", "vx_ned", "vy_ned", "vz_ned",
        "qw", "qx", "qy", "qz", "armed", "nav_state", "cross_track_error_m",
        "nearest_waypoint_id", "nearest_waypoint_distance_m", "setpoint_x_ned",
        "setpoint_y_ned", "setpoint_z_ned", "setpoint_error_m", "safety_limited",
        "holding_for_safety", "geometry_collision",
    ]

    def __init__(self) -> None:
        super().__init__("flight_experiment_recorder")
        self.declare_parameter(
            "waypoint_json",
            str(PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"),
        )
        self.declare_parameter(
            "output_dir",
            str(PROJECT_ROOT / "output" / "flight_execution_minimal" / "run_01"),
        )
        self.declare_parameter("use_first_waypoint_as_local_origin", True)
        self.declare_parameter("acceptance_radius_m", 1.5)
        self.declare_parameter("landing_acceptance_radius_m", 0.6)
        self.declare_parameter("ground_acceptance_radius_m", 0.3)
        self.declare_parameter("maximum_duration_s", 240.0)
        self.declare_parameter("completion_settle_s", 2.0)

        waypoint_path = Path(str(self.get_parameter("waypoint_json").value)).expanduser()
        self.output_dir = Path(str(self.get_parameter("output_dir").value)).expanduser()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.mission = load_inspection_mission(waypoint_path, structure_kind_filter="bridge")
        self.use_local_origin = bool(self.get_parameter("use_first_waypoint_as_local_origin").value)
        self.acceptance_radius_m = float(self.get_parameter("acceptance_radius_m").value)
        self.landing_acceptance_radius_m = float(self.get_parameter("landing_acceptance_radius_m").value)
        self.ground_acceptance_radius_m = float(self.get_parameter("ground_acceptance_radius_m").value)
        self.maximum_duration_ns = int(float(self.get_parameter("maximum_duration_s").value) * 1e9)
        self.completion_settle_ns = int(float(self.get_parameter("completion_settle_s").value) * 1e9)

        self.origin_ned = (
            self.mission.waypoints[0].x_ned,
            self.mission.waypoints[0].y_ned,
            self.mission.waypoints[0].z_ned,
        )
        self.planned_positions = mission_positions_ned(
            self.mission.waypoints,
            use_first_waypoint_as_local_origin=self.use_local_origin,
        )
        self.route = PolylineRoute(self.planned_positions)
        self.obstacles = enu_boxes_to_planner_ned(
            inflated_bridge_obstacles(0.0),
            use_local_origin=self.use_local_origin,
            origin_ned=self.origin_ned,
        )

        self.started_ns = self.get_clock().now().nanoseconds
        self.first_sample_ns: int | None = None
        self.last_sample_ns: int | None = None
        self.latest_setpoint: tuple[float, float, float] | None = None
        self.vehicle_armed = False
        self.vehicle_status_received = False
        self.vehicle_nav_state = -1
        self.ever_armed = False
        self.ever_airborne = False
        self.completion_candidate_ns: int | None = None
        self.finalized = False
        self.rows: list[dict[str, object]] = []
        self.trajectory_length_m = 0.0
        self.previous_position: tuple[float, float, float] | None = None
        self.arrived_waypoints: set[str] = set()
        self.inside_inspection: dict[str, bool] = {
            waypoint.waypoint_id: False for waypoint in self.mission.inspection_waypoints
        }
        self.inspection_visit_counts: dict[str, int] = {
            waypoint.waypoint_id: 0 for waypoint in self.mission.inspection_waypoints
        }
        self.inspection_last_visit_ns: dict[str, int | None] = {
            waypoint.waypoint_id: None for waypoint in self.mission.inspection_waypoints
        }
        self.safety_limited = False
        self.holding_for_safety = False
        self.safety_trigger_count = 0
        self.geometry_collision = False
        self.geometry_collision_event_count = 0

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
            TrajectorySetpoint,
            "/fmu/in/trajectory_setpoint",
            self.setpoint_callback,
            10,
        )
        self.create_subscription(String, "/uav/guidance/status", self.guidance_callback, 10)
        self.timer = self.create_timer(0.5, self.timer_callback)
        self.get_logger().info(f"Flight experiment recorder output: {self.output_dir}")

    def setpoint_callback(self, msg: TrajectorySetpoint) -> None:
        values = tuple(float(value) for value in msg.position[:3])
        if len(values) == 3 and all(math.isfinite(value) for value in values):
            self.latest_setpoint = values

    def vehicle_status_callback(self, msg: VehicleStatus) -> None:
        self.vehicle_status_received = True
        self.vehicle_armed = msg.arming_state == VehicleStatus.ARMING_STATE_ARMED
        self.vehicle_nav_state = int(msg.nav_state)
        self.ever_armed = self.ever_armed or self.vehicle_armed

    def guidance_callback(self, msg: String) -> None:
        try:
            data = json.loads(msg.data)
        except (TypeError, ValueError, json.JSONDecodeError):
            return
        limited = bool(data.get("safety_limited", False))
        holding = bool(data.get("holding_for_safety", False))
        if limited and not self.safety_limited:
            self.safety_trigger_count += 1
        self.safety_limited = limited
        self.holding_for_safety = holding

    def waypoint_radius(self, role: str) -> float:
        return acceptance_radius_for_role(
            role,
            default_radius_m=self.acceptance_radius_m,
            landing_radius_m=self.landing_acceptance_radius_m,
            ground_radius_m=self.ground_acceptance_radius_m,
        )

    def odometry_callback(self, msg: VehicleOdometry) -> None:
        position = tuple(float(value) for value in msg.position[:3])
        velocity = tuple(float(value) for value in msg.velocity[:3])
        quaternion = tuple(float(value) for value in msg.q[:4])
        if not all(math.isfinite(value) for value in (*position, *velocity, *quaternion)):
            return
        now_ns = self.get_clock().now().nanoseconds
        self.first_sample_ns = now_ns if self.first_sample_ns is None else self.first_sample_ns
        self.last_sample_ns = now_ns
        self.ever_airborne = self.ever_airborne or position[2] < -0.5
        if self.previous_position is not None:
            self.trajectory_length_m += math.dist(self.previous_position, position)
        self.previous_position = position

        projection = self.route.project(position)
        distances = [math.dist(position, target) for target in self.planned_positions]
        nearest_index = min(range(len(distances)), key=distances.__getitem__)
        nearest_waypoint = self.mission.waypoints[nearest_index]
        nearest_distance = distances[nearest_index]
        for waypoint, target, distance_value in zip(
            self.mission.waypoints,
            self.planned_positions,
            distances,
        ):
            if distance_value <= self.waypoint_radius(waypoint.role):
                self.arrived_waypoints.add(waypoint.waypoint_id)
            if waypoint.role == "inspection":
                inside = distance_value <= self.waypoint_radius(waypoint.role)
                previous_inside = self.inside_inspection[waypoint.waypoint_id]
                if inside and not previous_inside:
                    last_visit_ns = self.inspection_last_visit_ns[waypoint.waypoint_id]
                    if last_visit_ns is None or now_ns - last_visit_ns >= 10_000_000_000:
                        self.inspection_visit_counts[waypoint.waypoint_id] += 1
                        self.inspection_last_visit_ns[waypoint.waypoint_id] = now_ns
                self.inside_inspection[waypoint.waypoint_id] = inside

        collision = any(point_inside_box(position, obstacle) for obstacle in self.obstacles)
        if collision and not self.geometry_collision:
            self.geometry_collision_event_count += 1
        self.geometry_collision = collision
        setpoint_error = (
            math.dist(position, self.latest_setpoint)
            if self.latest_setpoint is not None
            else math.nan
        )
        setpoint = self.latest_setpoint or (math.nan, math.nan, math.nan)
        self.rows.append(
            {
                "timestamp_ns": now_ns,
                "x_ned": position[0], "y_ned": position[1], "z_ned": position[2],
                "vx_ned": velocity[0], "vy_ned": velocity[1], "vz_ned": velocity[2],
                "qw": quaternion[0], "qx": quaternion[1], "qy": quaternion[2], "qz": quaternion[3],
                "armed": int(self.vehicle_armed), "nav_state": self.vehicle_nav_state,
                "cross_track_error_m": projection.distance_m,
                "nearest_waypoint_id": nearest_waypoint.waypoint_id,
                "nearest_waypoint_distance_m": nearest_distance,
                "setpoint_x_ned": setpoint[0], "setpoint_y_ned": setpoint[1], "setpoint_z_ned": setpoint[2],
                "setpoint_error_m": setpoint_error,
                "safety_limited": int(self.safety_limited),
                "holding_for_safety": int(self.holding_for_safety),
                "geometry_collision": int(collision),
            }
        )

        final_target = self.planned_positions[-1]
        final_reached = math.dist(position, final_target) <= self.ground_acceptance_radius_m
        flight_started = self.ever_armed or self.ever_airborne
        landed = not self.vehicle_armed if self.vehicle_status_received else position[2] > -0.5
        if flight_started and final_reached and landed:
            self.completion_candidate_ns = self.completion_candidate_ns or now_ns
        else:
            self.completion_candidate_ns = None

    def timer_callback(self) -> None:
        now_ns = self.get_clock().now().nanoseconds
        complete = bool(
            self.completion_candidate_ns is not None
            and now_ns - self.completion_candidate_ns >= self.completion_settle_ns
        )
        timed_out = now_ns - self.started_ns >= self.maximum_duration_ns
        if complete or timed_out:
            self.finalize("completed" if complete else "timeout")
            rclpy.shutdown()

    def finalize(self, status: str) -> None:
        if self.finalized:
            return
        self.finalized = True
        trajectory_path = self.output_dir / "flight_trajectory.csv"
        with trajectory_path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=self.fieldnames)
            writer.writeheader()
            writer.writerows(self.rows)

        cross_track = [float(row["cross_track_error_m"]) for row in self.rows]
        setpoint_errors = [
            float(row["setpoint_error_m"])
            for row in self.rows
            if math.isfinite(float(row["setpoint_error_m"]))
        ]
        inspection_count = len(self.inspection_visit_counts)
        reached_inspections = sum(count > 0 for count in self.inspection_visit_counts.values())
        repeated_visits = sum(max(0, count - 1) for count in self.inspection_visit_counts.values())
        duration_s = (
            (self.last_sample_ns - self.first_sample_ns) / 1e9
            if self.first_sample_ns is not None and self.last_sample_ns is not None
            else 0.0
        )
        summary = {
            "status": status,
            "sample_count": len(self.rows),
            "duration_s": duration_s,
            "trajectory_length_m": self.trajectory_length_m,
            "planned_route_length_m": self.route.total_length,
            "mean_cross_track_error_m": sum(cross_track) / len(cross_track) if cross_track else None,
            "rmse_cross_track_error_m": math.sqrt(sum(value * value for value in cross_track) / len(cross_track)) if cross_track else None,
            "maximum_cross_track_error_m": max(cross_track) if cross_track else None,
            "mean_setpoint_error_m": sum(setpoint_errors) / len(setpoint_errors) if setpoint_errors else None,
            "maximum_setpoint_error_m": max(setpoint_errors) if setpoint_errors else None,
            "waypoint_count": len(self.mission.waypoints),
            "waypoints_reached": len(self.arrived_waypoints),
            "waypoint_arrival_rate": len(self.arrived_waypoints) / len(self.mission.waypoints),
            "inspection_waypoint_count": inspection_count,
            "inspection_waypoints_reached": reached_inspections,
            "inspection_arrival_rate": reached_inspections / inspection_count if inspection_count else 0.0,
            "missed_inspection_count": inspection_count - reached_inspections,
            "repeated_inspection_visit_count": repeated_visits,
            "inspection_visit_counts": self.inspection_visit_counts,
            "safety_boundary_trigger_count": self.safety_trigger_count,
            "geometry_collision_event_count": self.geometry_collision_event_count,
            "physical_contact_sensor_used": False,
            "vehicle_status_received": self.vehicle_status_received,
            "ever_armed": self.ever_armed,
            "ever_airborne": self.ever_airborne,
            "mission_success": status == "completed" and reached_inspections == inspection_count,
            "trajectory_csv": str(trajectory_path),
        }
        (self.output_dir / "flight_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.get_logger().info(f"Flight experiment summary saved: {self.output_dir / 'flight_summary.json'}")

    def destroy_node(self):
        self.finalize("interrupted")
        return super().destroy_node()


def main(args=None) -> None:
    rclpy.init(args=args)
    node = FlightExperimentRecorder()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
