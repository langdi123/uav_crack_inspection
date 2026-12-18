"""Launch the UAV inspection waypoint executor."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from uav_vision_node.project_paths import find_project_root


PROJECT_ROOT = find_project_root(__file__)


def generate_launch_description():
    waypoint_json = LaunchConfiguration("waypoint_json")
    capture_dir = LaunchConfiguration("capture_dir")
    structure_kind_filter = LaunchConfiguration("structure_kind_filter")
    advance_without_odometry = LaunchConfiguration("advance_without_odometry")
    waypoint_hold_ticks = LaunchConfiguration("waypoint_hold_ticks")
    image_capture_interval_s = LaunchConfiguration("image_capture_interval_s")
    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "waypoint_json",
                default_value=str(PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"),
                description="Path to 3D inspection waypoint JSON.",
            ),
            DeclareLaunchArgument(
                "capture_dir",
                default_value=str(PROJECT_ROOT / "output" / "uav_inspection_captures"),
                description="Directory for camera frame payloads and capture_index.csv.",
            ),
            DeclareLaunchArgument(
                "structure_kind_filter",
                default_value="bridge",
                description="Inspection waypoint structure filter. Use empty string for all structures.",
            ),
            DeclareLaunchArgument(
                "advance_without_odometry",
                default_value="false",
                description="Set true for a dry-run waypoint demo without PX4 odometry.",
            ),
            DeclareLaunchArgument(
                "waypoint_hold_ticks",
                default_value="50",
                description="Timer ticks to hold each waypoint after it is reached, or between dry-run advances.",
            ),
            DeclareLaunchArgument(
                "image_capture_interval_s",
                default_value="2.0",
                description="Minimum seconds between saved camera frames at the same waypoint.",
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
                        "structure_kind_filter": structure_kind_filter,
                        "waypoint_hold_ticks": waypoint_hold_ticks,
                        "acceptance_radius_m": 1.2,
                        "advance_without_odometry": advance_without_odometry,
                        "image_capture_interval_s": image_capture_interval_s,
                    }
                ],
            ),
        ]
    )
