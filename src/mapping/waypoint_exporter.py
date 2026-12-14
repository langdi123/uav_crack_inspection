"""Export 2D inspection targets as camera-aware 3D UAV waypoints."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from math import atan2, ceil, degrees, hypot, radians, tan
from pathlib import Path
from typing import Any

from .bridge_obstacles import BRIDGE_CLEARANCE_M, inflated_bridge_obstacles, segment_intersects_box


@dataclass(frozen=True)
class WaypointExportConfig:
    map_resolution_m: float = 1.0
    ground_altitude_m: float = 0.06
    takeoff_altitude_m: float = 3.0
    safe_cruise_altitude_m: float = 16.0
    goal_approach_altitude_m: float = 3.0
    landing_altitude_m: float = 1.2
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
    bridge_inspection_altitude_m: float = 13.5
    bridge_corridor_y_m: float = 10.0
    max_transit_spacing_m: float = 3.0
    collision_clearance_m: float = BRIDGE_CLEARANCE_M
    structure_kind_filter: str | None = None
    bridge_feature_points: tuple[tuple[str, float, float, float], ...] = (
        ("桥面特征点", 35.0, 10.0, 15.0),
        ("桥侧特征点1", 35.0, 10.0, 11.3),
        ("桥侧特征点2", 50.0, 10.0, 11.3),
        ("桥侧特征点3", 65.0, 10.0, 11.3),
    )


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


@dataclass(frozen=True)
class _BridgeFeatureTarget:
    point: tuple[float, float]
    label: str
    structure_name: str = "大跨桥梁"
    structure_kind: str = "bridge"
    risk: float = 0.75
    revisit_required: bool = False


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
        "target_count": (
            inspection_waypoint_count
            if export_config.structure_kind_filter == "bridge"
            else len(getattr(result, "inspection_targets", []))
        ),
        "output_csv": str(output_csv),
        "output_json": str(output_json),
    }


def build_inspection_waypoints_3d(
    result: Any,
    planner_config: Any,
    export_config: WaypointExportConfig,
) -> list[InspectionWaypoint3D]:
    path = list(getattr(result, "path", []))
    if not path:
        raise ValueError("planning result requires a non-empty A* path")
    ordered_targets = [
        target
        for target in getattr(result, "ordered_targets", [])
        if export_config.structure_kind_filter is None
        or getattr(target, "structure_kind", "") == export_config.structure_kind_filter
    ]
    start_2d = tuple(getattr(planner_config, "start"))
    goal_2d = tuple(getattr(planner_config, "goal"))
    waypoints: list[InspectionWaypoint3D] = []
    visit_counts: dict[str, int] = {}
    start_world = map_to_world_xy(start_2d, planner_config, export_config)
    goal_world = map_to_world_xy(goal_2d, planner_config, export_config)

    def append_waypoint(
        role: str,
        point_2d: tuple[float, float],
        altitude: float,
        target: Any = None,
        world_xy: tuple[float, float] | None = None,
    ) -> None:
        index = len(waypoints) + 1
        previous_point = (waypoints[-1].x_2d, waypoints[-1].y_2d) if waypoints else None
        waypoint = build_single_waypoint(
            index=index,
            role=role,
            point_2d=point_2d,
            target=target,
            previous_point=previous_point,
            next_point=None,
            planner_config=planner_config,
            export_config=export_config,
            visit_counts=visit_counts,
            altitude_override=altitude,
            world_xy_override=world_xy,
        )
        if waypoints and _same_pose(waypoints[-1], waypoint) and waypoints[-1].role == role:
            return
        waypoints.append(waypoint)

    append_waypoint("ground_start", start_2d, export_config.ground_altitude_m)
    append_waypoint("takeoff", start_2d, export_config.takeoff_altitude_m)
    append_waypoint("transit", start_2d, export_config.safe_cruise_altitude_m)

    if export_config.structure_kind_filter == "bridge":
        _append_bridge_feature_mission(
            append_waypoint=append_waypoint,
            planner_config=planner_config,
            export_config=export_config,
            goal_2d=goal_2d,
            goal_world=goal_world,
        )
        validate_mission_segments(waypoints, export_config.collision_clearance_m)
        return waypoints

    current_path_index = 0
    for target in ordered_targets:
        target_index = _nearest_path_index(path, target.point, minimum_index=current_path_index)
        _append_sampled_transit(
            append_waypoint,
            path[current_path_index : target_index + 1],
            export_config.safe_cruise_altitude_m,
            export_config.max_transit_spacing_m,
        )
        if getattr(target, "structure_kind", "") == "bridge":
            target_world_x, _target_world_y = map_to_world_xy(target.point, planner_config, export_config)
            corridor_xy = (target_world_x, export_config.bridge_corridor_y_m)
            append_waypoint(
                "transit",
                target.point,
                export_config.safe_cruise_altitude_m,
                world_xy=corridor_xy,
            )
            append_waypoint(
                "inspection",
                target.point,
                export_config.bridge_inspection_altitude_m,
                target=target,
                world_xy=corridor_xy,
            )
            append_waypoint(
                "retreat",
                target.point,
                export_config.safe_cruise_altitude_m,
                world_xy=corridor_xy,
            )
        else:
            append_waypoint(
                "inspection",
                target.point,
                estimate_world_altitude("inspection", target.point, target.structure_kind, planner_config, export_config),
                target=target,
            )
            append_waypoint("retreat", target.point, export_config.safe_cruise_altitude_m)
        current_path_index = target_index

    _append_sampled_transit(
        append_waypoint,
        path[current_path_index:],
        export_config.safe_cruise_altitude_m,
        export_config.max_transit_spacing_m,
    )
    if waypoints:
        last = waypoints[-1]
        if last.role == "transit":
            waypoints[-1] = InspectionWaypoint3D(**{**asdict(last), "role": "retreat"})
    append_waypoint(
        "goal_approach",
        goal_2d,
        export_config.goal_approach_altitude_m,
        world_xy=goal_world,
    )
    append_waypoint("landing", goal_2d, export_config.landing_altitude_m, world_xy=goal_world)
    append_waypoint("ground_end", goal_2d, export_config.ground_altitude_m, world_xy=goal_world)

    validate_mission_segments(waypoints, export_config.collision_clearance_m)
    return waypoints


def _append_bridge_feature_mission(
    append_waypoint,
    planner_config: Any,
    export_config: WaypointExportConfig,
    goal_2d: tuple[float, float],
    goal_world: tuple[float, float],
) -> None:
    features = [
        _BridgeFeatureTarget(
            point=world_to_map_xy(x_world, y_world, planner_config, export_config),
            label=label,
            risk=0.85 if index == 0 else 0.75,
        )
        for index, (label, x_world, y_world, _z_world) in enumerate(
            export_config.bridge_feature_points
        )
    ]

    deck_label, deck_x, deck_y, deck_z = export_config.bridge_feature_points[0]
    deck_target = features[0]
    append_waypoint(
        "transit",
        deck_target.point,
        export_config.safe_cruise_altitude_m,
        world_xy=(deck_x, deck_y),
    )
    append_waypoint(
        "inspection",
        deck_target.point,
        deck_z,
        target=deck_target,
        world_xy=(deck_x, deck_y),
    )

    first_side_label, first_side_x, first_side_y, first_side_z = (
        export_config.bridge_feature_points[1]
    )
    first_side_target = features[1]
    append_waypoint(
        "transit",
        first_side_target.point,
        export_config.safe_cruise_altitude_m,
        world_xy=(first_side_x, first_side_y),
    )
    append_waypoint(
        "inspection",
        first_side_target.point,
        first_side_z,
        target=first_side_target,
        world_xy=(first_side_x, first_side_y),
    )

    for target, (_label, x_world, y_world, z_world) in zip(
        features[2:],
        export_config.bridge_feature_points[2:],
    ):
        append_waypoint(
            "transit",
            target.point,
            z_world,
            world_xy=(x_world, y_world),
        )
        append_waypoint(
            "inspection",
            target.point,
            z_world,
            target=target,
            world_xy=(x_world, y_world),
        )

    _last_label, last_x, last_y, _last_z = export_config.bridge_feature_points[-1]
    last_point_2d = features[-1].point
    append_waypoint(
        "retreat",
        last_point_2d,
        export_config.safe_cruise_altitude_m,
        world_xy=(last_x, last_y),
    )
    append_waypoint(
        "retreat",
        goal_2d,
        export_config.safe_cruise_altitude_m,
        world_xy=goal_world,
    )
    append_waypoint(
        "goal_approach",
        goal_2d,
        export_config.goal_approach_altitude_m,
        world_xy=goal_world,
    )
    append_waypoint(
        "landing",
        goal_2d,
        export_config.landing_altitude_m,
        world_xy=goal_world,
    )
    append_waypoint(
        "ground_end",
        goal_2d,
        export_config.ground_altitude_m,
        world_xy=goal_world,
    )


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
    altitude_override: float | None = None,
    world_xy_override: tuple[float, float] | None = None,
) -> InspectionWaypoint3D:
    x_2d, y_2d = point_2d
    structure_kind = getattr(target, "structure_kind", "") if target is not None else ""
    x_world, y_world = world_xy_override or map_to_world_xy(point_2d, planner_config, export_config)
    z_world = (
        altitude_override
        if altitude_override is not None
        else estimate_world_altitude(role, point_2d, structure_kind, planner_config, export_config)
    )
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


def sample_path(
    points: list[tuple[float, float]],
    max_spacing: float,
) -> list[tuple[float, float]]:
    if not points:
        return []
    sampled = [(float(points[0][0]), float(points[0][1]))]
    for start, end in zip(points[:-1], points[1:]):
        distance = hypot(end[0] - start[0], end[1] - start[1])
        steps = max(1, ceil(distance / max_spacing))
        for step in range(1, steps + 1):
            ratio = step / steps
            sampled.append(
                (
                    float(start[0] + (end[0] - start[0]) * ratio),
                    float(start[1] + (end[1] - start[1]) * ratio),
                )
            )
    return sampled


def validate_mission_segments(
    waypoints: list[InspectionWaypoint3D],
    clearance_m: float = BRIDGE_CLEARANCE_M,
) -> None:
    obstacles = inflated_bridge_obstacles(clearance_m)
    for start, end in zip(waypoints[:-1], waypoints[1:]):
        start_xyz = (start.x_world, start.y_world, start.z_world)
        end_xyz = (end.x_world, end.y_world, end.z_world)
        for obstacle in obstacles:
            if segment_intersects_box(start_xyz, end_xyz, obstacle):
                raise ValueError(
                    f"Mission segment {start.waypoint_id}->{end.waypoint_id} "
                    f"intersects inflated obstacle {obstacle.name}"
                )


def _append_sampled_transit(
    append_waypoint,
    path_points: list[tuple[int, int]],
    altitude: float,
    max_spacing: float,
) -> None:
    for point in sample_path(path_points, max_spacing):
        append_waypoint("transit", point, altitude)


def _nearest_path_index(
    path: list[tuple[int, int]],
    point: tuple[int, int],
    minimum_index: int = 0,
) -> int:
    candidates = range(minimum_index, len(path))
    return min(candidates, key=lambda index: hypot(path[index][0] - point[0], path[index][1] - point[1]))


def _same_pose(first: InspectionWaypoint3D, second: InspectionWaypoint3D) -> bool:
    return (
        abs(first.x_world - second.x_world) < 1e-6
        and abs(first.y_world - second.y_world) < 1e-6
        and abs(first.z_world - second.z_world) < 1e-6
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


def world_to_map_xy(
    x_world: float,
    y_world: float,
    planner_config: Any,
    export_config: WaypointExportConfig,
) -> tuple[float, float]:
    grid_height = float(getattr(planner_config, "grid_height"))
    return (
        x_world / export_config.map_resolution_m,
        grid_height - y_world / export_config.map_resolution_m,
    )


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
