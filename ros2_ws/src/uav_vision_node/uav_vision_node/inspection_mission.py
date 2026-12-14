"""Mission helpers for PX4 bridge/slope inspection waypoints."""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .route_guidance import AxisAlignedBox


CONTINUOUS_GUIDANCE_ROLES = frozenset({"transit", "retreat", "goal_approach"})


@dataclass(frozen=True)
class InspectionWaypoint:
    waypoint_id: str
    role: str
    x_ned: float
    y_ned: float
    z_ned: float
    yaw_deg: float
    target_structure: str = ""
    target_crack_id: str = ""
    structure_kind: str = ""

    @property
    def yaw_rad(self) -> float:
        return math.radians(self.yaw_deg)


class InspectionMission:
    def __init__(self, waypoints: Iterable[InspectionWaypoint]):
        self.waypoints = list(waypoints)
        if not self.waypoints:
            raise ValueError("inspection mission requires at least one waypoint")

    @property
    def inspection_waypoints(self) -> list[InspectionWaypoint]:
        return [waypoint for waypoint in self.waypoints if waypoint.role == "inspection"]

    def to_setpoint_payload(self, waypoint: InspectionWaypoint, timestamp_us: int) -> dict[str, object]:
        return {
            "waypoint_id": waypoint.waypoint_id,
            "role": waypoint.role,
            "position": [waypoint.x_ned, waypoint.y_ned, waypoint.z_ned],
            "yaw": waypoint.yaw_rad,
            "target_structure": waypoint.target_structure,
            "target_crack_id": waypoint.target_crack_id,
            "structure_kind": waypoint.structure_kind,
            "timestamp": timestamp_us,
        }


def hold_ticks_for_role(
    role: str,
    default_ticks: int,
    transit_ticks: int,
    inspection_ticks: int,
    phase_ticks: int,
) -> int:
    if role in {"transit", "retreat"}:
        return max(1, transit_ticks)
    if role == "inspection":
        return max(1, inspection_ticks)
    if role in {"ground_start", "takeoff", "goal_approach", "landing", "ground_end"}:
        return max(1, phase_ticks)
    return max(1, default_ticks)


def acceptance_radius_for_role(
    role: str,
    default_radius_m: float,
    landing_radius_m: float,
    ground_radius_m: float,
) -> float:
    if role == "ground_end":
        return max(0.05, ground_radius_m)
    if role == "landing":
        return max(0.05, landing_radius_m)
    return max(0.05, default_radius_m)


def local_position_ned(
    position_ned: tuple[float, float, float],
    origin_ned: tuple[float, float, float],
) -> tuple[float, float, float]:
    return tuple(position - origin for position, origin in zip(position_ned, origin_ned))


def uses_continuous_guidance(role: str) -> bool:
    return role in CONTINUOUS_GUIDANCE_ROLES


def mission_positions_ned(
    waypoints: Iterable[InspectionWaypoint],
    use_first_waypoint_as_local_origin: bool,
) -> list[tuple[float, float, float]]:
    positions = [(waypoint.x_ned, waypoint.y_ned, waypoint.z_ned) for waypoint in waypoints]
    if not positions or not use_first_waypoint_as_local_origin:
        return positions
    origin_ned = positions[0]
    return [local_position_ned(position_ned, origin_ned) for position_ned in positions]


def continuous_guidance_run_bounds(
    waypoints: Iterable[InspectionWaypoint],
    waypoint_index: int,
) -> tuple[int, int] | None:
    waypoint_list = list(waypoints)
    if not 0 <= waypoint_index < len(waypoint_list):
        raise IndexError("waypoint_index outside mission")
    if not uses_continuous_guidance(waypoint_list[waypoint_index].role):
        return None
    run_start = waypoint_index
    while run_start > 0 and uses_continuous_guidance(waypoint_list[run_start - 1].role):
        run_start -= 1
    run_end = waypoint_index + 1
    while run_end < len(waypoint_list) and uses_continuous_guidance(waypoint_list[run_end].role):
        run_end += 1
    return max(0, run_start - 1), run_end


def enu_boxes_to_planner_ned(
    boxes: Iterable[object],
    use_local_origin: bool,
    origin_ned: tuple[float, float, float],
) -> list[AxisAlignedBox]:
    converted: list[AxisAlignedBox] = []
    for box in boxes:
        minimum = (float(box.min_y), float(box.min_x), -float(box.max_z))
        maximum = (float(box.max_y), float(box.max_x), -float(box.min_z))
        if use_local_origin:
            minimum = local_position_ned(minimum, origin_ned)
            maximum = local_position_ned(maximum, origin_ned)
        converted.append(
            AxisAlignedBox(
                str(box.name),
                minimum[0], minimum[1], minimum[2],
                maximum[0], maximum[1], maximum[2],
            )
        )
    return converted


