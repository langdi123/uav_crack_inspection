"""Project analyzed crack skeleton pixels onto a simplified 3D bridge plane."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))

from mapping.back_projector import (  # noqa: E402
    DEFAULT_BRIDGE_PLANE,
    CameraIntrinsics,
    ProjectedCrackPoint,
    project_mask_pixels_to_plane,
    sample_binary_pixels,
)


DEFAULT_METRICS_CSV = PROJECT_ROOT / "output" / "uav_inspection_captures" / "analysis" / "inspection_analysis_metrics.csv"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output" / "crack_3d_projection"

POINT_FIELDNAMES = [
    "waypoint_id",
    "stamp_ns",
    "pixel_u",
    "pixel_v",
    "x_world",
    "y_world",
    "z_world",
    "plane_name",
    "severity_level",
]


def project_analysis_to_3d(
    metrics_csv: str | Path = DEFAULT_METRICS_CSV,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    image_width: int | None = None,
    image_height: int | None = None,
    max_points_per_capture: int = 500,
) -> dict[str, int | str]:
    metrics_csv = Path(metrics_csv)
    output_dir = Path(output_dir)
    if not metrics_csv.exists():
        raise FileNotFoundError(f"Missing analysis metrics CSV: {metrics_csv}")

    output_dir.mkdir(parents=True, exist_ok=True)
    rows = read_csv(metrics_csv)
    all_points: list[ProjectedCrackPoint] = []
    skipped_missing_masks = 0

    for row in rows:
        mask_path = resolve_project_path(row.get("skeleton_path") or row.get("mask_path") or "")
        if not mask_path.exists():
            skipped_missing_masks += 1
            continue

        mask = np.asarray(Image.open(mask_path).convert("L")) > 0
        height, width = mask.shape
        intrinsics = CameraIntrinsics.from_fov(width=image_width or width, height=image_height or height)
        pixels = sample_binary_pixels(mask, max_points=max_points_per_capture)
        points = project_mask_pixels_to_plane(
            pixels=pixels,
            waypoint_id=row.get("waypoint_id", ""),
            stamp_ns=row.get("stamp_ns", ""),
            position_ned=read_vector(row, ["x_ned", "y_ned", "z_ned"]),
            quaternion_wxyz=read_vector(row, ["qw", "qx", "qy", "qz"], fallback=(1.0, 0.0, 0.0, 0.0)),
            intrinsics=intrinsics,
            plane=DEFAULT_BRIDGE_PLANE,
            severity_level=row.get("severity_level", ""),
        )
        all_points.extend(points)

    points_csv = output_dir / "crack_points_3d.csv"
    defect_json = output_dir / "defect_map_3d.json"
    topdown_png = output_dir / "crack_projection_topdown.png"
    plane_view_png = output_dir / "crack_projection_plane_view.png"
    write_points_csv(points_csv, all_points)
    write_defect_json(defect_json, all_points)
    save_topdown_map(topdown_png, all_points)
    save_plane_view_map(plane_view_png, all_points)

    summary = {
        "metrics_csv": str(metrics_csv),
        "output_dir": str(output_dir),
        "points_csv": str(points_csv),
        "defect_map_3d": str(defect_json),
        "topdown_png": str(topdown_png),
        "plane_view_png": str(plane_view_png),
        "capture_count": len(rows),
        "point_count": len(all_points),
        "skipped_missing_masks": skipped_missing_masks,
    }
    (output_dir / "projection_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as csv_file:
        return [dict(row) for row in csv.DictReader(csv_file)]


def write_points_csv(path: Path, points: list[ProjectedCrackPoint]) -> None:
    with path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=POINT_FIELDNAMES)
        writer.writeheader()
        for point in points:
            row = asdict(point)
            row["pixel_u"] = f"{point.pixel_u:.2f}"
            row["pixel_v"] = f"{point.pixel_v:.2f}"
            row["x_world"] = f"{point.x_world:.4f}"
            row["y_world"] = f"{point.y_world:.4f}"
            row["z_world"] = f"{point.z_world:.4f}"
            writer.writerow(row)


def write_defect_json(path: Path, points: list[ProjectedCrackPoint]) -> None:
    grouped: dict[tuple[str, str], list[ProjectedCrackPoint]] = defaultdict(list)
    for point in points:
        grouped[(point.waypoint_id, point.stamp_ns)].append(point)

    defects = []
    for (waypoint_id, stamp_ns), group in sorted(grouped.items()):
        xs = [point.x_world for point in group]
        ys = [point.y_world for point in group]
        zs = [point.z_world for point in group]
        defects.append(
            {
                "waypoint_id": waypoint_id,
                "stamp_ns": stamp_ns,
                "plane_name": group[0].plane_name,
                "severity_level": group[0].severity_level,
                "point_count": len(group),
                "centroid_world": {
                    "x": round(sum(xs) / len(xs), 4),
                    "y": round(sum(ys) / len(ys), 4),
                    "z": round(sum(zs) / len(zs), 4),
                },
                "bounds_world": {
                    "x_min": round(min(xs), 4),
                    "x_max": round(max(xs), 4),
                    "y_min": round(min(ys), 4),
                    "y_max": round(max(ys), 4),
                    "z_min": round(min(zs), 4),
                    "z_max": round(max(zs), 4),
                },
            }
        )

    payload = {
        "metadata": {
            "coordinate_frame": "Gazebo ENU",
            "method": "pinhole camera ray intersection with simplified bridge inspection plane",
            "plane": {
                "name": DEFAULT_BRIDGE_PLANE.name,
                "point": DEFAULT_BRIDGE_PLANE.point,
                "normal": DEFAULT_BRIDGE_PLANE.normal,
            },
        },
        "defects": defects,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def save_topdown_map(path: Path, points: list[ProjectedCrackPoint]) -> None:
    width, height = 900, 520
    margin = 55
    image = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(image)
    draw.text((margin, 18), "3D crack projection topdown map (Gazebo ENU)", fill=(15, 23, 42))
    draw.rectangle([margin, margin, width - margin, height - margin], outline=(148, 163, 184), width=2)
    draw.rectangle([margin + 65, margin + 150, width - margin - 65, margin + 250], fill=(226, 232, 240), outline=(100, 116, 139))
    draw.text((margin + 78, margin + 160), "long-span bridge inspection plane", fill=(51, 65, 85))

    if points:
        xs = [point.x_world for point in points]
        ys = [point.y_world for point in points]
        x_min, x_max = min(xs), max(xs)
        y_min, y_max = min(ys), max(ys)
        if abs(x_max - x_min) < 1e-6:
            x_min -= 1.0
            x_max += 1.0
        if abs(y_max - y_min) < 1e-6:
            y_min -= 1.0
            y_max += 1.0
        for point in points:
            px = margin + int((point.x_world - x_min) / (x_max - x_min) * (width - 2 * margin))
            py = height - margin - int((point.y_world - y_min) / (y_max - y_min) * (height - 2 * margin))
            draw.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(220, 38, 38))

    draw.text((margin, height - 36), "red points: projected crack skeleton pixels", fill=(71, 85, 105))
    image.save(path)


def save_plane_view_map(path: Path, points: list[ProjectedCrackPoint]) -> None:
    width, height = 900, 520
    margin = 60
    image = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(image)
    draw.text((margin, 18), "3D crack projection plane view (bridge side surface)", fill=(15, 23, 42))
    plot_box = [margin, margin, width - margin, height - margin]
    draw.rectangle(plot_box, fill=(241, 245, 249), outline=(100, 116, 139), width=2)
    draw.text((margin, height - 35), "horizontal: y_world (bridge span/lateral axis), vertical: z_world height", fill=(71, 85, 105))

    if points:
        ys = [point.y_world for point in points]
        zs = [point.z_world for point in points]
        y_min, y_max = min(ys), max(ys)
        z_min, z_max = min(zs), max(zs)
        if abs(y_max - y_min) < 1e-6:
            y_min -= 1.0
            y_max += 1.0
        if abs(z_max - z_min) < 1e-6:
            z_min -= 1.0
            z_max += 1.0

        for point in points:
            px = margin + int((point.y_world - y_min) / (y_max - y_min) * (width - 2 * margin))
            py = height - margin - int((point.z_world - z_min) / (z_max - z_min) * (height - 2 * margin))
            draw.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(220, 38, 38))

        draw.text((margin + 12, margin + 12), f"projected points: {len(points)}", fill=(51, 65, 85))

    image.save(path)


def read_vector(row: dict[str, str], keys: list[str], fallback: tuple[float, ...] | None = None) -> tuple[float, ...]:
    values = []
    for key in keys:
        raw = row.get(key, "")
        if raw == "":
            if fallback is None:
                raise ValueError(f"Missing required field: {key}")
            return fallback
        values.append(float(raw))
    return tuple(values)


def resolve_project_path(path_value: str) -> Path:
    path = Path(path_value)
    if path.exists():
        return path
    normalized = path_value.replace("\\", "/")
    marker = "/uav_crack_inspection/"
    if marker in normalized:
        relative = normalized.split(marker, maxsplit=1)[1]
        candidate = PROJECT_ROOT / relative
        if candidate.exists():
            return candidate
    return path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics-csv", type=Path, default=DEFAULT_METRICS_CSV)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--image-width", type=int, default=None)
    parser.add_argument("--image-height", type=int, default=None)
    parser.add_argument("--max-points-per-capture", type=int, default=500)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = project_analysis_to_3d(
        metrics_csv=args.metrics_csv,
        output_dir=args.output_dir,
        image_width=args.image_width,
        image_height=args.image_height,
        max_points_per_capture=args.max_points_per_capture,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
