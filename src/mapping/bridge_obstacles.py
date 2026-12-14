"""Shared bridge collision geometry in Gazebo ENU coordinates."""

from __future__ import annotations

from dataclasses import dataclass


UAV_COLLISION_RADIUS_M = 0.55
OPERATIONAL_CLEARANCE_M = 1.0
BRIDGE_CLEARANCE_M = UAV_COLLISION_RADIUS_M + OPERATIONAL_CLEARANCE_M


@dataclass(frozen=True)
class AxisAlignedBox:
    name: str
    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float

    @property
    def center(self) -> tuple[float, float, float]:
        return (
            (self.min_x + self.max_x) / 2.0,
            (self.min_y + self.max_y) / 2.0,
            (self.min_z + self.max_z) / 2.0,
        )

    @property
    def size(self) -> tuple[float, float, float]:
        return (
            self.max_x - self.min_x,
            self.max_y - self.min_y,
            self.max_z - self.min_z,
        )


def bridge_obstacle_boxes() -> list[AxisAlignedBox]:
    """Return the major occupied bridge volumes rendered in the Gazebo world."""
    return [
        AxisAlignedBox("bridge_deck_slab", 26.0, 13.5, 10.85, 74.0, 20.5, 11.55),
        AxisAlignedBox("box_girder", 30.0, 15.3, 8.0, 70.0, 18.7, 10.8),
        AxisAlignedBox("left_railing", 26.0, 20.675, 11.5, 74.0, 21.025, 12.6),
        AxisAlignedBox("right_railing", 26.0, 12.975, 11.5, 74.0, 13.325, 12.6),
        AxisAlignedBox("pier_left", 28.4, 15.4, 0.0, 31.6, 18.6, 7.6),
        AxisAlignedBox("pier_right", 68.4, 15.4, 0.0, 71.6, 18.6, 7.6),
        AxisAlignedBox("pier_cap_left", 27.1, 14.6, 7.6, 32.9, 19.4, 8.3),
        AxisAlignedBox("pier_cap_right", 67.1, 14.6, 7.6, 72.9, 19.4, 8.3),
    ]


def inflate_box(box: AxisAlignedBox, margin: float) -> AxisAlignedBox:
    return AxisAlignedBox(
        name=box.name,
        min_x=box.min_x - margin,
        min_y=box.min_y - margin,
        min_z=box.min_z - margin,
        max_x=box.max_x + margin,
        max_y=box.max_y + margin,
        max_z=box.max_z + margin,
    )


def inflated_bridge_obstacles(clearance_m: float = BRIDGE_CLEARANCE_M) -> list[AxisAlignedBox]:
    return [inflate_box(box, clearance_m) for box in bridge_obstacle_boxes()]


def point_inside_box(point: tuple[float, float, float], box: AxisAlignedBox) -> bool:
    x, y, z = point
    return (
        box.min_x <= x <= box.max_x
        and box.min_y <= y <= box.max_y
        and box.min_z <= z <= box.max_z
    )


def segment_intersects_box(
    start: tuple[float, float, float],
    end: tuple[float, float, float],
    box: AxisAlignedBox,
) -> bool:
    """Return whether a closed line segment intersects an axis-aligned box."""
    interval_min = 0.0
    interval_max = 1.0

    for start_value, end_value, box_min, box_max in zip(
        start,
        end,
        (box.min_x, box.min_y, box.min_z),
        (box.max_x, box.max_y, box.max_z),
    ):
        delta = end_value - start_value
        if abs(delta) < 1e-12:
            if start_value < box_min or start_value > box_max:
                return False
            continue

        enter = (box_min - start_value) / delta
        exit_ = (box_max - start_value) / delta
        if enter > exit_:
            enter, exit_ = exit_, enter
        interval_min = max(interval_min, enter)
        interval_max = min(interval_max, exit_)
        if interval_min > interval_max:
            return False

    return True