def continuous_waypoint_reached_by_progress(
    current_index: int,
    run_end_index: int,
    route_progress_m: float | None,
    waypoint_progress_m: float | None,
    acceptance_radius_m: float,
) -> bool:
    return bool(
        current_index < run_end_index
        and route_progress_m is not None
        and waypoint_progress_m is not None
        and route_progress_m >= waypoint_progress_m - acceptance_radius_m
    )


def finite_ned_state(
    position: Iterable[float],
    velocity: Iterable[float],
    quaternion: Iterable[float],
) -> bool:
    try:
        position_values = tuple(position)
        velocity_values = tuple(velocity)
        quaternion_values = tuple(quaternion)
        required_values = (
            position_values[:3],
            velocity_values[:3],
            quaternion_values[:4],
        )
        return (
            len(position_values) >= 3
            and len(velocity_values) >= 3
            and len(quaternion_values) >= 4
            and all(math.isfinite(float(value)) for values in required_values for value in values)
        )
    except (TypeError, ValueError):
        return False


def is_timestamp_fresh(
    last_timestamp_ns: int | None,
    now_ns: int,
    timeout_ns: int,
) -> bool:
    return bool(
        last_timestamp_ns is not None
        and timeout_ns >= 0
        and now_ns >= last_timestamp_ns
        and now_ns - last_timestamp_ns <= timeout_ns
    )


def guidance_command_position(
    target: object,
    current_position: tuple[float, float, float],
    epsilon: float,
) -> tuple[tuple[float, float, float], bool]:
    holding_for_safety = bool(
        target.safety_limited
        and target.carrot_progress_m <= target.route_progress_m + epsilon
    )
    return (
        tuple(current_position) if holding_for_safety else tuple(target.position),
        holding_for_safety,
    )


def should_request_offboard_arm(
    *,
    setpoint_counter: int,
    vehicle_armed: bool,
    preflight_checks_pass: bool | None,
    stable_odometry_ticks: int,
    initial_setpoints: int,
    minimum_stable_odometry_ticks: int,
    request_interval_ticks: int,
) -> bool:
    if vehicle_armed:
        return False
    if preflight_checks_pass is False:
        return False
    if setpoint_counter < initial_setpoints:
        return False
    if stable_odometry_ticks < minimum_stable_odometry_ticks:
        return False
    interval = max(1, request_interval_ticks)
    return (setpoint_counter - initial_setpoints) % interval == 0


def can_advance_waypoint_for_vehicle_state(
    *,
    role: str,
    vehicle_armed: bool,
    advance_without_odometry: bool,
) -> bool:
    if advance_without_odometry:
        return True
    if role == "ground_start":
        return True
    return vehicle_armed


def effective_vehicle_armed_state(
    *,
    vehicle_armed: bool | None,
    arm_command_accepted: bool,
    airborne: bool,
) -> bool:
    if vehicle_armed is not None:
        return vehicle_armed
    return arm_command_accepted or airborne


def can_unlock_flight_setpoint(
    *,
    vehicle_armed: bool | None,
    arm_command_sent: bool,
) -> bool:
    if vehicle_armed is not None:
        return vehicle_armed
    return arm_command_sent


def commanded_waypoint_index_for_vehicle_state(
    *,
    current_index: int,
    vehicle_armed: bool,
    advance_without_odometry: bool,
) -> int:
    if vehicle_armed or advance_without_odometry:
        return current_index
    return 0


def cumulative_progress_for_positions(
    positions: Iterable[tuple[float, float, float]],
) -> list[float]:
    position_list = [tuple(float(value) for value in position) for position in positions]
    if not position_list:
        return []
    progress = [0.0]
    for start, end in zip(position_list, position_list[1:]):
        progress.append(progress[-1] + math.dist(start, end))
    return progress


def load_inspection_mission(path: str | Path, structure_kind_filter: str | None = None) -> InspectionMission:
    waypoint_path = Path(path)
    payload = json.loads(waypoint_path.read_text(encoding="utf-8"))
    waypoints: list[InspectionWaypoint] = []
    normalized_filter = (structure_kind_filter or "").strip()
    for index, row in enumerate(payload.get("waypoints", []), start=1):
        waypoint = InspectionWaypoint(
            waypoint_id=str(row.get("waypoint_id", f"wp_{index:03d}")),
            role=str(row.get("role", "inspection")),
            x_ned=float(row["x_ned"]),
            y_ned=float(row["y_ned"]),
            z_ned=float(row["z_ned"]),
            yaw_deg=float(row.get("yaw", 0.0)),
            target_structure=str(row.get("target_structure", "")),
            target_crack_id=str(row.get("target_crack_id", "")),
            structure_kind=str(row.get("structure_kind", "")),
        )
        if normalized_filter and waypoint.role == "inspection" and waypoint.structure_kind != normalized_filter:
            continue
        waypoints.append(waypoint)
    return InspectionMission(waypoints)


