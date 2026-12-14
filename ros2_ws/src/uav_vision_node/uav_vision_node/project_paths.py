"""Locate the repository root from source and colcon install layouts."""

from __future__ import annotations

from pathlib import Path


def find_project_root(module_path: str | Path) -> Path:
    resolved = Path(module_path).expanduser().resolve()
    for candidate in (resolved.parent, *resolved.parents):
        if (
            (candidate / "ros2_ws").is_dir()
            and (candidate / "src" / "core" / "crack_detector.py").is_file()
        ):
            return candidate
    raise RuntimeError(
        "Could not locate the uav_crack_inspection project root from "
        f"{resolved}. Run the node from this project checkout."
    )
