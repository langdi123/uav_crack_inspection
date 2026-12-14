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
            px4_world_path = Path(summary["px4_world_path"])
            launch_path = Path(summary["launch_path"])
            notes_path = Path(summary["notes_path"])
            self.assertTrue(world_path.exists())
            self.assertTrue(px4_world_path.exists())
            self.assertTrue(launch_path.exists())
            self.assertTrue(notes_path.exists())
            self.assertEqual(4, summary["crack_decal_count"])
            self.assertEqual(2, summary["waypoint_marker_count"])
            self.assertEqual(0, summary["sight_line_count"])
            self.assertEqual(0, summary["nav_carrot_count"])
            self.assertEqual(8, summary["guidance_line_segment_count"])

            tree = ET.parse(world_path)
            root_node = tree.getroot()
            self.assertEqual(root_node.tag, "sdf")
            self.assertIsNotNone(root_node.find(".//model[@name='long_span_bridge']"))
            self.assertIsNotNone(root_node.find(".//model[@name='inspection_uav']"))
            self.assertIsNotNone(root_node.find(".//sensor[@name='inspection_uav_camera']"))
            self.assertIsNotNone(root_node.find(".//model[@name='bridge_crack_decals']"))
            self.assertIsNotNone(root_node.find(".//model[@name='uav_camera_waypoints']"))
            self.assertIsNotNone(root_node.find(".//model[@name='bridge_inspection_targets']"))
            self.assertIsNone(root_node.find(".//model[@name='inspection_route_preview']"))
            self.assertIsNone(root_node.find(".//model[@name='inspection_sight_lines']"))
            self.assertIsNone(root_node.find(".//model[@name='transit_route_segments']"))
            self.assertIsNotNone(root_node.find(".//plugin[@name='gazebo_ros_state']"))
            self._assert_clean_navigation_visuals(root_node)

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
            self.assertIn("bridge_expansion_joint_west", world_text)
            self.assertIn("bridge_center_lane_mark", world_text)
            self.assertIn("box_girder_web_stiffener_01", world_text)
            self.assertIn("left_railing_post_01", world_text)
            self.assertIn("pier_left", world_text)
            self.assertIn("pier_cap_left", world_text)
            self.assertIn("left_railing_collision", world_text)
            self.assertIn("right_railing_collision", world_text)
            self.assertIn("pier_cap_left_collision", world_text)
            self.assertIn("pier_cap_right_collision", world_text)
            self.assertIn("bearing_pad_left_north", world_text)
            self.assertIn("pier_crack_reference_left", world_text)
            self.assertIn("bridge_deck_crack", world_text)
            self.assertIn("uav_camera_waypoints", world_text)
            self.assertIn("bridge_inspection_targets", world_text)
            self.assertIn("guidance_line_segment_01", world_text)
            self.assertIn("guidance_line_segment_08", world_text)
            self.assertNotIn("route_preview_point_01", world_text)
            self.assertNotIn("route_preview_segment_01", world_text)
            self.assertIn("ground_start_marker", world_text)
            self.assertIn("ground_end_marker", world_text)
            self.assertNotIn("takeoff_marker", world_text)
            self.assertNotIn("goal_approach_marker", world_text)
            self.assertNotIn("wp_002_01_marker", world_text)
            self.assertNotIn("camera_pose_label", world_text)
            self.assertNotIn("inspection_sight_lines", world_text)
            self.assertNotIn("transit_route_segments", world_text)
            self.assertIn("deck_surface_target", world_text)
            self.assertIn("box_girder_web_target", world_text)
            self.assertIn("pier_cap_bearing_zone_target", world_text)
            self.assertIn("pier_column_target", world_text)
            self.assertIn("<light name=\"inspection_sun\"", world_text)
            self.assertIn("<gui fullscreen=\"0\">", world_text)
            self.assertIn("<camera name=\"inspection_overview_camera\">", world_text)
            self.assertIn("<pose>16.000 -58.000 40.000 0 0.3494 1.1452</pose>", world_text)
            self.assertIn("<view_controller>orbit</view_controller>", world_text)
            self.assertNotIn("model://sun", world_text)
            self.assertNotIn("<text>", world_text)

            unsupported_geometry = self._unsupported_geometry_tags(root_node)
            self.assertEqual([], unsupported_geometry)

            px4_tree = ET.parse(px4_world_path)
            px4_root_node = px4_tree.getroot()
            self.assertIsNotNone(px4_root_node.find(".//model[@name='long_span_bridge']"))
            self.assertIsNone(px4_root_node.find(".//model[@name='inspection_uav']"))
            self.assertIsNone(px4_root_node.find(".//sensor[@name='inspection_uav_camera']"))
            px4_uav_include = px4_root_node.find(
                ".//include[uri='model://iris_inspection_camera']"
            )
            self.assertIsNotNone(px4_uav_include)
            self.assertEqual(
                "iris_inspection_camera",
                px4_uav_include.findtext("name"),
            )
            self.assertIsNone(px4_root_node.find(".//model[@name='inspection_sight_lines']"))
            self.assertIsNone(px4_root_node.find(".//model[@name='transit_route_segments']"))
            self.assertIsNone(
                px4_root_node.find(".//visual[@name='deck_surface_target']")
            )
            self.assertIsNone(
                px4_root_node.find(".//visual[@name='box_girder_web_target']")
            )
            self.assertIsNone(
                px4_root_node.find(
                    ".//visual[@name='pier_cap_bearing_zone_target_left']"
                )
            )
            self.assertIsNone(
                px4_root_node.find(
                    ".//visual[@name='pier_column_target_left']"
                )
            )
            self._assert_clean_navigation_visuals(px4_root_node)
            px4_camera_pose = px4_root_node.findtext(".//camera[@name='inspection_overview_camera']/pose")
            self.assertEqual("2.000 1.000 6.000 0 0.4213 0.8761", px4_camera_pose)

            launch_text = launch_path.read_text(encoding="utf-8")
            self.assertIn("bridge_inspection.world", launch_text)
            self.assertIn('"gazebo"', launch_text)
            self.assertIn("libgazebo_ros_init.so", launch_text)
            self.assertIn("gazebo_ros", launch_text)
            self.assertNotIn("ALSOFT_DRIVERS", launch_text)
            self.assertNotIn("GAZEBO_MODEL_DATABASE_URI", launch_text)
            self.assertNotIn('"gzclient"', launch_text)
            self.assertIn("--verbose", launch_text)
            self.assertIn('output="screen"', launch_text)

            notes_text = notes_path.read_text(encoding="utf-8")
            self.assertIn("inspection_waypoints_3d.json", notes_text)
            self.assertIn("ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world", notes_text)
            self.assertIn("ros2_ws/src/uav_vision_node/worlds/bridge_inspection_px4.world", notes_text)
            self.assertIn("ros2_ws/src/uav_vision_node/launch/bridge_inspection_world.launch.py", notes_text)
            self.assertNotIn(str(root), notes_text)
            self.assertIn("Gazebo ENU", notes_text)
            self.assertIn("v0.6.0", notes_text)
            self.assertIn("绿色起点", notes_text)
            self.assertIn("红色终点", notes_text)
            self.assertIn("动态青色引导线", notes_text)
            self.assertNotIn("唯一橙色", notes_text)
            self.assertIn("橙色导航球 `nav_carrot`", notes_text)
            self.assertIn("均已关闭", notes_text)
            self.assertIn("静态路线柱", notes_text)
            self.assertIn("静态视线", notes_text)
            self.assertIn("相机遮挡", notes_text)
            self.assertIn("桥面板", notes_text)
            self.assertIn("箱梁腹板", notes_text)
            self.assertIn("墩顶支座区", notes_text)
            self.assertIn("桥墩柱身", notes_text)
            self.assertIn("inspection_overview_camera", notes_text)
            self.assertIn("Gazebo 初始 GUI 视角", notes_text)
            self.assertIn("fallback world", notes_text)
            self.assertIn("inspection_uav 自建模型", notes_text)
            self.assertIn("相机与 FOV", notes_text)
            self.assertIn("PX4 world", notes_text)
            self.assertIn("不包含 `inspection_uav`", notes_text)
            self.assertIn("include `iris_inspection_camera`", notes_text)

    def test_ros2_package_installs_world_launch_and_scene_notes(self) -> None:
        setup_py = PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node" / "setup.py"
        content = setup_py.read_text(encoding="utf-8")

        self.assertIn("worlds/*.world", content)
        self.assertIn("launch/*.launch.py", content)
        self.assertIn("docs/*.md", content)
        self.assertIn("models/iris_inspection_camera/*", content)

    def test_fixed_pitch_px4_camera_model_is_project_owned(self) -> None:
        model_dir = (
            PROJECT_ROOT
            / "ros2_ws"
            / "src"
            / "uav_vision_node"
            / "models"
            / "iris_inspection_camera"
        )
        model_config = model_dir / "model.config"
        model_sdf = model_dir / "model.sdf"

        self.assertTrue(model_config.is_file())
        self.assertTrue(model_sdf.is_file())
        config_text = model_config.read_text(encoding="utf-8")
        sdf_text = model_sdf.read_text(encoding="utf-8")
        self.assertIn("<name>iris_inspection_camera</name>", config_text)
        self.assertIn("<uri>model://iris</uri>", sdf_text)
        self.assertNotIn("<uri>model://depth_camera</uri>", sdf_text)
        self.assertIn("<pose>0.1 0 -0.05 0 0.3491 0</pose>", sdf_text)
        self.assertIn('type="camera"', sdf_text)
        self.assertIn("<sensor name=\"inspection_uav_camera\"", sdf_text)
        self.assertIn("libgazebo_ros_camera.so", sdf_text)
        self.assertIn("<namespace>/camera</namespace>", sdf_text)
        self.assertIn("<camera_name>inspection_uav_camera</camera_name>", sdf_text)
        self.assertIn("<format>R8G8B8</format>", sdf_text)
        self.assertIn("<width>848</width>", sdf_text)
        self.assertIn("<height>480</height>", sdf_text)
        self.assertIn("inspection_camera_joint", sdf_text)

    def test_crack_layouts_are_branched_and_attached_to_surfaces(
        self,
    ) -> None:
        from scripts.generate_bridge_gazebo_scene import (
            bridge_crack_layouts,
        )

        layouts = bridge_crack_layouts()

        self.assertEqual(4, len(layouts))
        self.assertEqual("deck", layouts[0]["surface"])
        self.assertTrue(
            all(layout["surface"] == "web" for layout in layouts[1:])
        )
        self.assertTrue(
            all(len(layout["segments"]) >= 6 for layout in layouts)
        )
        damage_types = {layout.get("damage_type") for layout in layouts}
        self.assertIn("minor_hairline", damage_types)
        self.assertIn("major_branching", damage_types)
        self.assertIn("through_support", damage_types)
        through_layouts = [
            layout
            for layout in layouts
            if layout.get("damage_type") == "through_support"
        ]
        self.assertTrue(through_layouts)
        self.assertTrue(
            any(
                segment.get("occlusion_role") == "before_support"
                for layout in through_layouts
                for segment in layout["segments"]
            )
        )
        self.assertTrue(
            any(
                segment.get("occlusion_role") == "after_support"
                for layout in through_layouts
                for segment in layout["segments"]
            )
        )
        for segment in layouts[0]["segments"]:
            self.assertAlmostEqual(11.56, segment["start"][2], places=3)
            self.assertAlmostEqual(11.56, segment["end"][2], places=3)
        for layout in layouts[1:]:
            for segment in layout["segments"]:
                self.assertAlmostEqual(15.27, segment["start"][1], places=3)
                self.assertAlmostEqual(15.27, segment["end"][1], places=3)
        widths = [
            segment["width"]
            for layout in layouts
            for segment in layout["segments"]
        ]
        self.assertGreaterEqual(min(widths), 0.016)
        self.assertLessEqual(max(widths), 0.065)
        minor_layout = next(layout for layout in layouts if layout.get("damage_type") == "minor_hairline")
        major_layout = next(layout for layout in layouts if layout.get("damage_type") == "major_branching")
        self.assertLessEqual(max(segment["width"] for segment in minor_layout["segments"]), 0.028)
        self.assertGreaterEqual(max(segment["width"] for segment in major_layout["segments"]), 0.052)
        self.assertGreater(
            len(major_layout["segments"]),
            len(minor_layout["segments"]),
        )

    def test_gui_camera_pose_is_computed_from_viewpoint_to_bridge_target(self) -> None:
        from scripts.generate_bridge_gazebo_scene import format_gui_camera_look_at

        pose = format_gui_camera_look_at(
            camera=(16.0, -58.0, 40.0),
            target=(50.0, 17.0, 10.0),
        )

        self.assertEqual("16.000 -58.000 40.000 0 0.3494 1.1452", pose)

    def _assert_clean_navigation_visuals(self, root_node: ET.Element) -> None:
        carrots = root_node.findall(".//model[@name='nav_carrot']")
        self.assertEqual(0, len(carrots))
        self.assertIsNone(root_node.find(".//model[@name='inspection_route_preview']"))
        line_segments = [
            model
            for model in root_node.findall(".//model")
            if (model.get("name") or "").startswith("guidance_line_segment_")
        ]
        self.assertEqual(8, len(line_segments))
        for segment in line_segments:
            self.assertEqual("false", segment.findtext("static"))
            self.assertEqual("false", segment.findtext(".//gravity"))
            self.assertEqual("true", segment.findtext(".//kinematic"))
            self.assertEqual(0, len(segment.findall(".//collision")))
            self.assertEqual("-50.000", segment.findtext("pose").split()[2])

        waypoint_model = root_node.find(".//model[@name='uav_camera_waypoints']")
        self.assertIsNotNone(waypoint_model)
        marker_names = [visual.get("name") for visual in waypoint_model.findall(".//visual")]
        self.assertEqual(["ground_start_marker", "ground_end_marker"], marker_names)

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
      "role": "ground_start",
      "x_world": 7.0,
      "y_world": 7.0,
      "z_world": 0.06,
      "target_crack_id": "",
      "target_structure": "",
      "structure_kind": ""
    },
    {
      "waypoint_id": "wp_002",
      "role": "takeoff",
      "x_world": 7.0,
      "y_world": 7.0,
      "z_world": 3.0,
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
      "role": "goal_approach",
      "x_world": 92.0,
      "y_world": 7.0,
      "z_world": 3.0,
      "target_crack_id": "",
      "target_structure": "",
      "structure_kind": ""
    },
    {
      "waypoint_id": "wp_004",
      "role": "landing",
      "x_world": 92.0,
      "y_world": 7.0,
      "z_world": 1.2,
      "target_crack_id": "",
      "target_structure": "",
      "structure_kind": ""
    },
    {
      "waypoint_id": "wp_005",
      "role": "ground_end",
      "x_world": 92.0,
      "y_world": 7.0,
      "z_world": 0.06,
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
