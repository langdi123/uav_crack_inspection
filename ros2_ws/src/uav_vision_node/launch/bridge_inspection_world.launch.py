"""Launch Gazebo with the simplified bridge inspection world."""

from launch import LaunchDescription
from launch.actions import ExecuteProcess
from ament_index_python.packages import get_package_share_directory
from pathlib import Path


def generate_launch_description():
    package_share = Path(get_package_share_directory("uav_vision_node"))
    world_path = package_share / "worlds" / "bridge_inspection.world"
    return LaunchDescription([
        ExecuteProcess(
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
        ),
    ])
