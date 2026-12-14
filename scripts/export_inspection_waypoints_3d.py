"""Export current 2D inspection planning result to 3D waypoint CSV/JSON."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))

from config import DEFAULT_PLANNER_CONFIG, OUTPUT_DIR  # noqa: E402
from core.path_planner import PlannerConfig, UAVPathPlanner  # noqa: E402
from mapping.waypoint_exporter import WaypointExportConfig, export_inspection_waypoints_3d  # noqa: E402


def export_current_plan(
    output_csv: Path = OUTPUT_DIR / "inspection_waypoints_3d.csv",
    output_json: Path = OUTPUT_DIR / "inspection_waypoints_3d.json",
) -> dict[str, int | str]:
    planner = UAVPathPlanner(PlannerConfig(**DEFAULT_PLANNER_CONFIG))
    result = planner.plan(structure_kind_filter="bridge")
    return export_inspection_waypoints_3d(
        result=result,
        planner_config=planner.config,
        output_csv=output_csv,
        output_json=output_json,
        export_config=WaypointExportConfig(structure_kind_filter="bridge"),
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-csv", type=Path, default=OUTPUT_DIR / "inspection_waypoints_3d.csv")
    parser.add_argument("--output-json", type=Path, default=OUTPUT_DIR / "inspection_waypoints_3d.json")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = export_current_plan(output_csv=args.output_csv, output_json=args.output_json)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
