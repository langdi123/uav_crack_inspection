"""Back-project crack mask pixels onto simplified 3D inspection planes."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

import numpy as np


@dataclass(frozen=True)
class CameraIntrinsics:
    width: int
    height: int
    fx: float
    fy: float
    cx: float
    cy: float

    @classmethod
    def from_fov(cls, width: int, height: int, horizontal_fov_deg: float = 68.0, vertical_fov_deg: float = 42.0) -> "CameraIntrinsics":
        fx = (width / 2.0) / math.tan(math.radians(horizontal_fov_deg) / 2.0)
        fy = (height / 2.0) / math.tan(math.radians(vertical_fov_deg) / 2.0)
        return cls(width=width, height=height, fx=fx, fy=fy, cx=(width - 1) / 2.0, cy=(height - 1) / 2.0)


@dataclass(frozen=True)
class InspectionPlane:
    name: str
    point: tuple[float, float, float]
    normal: tuple[float, float, float]


@dataclass(frozen=True)
class ProjectedCrackPoint:
    waypoint_id: str
    stamp_ns: str
    pixel_u: float
    pixel_v: float
    x_world: float
    y_world: float
    z_world: float
    plane_name: str
    severity_level: str


DEFAULT_BRIDGE_PLANE = InspectionPlane(
    name="box_girder_web",
    point=(58.0, 17.0, 12.0),
    normal=(-1.0, 0.0, 0.0),
)


def ned_to_world_enu(position_ned: tuple[float, float, float]) -> tuple[float, float, float]:
    x_ned, y_ned, z_ned = position_ned
    return y_ned, x_ned, -z_ned


def project_pixel_to_plane(
    pixel: tuple[float, float],
    intrinsics: CameraIntrinsics,
    camera_position_world: tuple[float, float, float],
    camera_quaternion_wxyz: tuple[float, float, float, float],
    plane: InspectionPlane = DEFAULT_BRIDGE_PLANE,
) -> tuple[float, float, float] | None:
    ray_world = pixel_to_world_ray(pixel, intrinsics, camera_quaternion_wxyz)
    origin = np.asarray(camera_position_world, dtype=np.float64)
    plane_point = np.asarray(plane.point, dtype=np.float64)
    plane_normal = normalize(np.asarray(plane.normal, dtype=np.float64))
    denominator = float(np.dot(ray_world, plane_normal))
    if abs(denominator) < 1e-9:
        return None
    distance = float(np.dot(plane_point - origin, plane_normal) / denominator)
    if distance <= 0:
        return None
    point = origin + ray_world * distance
    return float(point[0]), float(point[1]), float(point[2])


def pixel_to_world_ray(
    pixel: tuple[float, float],
    intrinsics: CameraIntrinsics,
    camera_quaternion_wxyz: tuple[float, float, float, float],
) -> np.ndarray:
    u, v = pixel
    x_camera = (u - intrinsics.cx) / intrinsics.fx
    y_camera = (v - intrinsics.cy) / intrinsics.fy
    base_ray_world = normalize(np.asarray([1.0, -x_camera, -y_camera], dtype=np.float64))
    return normalize(rotate_vector_by_quaternion(base_ray_world, camera_quaternion_wxyz))


def project_mask_pixels_to_plane(
    pixels: Iterable[tuple[int, int]],
    waypoint_id: str,
    stamp_ns: str,
    position_ned: tuple[float, float, float],
    quaternion_wxyz: tuple[float, float, float, float],
    intrinsics: CameraIntrinsics,
    plane: InspectionPlane = DEFAULT_BRIDGE_PLANE,
    severity_level: str = "",
) -> list[ProjectedCrackPoint]:
    camera_position = ned_to_world_enu(position_ned)
    projected: list[ProjectedCrackPoint] = []
    for u, v in pixels:
        point = project_pixel_to_plane(
            pixel=(float(u), float(v)),
            intrinsics=intrinsics,
            camera_position_world=camera_position,
            camera_quaternion_wxyz=quaternion_wxyz,
            plane=plane,
        )
        if point is None:
            continue
        projected.append(
            ProjectedCrackPoint(
                waypoint_id=waypoint_id,
                stamp_ns=stamp_ns,
                pixel_u=float(u),
                pixel_v=float(v),
                x_world=point[0],
                y_world=point[1],
                z_world=point[2],
                plane_name=plane.name,
                severity_level=severity_level,
            )
        )
    return projected


def sample_binary_pixels(mask: np.ndarray, max_points: int = 500) -> list[tuple[int, int]]:
    ys, xs = np.nonzero(mask > 0)
    if len(xs) == 0:
        return []
    if len(xs) <= max_points:
        indices = range(len(xs))
    else:
        indices = np.linspace(0, len(xs) - 1, max_points, dtype=int)
    return [(int(xs[index]), int(ys[index])) for index in indices]


def rotate_vector_by_quaternion(vector: np.ndarray, quaternion_wxyz: tuple[float, float, float, float]) -> np.ndarray:
    w, x, y, z = normalize_quaternion(quaternion_wxyz)
    q_vec = np.asarray([x, y, z], dtype=np.float64)
    uv = np.cross(q_vec, vector)
    uuv = np.cross(q_vec, uv)
    return vector + 2.0 * (w * uv + uuv)


def normalize_quaternion(quaternion_wxyz: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    values = np.asarray(quaternion_wxyz, dtype=np.float64)
    norm = float(np.linalg.norm(values))
    if norm == 0:
        return 1.0, 0.0, 0.0, 0.0
    values = values / norm
    return float(values[0]), float(values[1]), float(values[2]), float(values[3])


def normalize(vector: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    if norm == 0:
        raise ValueError("cannot normalize a zero-length vector")
    return vector / norm
