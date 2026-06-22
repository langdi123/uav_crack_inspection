"""Generate a simplified Gazebo bridge inspection scene aligned to 3D waypoints."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from xml.sax.saxutils import escape


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WAYPOINT_JSON = PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"
DEFAULT_PACKAGE_ROOT = PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node"


def generate_bridge_gazebo_scene(
    project_root: Path = PROJECT_ROOT,
    waypoint_json: Path = DEFAULT_WAYPOINT_JSON,
    package_root: Path = DEFAULT_PACKAGE_ROOT,
) -> dict[str, int | str]:
    project_root = project_root.resolve()
    waypoint_json = resolve_path(project_root, waypoint_json)
    package_root = resolve_path(project_root, package_root)
    if not waypoint_json.exists():
        raise FileNotFoundError(f"Missing 3D waypoint file: {waypoint_json}")

    payload = json.loads(waypoint_json.read_text(encoding="utf-8"))
    waypoints = payload.get("waypoints", [])
    bridge_waypoints = [
        waypoint
        for waypoint in waypoints
        if waypoint.get("role") == "inspection" and waypoint.get("structure_kind") == "bridge"
    ]

    worlds_dir = package_root / "worlds"
    launch_dir = package_root / "launch"
    docs_dir = package_root / "docs"
    worlds_dir.mkdir(parents=True, exist_ok=True)
    launch_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    world_path = worlds_dir / "bridge_inspection.world"
    launch_path = launch_dir / "bridge_inspection_world.launch.py"
    notes_path = docs_dir / "bridge_gazebo_scene.md"

    world_path.write_text(build_world_sdf(waypoints, bridge_waypoints), encoding="utf-8")
    launch_path.write_text(build_launch_file(), encoding="utf-8")
    notes_path.write_text(build_notes(waypoint_json, world_path, launch_path, len(bridge_waypoints), len(waypoints)), encoding="utf-8")

    return {
        "world_path": str(world_path),
        "launch_path": str(launch_path),
        "notes_path": str(notes_path),
        "crack_decal_count": len(bridge_waypoints),
        "waypoint_marker_count": len(waypoints),
        "inspection_target_count": 4,
        "sight_line_count": len(bridge_waypoints),
    }


def build_world_sdf(waypoints: list[dict[str, object]], bridge_waypoints: list[dict[str, object]]) -> str:
    crack_visuals = "\n".join(build_crack_decal(index, waypoint) for index, waypoint in enumerate(bridge_waypoints, start=1))
    waypoint_markers = "\n".join(build_waypoint_marker(index, waypoint) for index, waypoint in enumerate(waypoints, start=1))
    target_visuals = build_bridge_inspection_targets()
    sight_lines = "\n".join(build_sight_line(index, waypoint) for index, waypoint in enumerate(bridge_waypoints, start=1))
    return f"""<?xml version="1.0" ?>
