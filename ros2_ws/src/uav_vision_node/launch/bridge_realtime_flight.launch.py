"""Launch Gazebo bridge scene with a realtime UAV waypoint driver."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, RegisterEventHandler, Shutdown, TimerAction
from launch.event_handlers import OnProcessExit
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
from pathlib import Path
from uav_vision_node.project_paths import find_project_root


PROJECT_ROOT = find_project_root(__file__)


def generate_launch_description():
    package_share = Path(get_package_share_directory("uav_vision_node"))
    world_path = package_share / "worlds" / "bridge_inspection.world"
    waypoint_json = LaunchConfiguration("waypoint_json")
    capture_dir = LaunchConfiguration("capture_dir")
    gazebo = ExecuteProcess(
        cmd=[
            "gazebo",
            "--verbose",
            str(world_path),
            "-s",
            "libgazebo_ros_init.so",
            "-s",
            "libgazebo_ros_factory.so",
        ],
        output="screen",
    )
    gazebo_driver = Node(
        package="uav_vision_node",
        executable="gazebo_flight_driver",
        name="gazebo_flight_driver",
        output="screen",
        parameters=[
            {
                "model_name": "inspection_uav",
                "initial_x_ned": 7.0,
                "initial_y_ned": 7.0,
                "initial_z_ned": -2.5,
                "speed_mps": 12.0,
                "timer_period_s": 0.05,
                "model_update_period_s": 0.1,
            }
        ],
    )
    carrot_visualizer = Node(
        package="uav_vision_node",
        executable="carrot_visualizer",
        name="carrot_visualizer_realtime",
        output="screen",
        parameters=[
            {
                "segment_prefix": "guidance_line_segment_",
                "segment_count": 8,
                "odometry_topic": "/fmu/out/vehicle_odometry",
                "origin_ned": [0.0, 0.0, 0.0],
                "update_period_s": 0.25,
                "freshness_timeout_s": 2.0,
            }
        ],
    )
    planner = Node(
        package="uav_vision_node",
        executable="planner",
        name="uav_inspection_planner",
        output="screen",
        parameters=[
            {
                "waypoint_json": waypoint_json,
                "capture_dir": capture_dir,
                "structure_kind_filter": "bridge",
                "waypoint_hold_ticks": 8,
                "acceptance_radius_m": 1.2,
                "advance_without_odometry": False,
                "image_capture_interval_s": 1.0,
                "capture_settle_ticks": 3,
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
    analyzer = Node(
        package="uav_vision_node",
        executable="inspection_analyzer",
        name="inspection_analyzer",
        output="screen",
        parameters=[
            {
                "capture_dir": capture_dir,
                "image_width": 640,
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
                "waypoint_json",
                default_value=str(PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"),
            ),
            DeclareLaunchArgument(
                "capture_dir",
                default_value=str(PROJECT_ROOT / "output" / "uav_inspection_captures"),
            ),
            gazebo,
            RegisterEventHandler(
                OnProcessExit(
                    target_action=gazebo,
                    on_exit=[
                        Shutdown(
                            reason="Gazebo exited; stop realtime flight nodes instead of waiting for missing services."
                        )
                    ],
                )
            ),
            TimerAction(period=10.0, actions=[gazebo_driver]),
            TimerAction(period=11.0, actions=[carrot_visualizer]),
            TimerAction(period=12.0, actions=[planner]),
            TimerAction(period=14.0, actions=[analyzer]),
        ]
    )
