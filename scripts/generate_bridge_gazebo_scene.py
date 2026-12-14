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
    endpoint_waypoints = [
        waypoint for waypoint in waypoints if waypoint.get("role") in {"ground_start", "ground_end"}
    ]

    worlds_dir = package_root / "worlds"
    launch_dir = package_root / "launch"
    docs_dir = package_root / "docs"
    worlds_dir.mkdir(parents=True, exist_ok=True)
    launch_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    world_path = worlds_dir / "bridge_inspection.world"
    px4_world_path = worlds_dir / "bridge_inspection_px4.world"
    launch_path = launch_dir / "bridge_inspection_world.launch.py"
    notes_path = docs_dir / "bridge_gazebo_scene.md"

    world_path.write_text(build_world_sdf(waypoints, bridge_waypoints), encoding="utf-8")
    px4_world_path.write_text(
        build_world_sdf(waypoints, bridge_waypoints, include_placeholder_uav=False),
        encoding="utf-8",
    )
    launch_path.write_text(build_launch_file(), encoding="utf-8")
    notes_path.write_text(
        build_notes(
            project_root,
            waypoint_json,
            world_path,
            px4_world_path,
            launch_path,
            len(bridge_waypoints),
            len(endpoint_waypoints),
        ),
        encoding="utf-8",
    )

    return {
        "world_path": str(world_path),
        "px4_world_path": str(px4_world_path),
        "launch_path": str(launch_path),
        "notes_path": str(notes_path),
        "crack_decal_count": len(bridge_crack_layouts()),
        "waypoint_marker_count": len(endpoint_waypoints),
        "inspection_target_count": 4,
        "sight_line_count": 0,
        "nav_carrot_count": 0,
        "guidance_line_segment_count": 8,
    }


def build_world_sdf(
    waypoints: list[dict[str, object]],
    bridge_waypoints: list[dict[str, object]],
    include_placeholder_uav: bool = True,
) -> str:
    crack_visuals = build_bridge_crack_visuals()
    endpoint_waypoints = [
        waypoint for waypoint in waypoints if waypoint.get("role") in {"ground_start", "ground_end"}
    ]
    waypoint_markers = "\n".join(
        build_waypoint_marker(index, waypoint)
        for index, waypoint in enumerate(endpoint_waypoints, start=1)
    )
    guidance_line_models = build_guidance_line_models()
    target_visuals = (
        build_bridge_inspection_targets()
        if include_placeholder_uav
        else ""
    )
    bridge_details = build_bridge_detail_visuals()
    pier_details = build_pier_detail_visuals()
    if include_placeholder_uav:
        overview_camera_pose = format_gui_camera_look_at(
            camera=(16.0, -58.0, 40.0),
            target=(50.0, 17.0, 10.0),
        )
    else:
        overview_camera_pose = format_gui_camera_look_at(
            camera=(2.0, 1.0, 6.0),
            target=(7.0, 7.0, 2.5),
        )
    uav_model = build_uav_model() if include_placeholder_uav else build_px4_uav_include()
    return f"""<?xml version="1.0" ?>
<sdf version="1.7">
  <world name="uav_bridge_crack_inspection">
    <gravity>0 0 -9.81</gravity>
    <scene>
      <ambient>0.62 0.66 0.70 1</ambient>
      <background>0.78 0.86 0.94 1</background>
      <shadows>true</shadows>
    </scene>

    <gui fullscreen="0">
      <camera name="inspection_overview_camera">
        <pose>{overview_camera_pose}</pose>
        <view_controller>orbit</view_controller>
        <projection_type>perspective</projection_type>
      </camera>
    </gui>

    <plugin name="gazebo_ros_state" filename="libgazebo_ros_state.so">
      <update_rate>20.0</update_rate>
    </plugin>

    <light name="inspection_sun" type="directional">
      <cast_shadows>true</cast_shadows>
      <pose>0 0 20 0 0 0</pose>
      <diffuse>0.82 0.82 0.72 1</diffuse>
      <specular>0.16 0.16 0.12 1</specular>
      <direction>-0.35 0.25 -0.90</direction>
    </light>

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
        {bridge_details}
        {box_collision("bridge_deck_collision", (0, 0, 2.6), (48, 7.0, 0.7))}
        {box_collision("box_girder_collision", (0, 0, 0.8), (40, 3.4, 2.8))}
        {box_collision("left_railing_collision", (0, 3.85, 3.45), (48, 0.35, 1.1))}
        {box_collision("right_railing_collision", (0, -3.85, 3.45), (48, 0.35, 1.1))}
      </link>
    </model>

    <model name="bridge_piers">
      <static>true</static>
      <link name="pier_link">
        {box_visual("pier_left", (30, 17, 3.8), (3.2, 3.2, 7.6), (0.48, 0.50, 0.50, 1.0))}
        {box_visual("pier_right", (70, 17, 3.8), (3.2, 3.2, 7.6), (0.48, 0.50, 0.50, 1.0))}
        {pier_details}
        {box_collision("pier_left_collision", (30, 17, 3.8), (3.2, 3.2, 7.6))}
        {box_collision("pier_right_collision", (70, 17, 3.8), (3.2, 3.2, 7.6))}
        {box_collision("pier_cap_left_collision", (30, 17, 7.95), (5.8, 4.8, 0.7))}
        {box_collision("pier_cap_right_collision", (70, 17, 7.95), (5.8, 4.8, 0.7))}
      </link>
    </model>

    {uav_model}
    {guidance_line_models}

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

    <model name="uav_camera_waypoints">
      <static>true</static>
      <link name="waypoint_marker_link">
        {waypoint_markers}
      </link>
    </model>

  </world>
</sdf>
"""


