from __future__ import annotations

import csv
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ROS_PACKAGE_ROOT = PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node"
sys.path.insert(0, str(ROS_PACKAGE_ROOT))


class UavInspectionMissionTest(unittest.TestCase):
    def test_loads_waypoints_and_converts_to_px4_setpoint_payloads(self) -> None:
        from uav_vision_node.inspection_mission import load_inspection_mission

        with tempfile.TemporaryDirectory() as temp_dir:
            waypoint_json = Path(temp_dir) / "inspection_waypoints_3d.json"
            self._write_waypoints(waypoint_json)

            mission = load_inspection_mission(waypoint_json)

            self.assertEqual(["wp_001", "wp_002_01", "wp_slope_001", "wp_003"], [wp.waypoint_id for wp in mission.waypoints])
            self.assertEqual("wp_002_01", mission.inspection_waypoints[0].waypoint_id)
            self.assertEqual("大跨桥梁箱梁", mission.inspection_waypoints[0].target_structure)

            payload = mission.to_setpoint_payload(mission.waypoints[1], timestamp_us=123456)
            self.assertEqual([35.0, 30.0, -11.7], payload["position"])
            self.assertAlmostEqual(math.radians(-35.0), payload["yaw"], places=6)
            self.assertEqual("wp_002_01", payload["waypoint_id"])
            self.assertEqual("大跨桥梁箱梁", payload["target_structure"])
            self.assertEqual(123456, payload["timestamp"])

    def test_filters_mission_to_bridge_inspection_waypoints_but_keeps_takeoff_and_landing(self) -> None:
        from uav_vision_node.inspection_mission import load_inspection_mission

        with tempfile.TemporaryDirectory() as temp_dir:
            waypoint_json = Path(temp_dir) / "inspection_waypoints_3d.json"
            self._write_waypoints(waypoint_json)

            mission = load_inspection_mission(waypoint_json, structure_kind_filter="bridge")

            self.assertEqual(["wp_001", "wp_002_01", "wp_003"], [wp.waypoint_id for wp in mission.waypoints])
            self.assertEqual(["bridge"], [wp.structure_kind for wp in mission.inspection_waypoints])

    def test_records_image_and_odometry_index_by_waypoint(self) -> None:
        from uav_vision_node.inspection_mission import CaptureIndexWriter

        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "captures"
            writer = CaptureIndexWriter(output_dir)

            image_path = writer.save_image_bytes(
                waypoint_id="wp_002_01",
                stamp_ns=987654321,
                data=b"fake image bytes",
                extension=".jpg",
            )
            writer.record_odometry(
                waypoint_id="wp_002_01",
                stamp_ns=987654321,
                position_ned=(35.0, 30.0, -11.7),
                quaternion=(1.0, 0.0, 0.0, 0.0),
            )
            writer.write_index()

            self.assertTrue(image_path.exists())
            self.assertEqual(b"fake image bytes", image_path.read_bytes())

            index_path = output_dir / "capture_index.csv"
            with index_path.open(encoding="utf-8") as index_file:
                rows = list(csv.DictReader(index_file))
            self.assertEqual(1, len(rows))
            self.assertEqual("wp_002_01", rows[0]["waypoint_id"])
            self.assertEqual(str(image_path), rows[0]["image_path"])
            self.assertEqual("35.000", rows[0]["x_ned"])
            self.assertEqual("30.000", rows[0]["y_ned"])
            self.assertEqual("-11.700", rows[0]["z_ned"])

    def test_ros_launch_exposes_waypoint_executor_parameters(self) -> None:
        launch_file = ROS_PACKAGE_ROOT / "launch" / "bridge_inspection_mission.launch.py"
        realtime_launch_file = ROS_PACKAGE_ROOT / "launch" / "bridge_realtime_flight.launch.py"
        package_xml = ROS_PACKAGE_ROOT / "package.xml"
        setup_py = ROS_PACKAGE_ROOT / "setup.py"

        launch_text = launch_file.read_text(encoding="utf-8")
        realtime_launch_text = realtime_launch_file.read_text(encoding="utf-8")
        package_text = package_xml.read_text(encoding="utf-8")
        setup_text = setup_py.read_text(encoding="utf-8")

        self.assertIn("waypoint_json", launch_text)
        self.assertIn("capture_dir", launch_text)
        self.assertIn("structure_kind_filter", launch_text)
        self.assertIn("advance_without_odometry", launch_text)
        self.assertIn("waypoint_hold_ticks", launch_text)
        self.assertIn("image_capture_interval_s", launch_text)
        self.assertIn("bridge", launch_text)
        self.assertIn("uav_inspection_planner", launch_text)
        self.assertIn("planner", launch_text)
        self.assertIn("bridge_inspection_world.launch.py", realtime_launch_text)
        self.assertIn("gazebo_flight_driver", realtime_launch_text)
        self.assertIn("<depend>px4_msgs</depend>", package_text)
        self.assertIn("<depend>gazebo_msgs</depend>", package_text)
        self.assertIn("<exec_depend>launch_ros</exec_depend>", package_text)
        self.assertIn("gazebo_flight_driver = uav_vision_node.gazebo_flight_driver:main", setup_text)

    def test_planner_parses_launch_boolean_parameters_and_shutdown_safely(self) -> None:
        planner_py = ROS_PACKAGE_ROOT / "uav_vision_node" / "planner.py"
        content = planner_py.read_text(encoding="utf-8")

        self.assertIn("def parse_bool", content)
        self.assertIn("parse_bool(self.get_parameter(\"advance_without_odometry\").value)", content)
        self.assertIn("if rclpy.ok():", content)
        self.assertIn("image_capture_interval_ns", content)
        self.assertIn("should_capture_image", content)
        self.assertIn("/camera/inspection_uav_camera/image_raw", content)

    def test_exports_mission_preview_csv_and_json(self) -> None:
        from scripts.export_uav_inspection_mission_preview import export_mission_preview

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            waypoint_json = root / "inspection_waypoints_3d.json"
            output_dir = root / "preview"
            self._write_waypoints(waypoint_json)

            summary = export_mission_preview(waypoint_json, output_dir)

            self.assertEqual(3, summary["waypoint_count"])
            self.assertEqual(1, summary["inspection_waypoint_count"])
            csv_path = Path(summary["csv_path"])
            json_path = Path(summary["json_path"])
            self.assertTrue(csv_path.exists())
            self.assertTrue(json_path.exists())
            self.assertIn("wp_002_01", csv_path.read_text(encoding="utf-8"))
            self.assertIn("大跨桥梁箱梁", json_path.read_text(encoding="utf-8"))

    @staticmethod
    def _write_waypoints(path: Path) -> None:
        path.write_text(
            json.dumps(
                {
                    "metadata": {
                        "coordinate_frames": {
                            "world": "Gazebo ENU",
                            "px4": "PX4 NED",
                        }
                    },
                    "waypoints": [
                        {
                            "waypoint_id": "wp_001",
                            "role": "takeoff",
                            "x_ned": 7.0,
                            "y_ned": 7.0,
                            "z_ned": -2.5,
                            "yaw": 0.0,
                            "target_structure": "",
                            "target_crack_id": "",
                            "structure_kind": "",
                        },
                        {
                            "waypoint_id": "wp_002_01",
                            "role": "inspection",
                            "x_ned": 35.0,
                            "y_ned": 30.0,
                            "z_ned": -11.7,
                            "yaw": -35.0,
                            "target_structure": "大跨桥梁箱梁",
                            "target_crack_id": "梁体裂缝",
                            "structure_kind": "bridge",
                        },
                        {
                            "waypoint_id": "wp_slope_001",
                            "role": "inspection",
                            "x_ned": 12.0,
                            "y_ned": 22.0,
                            "z_ned": -8.0,
                            "yaw": 45.0,
                            "target_structure": "锚杆框架梁",
                            "target_crack_id": "框架梁裂缝",
                            "structure_kind": "slope",
                        },
                        {
                            "waypoint_id": "wp_003",
                            "role": "landing",
                            "x_ned": 7.0,
                            "y_ned": 92.0,
                            "z_ned": -2.5,
                            "yaw": 180.0,
                            "target_structure": "",
                            "target_crack_id": "",
                            "structure_kind": "",
                        },
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )


if __name__ == "__main__":
    unittest.main()
