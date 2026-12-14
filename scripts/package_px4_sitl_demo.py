"""Package runnable PX4 SITL virtual UAV demo assets for backup."""

from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output" / "px4_sitl_demo_package"
DEFAULT_WAYPOINT_JSON = PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"
DEFAULT_PROJECTION_DIR = PROJECT_ROOT / "output" / "crack_3d_projection"


def package_px4_sitl_demo(
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    waypoint_json: str | Path = DEFAULT_WAYPOINT_JSON,
    projection_dir: str | Path = DEFAULT_PROJECTION_DIR,
) -> dict[str, str | int]:
    output_dir = Path(output_dir)
    waypoint_json = Path(waypoint_json)
    projection_dir = Path(projection_dir)
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    copied_files: list[str] = []
    copy_required(waypoint_json, output_dir / "inspection_waypoints_3d.json", copied_files)
    for filename in [
        "bridge_defect_report.md",
        "bridge_defect_3d_overview.png",
        "defect_map_3d.json",
        "crack_points_3d.csv",
        "projection_summary.json",
    ]:
        source = projection_dir / filename
        if source.exists():
            copy_required(source, output_dir / filename, copied_files)

    write_readme(output_dir / "README_px4_sitl_demo.md")
    write_run_commands(output_dir / "run_commands.sh")
    write_manifest(output_dir / "package_manifest.json", copied_files)

    archive_path = shutil.make_archive(str(output_dir), "zip", root_dir=output_dir)
    return {
        "package_dir": str(output_dir),
        "archive_path": archive_path,
        "copied_file_count": len(copied_files),
    }


def copy_required(source: Path, destination: Path, copied_files: list[str]) -> None:
    if not source.exists():
        raise FileNotFoundError(f"Missing required package asset: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    copied_files.append(destination.name)


def write_readme(path: Path) -> None:
    path.write_text(
        """# PX4 SITL Virtual UAV Demo Package

This package is a runnable/backup bundle for the simulated bridge crack inspection demo.

## Primary PX4 SITL path

```bash
cd /home/gty/Projects/uav_crack_inspection
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
export PX4_AUTOPILOT_DIR=/home/gty/PX4-Autopilot
bash scripts/check_px4_sitl_env.sh
ros2 launch uav_vision_node bridge_px4_sitl.launch.py
```

## Fallback path

If PX4 SITL or MicroXRCEAgent is unavailable, use the stable fallback demo:

```bash
cd /home/gty/Projects/uav_crack_inspection
ros2 launch uav_vision_node bridge_realtime_flight.launch.py
```

## Included assets

- `inspection_waypoints_3d.json`
- `bridge_defect_report.md`
- `bridge_defect_3d_overview.png`
- `defect_map_3d.json`
- `crack_points_3d.csv`
- `run_commands.sh`
- `package_manifest.json`
""",
        encoding="utf-8",
    )


def write_run_commands(path: Path) -> None:
    path.write_text(
        """#!/usr/bin/env bash
set -euo pipefail

cd /home/gty/Projects/uav_crack_inspection
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
export PX4_AUTOPILOT_DIR="${PX4_AUTOPILOT_DIR:-/home/gty/PX4-Autopilot}"

echo "Checking PX4 SITL environment..."
bash scripts/check_px4_sitl_env.sh

echo "Starting PX4 SITL bridge inspection demo..."
ros2 launch uav_vision_node bridge_px4_sitl.launch.py \
  px4_model:=iris_depth_camera \
  waypoint_json:=/home/gty/Projects/uav_crack_inspection/output/inspection_waypoints_3d.json \
  capture_dir:=/home/gty/Projects/uav_crack_inspection/output/uav_inspection_captures_px4_sitl
""",
        encoding="utf-8",
    )


def write_manifest(path: Path, copied_files: list[str]) -> None:
    payload = {
        "package_name": "px4_sitl_virtual_uav_demo",
        "purpose": "Runnable and backup assets for virtual PX4 SITL UAV bridge inspection.",
        "primary_launch": "ros2 launch uav_vision_node bridge_px4_sitl.launch.py",
        "fallback_launch": "ros2 launch uav_vision_node bridge_realtime_flight.launch.py",
        "environment_check": "bash scripts/check_px4_sitl_env.sh",
        "files": copied_files + ["README_px4_sitl_demo.md", "run_commands.sh", "package_manifest.json"],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--waypoint-json", type=Path, default=DEFAULT_WAYPOINT_JSON)
    parser.add_argument("--projection-dir", type=Path, default=DEFAULT_PROJECTION_DIR)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = package_px4_sitl_demo(
        output_dir=args.output_dir,
        waypoint_json=args.waypoint_json,
        projection_dir=args.projection_dir,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