def format_gui_camera_look_at(
    camera: tuple[float, float, float],
    target: tuple[float, float, float],
) -> str:
    cam_x, cam_y, cam_z = camera
    target_x, target_y, target_z = target
    dx = target_x - cam_x
    dy = target_y - cam_y
    dz = target_z - cam_z
    yaw = math.atan2(dy, dx)
    pitch = math.atan2(-dz, math.hypot(dx, dy))
    return f"{cam_x:.3f} {cam_y:.3f} {cam_z:.3f} 0 {pitch:.4f} {yaw:.4f}"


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


def build_bridge_detail_visuals() -> str:
    visuals: list[str] = [
        box_visual("bridge_expansion_joint_west", (-22.5, 0, 3.02), (0.18, 6.7, 0.055), (0.035, 0.035, 0.035, 1.0)),
        box_visual("bridge_expansion_joint_east", (22.5, 0, 3.02), (0.18, 6.7, 0.055), (0.035, 0.035, 0.035, 1.0)),
        box_visual("bridge_center_lane_mark", (0, 0, 3.04), (40.0, 0.12, 0.035), (0.96, 0.92, 0.58, 0.72)),
        box_visual("box_girder_bottom_flange", (0, 0, -0.72), (42.0, 4.2, 0.22), (0.34, 0.37, 0.39, 1.0)),
    ]
    for index, x in enumerate((-18, -12, -6, 0, 6, 12, 18), start=1):
        visuals.append(
            box_visual(
                f"box_girder_web_stiffener_{index:02d}",
                (x, -1.78, 0.85),
                (0.16, 0.16, 2.55),
                (0.30, 0.33, 0.35, 1.0),
            )
        )
    for index, x in enumerate((-21, -15, -9, -3, 3, 9, 15, 21), start=1):
        visuals.append(
            box_visual(
                f"left_railing_post_{index:02d}",
                (x, 3.85, 3.05),
                (0.18, 0.42, 0.95),
                (0.16, 0.18, 0.20, 1.0),
            )
        )
        visuals.append(
            box_visual(
                f"right_railing_post_{index:02d}",
                (x, -3.85, 3.05),
                (0.18, 0.42, 0.95),
                (0.16, 0.18, 0.20, 1.0),
            )
        )
    return "\n        ".join(visuals)


def build_pier_detail_visuals() -> str:
    visuals: list[str] = []
    for pier_name, x in (("left", 30.0), ("right", 70.0)):
        visuals.extend(
            [
                box_visual(
                    f"pier_cap_{pier_name}",
                    (x, 17, 7.95),
                    (5.8, 4.8, 0.7),
                    (0.42, 0.45, 0.46, 1.0),
                ),
                box_visual(
                    f"bearing_pad_{pier_name}_north",
                    (x - 0.95, 18.15, 8.42),
                    (0.85, 0.58, 0.18),
                    (0.045, 0.050, 0.055, 1.0),
                ),
                box_visual(
                    f"bearing_pad_{pier_name}_south",
                    (x + 0.95, 15.85, 8.42),
                    (0.85, 0.58, 0.18),
                    (0.045, 0.050, 0.055, 1.0),
                ),
                box_visual(
                    f"pier_crack_reference_{pier_name}",
                    (x, 15.34, 4.9),
                    (0.09, 0.045, 2.1),
                    (0.06, 0.025, 0.025, 1.0),
                ),
            ]
        )
    return "\n        ".join(visuals)