<sdf version="1.7">
  <world name="uav_bridge_crack_inspection">
    <gravity>0 0 -9.81</gravity>
    <scene>
      <ambient>0.62 0.66 0.70 1</ambient>
      <background>0.78 0.86 0.94 1</background>
      <shadows>true</shadows>
    </scene>

    <plugin name="gazebo_ros_state" filename="libgazebo_ros_state.so">
      <update_rate>20.0</update_rate>
    </plugin>

    <include>
      <uri>model://sun</uri>
    </include>

    <model name="inspection_ground_plane">
      <static>true</static>
      <pose>50 25 -0.03 0 0 0</pose>
      <link name="ground_link">
        <visual name="ground_visual">
          <geometry>
            <box><size>110 60 0.06</size></box>
          </geometry>
          <material>
            <ambient>0.42 0.50 0.42 1</ambient>
            <diffuse>0.42 0.50 0.42 1</diffuse>
          </material>
        </visual>
        <collision name="ground_collision">
          <geometry>
            <box><size>110 60 0.06</size></box>
          </geometry>
        </collision>
      </link>
    </model>

    <model name="long_span_bridge">
      <static>true</static>
      <pose>50 17 8.6 0 0 0</pose>
      <link name="bridge_link">
        {box_visual("bridge_deck_slab", (0, 0, 2.6), (48, 7.0, 0.7), (0.55, 0.58, 0.58, 1.0))}
        {box_visual("box_girder", (0, 0, 0.8), (40, 3.4, 2.8), (0.43, 0.46, 0.48, 1.0))}
        {box_visual("left_railing", (0, 3.85, 3.45), (48, 0.35, 1.1), (0.22, 0.25, 0.27, 1.0))}
        {box_visual("right_railing", (0, -3.85, 3.45), (48, 0.35, 1.1), (0.22, 0.25, 0.27, 1.0))}
        {box_collision("bridge_deck_collision", (0, 0, 2.6), (48, 7.0, 0.7))}
        {box_collision("box_girder_collision", (0, 0, 0.8), (40, 3.4, 2.8))}
      </link>
    </model>

    <model name="bridge_piers">
      <static>true</static>
      <link name="pier_link">
        {box_visual("pier_left", (30, 17, 3.8), (3.2, 3.2, 7.6), (0.48, 0.50, 0.50, 1.0))}
        {box_visual("pier_right", (70, 17, 3.8), (3.2, 3.2, 7.6), (0.48, 0.50, 0.50, 1.0))}
        {box_collision("pier_left_collision", (30, 17, 3.8), (3.2, 3.2, 7.6))}
        {box_collision("pier_right_collision", (70, 17, 3.8), (3.2, 3.2, 7.6))}
      </link>
    </model>

    {build_uav_model()}

    <model name="bridge_inspection_targets">
      <static>true</static>
      <link name="inspection_target_link">
        {target_visuals}
      </link>
    </model>

    <model name="bridge_crack_decals">
      <static>true</static>
      <link name="crack_decal_link">
        {crack_visuals}
      </link>
    </model>

    <model name="inspection_sight_lines">
      <static>true</static>
      <link name="sight_line_link">
        {sight_lines}
      </link>
    </model>

    <model name="uav_camera_waypoints">
      <static>true</static>
      <link name="waypoint_marker_link">
        {waypoint_markers}
      </link>
    </model>
  </world>
