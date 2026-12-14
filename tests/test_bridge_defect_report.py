from __future__ import annotations

import json
import sys
import tempfile
import unittest
import warnings
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


class BridgeDefectReportTest(unittest.TestCase):
    def test_generates_bridge_defect_overview_and_markdown_report(self) -> None:
        from scripts.generate_bridge_defect_report import generate_bridge_defect_report

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            defect_map = root / "defect_map_3d.json"
            projection_summary = root / "projection_summary.json"
            output_dir = root / "report"
            self._write_defect_map(defect_map)
            self._write_projection_summary(projection_summary, defect_map)

            summary = generate_bridge_defect_report(
                defect_map_path=defect_map,
                projection_summary_path=projection_summary,
                output_dir=output_dir,
            )

            overview_path = output_dir / "bridge_defect_3d_overview.png"
            report_path = output_dir / "bridge_defect_report.md"
            self.assertEqual(str(overview_path), summary["overview_png"])
            self.assertEqual(str(report_path), summary["report_md"])
            self.assertTrue(overview_path.exists())
            self.assertTrue(report_path.exists())

            report_text = report_path.read_text(encoding="utf-8")
            self.assertIn("v0.6.1 Bridge Defect 3D Overview", report_text)
            self.assertIn("wp_008_01", report_text)
            self.assertIn("point_count", report_text)
            self.assertIn("centroid_world", report_text)
            self.assertIn("bounds_world", report_text)
            self.assertIn("虚拟仿真真实化无人机", report_text)
            self.assertIn("不涉及物理实飞", report_text)
            self.assertIn("答辩展示", report_text)

    def test_empty_defect_report_does_not_emit_empty_legend_warning(
        self,
    ) -> None:
        from scripts.generate_bridge_defect_report import (
            generate_bridge_defect_report,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            defect_map = root / "defect_map_3d.json"
            defect_map.write_text(
                json.dumps(
                    {
                        "metadata": {
                            "coordinate_frame": "Gazebo ENU",
                            "method": "test projection",
                        },
                        "defects": [],
                    }
                ),
                encoding="utf-8",
            )
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                generate_bridge_defect_report(
                    defect_map_path=defect_map,
                    projection_summary_path=root / "missing_summary.json",
                    output_dir=root / "report",
                )

            self.assertFalse(
                any(
                    "No artists with labels found" in str(item.message)
                    for item in caught
                )
            )

    @staticmethod
    def _write_defect_map(path: Path) -> None:
        payload = {
            "metadata": {
                "coordinate_frame": "Gazebo ENU",
                "method": "pinhole camera ray intersection with simplified bridge inspection plane",
                "plane": {
                    "name": "box_girder_web",
                    "point": [58.0, 17.0, 12.0],
                    "normal": [-1.0, 0.0, 0.0],
                },
            },
            "defects": [
                {
                    "waypoint_id": "wp_008_01",
                    "stamp_ns": "100",
                    "plane_name": "box_girder_web",
                    "severity_level": "heavy",
                    "point_count": 12,
                    "centroid_world": {"x": 58.0, "y": 16.2, "z": 12.5},
                    "bounds_world": {
                        "x_min": 58.0,
                        "x_max": 58.0,
                        "y_min": 14.0,
                        "y_max": 18.0,
                        "z_min": 11.0,
                        "z_max": 14.0,
                    },
                }
            ],
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _write_projection_summary(path: Path, defect_map: Path) -> None:
        payload = {
            "defect_map_3d": str(defect_map),
            "point_count": 12,
            "capture_count": 1,
            "topdown_png": "topdown.png",
            "plane_view_png": "plane_view.png",
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