def build_px4_uav_include() -> str:
    return """<include>
      <uri>model://iris_inspection_camera</uri>
      <name>iris_inspection_camera</name>
      <pose>7.000 7.000 0.060 0 0 0</pose>
    </include>"""


def build_guidance_line_models(segment_count: int = 8) -> str:
    models: list[str] = []
    for index in range(1, segment_count + 1):
        models.append(f"""<model name="guidance_line_segment_{index:02d}">
      <static>false</static>
      <pose>{float(index):.3f} 0.000 -50.000 0 0 0</pose>
      <link name="guidance_line_link_{index:02d}">
        <gravity>false</gravity>
        <kinematic>true</kinematic>
        <visual name="guidance_line_visual_{index:02d}">
          <geometry><box><size>1.100 0.055 0.055</size></box></geometry>
          <material>
            <ambient>0.040 0.720 0.920 0.920</ambient>
            <diffuse>0.080 0.820 1.000 0.920</diffuse>
            <emissive>0.040 0.550 0.900 0.850</emissive>
          </material>
        </visual>
      </link>
    </model>""")
    return "\n    ".join(models)


def build_uav_model() -> str:
    arm_color = (0.045, 0.055, 0.065, 1.0)
    rotor_color = (0.08, 0.22, 0.42, 0.42)
    motor_color = (0.03, 0.035, 0.04, 1.0)
    fov_color = (0.15, 0.82, 0.95, 0.36)
    return f"""<model name="inspection_uav">
      <static>false</static>
      <pose>7.000 7.000 0.350 0 0 0</pose>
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


def bridge_crack_layouts() -> list[dict[str, object]]:
    deck_minor_paths = (
        {
            "points": (
                (-0.75, -0.10),
                (-0.42, -0.05),
                (-0.18, -0.16),
                (0.10, -0.08),
                (0.36, -0.18),
            ),
            "widths": (0.018, 0.020, 0.018, 0.022),
        },
        {
            "points": ((-0.18, -0.16), (-0.02, 0.06), (0.16, 0.12)),
            "widths": (0.016, 0.018),
        },
        {
            "points": ((0.16, -0.12), (0.34, 0.02)),
            "widths": (0.016,),
        },
    )
    web_major_paths = (
        {
            "points": (
                (-1.60, 0.36),
                (-1.10, 0.08),
                (-0.50, 0.18),
                (0.05, -0.12),
                (0.58, -0.05),
                (1.18, -0.42),
            ),
            "widths": (0.050, 0.055, 0.060, 0.052, 0.048),
        },
        {
            "points": ((0.05, -0.12), (0.36, 0.32), (0.72, 0.58)),
            "widths": (0.042, 0.036),
        },
        {
            "points": ((-0.50, 0.18), (-0.18, -0.34), (0.12, -0.48)),
            "widths": (0.034, 0.030),
        },
        {
            "points": ((0.58, -0.05), (0.92, 0.18), (1.28, 0.24)),
            "widths": (0.028, 0.026),
        },
    )
    web_through_support_paths = (
        {
            "points": (
                (-1.55, 0.24),
                (-1.02, 0.02),
                (-0.45, 0.10),
                (-0.12, -0.06),
            ),
            "widths": (0.038, 0.042, 0.040),
            "occlusion_role": "before_support",
        },
        {
            "points": (
                (0.18, -0.04),
                (0.55, 0.00),
                (0.96, -0.18),
                (1.40, -0.38),
            ),
            "widths": (0.040, 0.044, 0.038),
            "occlusion_role": "after_support",
        },
        {
            "points": ((0.22, -0.02), (0.48, 0.42), (0.82, 0.65)),
            "widths": (0.030, 0.026),
            "occlusion_role": "after_support",
        },
        {
            "points": ((-0.62, 0.07), (-0.38, -0.32)),
            "widths": (0.024,),
            "occlusion_role": "before_support",
        },
    )
    web_mixed_paths = (
        {
            "points": (
                (-1.25, 0.25),
                (-0.85, 0.05),
                (-0.35, 0.12),
                (0.10, -0.06),
                (0.58, -0.02),
                (1.05, -0.25),
            ),
            "widths": (0.034, 0.038, 0.042, 0.040, 0.036),
        },
        {
            "points": ((0.10, -0.06), (0.32, 0.30), (0.58, 0.48)),
            "widths": (0.026, 0.022),
        },
        {
            "points": ((-0.85, 0.05), (-0.62, -0.18)),
            "widths": (0.020,),
        },
    )
    layouts = [
        {
            "target_id": "桥面特征点",
            "surface": "deck",
            "center": (35.0, 17.0, 11.56),
            "damage_type": "minor_hairline",
            "segments": _surface_segments_from_paths(
                center=(35.0, 17.0, 11.56),
                surface="deck",
                paths=deck_minor_paths,
            ),
        },
        {
            "target_id": "桥侧特征点1",
            "surface": "web",
            "center": (35.0, 15.27, 9.60),
            "damage_type": "major_branching",
            "segments": _surface_segments_from_paths(
                center=(35.0, 15.27, 9.60),
                surface="web",
                paths=web_major_paths,
            ),
        },
        {
            "target_id": "桥侧特征点2",
            "surface": "web",
            "center": (50.0, 15.27, 9.60),
            "damage_type": "through_support",
            "segments": _surface_segments_from_paths(
                center=(50.0, 15.27, 9.60),
                surface="web",
                paths=web_through_support_paths,
            ),
        },
        {
            "target_id": "桥侧特征点3",
            "surface": "web",
            "center": (65.0, 15.27, 9.60),
            "damage_type": "mixed_branching",
            "segments": _surface_segments_from_paths(
                center=(65.0, 15.27, 9.60),
                surface="web",
                paths=web_mixed_paths,
            ),
        },
    ]
    return layouts


def _surface_segments_from_paths(
    center: tuple[float, float, float],
    surface: str,
    paths: tuple[dict[str, object], ...],
) -> list[dict[str, object]]:
    segments: list[dict[str, object]] = []
    for path in paths:
        points = tuple(path["points"])
        widths = tuple(float(width) for width in path["widths"])
        occlusion_role = path.get("occlusion_role", "")
        for index, (start_2d, end_2d) in enumerate(zip(points[:-1], points[1:])):
            if surface == "deck":
                start = (
                    center[0] + start_2d[0],
                    center[1] + start_2d[1],
                    center[2],
                )
                end = (
                    center[0] + end_2d[0],
                    center[1] + end_2d[1],
                    center[2],
                )
            else:
                start = (
                    center[0] + start_2d[0],
                    center[1],
                    center[2] + start_2d[1],
                )
                end = (
                    center[0] + end_2d[0],
                    center[1],
                    center[2] + end_2d[1],
                )
            segment = {
                "start": start,
                "end": end,
                "width": widths[index % len(widths)],
            }
            if occlusion_role:
                segment["occlusion_role"] = occlusion_role
            segments.append(segment)
    return segments


def build_bridge_crack_visuals() -> str:
    visuals: list[str] = []
    for layout_index, layout in enumerate(bridge_crack_layouts(), start=1):
        for segment_index, segment in enumerate(
            layout["segments"],
            start=1,
        ):
            visuals.append(
                build_crack_segment_visual(
                    layout_index=layout_index,
                    segment_index=segment_index,
                    surface=str(layout["surface"]),
                    segment=segment,
                )
            )
    return "\n        ".join(visuals)


def build_crack_segment_visual(
    layout_index: int,
    segment_index: int,
    surface: str,
    segment: dict[str, object],
) -> str:
    start = tuple(float(value) for value in segment["start"])
    end = tuple(float(value) for value in segment["end"])
    width = float(segment["width"])
    midpoint = tuple((a + b) / 2.0 for a, b in zip(start, end))
    dx = end[0] - start[0]
    name_prefix = "bridge_deck_crack" if surface == "deck" else "bridge_web_crack"
    if surface == "deck":
        dy = end[1] - start[1]
        length = math.hypot(dx, dy)
        rpy = (0.0, 0.0, math.atan2(dy, dx))
        size = (length, width, 0.012)
    else:
        dz = end[2] - start[2]
        length = math.hypot(dx, dz)
        rpy = (0.0, -math.atan2(dz, dx), 0.0)
        size = (length, 0.012, width)
    return box_visual_rpy(
        f"{name_prefix}_{layout_index:02d}_segment_{segment_index:02d}",
        midpoint,
        rpy,
        size,
        (0.030, 0.025, 0.022, 1.0),
    )


def build_waypoint_marker(index: int, waypoint: dict[str, object]) -> str:
    x = float(waypoint.get("x_world", 0.0))
    y = float(waypoint.get("y_world", 0.0))
    z = float(waypoint.get("z_world", 1.0))
    display_z = z + 0.18
    role = str(waypoint.get("role", "inspection"))
    color = {
        "ground_start": "0.05 0.80 0.20 0.90",
        "ground_end": "0.85 0.02 0.02 0.92",
    }.get(role, "0.20 0.20 0.20 0.45")
    marker_name = {
        "ground_start": "ground_start_marker",
        "ground_end": "ground_end_marker",
    }.get(role, f"endpoint_{index:03d}_marker")
    return f"""<visual name="{marker_name}">
          <pose>{x:.3f} {y:.3f} {display_z:.3f} 0 0 0</pose>
          <geometry><sphere><radius>0.180</radius></sphere></geometry>
          <material><ambient>{color}</ambient><diffuse>{color}</diffuse></material>
        </visual>"""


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
        ),
    ])
'''


def build_notes(
    project_root: Path,
    waypoint_json: Path,
    world_path: Path,
    px4_world_path: Path,
    launch_path: Path,
    crack_count: int,
    waypoint_count: int,
) -> str:
    return f"""# Gazebo 大跨桥梁巡检场景

