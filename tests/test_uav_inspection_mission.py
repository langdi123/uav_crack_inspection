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

    def test_converts_absolute_ned_waypoint_to_px4_local_origin(self) -> None:
        from uav_vision_node.inspection_mission import local_position_ned

        expected_positions = (
            ((0.0, 0.0, 0.0), local_position_ned((7.0, 7.0, -2.5), (7.0, 7.0, -2.5))),
            ((10.0, 43.0, -10.35), local_position_ned((17.0, 50.0, -12.85), (7.0, 7.0, -2.5))),
        )
        for expected, actual in expected_positions:
            for expected_coordinate, actual_coordinate in zip(expected, actual):
                self.assertAlmostEqual(expected_coordinate, actual_coordinate)

    def test_classifies_roles_that_use_continuous_guidance(self) -> None:
        from uav_vision_node.inspection_mission import uses_continuous_guidance

        for role in ("transit", "retreat", "goal_approach"):
            with self.subTest(role=role):
                self.assertTrue(uses_continuous_guidance(role))

        for role in ("takeoff", "inspection", "landing"):
            with self.subTest(role=role):
                self.assertFalse(uses_continuous_guidance(role))

    def test_continuous_run_bounds_include_previous_direct_waypoint_and_stop_at_semantic_role(self) -> None:
        from uav_vision_node.inspection_mission import InspectionWaypoint, continuous_guidance_run_bounds

        roles = ("takeoff", "transit", "transit", "inspection", "retreat", "goal_approach", "landing")
        waypoints = [
            InspectionWaypoint(f"wp_{index}", role, float(index), 0.0, 0.0, 0.0)
            for index, role in enumerate(roles)
        ]

        self.assertEqual((0, 3), continuous_guidance_run_bounds(waypoints, 1))
        self.assertEqual((0, 3), continuous_guidance_run_bounds(waypoints, 2))
        self.assertEqual((3, 6), continuous_guidance_run_bounds(waypoints, 4))
        self.assertEqual((3, 6), continuous_guidance_run_bounds(waypoints, 5))
        self.assertIsNone(continuous_guidance_run_bounds(waypoints, 3))
        self.assertNotIn(6, range(*continuous_guidance_run_bounds(waypoints, 5)))

    def test_converts_inflated_enu_box_to_absolute_and_local_planner_ned(self) -> None:
        from types import SimpleNamespace
        from uav_vision_node.inspection_mission import enu_boxes_to_planner_ned

        box = SimpleNamespace(
            name="bridge",
            min_x=10.0, min_y=20.0, min_z=3.0,
            max_x=14.0, max_y=26.0, max_z=9.0,
        )
        absolute = enu_boxes_to_planner_ned([box], False, (7.0, 8.0, -2.0))[0]
        local = enu_boxes_to_planner_ned([box], True, (7.0, 8.0, -2.0))[0]

        self.assertEqual((20.0, 10.0, -9.0, 26.0, 14.0, -3.0),
                         (absolute.min_x, absolute.min_y, absolute.min_z,
                          absolute.max_x, absolute.max_y, absolute.max_z))
        self.assertEqual((13.0, 2.0, -7.0, 19.0, 6.0, -1.0),
                         (local.min_x, local.min_y, local.min_z,
                          local.max_x, local.max_y, local.max_z))

    def test_continuous_progress_reaches_intermediate_waypoint_but_not_run_terminal(self) -> None:
        from uav_vision_node.inspection_mission import continuous_waypoint_reached_by_progress

        self.assertTrue(continuous_waypoint_reached_by_progress(4, 5, 12.0, 10.0, 1.2))
        self.assertFalse(continuous_waypoint_reached_by_progress(5, 5, 12.0, 10.0, 1.2))
        self.assertFalse(continuous_waypoint_reached_by_progress(4, 5, None, 10.0, 1.2))

    def test_finite_ned_state_rejects_short_nan_and_infinite_arrays(self) -> None:
        from uav_vision_node.inspection_mission import finite_ned_state

        self.assertTrue(finite_ned_state((1, 2, 3), (4, 5, 6), (1, 0, 0, 0)))
        self.assertFalse(finite_ned_state((1, 2), (4, 5, 6), (1, 0, 0, 0)))
        self.assertFalse(finite_ned_state((1, 2, math.nan), (4, 5, 6), (1, 0, 0, 0)))
        self.assertFalse(finite_ned_state((1, 2, 3), (4, math.inf, 6), (1, 0, 0, 0)))
        self.assertFalse(finite_ned_state((1, 2, 3), (4, 5, 6), (1, 0, 0)))

    def test_timestamp_freshness_includes_timeout_boundary(self) -> None:
        from uav_vision_node.inspection_mission import is_timestamp_fresh

        self.assertTrue(is_timestamp_fresh(1_000, 2_000, 1_000))
        self.assertFalse(is_timestamp_fresh(1_000, 2_001, 1_000))
        self.assertFalse(is_timestamp_fresh(None, 2_000, 1_000))
        self.assertFalse(is_timestamp_fresh(2_001, 2_000, 1_000))

    def test_guidance_command_holds_current_position_when_completely_blocked(self) -> None:
        from uav_vision_node.inspection_mission import guidance_command_position
        from uav_vision_node.route_guidance import GuidanceTarget

        blocked = GuidanceTarget((9.0, 8.0, -7.0), 0.5, 10.0, 10.0, 4.0, 0.2, True)
        advancing = GuidanceTarget((9.0, 8.0, -7.0), 0.5, 10.0, 10.01, 4.0, 0.2, True)
        current = (1.0, 2.0, -3.0)

        self.assertEqual((current, True), guidance_command_position(blocked, current, 1e-6))
        self.assertEqual((advancing.position, False), guidance_command_position(advancing, current, 1e-6))

    def test_prearm_request_keeps_retrying_after_estimator_becomes_stable(self) -> None:
        from uav_vision_node.inspection_mission import should_request_offboard_arm

        self.assertFalse(
            should_request_offboard_arm(
                setpoint_counter=250,
                vehicle_armed=False,
                preflight_checks_pass=False,
                stable_odometry_ticks=0,
                initial_setpoints=10,
                minimum_stable_odometry_ticks=5,
                request_interval_ticks=20,
            )
        )
        self.assertTrue(
            should_request_offboard_arm(
                setpoint_counter=250,
                vehicle_armed=False,
                preflight_checks_pass=True,
                stable_odometry_ticks=5,
                initial_setpoints=10,
                minimum_stable_odometry_ticks=5,
                request_interval_ticks=20,
            )
        )
        self.assertFalse(
            should_request_offboard_arm(
                setpoint_counter=250,
                vehicle_armed=True,
                preflight_checks_pass=True,
                stable_odometry_ticks=5,
                initial_setpoints=10,
                minimum_stable_odometry_ticks=5,
                request_interval_ticks=20,
            )
        )

    def test_prearm_request_waits_for_px4_preflight_checks(self) -> None:
        from uav_vision_node.inspection_mission import should_request_offboard_arm

        self.assertFalse(
            should_request_offboard_arm(
                setpoint_counter=250,
                vehicle_armed=False,
                preflight_checks_pass=False,
                stable_odometry_ticks=500,
                initial_setpoints=10,
                minimum_stable_odometry_ticks=5,
                request_interval_ticks=20,
            )
        )
        self.assertTrue(
            should_request_offboard_arm(
                setpoint_counter=250,
                vehicle_armed=False,
                preflight_checks_pass=None,
                stable_odometry_ticks=500,
                initial_setpoints=10,
                minimum_stable_odometry_ticks=5,
                request_interval_ticks=20,
            )
        )
        self.assertTrue(
            should_request_offboard_arm(
                setpoint_counter=250,
                vehicle_armed=False,
                preflight_checks_pass=True,
                stable_odometry_ticks=500,
                initial_setpoints=10,
                minimum_stable_odometry_ticks=5,
                request_interval_ticks=20,
            )
        )

    def test_blocks_non_ground_waypoint_advancement_until_armed(self) -> None:
        from uav_vision_node.inspection_mission import (
            can_advance_waypoint_for_vehicle_state,
            can_unlock_flight_setpoint,
            effective_vehicle_armed_state,
        )

        self.assertTrue(
            can_advance_waypoint_for_vehicle_state(
                role="ground_start",
                vehicle_armed=False,
                advance_without_odometry=False,
            )
        )
        self.assertFalse(
            can_advance_waypoint_for_vehicle_state(
                role="takeoff",
                vehicle_armed=False,
                advance_without_odometry=False,
            )
        )
        self.assertTrue(
            can_advance_waypoint_for_vehicle_state(
                role="takeoff",
                vehicle_armed=True,
                advance_without_odometry=False,
            )
        )
        self.assertTrue(
            can_unlock_flight_setpoint(
                vehicle_armed=None,
                arm_command_sent=True,
            )
        )
        self.assertFalse(
            effective_vehicle_armed_state(
                vehicle_armed=None,
                arm_command_accepted=False,
                airborne=False,
            )
        )
        self.assertTrue(
            effective_vehicle_armed_state(
                vehicle_armed=None,
                arm_command_accepted=True,
                airborne=False,
            )
        )
        self.assertTrue(
            effective_vehicle_armed_state(
                vehicle_armed=None,
                arm_command_accepted=False,
                airborne=True,
            )
        )
        self.assertFalse(
            effective_vehicle_armed_state(
                vehicle_armed=False,
                arm_command_accepted=True,
                airborne=True,
            )
        )

    def test_arm_command_sent_unlocks_takeoff_setpoint_but_not_waypoint_advance(self) -> None:
        from uav_vision_node.inspection_mission import (
            can_unlock_flight_setpoint,
            effective_vehicle_armed_state,
        )

        self.assertTrue(
            can_unlock_flight_setpoint(
                vehicle_armed=None,
                arm_command_sent=True,
            )
        )
        self.assertFalse(
            effective_vehicle_armed_state(
                vehicle_armed=None,
                arm_command_accepted=False,
                airborne=False,
            )
        )

    def test_prearm_setpoint_is_locked_to_ground_start(self) -> None:
        from uav_vision_node.inspection_mission import (
            commanded_waypoint_index_for_vehicle_state,
        )

        self.assertEqual(
            0,
            commanded_waypoint_index_for_vehicle_state(
                current_index=2,
                vehicle_armed=False,
                advance_without_odometry=False,
            ),
        )
        self.assertEqual(
            2,
            commanded_waypoint_index_for_vehicle_state(
                current_index=2,
                vehicle_armed=True,
                advance_without_odometry=False,
            ),
        )
        self.assertEqual(
            2,
            commanded_waypoint_index_for_vehicle_state(
                current_index=2,
                vehicle_armed=False,
                advance_without_odometry=True,
            ),
        )

    def test_cumulative_progress_preserves_duplicate_waypoint_indices(self) -> None:
        from uav_vision_node.inspection_mission import cumulative_progress_for_positions

        progress = cumulative_progress_for_positions([(0, 0, 0), (0, 0, 0), (3, 4, 0)])

        self.assertEqual([0.0, 0.0, 5.0], progress)

    def test_returns_absolute_or_first_waypoint_relative_mission_positions(self) -> None:
        from uav_vision_node.inspection_mission import (
            load_inspection_mission,
            mission_positions_ned,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            waypoint_json = Path(temp_dir) / "inspection_waypoints_3d.json"
            self._write_waypoints(waypoint_json)
            mission = load_inspection_mission(waypoint_json)

            absolute_positions = mission_positions_ned(
                mission.waypoints,
                use_first_waypoint_as_local_origin=False,
            )
            local_positions = mission_positions_ned(
                mission.waypoints,
                use_first_waypoint_as_local_origin=True,
            )
            generator_positions = mission_positions_ned(
                (waypoint for waypoint in mission.waypoints[:2]),
                use_first_waypoint_as_local_origin=True,
            )

        expected_positions = (
            ((7.0, 7.0, -2.5), absolute_positions[0]),
            ((35.0, 30.0, -11.7), absolute_positions[1]),
            ((0.0, 0.0, 0.0), local_positions[0]),
            ((28.0, 23.0, -9.2), local_positions[1]),
            ((0.0, 0.0, 0.0), generator_positions[0]),
            ((28.0, 23.0, -9.2), generator_positions[1]),
        )
        for expected, actual in expected_positions:
            for expected_coordinate, actual_coordinate in zip(expected, actual):
                self.assertAlmostEqual(expected_coordinate, actual_coordinate)
        self.assertEqual([], mission_positions_ned([], use_first_waypoint_as_local_origin=True))

    def test_uses_short_transit_hold_and_longer_inspection_hold(self) -> None:
        from uav_vision_node.inspection_mission import hold_ticks_for_role

        values = {
            role: hold_ticks_for_role(
                role,
                default_ticks=50,
                transit_ticks=2,
                inspection_ticks=30,
                phase_ticks=8,
            )
            for role in ("ground_start", "takeoff", "transit", "inspection", "retreat", "ground_end")
        }

        self.assertEqual(8, values["ground_start"])
        self.assertEqual(8, values["takeoff"])
        self.assertEqual(2, values["transit"])
        self.assertEqual(30, values["inspection"])
        self.assertEqual(2, values["retreat"])
        self.assertEqual(8, values["ground_end"])

    def test_requires_tight_ground_acceptance_before_disarm(self) -> None:
        from uav_vision_node.inspection_mission import acceptance_radius_for_role

        self.assertEqual(1.5, acceptance_radius_for_role("transit", 1.5, 0.6, 0.3))
        self.assertEqual(0.6, acceptance_radius_for_role("landing", 1.5, 0.6, 0.3))
        self.assertEqual(0.3, acceptance_radius_for_role("ground_end", 1.5, 0.6, 0.3))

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

    def test_saves_viewable_png_preview_for_rgb_camera_bytes(self) -> None:
        from PIL import Image

        from uav_vision_node.inspection_mission import save_image_preview_png

        with tempfile.TemporaryDirectory() as temp_dir:
            raw_path = Path(temp_dir) / "debug_01.raw"
            raw_path.write_bytes(b"raw")
            preview_path = save_image_preview_png(
                raw_path=raw_path,
                data=bytes([255, 0, 0, 0, 255, 0, 99]),
                width=2,
                height=1,
                encoding="rgb8",
                step=7,
            )

            self.assertEqual(raw_path.with_suffix(".png"), preview_path)
            self.assertTrue(preview_path.exists())
            with Image.open(preview_path) as image:
                self.assertEqual((2, 1), image.size)
                self.assertEqual("RGB", image.mode)
                self.assertEqual((255, 0, 0), image.getpixel((0, 0)))
                self.assertEqual((0, 255, 0), image.getpixel((1, 0)))

    def test_saves_viewable_png_preview_for_bgr_camera_bytes(self) -> None:
        from PIL import Image

        from uav_vision_node.inspection_mission import save_image_preview_png

        with tempfile.TemporaryDirectory() as temp_dir:
            raw_path = Path(temp_dir) / "debug_02.raw"
            preview_path = save_image_preview_png(
                raw_path=raw_path,
                data=bytes([0, 0, 255, 0, 255, 0]),
                width=2,
                height=1,
                encoding="bgr8",
                step=6,
            )

            self.assertEqual(raw_path.with_suffix(".png"), preview_path)
            with Image.open(preview_path) as image:
                self.assertEqual((255, 0, 0), image.getpixel((0, 0)))
                self.assertEqual((0, 255, 0), image.getpixel((1, 0)))

    def test_planner_subscribes_to_px4_depth_camera_rgb_topic(self) -> None:
        planner_py = ROS_PACKAGE_ROOT / "uav_vision_node" / "planner.py"
        content = planner_py.read_text(encoding="utf-8")

        self.assertIn('"/camera/image_raw"', content)
        self.assertIn('"/camera/rgb/image_raw"', content)
        self.assertIn('"/camera/inspection_uav_camera/image_raw"', content)
        self.assertIn('"debug_capture_frames"', content)
        self.assertIn("debug_frames", content)
        self.assertIn("save_debug_camera_frame", content)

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
        self.assertIn("capture_settle_ticks", realtime_launch_text)
        self.assertIn("bridge", launch_text)
        self.assertIn("uav_inspection_planner", launch_text)
        self.assertIn("planner", launch_text)
        self.assertIn("bridge_inspection.world", realtime_launch_text)
        self.assertIn("OnProcessExit", realtime_launch_text)
        self.assertIn("Shutdown", realtime_launch_text)
        self.assertIn("gazebo_flight_driver", realtime_launch_text)
        self.assertIn("inspection_analyzer", realtime_launch_text)
        self.assertIn("<depend>px4_msgs</depend>", package_text)
        self.assertIn("<depend>gazebo_msgs</depend>", package_text)
        self.assertIn("<exec_depend>launch_ros</exec_depend>", package_text)
        self.assertIn("gazebo_flight_driver = uav_vision_node.gazebo_flight_driver:main", setup_text)
        self.assertIn("inspection_analyzer = uav_vision_node.inspection_analyzer:main", setup_text)

    def test_realtime_launch_uses_demo_speed_and_short_hold(self) -> None:
        realtime_launch_file = ROS_PACKAGE_ROOT / "launch" / "bridge_realtime_flight.launch.py"
        realtime_launch_text = realtime_launch_file.read_text(encoding="utf-8")

        self.assertIn("\"speed_mps\": 12.0", realtime_launch_text)
        self.assertIn("\"model_update_period_s\": 0.1", realtime_launch_text)
        self.assertIn("\"waypoint_hold_ticks\": 8", realtime_launch_text)
        self.assertIn("\"image_capture_interval_s\": 1.0", realtime_launch_text)
        self.assertIn("\"capture_settle_ticks\": 3", realtime_launch_text)
        self.assertNotIn("GAZEBO_MODEL_DATABASE_URI", realtime_launch_text)
        self.assertIn("TimerAction(period=10.0", realtime_launch_text)
        self.assertIn("TimerAction(period=12.0", realtime_launch_text)
        self.assertIn("TimerAction(period=14.0", realtime_launch_text)

    def test_bridge_launches_share_complete_dynamic_guidance_defaults(self) -> None:
        launch_files = (
            ROS_PACKAGE_ROOT / "launch" / "bridge_px4_sitl.launch.py",
            ROS_PACKAGE_ROOT / "launch" / "bridge_realtime_flight.launch.py",
        )
        expected_parameters = {
            "dynamic_guidance_enabled": True,
            "guidance_base_lookahead_m": 4.0,
            "guidance_minimum_lookahead_m": 1.5,
            "guidance_maximum_lookahead_m": 8.0,
            "guidance_speed_gain_s": 0.45,
            "guidance_curvature_gain_m": 3.0,
            "guidance_curvature_sample_m": 3.0,
            "guidance_projection_backtrack_m": 1.0,
            "guidance_projection_forward_m": 18.0,
            "guidance_safe_sample_step_m": 0.25,
            "odometry_timeout_s": 2.0,
        }

        for launch_file in launch_files:
            launch_text = launch_file.read_text(encoding="utf-8")
            with self.subTest(launch_file=launch_file.name):
                for key, value in expected_parameters.items():
                    self.assertIn(f'"{key}": {value!r}', launch_text)

    def test_bridge_launches_start_guidance_visualizer_before_planner(self) -> None:
        px4_launch_text = (
            ROS_PACKAGE_ROOT / "launch" / "bridge_px4_sitl.launch.py"
        ).read_text(encoding="utf-8")
        realtime_launch_text = (
            ROS_PACKAGE_ROOT / "launch" / "bridge_realtime_flight.launch.py"
        ).read_text(encoding="utf-8")

        for launch_text in (px4_launch_text, realtime_launch_text):
            self.assertIn('executable="carrot_visualizer"', launch_text)
            self.assertIn('"segment_prefix": "guidance_line_segment_"', launch_text)
            self.assertIn('"segment_count": 8', launch_text)
            self.assertIn('"odometry_topic": "/fmu/out/vehicle_odometry"', launch_text)
            self.assertIn('"freshness_timeout_s": 2.0', launch_text)
            self.assertNotIn('"model_name": "nav_carrot"', launch_text)

        px4_chain = (
            "micro_xrce_agent,",
            "TimerAction(period=2.0, actions=[gazebo])",
            "TimerAction(period=8.0, actions=[px4_sitl])",
            "TimerAction(period=12.0, actions=[carrot_visualizer])",
            "TimerAction(period=14.0, actions=[planner])",
            "TimerAction(period=16.0, actions=[analyzer])",
        )
        realtime_chain = (
            "gazebo,",
            "RegisterEventHandler(",
            "TimerAction(period=10.0, actions=[gazebo_driver])",
            "TimerAction(period=11.0, actions=[carrot_visualizer])",
            "TimerAction(period=12.0, actions=[planner])",
            "TimerAction(period=14.0, actions=[analyzer])",
        )

        for launch_text, chain in (
            (px4_launch_text, px4_chain),
            (realtime_launch_text, realtime_chain),
        ):
            positions = [launch_text.index(fragment) for fragment in chain]
            self.assertEqual(sorted(positions), positions)

        self.assertIn("OnProcessExit", realtime_launch_text)
        self.assertIn("Shutdown", realtime_launch_text)
        self.assertIn('"origin_ned": [7.0, 7.0, -0.06]', px4_launch_text)
        self.assertIn("source /opt/ros/humble/setup.bash", px4_launch_text)
        self.assertIn("GAZEBO_PLUGIN_PATH", px4_launch_text)
        self.assertIn("/opt/ros/humble/lib:${GAZEBO_PLUGIN_PATH:-}", px4_launch_text)
        self.assertIn('"origin_ned": [0.0, 0.0, 0.0]', realtime_launch_text)

    def test_gazebo_driver_logs_target_and_remaining_distance(self) -> None:
        driver_py = ROS_PACKAGE_ROOT / "uav_vision_node" / "gazebo_flight_driver.py"
        content = driver_py.read_text(encoding="utf-8")

        self.assertIn("target_update_count", content)
        self.assertIn("last_motion_log_time_ns", content)
        self.assertIn("model_update_period_s", content)
        self.assertIn("pending_set_entity_future", content)
        self.assertIn("add_done_callback", content)
        self.assertIn("Skipping Gazebo model update while previous /set_entity_state request is pending", content)
        self.assertIn("distance_to_target", content)
        self.assertIn("Received setpoint", content)
        self.assertIn("remaining", content)

    def test_gazebo_driver_waits_for_visual_service_before_odometry(self) -> None:
        driver_py = ROS_PACKAGE_ROOT / "uav_vision_node" / "gazebo_flight_driver.py"
        content = driver_py.read_text(encoding="utf-8")

        self.assertIn("if not self.gazebo_service_ready():", content)
        self.assertIn("def gazebo_service_ready", content)
        self.assertIn("return", content)
        self.assertIn("wait_for_service(timeout_sec=0.0)", content)

    def test_cleanup_script_targets_stale_gazebo_and_ros_processes(self) -> None:
        cleanup_script = PROJECT_ROOT / "scripts" / "cleanup_gazebo_ros.sh"
        content = cleanup_script.read_text(encoding="utf-8")

        self.assertIn("gzserver", content)
        self.assertIn("gzclient", content)
        self.assertIn("gazebo_flight_driver", content)
        self.assertIn("inspection_analyzer", content)
        self.assertIn("uav_vision_node/lib/uav_vision_node/planner", content)
        self.assertIn("bridge_realtime_flight.launch.py", content)

    def test_gui_environment_check_script_diagnoses_missing_gazebo_window(self) -> None:
        check_script = PROJECT_ROOT / "scripts" / "check_gazebo_gui_env.sh"
        content = check_script.read_text(encoding="utf-8")

        self.assertIn("DISPLAY", content)
        self.assertIn("/tmp/.X11-unix", content)
        self.assertIn("xdpyinfo", content)
        self.assertIn("wsl --shutdown", content)
        self.assertIn("command -v \"$command_name\"", content)
        self.assertIn("source /opt/ros/humble/setup.bash", content)
        self.assertIn("bridge_inspection_world.launch.py", content)
        self.assertIn("gazebo --verbose", content)
        self.assertIn("cleanup_gazebo_ros.sh", content)
        self.assertIn("bridge_realtime_flight.launch.py", content)

    def test_planner_parses_launch_boolean_parameters_and_shutdown_safely(self) -> None:
        planner_py = ROS_PACKAGE_ROOT / "uav_vision_node" / "planner.py"
        content = planner_py.read_text(encoding="utf-8")

        self.assertIn("def parse_bool", content)
        self.assertIn("parse_bool(self.get_parameter(\"advance_without_odometry\").value)", content)
        self.assertIn("if rclpy.ok():", content)
        self.assertIn("image_capture_interval_ns", content)
        self.assertIn("capture_settle_ticks", content)
        self.assertIn("should_capture_image", content)
        self.assertIn("not self.current_waypoint_reached()", content)
        self.assertIn("self.current_waypoint_ticks < self.capture_settle_ticks", content)
        self.assertIn("/camera/inspection_uav_camera/image_raw", content)
        self.assertIn("qos_profile_sensor_data", content)
        self.assertIn('"/fmu/out/vehicle_odometry"', content)
        self.assertIn("self.odometry_callback", content)
        self.assertIn("qos_profile_sensor_data,", content)
        self.assertIn("use_first_waypoint_as_local_origin", content)
        self.assertIn("should_request_offboard_arm", content)
        self.assertIn("minimum_stable_odometry_ticks", content)
        self.assertIn("arm_request_interval_ticks", content)
        self.assertIn("maximum_prearm_speed_m_s", content)
        self.assertIn('"/fmu/out/vehicle_status"', content)
        self.assertIn("self.vehicle_status_callback", content)
        self.assertIn("can_advance_waypoint_for_vehicle_state", content)
        self.assertIn("def required_hold_ticks", content)
        self.assertIn("def complete_mission", content)
        self.assertIn("def initiate_landing_if_needed", content)
        self.assertIn("VEHICLE_CMD_NAV_LAND", content)
        self.assertIn("ground_hold_ticks", content)
        self.assertIn("PX4 disarm command sent", content)
        self.assertIn("VEHICLE_CMD_COMPONENT_ARM_DISARM, 0.0", content)
        self.assertIn("ground_acceptance_radius_m", content)
        self.assertIn("acceptance_radius_for_role", content)
        self.assertEqual(1, content.count('create_publisher(TrajectorySetpoint, "/fmu/in/trajectory_setpoint"'))
        for parameter in (
            "dynamic_guidance_enabled", "guidance_base_lookahead_m",
            "guidance_minimum_lookahead_m", "guidance_maximum_lookahead_m",
            "guidance_speed_gain_s", "guidance_curvature_gain_m",
            "guidance_curvature_sample_m", "guidance_projection_backtrack_m",
            "guidance_projection_forward_m", "guidance_safe_sample_step_m",
            "odometry_timeout_s",
        ):
            self.assertIn(parameter, content)
        self.assertIn('"/uav/guidance/carrot_ned"', content)
        self.assertIn('"/uav/guidance/status"', content)
        self.assertIn("Float32MultiArray", content)
        self.assertIn("String", content)
        self.assertIn("VEHICLE_CMD_NAV_LAND", content)
        self.assertIn("VEHICLE_CMD_COMPONENT_ARM_DISARM, 0.0", content)
        self.assertIn("latest_odometry_time_ns", content)
        self.assertIn("def odometry_is_fresh", content)
        self.assertIn("finite_ned_state", content)
        self.assertIn("Invalid PX4 odometry ignored", content)
        self.assertIn("guidance_command_position", content)
        self.assertIn('"holding_for_safety"', content)
        self.assertIn("cumulative_progress_for_positions", content)

    def test_carrot_visualizer_converts_finite_ned_position_to_gazebo_enu(self) -> None:
        from uav_vision_node.carrot_visualizer import ned_position_to_enu

        self.assertEqual((2.0, 1.0, 3.0), ned_position_to_enu(1.0, 2.0, -3.0))
        self.assertEqual(
            (12.0, 8.0, 4.0),
            ned_position_to_enu(
                1.0,
                5.0,
                -3.94,
                origin_ned=(7.0, 7.0, -0.06),
            ),
        )

    def test_carrot_visualizer_rejects_non_finite_ned_position(self) -> None:
        from uav_vision_node.carrot_visualizer import ned_position_to_enu

        for coordinates in (
            (math.nan, 2.0, -3.0),
            (1.0, math.inf, -3.0),
            (1.0, 2.0, -math.inf),
        ):
            with self.subTest(coordinates=coordinates):
                with self.assertRaises(ValueError):
                    ned_position_to_enu(*coordinates)

    def test_builds_even_dynamic_line_segments_between_uav_and_carrot(self) -> None:
        from uav_vision_node.carrot_visualizer import build_guidance_line_frame

        frame = build_guidance_line_frame(
            (0.0, 0.0, 1.0),
            (4.0, 0.0, 1.0),
            segment_count=4,
        )

        self.assertEqual(4, len(frame))
        self.assertEqual([0.5, 1.5, 2.5, 3.5], [pose.x for pose in frame])
        self.assertTrue(all(pose.y == 0.0 and pose.z == 1.0 for pose in frame))
        self.assertTrue(all(pose.yaw == 0.0 and pose.pitch == 0.0 for pose in frame))

    def test_dynamic_line_frame_tracks_3d_direction_and_rejects_invalid_input(self) -> None:
        from uav_vision_node.carrot_visualizer import build_guidance_line_frame

        frame = build_guidance_line_frame(
            (1.0, 2.0, 3.0),
            (1.0, 6.0, 7.0),
            segment_count=2,
        )

        self.assertEqual(2, len(frame))
        self.assertAlmostEqual(math.pi / 2.0, frame[0].yaw)
        self.assertAlmostEqual(-math.pi / 4.0, frame[0].pitch)
        with self.assertRaises(ValueError):
            build_guidance_line_frame(
                (math.nan, 0.0, 0.0),
                (1.0, 2.0, 3.0),
                segment_count=8,
            )
        with self.assertRaises(ValueError):
            build_guidance_line_frame(
                (0.0, 0.0, 0.0),
                (1.0, 2.0, 3.0),
                segment_count=0,
            )

    def test_hidden_dynamic_line_frame_places_all_segments_below_world(self) -> None:
        from uav_vision_node.carrot_visualizer import hidden_guidance_line_frame

        frame = hidden_guidance_line_frame(segment_count=8)

        self.assertEqual(8, len(frame))
        self.assertTrue(all(pose.z == -50.0 for pose in frame))

    def test_guidance_frame_buffer_overwrites_stale_frame_while_busy(self) -> None:
        from uav_vision_node.carrot_visualizer import GuidanceFrameBuffer, SegmentPose

        first = (SegmentPose(1.0, 2.0, 3.0, 0.0, 0.0),)
        second = (SegmentPose(4.0, 5.0, 6.0, 0.1, 0.2),)
        latest = (SegmentPose(7.0, 8.0, 9.0, 0.3, 0.4),)
        buffer = GuidanceFrameBuffer()

        self.assertEqual(first, buffer.offer(first))
        self.assertIsNone(buffer.offer(second))
        self.assertIsNone(buffer.offer(latest))
        self.assertEqual(latest, buffer.complete())
        self.assertIsNone(buffer.complete())

    def test_carrot_visualizer_source_is_read_only_from_px4_guidance(self) -> None:
        visualizer_py = ROS_PACKAGE_ROOT / "uav_vision_node" / "carrot_visualizer.py"
        content = visualizer_py.read_text(encoding="utf-8")

        self.assertIn('declare_parameter("segment_prefix", "guidance_line_segment_")', content)
        self.assertIn('declare_parameter("segment_count", 8)', content)
        self.assertIn('declare_parameter("update_topic", "/uav/guidance/carrot_ned")', content)
        self.assertIn('declare_parameter("odometry_topic", "/fmu/out/vehicle_odometry")', content)
        self.assertIn('declare_parameter("freshness_timeout_s", 2.0)', content)
        self.assertIn('declare_parameter("service_name", "/set_entity_state")', content)
        self.assertIn("Float32MultiArray", content)
        self.assertIn("VehicleOdometry", content)
        self.assertIn("SetEntityState", content)
        self.assertIn('request.state.reference_frame = "world"', content)
        self.assertIn("build_guidance_line_frame", content)
        self.assertIn("hidden_guidance_line_frame", content)
        self.assertIn("create_timer", content)
        self.assertNotIn("/fmu/in/trajectory_setpoint", content)
        self.assertNotIn("VehicleCommand", content)

    def test_carrot_visualizer_console_entrypoint_is_registered(self) -> None:
        setup_text = (ROS_PACKAGE_ROOT / "setup.py").read_text(encoding="utf-8")

        self.assertIn(
            "carrot_visualizer = uav_vision_node.carrot_visualizer:main",
            setup_text,
        )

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
