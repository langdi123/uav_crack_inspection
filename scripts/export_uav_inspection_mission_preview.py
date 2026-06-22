"""Export a preview table for the UAV waypoint execution mission."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ROS_PACKAGE_ROOT = PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node"
DEFAULT_WAYPOINT_JSON = PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output" / "uav_inspection_mission_preview"
DEFAULT_STRUCTURE_KIND_FILTER = "bridge"
sys.path.insert(0, str(ROS_PACKAGE_ROOT))

from uav_vision_node.inspection_mission import load_inspection_mission  # noqa: E402


def export_mission_preview(
    waypoint_json: Path,
    output_dir: Path,
    structure_kind_filter: str | None = DEFAULT_STRUCTURE_KIND_FILTER,
) -> dict[str, int | str]:
    mission = load_inspection_mission(waypoint_json, structure_kind_filter=structure_kind_filter)
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "uav_inspection_mission_preview.csv"
    json_path = output_dir / "uav_inspection_mission_preview.json"

    rows = []
    for sequence_id, waypoint in enumerate(mission.waypoints, start=1):
        rows.append(
            {
                "sequence_id": sequence_id,
                "waypoint_id": waypoint.waypoint_id,
                "role": waypoint.role,
                "x_ned": f"{waypoint.x_ned:.3f}",
                "y_ned": f"{waypoint.y_ned:.3f}",
                "z_ned": f"{waypoint.z_ned:.3f}",
                "yaw_deg": f"{waypoint.yaw_deg:.3f}",
                "yaw_rad": f"{waypoint.yaw_rad:.6f}",
                "target_structure": waypoint.target_structure,
                "target_crack_id": waypoint.target_crack_id,
                "structure_kind": waypoint.structure_kind,
                "mission_filter": structure_kind_filter or "",
            }
        )

    fieldnames = list(rows[0].keys()) if rows else []
    with csv_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    json_path.write_text(
        json.dumps(
            {
                "waypoint_count": len(mission.waypoints),
                "inspection_waypoint_count": len(mission.inspection_waypoints),
                "structure_kind_filter": structure_kind_filter or "",
                "waypoints": rows,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return {
        "csv_path": str(csv_path),
        "json_path": str(json_path),
        "waypoint_count": len(mission.waypoints),
        "inspection_waypoint_count": len(mission.inspection_waypoints),
        "structure_kind_filter": structure_kind_filter or "",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--waypoint-json", type=Path, default=DEFAULT_WAYPOINT_JSON)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--structure-kind-filter", default=DEFAULT_STRUCTURE_KIND_FILTER)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = export_mission_preview(args.waypoint_json, args.output_dir, args.structure_kind_filter)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