本场景面向 `v0.6.0` 演示净化方向。几何对象与 `inspection_waypoints_3d.json` 的 Gazebo ENU 坐标约定对齐，同时保留 fallback `inspection_uav` 与 PX4 `iris_inspection_camera` 两种 world 的差异。

## 输入

```text
{display_path(waypoint_json, project_root)}
```

## 输出

```text
{display_path(world_path, project_root)}
{display_path(px4_world_path, project_root)}
{display_path(launch_path, project_root)}
```

两种 world 的无人机来源不同：

- fallback world `bridge_inspection.world` 含 inspection_uav 自建模型，以及其自带的相机与 FOV rays。
- PX4 world `bridge_inspection_px4.world` 不包含 `inspection_uav`，而是 include `iris_inspection_camera`，由 PX4 SITL 提供飞行动力学与固定下倾机载相机模型。

## 场景内容

- `long_span_bridge`：简化桥面板、箱梁、护栏、护栏立柱、伸缩缝、中心标线、箱梁底板和腹板加劲肋。
- `bridge_piers`：两个简化桥墩，包含墩顶盖梁、支座垫块和墩身裂缝参考线。
- `bridge_crack_decals`：由桥梁 inspection 航点生成的裂缝 decal，占位数量 `{crack_count}`。
- `uav_camera_waypoints`：仅保留 `{waypoint_count}` 个地面端点标记，即绿色起点和红色终点；takeoff、普通巡检航点、goal approach 与 landing 不再显示 marker 或 label。
- `guidance_line_segment_01` 至 `guidance_line_segment_08`：无碰撞体的动态青色引导线段，由显示节点实时排列在无人机当前位置与当前追踪位置之间。
- `bridge_inspection_targets`：桥梁被检部位标记，包括桥面板、箱梁腹板、墩顶支座区和桥墩柱身。
- `inspection_uav`：四旋翼巡检机占位模型，包含机身、四个斜臂、电机、旋翼盘、起落架、前置云台相机和相机 FOV 射线。
- `inspection_overview_camera`：Gazebo 初始 GUI 视角，默认从桥梁前侧斜上方观察，便于启动后直接看到桥梁、航点、无人机和飞行方向。

