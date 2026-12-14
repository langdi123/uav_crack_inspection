"""Generate static camera-frustum and procedural-crack preview assets."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.generate_bridge_gazebo_scene import (  # noqa: E402
    bridge_crack_layouts,
)
from src.mapping.waypoint_exporter import WaypointExportConfig  # noqa: E402


DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output" / "gazebo_closeup_imaging"
CAMERA_PITCH_DOWN_DEG = 20.0
CAMERA_HORIZONTAL_FOV_DEG = math.degrees(1.5009831567)
CAMERA_IMAGE_SIZE = (848, 480)


def generate_closeup_preview(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, object]:
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    layouts = bridge_crack_layouts()
    config = WaypointExportConfig()
    feature_points = config.bridge_feature_points
    if len(feature_points) != len(layouts):
        raise ValueError("Feature points and crack layouts must have equal size")
    vertical_fov_deg = vertical_fov_from_horizontal(
        CAMERA_HORIZONTAL_FOV_DEG,
        CAMERA_IMAGE_SIZE[0],
        CAMERA_IMAGE_SIZE[1],
    )
    targets: list[dict[str, object]] = []
    for feature, layout in zip(feature_points, layouts):
        label, camera_x, camera_y, camera_z = feature
        target_x, target_y, target_z = layout["center"]
        delta_x = target_x - camera_x
        delta_y = target_y - camera_y
        delta_z = target_z - camera_z
        horizontal_distance = math.hypot(delta_x, delta_y)
        distance = math.sqrt(
            delta_x * delta_x + delta_y * delta_y + delta_z * delta_z
        )
        horizontal_angle = math.degrees(math.atan2(delta_x, delta_y))
        vertical_angle = math.degrees(
            math.atan2(delta_z, horizontal_distance)
        )
        relative_vertical = vertical_angle + CAMERA_PITCH_DOWN_DEG
        in_view = (
            abs(horizontal_angle) <= CAMERA_HORIZONTAL_FOV_DEG / 2.0
            and abs(relative_vertical) <= vertical_fov_deg / 2.0
        )
        targets.append(
            {
                "target_id": label,
                "surface": layout["surface"],
                "damage_type": layout.get("damage_type", "unknown"),
                "segment_count": len(layout["segments"]),
                "camera_enu": [camera_x, camera_y, camera_z],
                "target_enu": [target_x, target_y, target_z],
                "distance_m": round(distance, 4),
                "horizontal_distance_m": round(horizontal_distance, 4),
                "horizontal_angle_deg": round(horizontal_angle, 4),
                "vertical_angle_deg": round(vertical_angle, 4),
                "camera_pitch_down_deg": CAMERA_PITCH_DOWN_DEG,
                "relative_vertical_angle_deg": round(relative_vertical, 4),
                "horizontal_fov_deg": round(
                    CAMERA_HORIZONTAL_FOV_DEG,
                    4,
                ),
                "vertical_fov_deg": round(vertical_fov_deg, 4),
                "in_view": in_view,
            }
        )
    geometry = {
        "coordinate_frame": "Gazebo ENU",
        "camera_model": "iris_inspection_camera",
        "camera_image_size": list(CAMERA_IMAGE_SIZE),
        "targets": targets,
    }
    write_json(output_dir / "target_geometry.json", geometry)
    save_frustum_preview(
        output_dir / "camera_frustum_preview.png",
        targets,
    )
    save_crack_layout_preview(
        output_dir / "crack_layout_preview.png",
        layouts,
    )
    summary: dict[str, object] = {
        "output_dir": str(output_dir),
        "target_count": len(targets),
        "targets_in_view": sum(bool(target["in_view"]) for target in targets),
        "camera_pitch_down_deg": CAMERA_PITCH_DOWN_DEG,
        "horizontal_fov_deg": CAMERA_HORIZONTAL_FOV_DEG,
        "vertical_fov_deg": vertical_fov_deg,
        "camera_frustum_preview": str(
            output_dir / "camera_frustum_preview.png"
        ),
        "crack_layout_preview": str(
            output_dir / "crack_layout_preview.png"
        ),
    }
    write_json(output_dir / "verification_summary.json", summary)
    return summary


def vertical_fov_from_horizontal(
    horizontal_fov_deg: float,
    width: int,
    height: int,
) -> float:
    return math.degrees(
        2.0
        * math.atan(
            math.tan(math.radians(horizontal_fov_deg) / 2.0)
            * height
            / width
        )
    )


def save_frustum_preview(
    path: Path,
    targets: list[dict[str, object]],
) -> None:
    image = Image.new("RGB", (1000, 610), color=(244, 247, 250))
    draw = ImageDraw.Draw(image)
    draw.text(
        (24, 18),
        "PX4 close-up inspection camera frustum (side view)",
        fill=(15, 23, 42),
    )
    panel_width, panel_height = 460, 250
    for index, target in enumerate(targets):
        panel_x = 24 + (index % 2) * 486
        panel_y = 54 + (index // 2) * 270
        draw.rectangle(
            (
                panel_x,
                panel_y,
                panel_x + panel_width,
                panel_y + panel_height,
            ),
            fill=(255, 255, 255),
            outline=(148, 163, 184),
            width=2,
        )
        camera = (panel_x + 55, panel_y + 85)
        scale = 43.0
        horizontal = float(target["horizontal_distance_m"])
        delta_z = (
            float(target["target_enu"][2])
            - float(target["camera_enu"][2])
        )
        target_pixel = (
            camera[0] + horizontal * scale,
            camera[1] - delta_z * scale,
        )
        half_vertical = float(target["vertical_fov_deg"]) / 2.0
        for angle_deg, color in (
            (
                -CAMERA_PITCH_DOWN_DEG - half_vertical,
                (125, 211, 252),
            ),
            (-CAMERA_PITCH_DOWN_DEG, (2, 132, 199)),
            (
                -CAMERA_PITCH_DOWN_DEG + half_vertical,
                (125, 211, 252),
            ),
        ):
            length = 8.2 * scale
            angle = math.radians(angle_deg)
            endpoint = (
                camera[0] + math.cos(angle) * length,
                camera[1] - math.sin(angle) * length,
            )
            draw.line((camera, endpoint), fill=color, width=2)
        draw.ellipse(
            (
                camera[0] - 7,
                camera[1] - 7,
                camera[0] + 7,
                camera[1] + 7,
            ),
            fill=(30, 64, 175),
        )
        draw.line(
            (
                panel_x + 30,
                target_pixel[1],
                panel_x + panel_width - 25,
                target_pixel[1],
            ),
            fill=(100, 116, 139),
            width=3,
        )
        draw.ellipse(
            (
                target_pixel[0] - 7,
                target_pixel[1] - 7,
                target_pixel[0] + 7,
                target_pixel[1] + 7,
            ),
            fill=(220, 38, 38),
        )
        status = "IN VIEW" if target["in_view"] else "OUT OF VIEW"
        draw.text(
            (panel_x + 14, panel_y + 12),
            f"target {index + 1} / {target['surface']} / {status}",
            fill=(22, 101, 52) if target["in_view"] else (185, 28, 28),
        )
        draw.text(
            (panel_x + 14, panel_y + 218),
            (
                f"distance={target['distance_m']}m  "
                f"relative vertical={target['relative_vertical_angle_deg']}deg"
            ),
            fill=(51, 65, 85),
        )
    image.save(path)


def save_crack_layout_preview(
    path: Path,
    layouts: list[dict[str, object]],
) -> None:
    image = Image.new("RGB", (1000, 610), color=(235, 232, 224))
    draw = ImageDraw.Draw(image)
    draw.text(
        (24, 18),
        "Deterministic branched crack layouts on bridge surfaces",
        fill=(31, 41, 55),
    )
    for index, layout in enumerate(layouts):
        panel_x = 24 + (index % 2) * 486
        panel_y = 54 + (index // 2) * 270
        draw.rectangle(
            (panel_x, panel_y, panel_x + 460, panel_y + 250),
            fill=(164, 167, 164),
            outline=(71, 85, 105),
            width=2,
        )
        center_x = panel_x + 230
        center_y = panel_y + 130
        center = layout["center"]
        for segment in layout["segments"]:
            start = segment["start"]
            end = segment["end"]
            if layout["surface"] == "deck":
                start_2d = (
                    start[0] - center[0],
                    start[1] - center[1],
                )
                end_2d = (
                    end[0] - center[0],
                    end[1] - center[1],
                )
            else:
                start_2d = (
                    start[0] - center[0],
                    start[2] - center[2],
                )
                end_2d = (
                    end[0] - center[0],
                    end[2] - center[2],
                )
            scale = 130.0
            draw.line(
                (
                    center_x + start_2d[0] * scale,
                    center_y - start_2d[1] * scale,
                    center_x + end_2d[0] * scale,
                    center_y - end_2d[1] * scale,
                ),
                fill=(30, 25, 22),
                width=max(2, round(float(segment["width"]) * scale)),
            )
        draw.text(
            (panel_x + 14, panel_y + 12),
            (
                f"target {index + 1} / {layout['surface']} / "
                f"{layout.get('damage_type', 'unknown')} / "
                f"{len(layout['segments'])} segments"
            ),
            fill=(15, 23, 42),
        )
    image.save(path)


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args()


def main() -> None:
    summary = generate_closeup_preview(parse_args().output_dir)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
