from __future__ import annotations

import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


class GazeboBridgeSceneTest(unittest.TestCase):
    def test_generates_bridge_world_launch_and_notes_from_waypoints(self) -> None:
        from scripts.generate_bridge_gazebo_scene import generate_bridge_gazebo_scene

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            waypoints = root / "inspection_waypoints_3d.json"
            self._write_waypoints(waypoints)

            summary = generate_bridge_gazebo_scene(
                project_root=root,
                waypoint_json=waypoints,
                package_root=root / "ros2_ws" / "src" / "uav_vision_node",
            )

            world_path = Path(summary["world_path"])
            launch_path = Path(summary["launch_path"])
            notes_path = Path(summary["notes_path"])
            self.assertTrue(world_path.exists())
            self.assertTrue(launch_path.exists())
            self.assertTrue(notes_path.exists())
            self.assertGreaterEqual(summary["crack_decal_count"], 1)
            self.assertGreaterEqual(summary["waypoint_marker_count"], 3)

            tree = ET.parse(world_path)
            root_node = tree.getroot()
            self.assertEqual(root_node.tag, "sdf")
            self.assertIsNotNone(root_node.find(".//model[@name='long_span_bridge']"))
            self.assertIsNotNone(root_node.find(".//model[@name='inspection_uav']"))
            self.assertIsNotNone(root_node.find(".//sensor[@name='inspection_uav_camera']"))
            self.assertIsNotNone(root_node.find(".//model[@name='bridge_crack_decals']"))
            self.assertIsNotNone(root_node.find(".//model[@name='uav_camera_waypoints']"))
            self.assertIsNotNone(root_node.find(".//model[@name='bridge_inspection_targets']"))
            self.assertIsNotNone(root_node.find(".//model[@name='inspection_sight_lines']"))
            self.assertIsNotNone(root_node.find(".//plugin[@name='gazebo_ros_state']"))

            world_text = world_path.read_text(encoding="utf-8")
            self.assertIn("bridge_deck_slab", world_text)
            self.assertIn("inspection_uav_fuselage", world_text)
            self.assertIn("inspection_uav_arm_front_left", world_text)
            self.assertIn("inspection_uav_arm_front_right", world_text)
            self.assertIn("inspection_uav_arm_rear_left", world_text)
            self.assertIn("inspection_uav_arm_rear_right", world_text)
            self.assertIn("inspection_uav_motor_front_left", world_text)
            self.assertIn("inspection_uav_rotor_front_left", world_text)
            self.assertIn("inspection_uav_landing_skid_left", world_text)
            self.assertIn("inspection_uav_gimbal_mount", world_text)
            self.assertIn("inspection_uav_camera_body", world_text)
            self.assertIn("inspection_uav_camera_lens", world_text)
            self.assertIn("inspection_uav_fov_center_ray", world_text)
            self.assertIn("inspection_uav_front_marker", world_text)
            self.assertIn("inspection_uav_camera", world_text)
            self.assertIn("libgazebo_ros_camera.so", world_text)
            self.assertIn("<namespace>/camera</namespace>", world_text)
            self.assertIn("<remapping>image_raw:=image_raw</remapping>", world_text)
            self.assertIn("<remapping>camera_info:=camera_info</remapping>", world_text)
            self.assertIn("libgazebo_ros_state.so", world_text)
            self.assertIn("box_girder", world_text)
            self.assertIn("pier_left", world_text)
            self.assertIn("bridge_deck_crack", world_text)
            self.assertIn("wp_002_01", world_text)
            self.assertIn("uav_camera_waypoints", world_text)
            self.assertIn("bridge_inspection_targets", world_text)
            self.assertIn("inspection_sight_lines", world_text)
            self.assertIn("deck_surface_target", world_text)
            self.assertIn("box_girder_web_target", world_text)
            self.assertIn("pier_cap_bearing_zone_target", world_text)
            self.assertIn("pier_column_target", world_text)
            self.assertIn("wp_002_01_camera_pose_label", world_text)
            self.assertIn("wp_002_01_to_target_sight_line", world_text)
            self.assertNotIn("<text>", world_text)

            unsupported_geometry = self._unsupported_geometry_tags(root_node)
            self.assertEqual([], unsupported_geometry)

            launch_text = launch_path.read_text(encoding="utf-8")
            self.assertIn("bridge_inspection.world", launch_text)
            self.assertIn("libgazebo_ros_init.so", launch_text)
            self.assertIn("gazebo_ros", launch_text)

            notes_text = notes_path.read_text(encoding="utf-8")
            self.assertIn("inspection_waypoints_3d.json", notes_text)
            self.assertIn("Gazebo ENU", notes_text)
            self.assertIn("蓝色球表示无人机需要到达的拍摄航点", notes_text)
            self.assertIn("桥面板", notes_text)
            self.assertIn("箱梁腹板", notes_text)
            self.assertIn("墩顶支座区", notes_text)
            self.assertIn("桥墩柱身", notes_text)

    def test_ros2_package_installs_world_launch_and_scene_notes(self) -> None:
        setup_py = PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node" / "setup.py"
        content = setup_py.read_text(encoding="utf-8")

        self.assertIn("worlds/*.world", content)
        self.assertIn("launch/*.launch.py", content)
        self.assertIn("docs/*.md", content)

    @staticmethod
    def _unsupported_geometry_tags(root_node: ET.Element) -> list[str]:
        supported = {"box", "sphere", "cylinder", "plane", "mesh", "heightmap", "image"}
        unsupported: list[str] = []
        for geometry in root_node.findall(".//geometry"):
            for child in list(geometry):
                tag = child.tag.split("}", maxsplit=1)[-1]
                if tag not in supported:
                    unsupported.append(tag)
        return unsupported

    @staticmethod
    def _write_waypoints(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            """{
  "metadata": {
    "coordinate_frames": {
      "world": "Gazebo ENU",
      "px4": "PX4 NED"
    }
  },
  "waypoints": [
    {
      "waypoint_id": "wp_001",
      "role": "takeoff",
      "x_world": 7.0,
      "y_world": 7.0,
      "z_world": 2.5,
      "target_crack_id": "",
      "target_structure": "",
      "structure_kind": ""
    },
    {
      "waypoint_id": "wp_002_01",
      "role": "inspection",
      "x_world": 50.0,
      "y_world": 17.0,
      "z_world": 12.0,
      "target_crack_id": "桥梁梁体裂缝",
      "target_structure": "大跨桥梁箱梁",
      "structure_kind": "bridge"
    },
    {
      "waypoint_id": "wp_003",
      "role": "landing",
      "x_world": 92.0,
      "y_world": 7.0,
      "z_world": 2.5,
      "target_crack_id": "",
      "target_structure": "",
      "structure_kind": ""
    }
  ]
}
""",
            encoding="utf-8",
        )


if __name__ == "__main__":
    unittest.main()
