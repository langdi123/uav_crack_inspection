from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ROS_PACKAGE_ROOT = PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node"
sys.path.insert(0, str(ROS_PACKAGE_ROOT))


class RosProjectPathsTest(unittest.TestCase):
    def test_finds_project_root_from_source_and_installed_module_paths(self) -> None:
        from uav_vision_node.project_paths import find_project_root

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "uav_crack_inspection"
            (root / "src" / "core").mkdir(parents=True)
            (root / "src" / "core" / "crack_detector.py").write_text("", encoding="utf-8")
            (root / "ros2_ws").mkdir()

            source_module = (
                root
                / "ros2_ws"
                / "src"
                / "uav_vision_node"
                / "uav_vision_node"
                / "planner.py"
            )
            installed_module = (
                root
                / "ros2_ws"
                / "install"
                / "uav_vision_node"
                / "lib"
                / "python3.10"
                / "site-packages"
                / "uav_vision_node"
                / "planner.py"
            )

            self.assertEqual(root, find_project_root(source_module))
            self.assertEqual(root, find_project_root(installed_module))
            for launch_dir in (
                root / "ros2_ws" / "src" / "uav_vision_node" / "launch",
                root / "ros2_ws" / "install" / "uav_vision_node" / "share" / "uav_vision_node" / "launch",
            ):
                self.assertEqual(root, find_project_root(launch_dir / "bridge_px4_sitl.launch.py"))

    def test_bridge_launch_defaults_use_the_checkout(self) -> None:
        for name in (
            "bridge_inspection_mission.launch.py",
            "bridge_realtime_flight.launch.py",
            "bridge_px4_sitl.launch.py",
        ):
            with self.subTest(launch=name):
                content = (ROS_PACKAGE_ROOT / "launch" / name).read_text(encoding="utf-8")
                self.assertIn("find_project_root(__file__)", content)
                self.assertNotIn("/home/gty/", content)
                if name == "bridge_px4_sitl.launch.py":
                    self.assertIn('os.environ.get("PX4_AUTOPILOT_DIR")', content)
                    self.assertIn('Path.home() / "PX4-Autopilot"', content)

    def test_raises_clear_error_outside_project_checkout(self) -> None:
        from uav_vision_node.project_paths import find_project_root

        with tempfile.TemporaryDirectory() as temp_dir:
            module_path = Path(temp_dir) / "site-packages" / "uav_vision_node" / "planner.py"
            with self.assertRaisesRegex(RuntimeError, "uav_crack_inspection project root"):
                find_project_root(module_path)


if __name__ == "__main__":
    unittest.main()
