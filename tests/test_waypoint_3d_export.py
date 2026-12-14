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
    def test_planner_can_build_bridge_only_route(self) -> None:
        from core.path_planner import UAVPathPlanner

        result = UAVPathPlanner().plan(structure_kind_filter="bridge")

        self.assertTrue(result.ordered_targets)
        self.assertTrue(all(target.structure_kind == "bridge" for target in result.ordered_targets))
        self.assertEqual(result.path[0], UAVPathPlanner().config.start)
        self.assertEqual(result.path[-1], UAVPathPlanner().config.goal)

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
            self.assertEqual(rows[0]["role"], "ground_start")
            self.assertEqual(rows[1]["role"], "takeoff")
            self.assertEqual(rows[-2]["role"], "landing")
            self.assertEqual(rows[-1]["role"], "ground_end")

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

    def test_expands_full_path_into_vertical_takeoff_transit_and_landing_phases(self) -> None:
        from mapping.bridge_obstacles import inflated_bridge_obstacles, segment_intersects_box
        from mapping.waypoint_exporter import WaypointExportConfig, build_inspection_waypoints_3d

        planner_config = SimpleNamespace(grid_height=70, start=(7, 63), goal=(92, 63))
        bridge_target = SimpleNamespace(
            point=(50, 53),
            label="bridge crack",
            structure_name="long span bridge",
            structure_kind="bridge",
            risk=0.9,
            revisit_required=True,
        )
        result = SimpleNamespace(
            inspection_targets=[bridge_target],
            ordered_targets=[bridge_target, bridge_target],
            path=[
                (7, 63),
                (7, 58),
                (20, 58),
                (28, 54),
                (50, 53),
                (75, 58),
                (92, 63),
            ],
        )

        waypoints = build_inspection_waypoints_3d(
            result,
            planner_config,
            WaypointExportConfig(),
        )

        roles = [waypoint.role for waypoint in waypoints]
        self.assertEqual(["ground_start", "takeoff", "transit"], roles[:3])
        self.assertIn("inspection", roles)
        self.assertIn("retreat", roles)
        self.assertEqual(["goal_approach", "landing", "ground_end"], roles[-3:])
        self.assertGreaterEqual(roles.count("transit"), 2)

        self.assertEqual((waypoints[0].x_world, waypoints[0].y_world), (waypoints[1].x_world, waypoints[1].y_world))
        self.assertEqual(0.06, waypoints[0].z_world)
        self.assertEqual(3.0, waypoints[1].z_world)
        self.assertEqual((waypoints[-2].x_world, waypoints[-2].y_world), (waypoints[-1].x_world, waypoints[-1].y_world))
        self.assertEqual(0.06, waypoints[-1].z_world)

        obstacles = inflated_bridge_obstacles()
        for start, end in zip(waypoints[:-1], waypoints[1:]):
            start_xyz = (start.x_world, start.y_world, start.z_world)
            end_xyz = (end.x_world, end.y_world, end.z_world)
            self.assertFalse(
                any(segment_intersects_box(start_xyz, end_xyz, obstacle) for obstacle in obstacles),
                f"{start.waypoint_id}->{end.waypoint_id} intersects a bridge obstacle",
            )

    def test_bridge_mission_visits_four_unique_features_once_then_goes_to_goal(self) -> None:
        from mapping.waypoint_exporter import WaypointExportConfig, build_inspection_waypoints_3d

        planner_config = SimpleNamespace(grid_height=70, start=(7, 63), goal=(92, 63))
        duplicate_target = SimpleNamespace(
            point=(50, 53),
            label="legacy repeated bridge crack",
            structure_name="long span bridge",
            structure_kind="bridge",
            risk=0.9,
            revisit_required=True,
        )
        result = SimpleNamespace(
            inspection_targets=[duplicate_target],
            ordered_targets=[duplicate_target, duplicate_target],
            path=[planner_config.start, duplicate_target.point, planner_config.goal],
        )

        waypoints = build_inspection_waypoints_3d(
            result,
            planner_config,
            WaypointExportConfig(structure_kind_filter="bridge"),
        )

        inspections = [waypoint for waypoint in waypoints if waypoint.role == "inspection"]
        self.assertEqual(
            [
                ("桥面特征点", 35.0, 10.0, 15.0),
                ("桥侧特征点1", 35.0, 10.0, 11.3),
                ("桥侧特征点2", 50.0, 10.0, 11.3),
                ("桥侧特征点3", 65.0, 10.0, 11.3),
            ],
            [
                (
                    waypoint.target_crack_id,
                    waypoint.x_world,
                    waypoint.y_world,
                    waypoint.z_world,
                )
                for waypoint in inspections
            ],
        )
        self.assertEqual(4, len({waypoint.target_crack_id for waypoint in inspections}))
        self.assertTrue(all(not waypoint.revisit_required for waypoint in inspections))
        self.assertEqual(["goal_approach", "landing", "ground_end"], [wp.role for wp in waypoints[-3:]])
        self.assertEqual((92.0, 7.0), (waypoints[-3].x_world, waypoints[-3].y_world))

    def test_samples_long_path_segments_at_bounded_spacing(self) -> None:
        from mapping.waypoint_exporter import sample_path

        sampled = sample_path([(0, 0), (10, 0)], max_spacing=3.0)
        self.assertEqual((0.0, 0.0), sampled[0])
        self.assertEqual((10.0, 0.0), sampled[-1])
        for start, end in zip(sampled[:-1], sampled[1:]):
            distance = ((end[0] - start[0]) ** 2 + (end[1] - start[1]) ** 2) ** 0.5
            self.assertLessEqual(distance, 3.0)


if __name__ == "__main__":
    unittest.main()
