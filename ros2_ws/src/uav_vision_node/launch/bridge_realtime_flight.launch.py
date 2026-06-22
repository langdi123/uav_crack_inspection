"""Launch Gazebo bridge scene with a realtime UAV waypoint driver."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
from pathlib import Path


PROJECT_ROOT = Path("/home/gty/Projects/uav_crack_inspection")


def generate_launch_description():
    package_share = Path(get_package_share_directory("uav_vision_node"))
    waypoint_json = LaunchConfiguration("waypoint_json")
    capture_dir = LaunchConfiguration("capture_dir")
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
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(package_share / "launch" / "bridge_inspection_world.launch.py")),
            ),
            Node(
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
                        "speed_mps": 6.0,
                        "timer_period_s": 0.05,
                    }
                ],
            ),
            Node(
                package="uav_vision_node",
                executable="planner",
                name="uav_inspection_planner",
                output="screen",
                parameters=[
                    {
                        "waypoint_json": waypoint_json,
                        "capture_dir": capture_dir,
                        "structure_kind_filter": "bridge",
                        "waypoint_hold_ticks": 20,
                        "acceptance_radius_m": 1.2,
                        "advance_without_odometry": False,
                        "image_capture_interval_s": 2.0,
                    }
                ],
            ),
        ]
    )
