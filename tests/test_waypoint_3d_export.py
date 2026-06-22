from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))


class Waypoint3DExportTest(unittest.TestCase):
    def test_exports_3d_waypoints_from_2d_planning_result(self) -> None:
        from mapping.waypoint_exporter import WaypointExportConfig, export_inspection_waypoints_3d

        planner_config = SimpleNamespace(grid_height=70, start=(7, 63), goal=(92, 63))
        targets = [
            SimpleNamespace(
                point=(20, 21),
                label="坡顶裂缝1",
                structure_name="坡顶截水沟",
                structure_kind="slope",
                risk=0.72,
                revisit_required=False,
            ),
            SimpleNamespace(
                point=(50, 53),
                label="桥梁梁体裂缝",
                structure_name="大跨桥梁箱梁",
                structure_kind="bridge",
                risk=0.90,
                revisit_required=True,
            ),
        ]
        result = SimpleNamespace(
            inspection_targets=targets,
            ordered_targets=[targets[0], targets[1], targets[1]],
            path=[planner_config.start, targets[0].point, targets[1].point, planner_config.goal],
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            summary = export_inspection_waypoints_3d(
                result=result,
                planner_config=planner_config,
                output_csv=output_dir / "inspection_waypoints_3d.csv",
                output_json=output_dir / "inspection_waypoints_3d.json",
                export_config=WaypointExportConfig(),
            )

            self.assertEqual(summary["target_count"], len(result.inspection_targets))
            self.assertGreaterEqual(summary["inspection_waypoint_count"], len(result.inspection_targets))
            self.assertTrue((output_dir / "inspection_waypoints_3d.csv").exists())
            self.assertTrue((output_dir / "inspection_waypoints_3d.json").exists())

            with (output_dir / "inspection_waypoints_3d.csv").open("r", newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
            self.assertGreaterEqual(len(rows), len(result.inspection_targets) + 2)
            self.assertEqual(rows[0]["role"], "takeoff")
            self.assertEqual(rows[-1]["role"], "landing")

            required_fields = {
                "waypoint_id",
                "role",
                "x_2d",
                "y_2d",
                "x_world",
                "y_world",
                "z_world",
                "x_ned",
                "y_ned",
                "z_ned",
                "yaw",
                "pitch",
                "target_structure",
                "target_crack_id",
                "standoff_distance",
                "fov_horizontal_deg",
                "fov_vertical_deg",
                "expected_imaging_area",
            }
            self.assertTrue(required_fields.issubset(rows[0].keys()))

            inspection_rows = [row for row in rows if row["role"] == "inspection"]
            target_ids = {target.label for target in result.inspection_targets}
            exported_target_ids = {row["target_crack_id"] for row in inspection_rows}
            self.assertTrue(target_ids.issubset(exported_target_ids))
            self.assertTrue(all(float(row["standoff_distance"]) > 0 for row in inspection_rows))
            self.assertTrue(all(float(row["expected_imaging_area"]) > 0 for row in inspection_rows))

            payload = json.loads((output_dir / "inspection_waypoints_3d.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["metadata"]["coordinate_frames"]["world"], "Gazebo ENU")
            self.assertEqual(len(payload["waypoints"]), len(rows))


if __name__ == "__main__":
    unittest.main()