</sdf>
"""


def box_visual(name: str, pose: tuple[float, float, float], size: tuple[float, float, float], color: tuple[float, float, float, float]) -> str:
    return box_visual_rpy(name, pose, (0.0, 0.0, 0.0), size, color)


def box_visual_rpy(
    name: str,
    pose: tuple[float, float, float],
    rpy: tuple[float, float, float],
    size: tuple[float, float, float],
    color: tuple[float, float, float, float],
) -> str:
    px, py, pz = pose
    rr, rp, ry = rpy
    sx, sy, sz = size
    rgba = " ".join(f"{channel:.3f}" for channel in color)
    return f"""<visual name="{name}">
          <pose>{px:.3f} {py:.3f} {pz:.3f} {rr:.4f} {rp:.4f} {ry:.4f}</pose>
          <geometry><box><size>{sx:.3f} {sy:.3f} {sz:.3f}</size></box></geometry>
          <material><ambient>{rgba}</ambient><diffuse>{rgba}</diffuse></material>
        </visual>"""


def box_collision(name: str, pose: tuple[float, float, float], size: tuple[float, float, float]) -> str:
    px, py, pz = pose
    sx, sy, sz = size
    return f"""<collision name="{name}">
          <pose>{px:.3f} {py:.3f} {pz:.3f} 0 0 0</pose>
          <geometry><box><size>{sx:.3f} {sy:.3f} {sz:.3f}</size></box></geometry>
        </collision>"""


def sphere_visual(name: str, pose: tuple[float, float, float], radius: float, color: tuple[float, float, float, float]) -> str:
    px, py, pz = pose
    rgba = " ".join(f"{channel:.3f}" for channel in color)
    return f"""<visual name="{name}">
          <pose>{px:.3f} {py:.3f} {pz:.3f} 0 0 0</pose>
          <geometry><sphere><radius>{radius:.3f}</radius></sphere></geometry>
          <material><ambient>{rgba}</ambient><diffuse>{rgba}</diffuse></material>
        </visual>"""


def cylinder_visual(
    name: str,
    pose: tuple[float, float, float],
    rpy: tuple[float, float, float],
    radius: float,
    length: float,
    color: tuple[float, float, float, float],
) -> str:
    px, py, pz = pose
    rr, rp, ry = rpy
    rgba = " ".join(f"{channel:.3f}" for channel in color)
    return f"""<visual name="{name}">
          <pose>{px:.3f} {py:.3f} {pz:.3f} {rr:.4f} {rp:.4f} {ry:.4f}</pose>
          <geometry><cylinder><radius>{radius:.3f}</radius><length>{length:.3f}</length></cylinder></geometry>
          <material><ambient>{rgba}</ambient><diffuse>{rgba}</diffuse></material>
        </visual>"""


def build_uav_model() -> str:
    arm_color = (0.045, 0.055, 0.065, 1.0)
    rotor_color = (0.08, 0.22, 0.42, 0.42)
    motor_color = (0.03, 0.035, 0.04, 1.0)
    fov_color = (0.15, 0.82, 0.95, 0.36)
    return f"""<model name="inspection_uav">
      <static>false</static>
      <pose>7.000 7.000 2.500 0 0 0</pose>
      <link name="inspection_uav_link">
        <gravity>false</gravity>
        {box_visual("inspection_uav_fuselage", (0, 0, 0.02), (0.78, 0.42, 0.22), (0.075, 0.09, 0.115, 1.0))}
        {box_visual("inspection_uav_top_battery", (-0.05, 0, 0.19), (0.46, 0.30, 0.12), (0.12, 0.14, 0.16, 1.0))}
        {box_visual_rpy("inspection_uav_arm_front_left", (0.33, 0.33, 0.07), (0, 0, 0.7854), (0.95, 0.075, 0.055), arm_color)}
        {box_visual_rpy("inspection_uav_arm_front_right", (0.33, -0.33, 0.07), (0, 0, -0.7854), (0.95, 0.075, 0.055), arm_color)}
        {box_visual_rpy("inspection_uav_arm_rear_left", (-0.33, 0.33, 0.07), (0, 0, -0.7854), (0.95, 0.075, 0.055), arm_color)}
        {box_visual_rpy("inspection_uav_arm_rear_right", (-0.33, -0.33, 0.07), (0, 0, 0.7854), (0.95, 0.075, 0.055), arm_color)}
        {cylinder_visual("inspection_uav_motor_front_left", (0.68, 0.68, 0.10), (0, 0, 0), 0.085, 0.12, motor_color)}
        {cylinder_visual("inspection_uav_motor_front_right", (0.68, -0.68, 0.10), (0, 0, 0), 0.085, 0.12, motor_color)}
        {cylinder_visual("inspection_uav_motor_rear_left", (-0.68, 0.68, 0.10), (0, 0, 0), 0.085, 0.12, motor_color)}
        {cylinder_visual("inspection_uav_motor_rear_right", (-0.68, -0.68, 0.10), (0, 0, 0), 0.085, 0.12, motor_color)}
        {cylinder_visual("inspection_uav_rotor_front_left", (0.68, 0.68, 0.19), (0, 0, 0), 0.25, 0.018, rotor_color)}
        {cylinder_visual("inspection_uav_rotor_front_right", (0.68, -0.68, 0.19), (0, 0, 0), 0.25, 0.018, rotor_color)}
        {cylinder_visual("inspection_uav_rotor_rear_left", (-0.68, 0.68, 0.19), (0, 0, 0), 0.25, 0.018, rotor_color)}
        {cylinder_visual("inspection_uav_rotor_rear_right", (-0.68, -0.68, 0.19), (0, 0, 0), 0.25, 0.018, rotor_color)}
        {box_visual_rpy("inspection_uav_propeller_front_left_a", (0.68, 0.68, 0.205), (0, 0, 0.15), (0.54, 0.040, 0.012), (0.02, 0.025, 0.030, 0.82))}
        {box_visual_rpy("inspection_uav_propeller_front_left_b", (0.68, 0.68, 0.207), (0, 0, 1.7208), (0.54, 0.040, 0.012), (0.02, 0.025, 0.030, 0.82))}
        {box_visual_rpy("inspection_uav_propeller_front_right_a", (0.68, -0.68, 0.205), (0, 0, -0.15), (0.54, 0.040, 0.012), (0.02, 0.025, 0.030, 0.82))}
        {box_visual_rpy("inspection_uav_propeller_front_right_b", (0.68, -0.68, 0.207), (0, 0, 1.4208), (0.54, 0.040, 0.012), (0.02, 0.025, 0.030, 0.82))}
        {box_visual_rpy("inspection_uav_propeller_rear_left_a", (-0.68, 0.68, 0.205), (0, 0, -0.25), (0.54, 0.040, 0.012), (0.02, 0.025, 0.030, 0.82))}
        {box_visual_rpy("inspection_uav_propeller_rear_left_b", (-0.68, 0.68, 0.207), (0, 0, 1.3208), (0.54, 0.040, 0.012), (0.02, 0.025, 0.030, 0.82))}
        {box_visual_rpy("inspection_uav_propeller_rear_right_a", (-0.68, -0.68, 0.205), (0, 0, 0.25), (0.54, 0.040, 0.012), (0.02, 0.025, 0.030, 0.82))}
        {box_visual_rpy("inspection_uav_propeller_rear_right_b", (-0.68, -0.68, 0.207), (0, 0, 1.8208), (0.54, 0.040, 0.012), (0.02, 0.025, 0.030, 0.82))}
        {box_visual("inspection_uav_landing_skid_left", (-0.05, 0.32, -0.24), (0.88, 0.055, 0.055), (0.05, 0.055, 0.060, 1.0))}
        {box_visual("inspection_uav_landing_skid_right", (-0.05, -0.32, -0.24), (0.88, 0.055, 0.055), (0.05, 0.055, 0.060, 1.0))}
        {box_visual("inspection_uav_landing_leg_left_front", (0.24, 0.32, -0.09), (0.055, 0.045, 0.30), (0.05, 0.055, 0.060, 1.0))}
        {box_visual("inspection_uav_landing_leg_left_rear", (-0.40, 0.32, -0.09), (0.055, 0.045, 0.30), (0.05, 0.055, 0.060, 1.0))}
        {box_visual("inspection_uav_landing_leg_right_front", (0.24, -0.32, -0.09), (0.055, 0.045, 0.30), (0.05, 0.055, 0.060, 1.0))}
        {box_visual("inspection_uav_landing_leg_right_rear", (-0.40, -0.32, -0.09), (0.055, 0.045, 0.30), (0.05, 0.055, 0.060, 1.0))}
        {box_visual("inspection_uav_gimbal_mount", (0.39, 0, -0.13), (0.17, 0.18, 0.08), (0.025, 0.030, 0.035, 1.0))}
        {box_visual("inspection_uav_camera_body", (0.52, 0, -0.16), (0.20, 0.16, 0.13), (0.015, 0.018, 0.022, 1.0))}
        {cylinder_visual("inspection_uav_camera_lens", (0.65, 0, -0.16), (0, 1.5708, 0), 0.055, 0.075, (0.02, 0.035, 0.055, 1.0))}
        {box_visual_rpy("inspection_uav_fov_center_ray", (1.35, 0, -0.35), (0, -0.22, 0), (1.45, 0.018, 0.018), fov_color)}
        {box_visual_rpy("inspection_uav_fov_left_ray", (1.27, 0.42, -0.35), (0, -0.22, 0.33), (1.35, 0.015, 0.015), fov_color)}
        {box_visual_rpy("inspection_uav_fov_right_ray", (1.27, -0.42, -0.35), (0, -0.22, -0.33), (1.35, 0.015, 0.015), fov_color)}
        {box_visual_rpy("inspection_uav_fov_lower_ray", (1.22, 0, -0.58), (0, -0.38, 0), (1.28, 0.015, 0.015), fov_color)}
        {sphere_visual("inspection_uav_front_marker", (0.52, 0, 0.17), 0.09, (0.95, 0.10, 0.08, 1.0))}
        {build_uav_camera_sensor()}
      </link>
    </model>"""


def build_uav_camera_sensor() -> str:
    return """<sensor name="inspection_uav_camera" type="camera">
          <pose>0.48 0 -0.08 0 0.35 0</pose>
          <always_on>true</always_on>
          <update_rate>5.0</update_rate>
          <visualize>true</visualize>
          <camera>
            <horizontal_fov>1.1868</horizontal_fov>
            <image>
              <width>640</width>
              <height>480</height>
              <format>R8G8B8</format>
            </image>
            <clip>
              <near>0.1</near>
              <far>120.0</far>
            </clip>
          </camera>
          <plugin name="inspection_uav_camera_controller" filename="libgazebo_ros_camera.so">
            <ros>
              <namespace>/camera</namespace>
              <remapping>image_raw:=image_raw</remapping>
              <remapping>camera_info:=camera_info</remapping>
            </ros>
            <camera_name>inspection_uav_camera</camera_name>
            <frame_name>inspection_uav_camera_frame</frame_name>
          </plugin>
        </sensor>"""


def build_bridge_inspection_targets() -> str:
    return "\n".join(
        [
            box_visual("deck_surface_target", (50, 17, 11.58), (42.0, 5.8, 0.055), (0.95, 0.72, 0.12, 0.42)),
            plaque_visual("deck_surface_target_label", (50, 20.9, 12.35), (5.4, 0.08, 0.55), (0.95, 0.72, 0.12, 1.0)),
            box_visual("box_girder_web_target", (50, 15.25, 9.65), (40.0, 0.075, 2.1), (0.10, 0.75, 0.86, 0.46)),
            plaque_visual("box_girder_web_target_label", (50, 14.55, 10.55), (5.4, 0.08, 0.55), (0.10, 0.75, 0.86, 1.0)),
            box_visual("pier_cap_bearing_zone_target_left", (30, 17, 8.55), (5.2, 4.4, 0.22), (0.98, 0.52, 0.18, 0.52)),
            box_visual("pier_cap_bearing_zone_target_right", (70, 17, 8.55), (5.2, 4.4, 0.22), (0.98, 0.52, 0.18, 0.52)),
            plaque_visual("pier_cap_bearing_zone_target_label", (50, 12.3, 8.9), (5.4, 0.08, 0.55), (0.98, 0.52, 0.18, 1.0)),
            box_visual("pier_column_target_left", (30, 15.35, 4.4), (2.6, 0.075, 6.5), (0.82, 0.28, 0.90, 0.42)),
            box_visual("pier_column_target_right", (70, 15.35, 4.4), (2.6, 0.075, 6.5), (0.82, 0.28, 0.90, 0.42)),
            plaque_visual("pier_column_target_label", (50, 13.2, 5.8), (5.4, 0.08, 0.55), (0.82, 0.28, 0.90, 1.0)),
        ]
    )


def plaque_visual(
    name: str,
    pose: tuple[float, float, float],
    size: tuple[float, float, float],
    color: tuple[float, float, float, float],
) -> str:
    px, py, pz = pose
    sx, sy, sz = size
    rgba = " ".join(f"{channel:.3f}" for channel in color)
    return f"""<visual name="{name}">
          <pose>{px:.3f} {py:.3f} {pz:.3f} 0 0 0</pose>
          <geometry><box><size>{sx:.3f} {sy:.3f} {sz:.3f}</size></box></geometry>
          <material><ambient>{rgba}</ambient><diffuse>{rgba}</diffuse></material>
        </visual>"""


def build_crack_decal(index: int, waypoint: dict[str, object]) -> str:
    x = float(waypoint.get("x_world", 50.0))
    y = float(waypoint.get("y_world", 17.0))
    z = min(float(waypoint.get("z_world", 12.0)), 11.65)
    yaw = math.radians(float(waypoint.get("yaw", 0.0)))
    crack_id = escape(str(waypoint.get("target_crack_id") or f"bridge_crack_{index}"))
    return f"""<visual name="bridge_deck_crack_{index}_{crack_id}">
          <pose>{x:.3f} {y:.3f} {z:.3f} 0 0 {yaw:.4f}</pose>
          <geometry><box><size>4.800 0.090 0.035</size></box></geometry>
          <material>
            <ambient>0.015 0.012 0.010 1</ambient>
            <diffuse>0.015 0.012 0.010 1</diffuse>
          </material>
        </visual>"""


def build_waypoint_marker(index: int, waypoint: dict[str, object]) -> str:
    x = float(waypoint.get("x_world", 0.0))
    y = float(waypoint.get("y_world", 0.0))
    z = float(waypoint.get("z_world", 1.0))
    waypoint_id = escape(str(waypoint.get("waypoint_id", f"wp_{index:03d}")))
    role = str(waypoint.get("role", "inspection"))
    color = {
        "takeoff": "0.08 0.65 0.25 0.65",
        "landing": "0.82 0.10 0.10 0.65",
        "inspection": "0.10 0.38 0.92 0.58",
    }.get(role, "0.20 0.20 0.20 0.45")
    return f"""<visual name="{waypoint_id}_marker">
          <pose>{x:.3f} {y:.3f} {z:.3f} 0 0 0</pose>
          <geometry><sphere><radius>0.42</radius></sphere></geometry>
          <material><ambient>{color}</ambient><diffuse>{color}</diffuse></material>
        </visual>
        {plaque_visual(f"{waypoint_id}_camera_pose_label", (x, y, z + 0.85), (1.25, 0.08, 0.34), (0.05, 0.16, 0.42, 1.0))}"""


def build_sight_line(index: int, waypoint: dict[str, object]) -> str:
    waypoint_id = escape(str(waypoint.get("waypoint_id", f"wp_{index:03d}")))
    start = (
        float(waypoint.get("x_world", 50.0)),
        float(waypoint.get("y_world", 17.0)),
        float(waypoint.get("z_world", 12.0)),
    )
    end = inspection_target_point(waypoint)
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    dz = end[2] - start[2]
    horizontal = math.hypot(dx, dy)
    if horizontal < 0.05:
        length = max(abs(dz), 0.1)
        midpoint = (start[0], start[1], (start[2] + end[2]) / 2)
        return f"""<visual name="{waypoint_id}_to_target_sight_line">
          <pose>{midpoint[0]:.3f} {midpoint[1]:.3f} {midpoint[2]:.3f} 0 0 0</pose>
          <geometry><cylinder><radius>0.035</radius><length>{length:.3f}</length></cylinder></geometry>
          <material><ambient>1.000 0.920 0.180 0.76</ambient><diffuse>1.000 0.920 0.180 0.76</diffuse></material>
        </visual>"""

    yaw = math.atan2(dy, dx)
    midpoint = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2, (start[2] + end[2]) / 2)
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    return f"""<visual name="{waypoint_id}_to_target_sight_line">
          <pose>{midpoint[0]:.3f} {midpoint[1]:.3f} {midpoint[2]:.3f} 0 0 {yaw:.4f}</pose>
          <geometry><box><size>{length:.3f} 0.050 0.050</size></box></geometry>
          <material><ambient>1.000 0.920 0.180 0.76</ambient><diffuse>1.000 0.920 0.180 0.76</diffuse></material>
        </visual>"""


def inspection_target_point(waypoint: dict[str, object]) -> tuple[float, float, float]:
    x = float(waypoint.get("x_world", 50.0))
    y = float(waypoint.get("y_world", 17.0))
    target = f"{waypoint.get('target_structure', '')} {waypoint.get('target_crack_id', '')}"
    if "桥墩" in target:
        return (nearest(x, (30.0, 70.0)), 15.35, 5.5)
    if "支座" in target or "墩顶" in target:
        return (nearest(x, (30.0, 70.0)), 17.0, 8.65)
    if "箱梁" in target or "梁体" in target:
        return (x, 15.25, 9.8)
    return (x, y, 11.65)


def nearest(value: float, candidates: tuple[float, ...]) -> float:
    return min(candidates, key=lambda candidate: abs(candidate - value))


def build_launch_file() -> str:
    return '''"""Launch Gazebo with the simplified bridge inspection world."""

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
        )
    ])
'''


def build_notes(
    waypoint_json: Path,
    world_path: Path,
    launch_path: Path,
    crack_count: int,
    waypoint_count: int,
) -> str:
    return f"""# Gazebo 大跨桥梁巡检场景

