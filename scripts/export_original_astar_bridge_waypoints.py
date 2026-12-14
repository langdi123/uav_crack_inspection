"""Export an unsmoothed original-A* bridge mission for PX4 comparison."""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from copy import deepcopy
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from config import DEFAULT_PLANNER_CONFIG  # noqa: E402
from core.path_planner import PlannerConfig, UAVPathPlanner  # noqa: E402
from mapping.waypoint_exporter import (  # noqa: E402
    InspectionWaypoint3D,
    validate_mission_segments,
)


DEFAULT_SOURCE = PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output" / "flight_algorithm_comparison"


def raw_astar_path(
    planner: UAVPathPlanner,
    grid,
    route_points: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    result: list[tuple[int, int]] = []
    for start, goal in zip(route_points[:-1], route_points[1:]):
        segment = planner._astar(grid, start, goal)
        if not segment:
            raise RuntimeError(f"Original A* failed from {start} to {goal}")
        if result:
            segment = segment[1:]
        result.extend(segment)
    return result


def build_original_astar_mission(source_json: Path) -> dict[str, object]:
    source = json.loads(source_json.read_text(encoding="utf-8"))
    source_waypoints = source["waypoints"]
    by_role = {}
    for waypoint in source_waypoints:
        by_role.setdefault(waypoint["role"], waypoint)
    inspections = {
        waypoint["target_crack_id"]: waypoint
        for waypoint in source_waypoints
        if waypoint["role"] == "inspection"
    }

    config = PlannerConfig(
        **{
            **DEFAULT_PLANNER_CONFIG,
            "safety_margin": 0,
            "standoff_weight": 0.0,
            "risk_priority_weight": 0.0,
        }
    )
    planner = UAVPathPlanner(config)
    grid = planner.build_demo_grid()
    feature_points = [(35, 60), (50, 60), (65, 60)]
    entry_path = raw_astar_path(
        planner,
        grid,
        [config.start, feature_points[0]],
    )
    corridor_1 = raw_astar_path(
        planner,
        grid,
        [feature_points[0], feature_points[1]],
    )
    corridor_2 = raw_astar_path(
        planner,
        grid,
        [feature_points[1], feature_points[2]],
    )
    exit_path = raw_astar_path(
        planner,
        grid,
        [feature_points[2], config.goal],
    )

    mission: list[dict[str, object]] = []

    def append_template(template: dict[str, object]) -> None:
        mission.append(deepcopy(template))

    def append_transit(point: tuple[int, int], altitude: float) -> None:
        template = deepcopy(by_role["transit"])
        x_2d, y_2d = point
        x_world = float(x_2d)
        y_world = float(config.grid_height - y_2d)
        template.update(
            {
                "role": "transit",
                "x_2d": float(x_2d),
                "y_2d": float(y_2d),
                "x_world": x_world,
                "y_world": y_world,
                "z_world": float(altitude),
                "x_ned": y_world,
                "y_ned": x_world,
                "z_ned": -float(altitude),
                "target_structure": "",
                "target_crack_id": "",
                "standoff_distance": 0.0,
                "expected_imaging_area": 0.0,
                "structure_kind": "",
                "risk": 0.0,
                "revisit_required": False,
            }
        )
        mission.append(template)

    append_template(by_role["ground_start"])
    append_template(by_role["takeoff"])
    for point in entry_path:
        append_transit(point, 16.0)
    append_template(inspections["桥面特征点"])
    append_transit(feature_points[0], 16.0)
    append_template(inspections["桥侧特征点1"])
    for point in corridor_1[1:]:
        append_transit(point, 11.3)
    append_template(inspections["桥侧特征点2"])
    for point in corridor_2[1:]:
        append_transit(point, 11.3)
    append_template(inspections["桥侧特征点3"])
    append_transit(feature_points[2], 16.0)
    for point in exit_path[1:]:
        append_transit(point, 16.0)
    append_template(by_role["goal_approach"])
    append_template(by_role["landing"])
    append_template(by_role["ground_end"])

    for index, waypoint in enumerate(mission, start=1):
        suffix = "_01" if waypoint["role"] == "inspection" else ""
        waypoint["waypoint_id"] = f"wp_{index:03d}{suffix}"
        if index < len(mission):
            next_waypoint = mission[index]
            dx = float(next_waypoint["x_world"]) - float(waypoint["x_world"])
            dy = float(next_waypoint["y_world"]) - float(waypoint["y_world"])
            if abs(dx) + abs(dy) > 1e-9 and waypoint["role"] != "inspection":
                waypoint["yaw"] = math.degrees(math.atan2(dx, dy))

    validate_mission_segments(
        [InspectionWaypoint3D(**waypoint) for waypoint in mission],
        clearance_m=1.5,
    )
    source["metadata"]["planning_algorithm"] = (
        "original_astar_unsmoothed_no_safety_inflation_no_standoff_penalty"
    )
    source["metadata"]["comparison_scope"] = (
        "Same four bridge inspection points; original A* is used for transit geometry."
    )
    source["waypoints"] = mission
    return source


def write_outputs(payload: dict[str, object], output_json: Path, output_csv: Path) -> None:
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    rows = payload["waypoints"]
    with output_csv.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-json", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument(
        "--output-json",
        type=Path,
        default=DEFAULT_OUTPUT_DIR / "original_astar_waypoints.json",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=DEFAULT_OUTPUT_DIR / "original_astar_waypoints.csv",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = build_original_astar_mission(args.source_json.resolve())
    write_outputs(payload, args.output_json.resolve(), args.output_csv.resolve())
    print(
        json.dumps(
            {
                "waypoint_count": len(payload["waypoints"]),
                "inspection_count": sum(
                    waypoint["role"] == "inspection"
                    for waypoint in payload["waypoints"]
                ),
                "output_json": str(args.output_json.resolve()),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
