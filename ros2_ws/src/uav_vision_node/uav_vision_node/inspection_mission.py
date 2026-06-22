"""Mission helpers for PX4 bridge/slope inspection waypoints."""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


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


def format_float(value: float) -> str:
    return "" if math.isnan(value) else f"{value:.3f}"