本场景用于 `v0.5.1` 大跨桥梁三维仿真基础版，并在 `v0.5.3` 中加入巡检无人机真实化表达。几何对象与 `inspection_waypoints_3d.json` 的 Gazebo ENU 坐标约定对齐。

## 输入

```text
{waypoint_json}
```

## 输出

```text
{world_path}
{launch_path}
```

## 场景内容

- `long_span_bridge`：简化桥面板、箱梁和护栏。
- `bridge_piers`：两个简化桥墩。
- `bridge_crack_decals`：由桥梁 inspection 航点生成的裂缝 decal，占位数量 `{crack_count}`。
- `uav_camera_waypoints`：三维航点位置标记，数量 `{waypoint_count}`。蓝色球表示无人机需要到达的拍摄航点，绿色球表示起飞点，红色球表示降落点。
- `bridge_inspection_targets`：桥梁被检部位标记，包括桥面板、箱梁腹板、墩顶支座区和桥墩柱身。
- `inspection_sight_lines`：从无人机拍摄航点指向检测目标的黄色视线，用于表达“航点在看哪里”。
- `inspection_uav`：四旋翼巡检机占位模型，包含机身、四个斜臂、电机、旋翼盘、起落架、前置云台相机和相机 FOV 射线。

## 检测对象表达