class CaptureIndexWriter:
    fieldnames = [
        "waypoint_id",
        "stamp_ns",
        "image_path",
        "x_ned",
        "y_ned",
        "z_ned",
        "qw",
        "qx",
        "qy",
        "qz",
    ]

    def __init__(self, output_dir: str | Path):
        self.output_dir = Path(output_dir)
        self.image_dir = self.output_dir / "images"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.image_dir.mkdir(parents=True, exist_ok=True)
        self._images_by_key: dict[tuple[str, int], Path] = {}
        self._odometry_by_key: dict[tuple[str, int], tuple[tuple[float, float, float], tuple[float, float, float, float]]] = {}

    def save_image_bytes(self, waypoint_id: str, stamp_ns: int, data: bytes, extension: str = ".jpg") -> Path:
        suffix = extension if extension.startswith(".") else f".{extension}"
        image_path = self.image_dir / f"{waypoint_id}_{stamp_ns}{suffix}"
        image_path.write_bytes(data)
        self._images_by_key[(waypoint_id, stamp_ns)] = image_path
        return image_path

    def record_odometry(
        self,
        waypoint_id: str,
        stamp_ns: int,
        position_ned: tuple[float, float, float],
        quaternion: tuple[float, float, float, float],
    ) -> None:
        self._odometry_by_key[(waypoint_id, stamp_ns)] = (position_ned, quaternion)

    def write_index(self) -> Path:
        index_path = self.output_dir / "capture_index.csv"
        keys = sorted(set(self._images_by_key) | set(self._odometry_by_key), key=lambda item: (item[1], item[0]))
        with index_path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=self.fieldnames)
            writer.writeheader()
            for key in keys:
                waypoint_id, stamp_ns = key
                image_path = self._images_by_key.get(key, Path(""))
                position, quaternion = self._odometry_by_key.get(key, ((math.nan, math.nan, math.nan), (math.nan, math.nan, math.nan, math.nan)))
                writer.writerow(
                    {
                        "waypoint_id": waypoint_id,
                        "stamp_ns": stamp_ns,
                        "image_path": str(image_path),
                        "x_ned": format_float(position[0]),
                        "y_ned": format_float(position[1]),
                        "z_ned": format_float(position[2]),
                        "qw": format_float(quaternion[0]),
                        "qx": format_float(quaternion[1]),
                        "qy": format_float(quaternion[2]),
                        "qz": format_float(quaternion[3]),
                    }
                )
        return index_path


def save_image_preview_png(
    raw_path: str | Path,
    data: bytes,
    width: int,
    height: int,
    encoding: str,
    step: int,
) -> Path:
    """Save a viewable PNG next to a raw ROS image dump."""
    from PIL import Image

    preview_path = Path(raw_path).with_suffix(".png")
    mode, row_stride, convert_bgr = image_preview_format(width, encoding)
    source_step = int(step) if int(step) > 0 else row_stride
    if width <= 0 or height <= 0:
        raise ValueError("image width and height must be positive")
    if source_step < row_stride:
        raise ValueError(f"image step {source_step} is smaller than required row stride {row_stride}")
    required_bytes = source_step * height
    if len(data) < required_bytes:
        raise ValueError(f"image data has {len(data)} bytes; expected at least {required_bytes}")

    packed_rows = bytearray(row_stride * height)
    for row_index in range(height):
        source_start = row_index * source_step
        packed_start = row_index * row_stride
        packed_rows[packed_start:packed_start + row_stride] = data[source_start:source_start + row_stride]

    image = Image.frombytes(mode, (width, height), bytes(packed_rows))
    if convert_bgr:
        if mode == "RGB":
            red, green, blue = image.split()
            image = Image.merge("RGB", (blue, green, red))
        else:
            blue, green, red, alpha = image.split()
            image = Image.merge("RGBA", (red, green, blue, alpha))
    image.save(preview_path)
    return preview_path


def image_preview_format(width: int, encoding: str) -> tuple[str, int, bool]:
    normalized = encoding.strip().lower()
    if normalized in {"rgb8", "8uc3"}:
        return "RGB", width * 3, False
    if normalized == "bgr8":
        return "RGB", width * 3, True
    if normalized == "rgba8":
        return "RGBA", width * 4, False
    if normalized == "bgra8":
        return "RGBA", width * 4, True
    if normalized in {"mono8", "8uc1"}:
        return "L", width, False
    raise ValueError(f"unsupported image encoding for PNG preview: {encoding}")


def format_float(value: float) -> str:
    return "" if math.isnan(value) else f"{value:.3f}"
