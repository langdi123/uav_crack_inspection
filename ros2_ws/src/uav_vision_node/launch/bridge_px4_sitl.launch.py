"""Launch PX4 SITL Offboard bridge inspection chain.

This launch file is the virtual-realistic UAV path: PX4 SITL supplies flight
dynamics while the existing planner/analyzer keep the inspection data pipeline.
The older bridge_realtime_flight.launch.py remains the fallback demo.
"""

import os
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, TimerAction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
from uav_vision_node.project_paths import find_project_root


PROJECT_ROOT = find_project_root(__file__)


def generate_launch_description():
    package_share = Path(get_package_share_directory("uav_vision_node"))
    px4_root = LaunchConfiguration("px4_root")
    px4_model = LaunchConfiguration("px4_model")
    world_path = LaunchConfiguration("world_path")
    waypoint_json = LaunchConfiguration("waypoint_json")
    capture_dir = LaunchConfiguration("capture_dir")
    experiment_dir = LaunchConfiguration("experiment_dir")

    micro_xrce_agent = ExecuteProcess(
        cmd=["MicroXRCEAgent", "udp4", "-p", "8888"],
        output="screen",
    )

    gazebo = ExecuteProcess(
        cmd=[
            "bash",
            "-lc",
            "source /opt/ros/humble/setup.bash && "
            "source \"$PX4_AUTOPILOT_DIR/Tools/simulation/gazebo-classic/setup_gazebo.bash\" "
            "\"$PX4_AUTOPILOT_DIR\" \"$PX4_AUTOPILOT_DIR/build/px4_sitl_default\" && "
            "export GAZEBO_MODEL_PATH=\"$INSPECTION_MODEL_PATH:${GAZEBO_MODEL_PATH:-}\" && "
            "export GAZEBO_PLUGIN_PATH=\"/opt/ros/humble/lib:${GAZEBO_PLUGIN_PATH:-}\" && "
            "exec gazebo --verbose \"$PX4_SITL_WORLD\" "
            "-s libgazebo_ros_init.so -s libgazebo_ros_factory.so "
            "--gui-client-plugin libgazebo_user_camera_plugin.so",
        ],
        output="screen",
        additional_env={
            "PX4_AUTOPILOT_DIR": px4_root,
            "PX4_SITL_WORLD": world_path,
            "PX4_SIM_MODEL": ["gazebo-classic_", px4_model],
            "INSPECTION_MODEL_PATH": str(package_share / "models"),
            "GAZEBO_MODEL_DATABASE_URI": "http://127.0.0.1:9",
        },
    )

    px4_sitl = ExecuteProcess(
        cmd=[
            "bash",
            "-lc",
            "cd \"$PX4_AUTOPILOT_DIR/build/px4_sitl_default/rootfs\" && "
            "PX4_SYS_AUTOSTART=1015 "
            "PX4_SIM_MODEL=gazebo-classic_${PX4_MODEL} "
            "../bin/px4 -i 0 ../etc",
        ],
        output="screen",
        additional_env={
            "PX4_AUTOPILOT_DIR": px4_root,
            "PX4_MODEL": px4_model,
        },
    )

    carrot_visualizer = Node(
        package="uav_vision_node",
        executable="carrot_visualizer",
        name="carrot_visualizer_px4_sitl",
        output="screen",
        parameters=[
            {
                "segment_prefix": "guidance_line_segment_",
                "segment_count": 8,
                "odometry_topic": "/fmu/out/vehicle_odometry",
                "origin_ned": [7.0, 7.0, -0.06],
                "update_period_s": 0.25,
                "freshness_timeout_s": 2.0,
            }
        ],
    )

    planner = Node(
        package="uav_vision_node",
        executable="planner",
        name="uav_inspection_planner_px4_sitl",
        output="screen",
        parameters=[
            {
                "waypoint_json": waypoint_json,
                "capture_dir": capture_dir,
                "structure_kind_filter": "bridge",
                "waypoint_hold_ticks": 30,
                "transit_hold_ticks": 2,
                "inspection_hold_ticks": 30,
                "phase_hold_ticks": 8,
                "ground_hold_ticks": 20,
                "acceptance_radius_m": 1.5,
                "landing_acceptance_radius_m": 0.6,
                "ground_acceptance_radius_m": 0.3,
                "advance_without_odometry": False,
                "use_first_waypoint_as_local_origin": True,
                "image_capture_interval_s": 1.0,
                "capture_settle_ticks": 8,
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
        ],
    )

    experiment_recorder = Node(
        package="uav_vision_node",
        executable="flight_experiment_recorder",
        name="flight_experiment_recorder_px4_sitl",
        output="screen",
        parameters=[
            {
                "waypoint_json": waypoint_json,
                "output_dir": experiment_dir,
                "use_first_waypoint_as_local_origin": True,
                "maximum_duration_s": 240.0,
            }
        ],
    )

    analyzer = Node(
        package="uav_vision_node",
        executable="inspection_analyzer",
        name="inspection_analyzer_px4_sitl",
        output="screen",
        parameters=[
            {
                "capture_dir": capture_dir,
                "image_width": 848,
                "image_height": 480,
                "min_component_area": 20,
                "max_image_side": 1200,
                "check_interval_s": 2.0,
            }
        ],
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "px4_root",
                default_value=os.environ.get("PX4_AUTOPILOT_DIR") or str(Path.home() / "PX4-Autopilot"),
                description="PX4_AUTOPILOT_DIR containing build/px4_sitl_default/bin/px4.",
            ),
            DeclareLaunchArgument(
                "px4_model",
                default_value="iris_depth_camera",
                description="Gazebo Classic PX4 model suffix.",
            ),
            DeclareLaunchArgument(
                "world_path",
                default_value=str(package_share / "worlds" / "bridge_inspection_px4.world"),
                description="Gazebo Classic bridge world without the placeholder UAV.",
            ),
            DeclareLaunchArgument(
                "waypoint_json",
                default_value=str(PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"),
            ),
            DeclareLaunchArgument(
                "capture_dir",
                default_value=str(PROJECT_ROOT / "output" / "uav_inspection_captures_px4_sitl"),
            ),
            DeclareLaunchArgument(
                "experiment_dir",
                default_value=str(PROJECT_ROOT / "output" / "flight_execution_minimal" / "run_01"),
            ),
            micro_xrce_agent,
            TimerAction(period=2.0, actions=[gazebo]),
            TimerAction(period=8.0, actions=[px4_sitl]),
            TimerAction(period=12.0, actions=[carrot_visualizer]),
            TimerAction(period=13.0, actions=[experiment_recorder]),
            TimerAction(period=14.0, actions=[planner]),
            TimerAction(period=16.0, actions=[analyzer]),
        ]
    )