```text
桥面板：桥面铺装/桥面板裂缝、纵横向裂缝
箱梁腹板：梁体侧面裂缝、腹板竖向/斜向裂缝
墩顶支座区：支座附近裂缝、局部剥落或异常区域
桥墩柱身：墩身竖向裂缝、环向裂缝和表面损伤
```

## 坐标约定

```text
Gazebo world: ENU
PX4: NED
world_x/world_y/world_z 来自 output/inspection_waypoints_3d.json
```

## 启动方式

在 ROS2 工作区构建安装后：

```bash
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
colcon build --packages-select uav_vision_node
source install/setup.bash
ros2 launch uav_vision_node bridge_inspection_world.launch.py
```

说明：当前 world 仍是轻量几何体，目标是先对齐路径、航点、桥梁构件、无人机外形和相机视场。下一步可继续细化桥梁构件、裂缝贴图、相机云台姿态和更真实的飞行动力学。
"""


def resolve_path(project_root: Path, path: Path) -> Path:
    return path if path.is_absolute() else project_root / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--waypoint-json", type=Path, default=DEFAULT_WAYPOINT_JSON)
    parser.add_argument("--package-root", type=Path, default=DEFAULT_PACKAGE_ROOT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = generate_bridge_gazebo_scene(waypoint_json=args.waypoint_json, package_root=args.package_root)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