旧版粗大蓝色静态路线柱 `transit_route_segments`、固定路线预览 `inspection_route_preview`、橙色导航球 `nav_carrot` 和静态视线 `inspection_sight_lines` 均已关闭，以减少画面杂乱和相机遮挡。当前只显示从无人机指向控制器当前 Carrot 的动态青色引导线。fallback `inspection_uav` 自身的 FOV rays 属于机体表达，继续保留。

PX4 SITL 中 Carrot topic 与无人机 odometry 都使用以出生点为原点的本地 NED。`bridge_px4_sitl.launch.py` 为 visualizer 配置 `origin_ned=[7.0, 7.0, -0.06]`，先恢复世界 NED 再转换为 Gazebo ENU；fallback launch 使用零原点。PX4 `iris` 机体碰撞盒最低点约为机体中心下方 `0.055m`，因此 PX4 world 的出生高度使用 `0.06m`，避免从 `0.35m` 自由落体撞地导致预检速度估计和加速度偏置不稳定。任一输入无效或超时后，所有线段会移到地面以下隐藏。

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

说明：当前 world 仍是轻量几何体，目标是先对齐路径、航点、桥梁构件、无人机外形、相机视场和演示初始视角。下一步可继续细化桥梁构件、裂缝贴图、相机云台姿态和更真实的飞行动力学。
"""


def display_path(path: Path, project_root: Path) -> str:
    try:
        return path.relative_to(project_root).as_posix()
    except ValueError:
        return str(path)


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
