from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))
sys.path.insert(0, str(PROJECT_ROOT))


class Crack3DProjectionTest(unittest.TestCase):
    def test_center_pixel_intersects_bridge_plane_in_world_coordinates(self) -> None:
        from mapping.back_projector import (
            CameraIntrinsics,
            InspectionPlane,
            ned_to_world_enu,
            project_pixel_to_plane,
        )

        camera_position = ned_to_world_enu((17.0, 50.0, -12.0))
        intrinsics = CameraIntrinsics(width=640, height=480, fx=500.0, fy=500.0, cx=320.0, cy=240.0)
        bridge_plane = InspectionPlane(name="box_girder_web", point=(58.0, 17.0, 12.0), normal=(-1.0, 0.0, 0.0))

        point = project_pixel_to_plane(
            pixel=(320.0, 240.0),
            intrinsics=intrinsics,
            camera_position_world=camera_position,
            camera_quaternion_wxyz=(1.0, 0.0, 0.0, 0.0),
            plane=bridge_plane,
        )

        self.assertIsNotNone(point)
        self.assertAlmostEqual(58.0, point[0], places=6)
        self.assertAlmostEqual(17.0, point[1], places=6)
        self.assertAlmostEqual(12.0, point[2], places=6)

    def test_projects_analysis_skeletons_to_3d_outputs_and_topdown_map(self) -> None:
        from scripts.project_crack_masks_to_3d import project_analysis_to_3d

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            analysis_dir = root / "analysis"
            skeleton_path = analysis_dir / "skeletons" / "wp_008_01_100_skeleton.png"
            self._write_skeleton(skeleton_path)
            metrics_path = analysis_dir / "inspection_analysis_metrics.csv"
            self._write_metrics(metrics_path, skeleton_path)
            output_dir = root / "crack_3d_projection"

            summary = project_analysis_to_3d(
                metrics_csv=metrics_path,
                output_dir=output_dir,
                image_width=64,
                image_height=48,
                max_points_per_capture=20,
            )

            self.assertGreater(summary["point_count"], 0)
            points_csv = output_dir / "crack_points_3d.csv"
            defect_json = output_dir / "defect_map_3d.json"
            topdown_png = output_dir / "crack_projection_topdown.png"
            plane_view_png = output_dir / "crack_projection_plane_view.png"
            self.assertTrue(points_csv.exists())
            self.assertTrue(defect_json.exists())
            self.assertTrue(topdown_png.exists())
            self.assertTrue(plane_view_png.exists())

            with points_csv.open("r", encoding="utf-8", newline="") as csv_file:
                rows = list(csv.DictReader(csv_file))
            self.assertGreater(len(rows), 0)
            self.assertEqual("wp_008_01", rows[0]["waypoint_id"])
            self.assertEqual("box_girder_web", rows[0]["plane_name"])
            self.assertAlmostEqual(58.0, float(rows[0]["x_world"]), places=4)

            payload = json.loads(defect_json.read_text(encoding="utf-8"))
            self.assertEqual("Gazebo ENU", payload["metadata"]["coordinate_frame"])
            self.assertEqual(1, len(payload["defects"]))
            self.assertGreater(payload["defects"][0]["point_count"], 0)

    @staticmethod
    def _write_skeleton(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new("L", (64, 48), color=0)
        draw = ImageDraw.Draw(image)
        draw.line([(28, 20), (32, 24), (36, 28)], fill=255, width=1)
        image.save(path)

    @staticmethod
    def _write_metrics(path: Path, skeleton_path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = [
            "waypoint_id",
            "stamp_ns",
            "skeleton_path",
            "mask_path",
            "x_ned",
            "y_ned",
            "z_ned",
            "qw",
            "qx",
            "qy",
            "qz",
            "severity_level",
        ]
        with path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerow(
                {
                    "waypoint_id": "wp_008_01",
                    "stamp_ns": "100",
                    "skeleton_path": str(skeleton_path),
                    "mask_path": "",
                    "x_ned": "17.000",
                    "y_ned": "50.000",
                    "z_ned": "-12.000",
                    "qw": "1.000",
                    "qx": "0.000",
                    "qy": "0.000",
                    "qz": "0.000",
                    "severity_level": "重度",
                }
            )


if __name__ == "__main__":
    unittest.main()
