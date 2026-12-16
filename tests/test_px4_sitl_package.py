from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ROS_PACKAGE_ROOT = PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node"
sys.path.insert(0, str(PROJECT_ROOT))


class Px4SitlPackageTest(unittest.TestCase):
    def test_px4_sitl_launch_env_check_and_docs_are_present(self) -> None:
        launch_file = ROS_PACKAGE_ROOT / "launch" / "bridge_px4_sitl.launch.py"
        env_check = PROJECT_ROOT / "scripts" / "check_px4_sitl_env.sh"
        cleanup_script = PROJECT_ROOT / "scripts" / "cleanup_gazebo_ros.sh"
        docs_file = ROS_PACKAGE_ROOT / "docs" / "px4_sitl_integration.md"

        launch_text = launch_file.read_text(encoding="utf-8")
        env_text = env_check.read_text(encoding="utf-8")
        cleanup_text = cleanup_script.read_text(encoding="utf-8")
        docs_text = docs_file.read_text(encoding="utf-8")

        self.assertIn("PX4_AUTOPILOT_DIR", launch_text)
        self.assertIn("MicroXRCEAgent", launch_text)
        self.assertIn("planner", launch_text)
        self.assertIn("inspection_analyzer", launch_text)
        self.assertIn("waypoint_json", launch_text)
        self.assertIn("capture_dir", launch_text)
        self.assertIn("setup_gazebo.bash", launch_text)
        self.assertIn("exec gazebo --verbose", launch_text)
        self.assertIn("--gui-client-plugin libgazebo_user_camera_plugin.so", launch_text)
        self.assertIn('"PX4_SIM_MODEL": ["gazebo-classic_", px4_model]', launch_text)
        self.assertIn('default_value="iris_depth_camera"', launch_text)
        self.assertIn("PX4_SITL_WORLD", launch_text)
        self.assertIn("GAZEBO_MODEL_DATABASE_URI", launch_text)
        self.assertIn("GAZEBO_MODEL_PATH", launch_text)
        self.assertIn('package_share / "models"', launch_text)
        self.assertIn("http://127.0.0.1:9", launch_text)
        self.assertIn("PX4_SYS_AUTOSTART=1015", launch_text)
        self.assertIn("PX4_SIM_MODEL=gazebo-classic_${PX4_MODEL}", launch_text)
        self.assertIn('"use_first_waypoint_as_local_origin": True', launch_text)
        self.assertIn('"image_width": 848', launch_text)
        self.assertNotIn("make px4_sitl", launch_text)
        self.assertNotIn("PX4_SYS_AUTOSTART=4001", launch_text)
        self.assertIn("bridge_px4_sitl.launch.py", env_text)
        self.assertIn("PX4_AUTOPILOT_DIR", env_text)
        self.assertIn("MicroXRCEAgent", env_text)
        self.assertIn("check_command gazebo", env_text)
        self.assertIn("iris_depth_camera", env_text)
        self.assertIn('${BASH_SOURCE[0]}', env_text)
        self.assertIn('$HOME/PX4-Autopilot', env_text)
        for argument in ("px4_root", "waypoint_json", "capture_dir", "experiment_dir"):
            self.assertIn(f"{argument}:=", env_text)
            self.assertIn(f"{argument}:=", docs_text)
        self.assertNotIn("/home/gty/", env_text)
        self.assertNotIn("/home/gty/", docs_text)
        self.assertIn("source /opt/ros/humble/setup.bash", env_text)
        self.assertIn("ros2 topic list", env_text)
        self.assertIn("bridge_px4_sitl.launch.py", cleanup_text)
        self.assertIn("MicroXRCEAgent", cleanup_text)
        self.assertIn("PX4 SITL", docs_text)
        self.assertIn("set_entity_state", docs_text)
        self.assertIn("fallback", docs_text)

    def test_exports_runnable_px4_sitl_demo_package_and_zip(self) -> None:
        from scripts.package_px4_sitl_demo import package_px4_sitl_demo

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            waypoint_json = root / "inspection_waypoints_3d.json"
            projection_dir = root / "crack_3d_projection"
            output_dir = root / "px4_sitl_demo_package"
            self._write_waypoints(waypoint_json)
            self._write_projection_outputs(projection_dir)

            summary = package_px4_sitl_demo(
                output_dir=output_dir,
                waypoint_json=waypoint_json,
                projection_dir=projection_dir,
            )

            package_dir = Path(summary["package_dir"])
            archive_path = Path(summary["archive_path"])
            manifest_path = package_dir / "package_manifest.json"
            readme_path = package_dir / "README_px4_sitl_demo.md"
            commands_path = package_dir / "run_commands.sh"

            self.assertTrue(package_dir.exists())
            self.assertTrue(archive_path.exists())
            self.assertTrue(manifest_path.exists())
            self.assertTrue(readme_path.exists())
            self.assertTrue(commands_path.exists())
            self.assertTrue((package_dir / "inspection_waypoints_3d.json").exists())
            self.assertTrue((package_dir / "bridge_defect_report.md").exists())
            self.assertTrue((package_dir / "bridge_defect_3d_overview.png").exists())

            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual("px4_sitl_virtual_uav_demo", manifest["package_name"])
            self.assertIn("bridge_px4_sitl.launch.py", readme_path.read_text(encoding="utf-8"))
            self.assertIn("bridge_realtime_flight.launch.py", readme_path.read_text(encoding="utf-8"))
            self.assertIn("PX4_AUTOPILOT_DIR", commands_path.read_text(encoding="utf-8"))

    @staticmethod
    def _write_waypoints(path: Path) -> None:
        path.write_text(
            json.dumps(
                {
                    "metadata": {"coordinate_frames": {"world": "Gazebo ENU", "px4": "PX4 NED"}},
                    "waypoints": [
                        {
                            "waypoint_id": "wp_001",
                            "role": "takeoff",
                            "x_ned": 7.0,
                            "y_ned": 7.0,
                            "z_ned": -2.5,
                            "yaw": 0.0,
                        }
                    ],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    @staticmethod
    def _write_projection_outputs(path: Path) -> None:
        path.mkdir(parents=True)
        (path / "bridge_defect_report.md").write_text("# report\n", encoding="utf-8")
        (path / "bridge_defect_3d_overview.png").write_bytes(b"fake png")
        (path / "defect_map_3d.json").write_text("{}", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
