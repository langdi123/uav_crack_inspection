"""Export 2D inspection targets as camera-aware 3D UAV waypoints."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from math import atan2, degrees, radians, tan
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class WaypointExportConfig:
    map_resolution_m: float = 1.0
    takeoff_altitude_m: float = 2.5
    landing_altitude_m: float = 2.5
    slope_base_altitude_m: float = 4.0
    slope_height_scale: float = 0.22
    bridge_altitude_m: float = 12.0
    default_altitude_m: float = 8.0
    slope_standoff_distance_m: float = 6.0
    bridge_standoff_distance_m: float = 8.0
    fov_horizontal_deg: float = 68.0
    fov_vertical_deg: float = 42.0
    slope_camera_pitch_deg: float = -28.0
    bridge_camera_pitch_deg: float = -18.0


@dataclass(frozen=True)
class InspectionWaypoint3D:
    waypoint_id: str
    role: str
    x_2d: float
    y_2d: float
    x_world: float
    y_world: float
    z_world: float
    x_ned: float
    y_ned: float
    z_ned: float
    yaw: float
    pitch: float
    target_structure: str
    target_crack_id: str
    standoff_distance: float
    fov_horizontal_deg: float
    fov_vertical_deg: float
    expected_imaging_area: float
    structure_kind: str
    risk: float
    revisit_required: bool


FIELDNAMES = list(InspectionWaypoint3D.__dataclass_fields__.keys())


def export_inspection_waypoints_3d(
    result: Any,
    planner_config: Any,
    output_csv: str | Path,
    output_json: str | Path,
    export_config: WaypointExportConfig | None = None,
) -> dict[str, int | str]:
    export_config = export_config or WaypointExportConfig()
    output_csv = Path(output_csv)
    output_json = Path(output_json)

    waypoints = build_inspection_waypoints_3d(result, planner_config, export_config)
    write_waypoints_csv(output_csv, waypoints)
    write_waypoints_json(output_json, waypoints, export_config)

    inspection_waypoint_count = sum(1 for waypoint in waypoints if waypoint.role == "inspection")
    return {
        "waypoint_count": len(waypoints),
        "inspection_waypoint_count": inspection_waypoint_count,
        "target_count": len(getattr(result, "inspection_targets", [])),
        "output_csv": str(output_csv),
        "output_json": str(output_json),
    }


def build_inspection_waypoints_3d(
    result: Any,
    planner_config: Any,
    export_config: WaypointExportConfig,
) -> list[InspectionWaypoint3D]:
    ordered_targets = list(getattr(result, "ordered_targets", []))
    route_items: list[tuple[str, Any]] = [("takeoff", None)]
    route_items.extend(("inspection", target) for target in ordered_targets)
    route_items.append(("landing", None))

    points_2d = [getattr(planner_config, "start")]
    points_2d.extend(target.point for target in ordered_targets)
    points_2d.append(getattr(planner_config, "goal"))

    waypoints: list[InspectionWaypoint3D] = []
    visit_counts: dict[str, int] = {}
    for index, ((role, target), point_2d) in enumerate(zip(route_items, points_2d), start=1):
        previous_point = points_2d[index - 2] if index > 1 else None
        next_point = points_2d[index] if index < len(points_2d) else None
        waypoint = build_single_waypoint(
            index=index,
            role=role,
            point_2d=point_2d,
            target=target,
            previous_point=previous_point,
            next_point=next_point,
            planner_config=planner_config,
            export_config=export_config,
            visit_counts=visit_counts,
        )
        waypoints.append(waypoint)
    return waypoints


def build_single_waypoint(
    index: int,
    role: str,
    point_2d: tuple[int, int],
    target: Any,
    previous_point: tuple[int, int] | None,
    next_point: tuple[int, int] | None,
    planner_config: Any,
    export_config: WaypointExportConfig,
    visit_counts: dict[str, int],
) -> InspectionWaypoint3D:
    x_2d, y_2d = point_2d
    structure_kind = getattr(target, "structure_kind", "") if target is not None else ""
    x_world, y_world = map_to_world_xy(point_2d, planner_config, export_config)
    z_world = estimate_world_altitude(role, point_2d, structure_kind, planner_config, export_config)
    x_ned, y_ned, z_ned = world_enu_to_px4_ned(x_world, y_world, z_world)

    target_label = getattr(target, "label", "") if target is not None else ""
    visit_counts[target_label] = visit_counts.get(target_label, 0) + 1 if target_label else 0
    waypoint_suffix = f"_{visit_counts[target_label]:02d}" if role == "inspection" and target_label else ""
    waypoint_id = f"wp_{index:03d}{waypoint_suffix}"

    standoff_distance = estimate_standoff_distance(role, structure_kind, export_config)
    fov_area = expected_imaging_area(
        standoff_distance,
        export_config.fov_horizontal_deg,
        export_config.fov_vertical_deg,
    )

    return InspectionWaypoint3D(
        waypoint_id=waypoint_id,
        role=role,
        x_2d=float(x_2d),
        y_2d=float(y_2d),
        x_world=round(x_world, 4),
        y_world=round(y_world, 4),
        z_world=round(z_world, 4),
        x_ned=round(x_ned, 4),
        y_ned=round(y_ned, 4),
        z_ned=round(z_ned, 4),
        yaw=round(estimate_yaw(point_2d, previous_point, next_point), 4),
        pitch=round(estimate_pitch(role, structure_kind, export_config), 4),
        target_structure=getattr(target, "structure_name", "") if target is not None else "",
        target_crack_id=target_label,
        standoff_distance=round(standoff_distance, 4),
        fov_horizontal_deg=export_config.fov_horizontal_deg,
        fov_vertical_deg=export_config.fov_vertical_deg,
        expected_imaging_area=round(fov_area, 4),
        structure_kind=structure_kind,
        risk=float(getattr(target, "risk", 0.0)) if target is not None else 0.0,
        revisit_required=bool(getattr(target, "revisit_required", False)) if target is not None else False,
    )


def map_to_world_xy(
    point_2d: tuple[int, int],
    planner_config: Any,
    export_config: WaypointExportConfig,
) -> tuple[float, float]:
    x_2d, y_2d = point_2d
    grid_height = float(getattr(planner_config, "grid_height"))
    x_world = x_2d * export_config.map_resolution_m
    y_world = (grid_height - y_2d) * export_config.map_resolution_m
    return x_world, y_world


def estimate_world_altitude(
    role: str,
    point_2d: tuple[int, int],
    structure_kind: str,
    planner_config: Any,
    export_config: WaypointExportConfig,
) -> float:
    if role == "takeoff":
        return export_config.takeoff_altitude_m
    if role == "landing":
        return export_config.landing_altitude_m
    if structure_kind == "bridge":
        return export_config.bridge_altitude_m
    if structure_kind == "slope":
        _x_world, y_world = map_to_world_xy(point_2d, planner_config, export_config)
        return export_config.slope_base_altitude_m + y_world * export_config.slope_height_scale
    return export_config.default_altitude_m


def world_enu_to_px4_ned(x_world: float, y_world: float, z_world: float) -> tuple[float, float, float]:
    return y_world, x_world, -z_world


def estimate_standoff_distance(
    role: str,
    structure_kind: str,
    export_config: WaypointExportConfig,
) -> float:
    if role != "inspection":
        return 0.0
    if structure_kind == "bridge":
        return export_config.bridge_standoff_distance_m
    if structure_kind == "slope":
        return export_config.slope_standoff_distance_m
    return export_config.slope_standoff_distance_m


def expected_imaging_area(standoff_distance: float, fov_horizontal_deg: float, fov_vertical_deg: float) -> float:
    if standoff_distance <= 0:
        return 0.0
    width = 2.0 * standoff_distance * tan(radians(fov_horizontal_deg) / 2.0)
    height = 2.0 * standoff_distance * tan(radians(fov_vertical_deg) / 2.0)
    return width * height


def estimate_yaw(
    point_2d: tuple[int, int],
    previous_point: tuple[int, int] | None,
    next_point: tuple[int, int] | None,
) -> float:
    reference = next_point or previous_point
    if reference is None:
        return 0.0
    dx = reference[0] - point_2d[0]
    dy = point_2d[1] - reference[1]
    if dx == 0 and dy == 0:
        return 0.0
    return degrees(atan2(dx, dy))


def estimate_pitch(role: str, structure_kind: str, export_config: WaypointExportConfig) -> float:
    if role != "inspection":
        return 0.0
    if structure_kind == "bridge":
        return export_config.bridge_camera_pitch_deg
    return export_config.slope_camera_pitch_deg


def write_waypoints_csv(path: Path, waypoints: list[InspectionWaypoint3D]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
        writer.writeheader()
        for waypoint in waypoints:
            writer.writerow(asdict(waypoint))


def write_waypoints_json(
    path: Path,
    waypoints: list[InspectionWaypoint3D],
    export_config: WaypointExportConfig,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "metadata": {
            "coordinate_frames": {
                "map": "2D planning grid, origin at top-left",
                "world": "Gazebo ENU",
                "px4": "PX4 NED",
            },
            "map_to_world": "world_x = map_x * resolution; world_y = (grid_height - map_y) * resolution",
            "world_to_ned": "x_ned = world_y; y_ned = world_x; z_ned = -z_world",
            "camera": {
                "fov_horizontal_deg": export_config.fov_horizontal_deg,
                "fov_vertical_deg": export_config.fov_vertical_deg,
            },
        },
        "waypoints": [asdict(waypoint) for waypoint in waypoints],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
