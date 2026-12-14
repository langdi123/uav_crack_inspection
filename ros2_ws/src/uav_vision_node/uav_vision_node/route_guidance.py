from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass
from typing import Iterable, TypeAlias


Point3: TypeAlias = tuple[float, float, float]
Point3Like: TypeAlias = Iterable[float]


@dataclass(frozen=True)
class RouteProjection:
    point: Point3
    progress_m: float
    distance_m: float
    segment_index: int


@dataclass(frozen=True)
class AxisAlignedBox:
    name: str
    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float

    def __post_init__(self) -> None:
        coordinate_names = ("min_x", "min_y", "min_z", "max_x", "max_y", "max_z")
        for coordinate_name in coordinate_names:
            coordinate = _finite_float(getattr(self, coordinate_name), coordinate_name)
            object.__setattr__(self, coordinate_name, coordinate)
        if self.min_x > self.max_x or self.min_y > self.max_y or self.min_z > self.max_z:
            raise ValueError("AxisAlignedBox minimum bounds must not exceed maximum bounds")


@dataclass(frozen=True)
class GuidanceTarget:
    position: Point3
    yaw_rad: float
    route_progress_m: float
    carrot_progress_m: float
    lookahead_m: float
    cross_track_error_m: float
    safety_limited: bool = False


def _point3(value: Point3Like, label: str) -> Point3:
    try:
        coordinates = tuple(float(coordinate) for coordinate in value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must contain exactly three finite coordinates") from error
    if len(coordinates) != 3 or not all(math.isfinite(coordinate) for coordinate in coordinates):
        raise ValueError(f"{label} must contain exactly three finite coordinates")
    return coordinates


def _finite_float(value: float, label: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must be finite") from error
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite")
    return result


def distance(first: Point3Like, second: Point3Like) -> float:
    return math.dist(_point3(first, "first point"), _point3(second, "second point"))


def interpolate(start: Point3Like, end: Point3Like, ratio: float) -> Point3:
    start_point = _point3(start, "start point")
    end_point = _point3(end, "end point")
    interpolation_ratio = _finite_float(ratio, "ratio")
    return tuple(
        start_coordinate + interpolation_ratio * (end_coordinate - start_coordinate)
        for start_coordinate, end_coordinate in zip(start_point, end_point)
    )


def heading(start: Point3Like, end: Point3Like) -> float:
    start_point = _point3(start, "start point")
    end_point = _point3(end, "end point")
    return math.atan2(end_point[1] - start_point[1], end_point[0] - start_point[0])


def wrapped_angle(angle_rad: float) -> float:
    angle = _finite_float(angle_rad, "angle_rad")
    wrapped = (angle + math.pi) % (2.0 * math.pi) - math.pi
    return math.pi if wrapped <= -math.pi else wrapped


def point_inside_box(point: Point3Like, box: AxisAlignedBox) -> bool:
    x, y, z = _point3(point, "point")
    return (
        box.min_x <= x <= box.max_x
        and box.min_y <= y <= box.max_y
        and box.min_z <= z <= box.max_z
    )


def segment_intersects_box(
    start: Point3Like,
    end: Point3Like,
    box: AxisAlignedBox,
) -> bool:
    start_point = _point3(start, "start point")
    end_point = _point3(end, "end point")
    t_min = 0.0
    t_max = 1.0
    bounds = (
        (box.min_x, box.max_x),
        (box.min_y, box.max_y),
        (box.min_z, box.max_z),
    )
    for start_coordinate, end_coordinate, (minimum, maximum) in zip(
        start_point,
        end_point,
        bounds,
    ):
        delta = end_coordinate - start_coordinate
        if delta == 0.0:
            if start_coordinate < minimum or start_coordinate > maximum:
                return False
            continue
        entry = (minimum - start_coordinate) / delta
        exit_ = (maximum - start_coordinate) / delta
        if entry > exit_:
            entry, exit_ = exit_, entry
        t_min = max(t_min, entry)
        t_max = min(t_max, exit_)
        if t_min > t_max:
            return False
    return True


class PolylineRoute:
    def __init__(self, points: Iterable[Point3Like]) -> None:
        cleaned_points: list[Point3] = []
        for index, point in enumerate(points):
            normalized = _point3(point, f"point {index}")
            if not cleaned_points or distance(normalized, cleaned_points[-1]) > 0.0:
                cleaned_points.append(normalized)

        if len(cleaned_points) < 2:
            raise ValueError("PolylineRoute requires at least two distinct points")

        self.points = tuple(cleaned_points)
        cumulative_lengths = [0.0]
        for start, end in zip(self.points, self.points[1:]):
            segment_length = distance(start, end)
            if segment_length <= 0.0 or not math.isfinite(segment_length):
                raise ValueError("Route segments must have positive finite length")
            cumulative_length = cumulative_lengths[-1] + segment_length
            if not math.isfinite(cumulative_length):
                raise ValueError("Route length must be finite")
            if cumulative_length <= cumulative_lengths[-1]:
                raise ValueError("Route cumulative lengths must be strictly increasing")
            cumulative_lengths.append(cumulative_length)
        self.cumulative_lengths = tuple(cumulative_lengths)
        self.total_length = self.cumulative_lengths[-1]

    def sample(self, progress_m: float) -> Point3:
        progress = max(0.0, min(_finite_float(progress_m, "progress_m"), self.total_length))
        if progress == self.total_length:
            return self.points[-1]

        segment_index = self._segment_index(progress)
        segment_start = self.cumulative_lengths[segment_index]
        segment_length = self.cumulative_lengths[segment_index + 1] - segment_start
        ratio = (progress - segment_start) / segment_length
        return interpolate(self.points[segment_index], self.points[segment_index + 1], ratio)

    def breakpoints_between(
        self,
        start_progress_m: float,
        end_progress_m: float,
    ) -> tuple[float, ...]:
        start = max(
            0.0,
            min(_finite_float(start_progress_m, "start_progress_m"), self.total_length),
        )
        end = max(
            0.0,
            min(_finite_float(end_progress_m, "end_progress_m"), self.total_length),
        )
        if end < start:
            raise ValueError("end_progress_m must not be less than start_progress_m")
        if end == start:
            return (start,)
        internal = (
            progress
            for progress in self.cumulative_lengths[1:-1]
            if start < progress < end
        )
        return (start, *internal, end)

    def project(
        self,
        point: Point3Like,
        minimum_progress_m: float = 0.0,
        maximum_progress_m: float | None = None,
    ) -> RouteProjection:
        query_point = _point3(point, "point")
        minimum = _finite_float(minimum_progress_m, "minimum_progress_m")
        lower = max(0.0, min(minimum, self.total_length))
        requested_upper = (
            self.total_length
            if maximum_progress_m is None
            else _finite_float(maximum_progress_m, "maximum_progress_m")
        )
        upper = max(lower, min(requested_upper, self.total_length))

        best_projection: RouteProjection | None = None
        for loop_index, (start, end) in enumerate(zip(self.points, self.points[1:])):
            segment_start = self.cumulative_lengths[loop_index]
            segment_end = self.cumulative_lengths[loop_index + 1]
            if segment_end < lower or segment_start > upper:
                continue

            direction = tuple(
                end_coordinate - start_coordinate
                for start_coordinate, end_coordinate in zip(start, end)
            )
            segment_length = distance(start, end)
            if segment_length <= 0.0 or not math.isfinite(segment_length):
                raise ValueError("Route segments must have positive finite length")
            unit_direction = tuple(coordinate / segment_length for coordinate in direction)
            offset = tuple(
                point_coordinate - start_coordinate
                for point_coordinate, start_coordinate in zip(query_point, start)
            )
            along = sum(a * b for a, b in zip(offset, unit_direction))
            ratio = max(0.0, min(along / segment_length, 1.0))
            progress = segment_start + ratio * (segment_end - segment_start)
            progress = max(lower, min(progress, upper))
            projected_point = self.sample(progress)
            projected_distance = distance(query_point, projected_point)

            candidate = RouteProjection(
                point=projected_point,
                progress_m=progress,
                distance_m=projected_distance,
                segment_index=self._segment_index(progress),
            )
            if best_projection is None or candidate.distance_m < best_projection.distance_m:
                best_projection = candidate

        if best_projection is None:
            raise RuntimeError("Route projection window does not intersect the route")
        return best_projection

    def _segment_index(self, progress_m: float) -> int:
        if progress_m >= self.total_length:
            return len(self.points) - 2
        return bisect_right(self.cumulative_lengths, progress_m) - 1


class CarrotController:
    def __init__(
        self,
        route: PolylineRoute,
        *,
        base_lookahead_m: float = 4.0,
        minimum_lookahead_m: float = 1.0,
        maximum_lookahead_m: float = 8.0,
        speed_gain: float = 0.5,
        curvature_gain: float = 0.75,
        curvature_sample_m: float = 3.0,
        projection_backtrack_m: float = 5.0,
        projection_forward_m: float = 50.0,
        obstacles: Iterable[AxisAlignedBox] = (),
        safe_sample_step_m: float = 0.25,
    ) -> None:
        self.route = route
        self.base_lookahead_m = self._nonnegative(base_lookahead_m, "base_lookahead_m")
        self.minimum_lookahead_m = _finite_float(
            minimum_lookahead_m,
            "minimum_lookahead_m",
        )
        self.maximum_lookahead_m = _finite_float(
            maximum_lookahead_m,
            "maximum_lookahead_m",
        )
        if self.minimum_lookahead_m <= 0.0:
            raise ValueError("minimum_lookahead_m must be positive")
        if self.maximum_lookahead_m < self.minimum_lookahead_m:
            raise ValueError("maximum_lookahead_m must be at least minimum_lookahead_m")

        self.speed_gain = self._nonnegative(speed_gain, "speed_gain")
        self.curvature_gain = self._nonnegative(curvature_gain, "curvature_gain")
        self.curvature_sample_m = self._nonnegative(
            curvature_sample_m,
            "curvature_sample_m",
        )
        self.projection_backtrack_m = self._nonnegative(
            projection_backtrack_m,
            "projection_backtrack_m",
        )
        self.projection_forward_m = self._nonnegative(
            projection_forward_m,
            "projection_forward_m",
        )
        self.obstacles = tuple(obstacles)
        self.safe_sample_step_m = _finite_float(
            safe_sample_step_m,
            "safe_sample_step_m",
        )
        if self.safe_sample_step_m <= 0.0:
            raise ValueError("safe_sample_step_m must be positive")
        self._route_progress_m = 0.0
        self._last_position: Point3 | None = None
        self._initialized = False

    def update(self, position: Point3Like, speed_m_s: float) -> GuidanceTarget:
        query_position = _point3(position, "position")
        speed = max(0.0, _finite_float(speed_m_s, "speed_m_s"))

        movement = (
            0.0
            if self._last_position is None
            else distance(self._last_position, query_position)
        )
        minimum_progress = max(0.0, self._route_progress_m - self.projection_backtrack_m)
        maximum_progress = min(
            self.route.total_length,
            self._route_progress_m + self.projection_forward_m + movement,
        )
        maximum_progress = max(minimum_progress, maximum_progress)
        local_projection = self.route.project(
            query_position,
            minimum_progress_m=minimum_progress,
            maximum_progress_m=maximum_progress,
        )
        projection = local_projection
        if not self._initialized:
            relocalization_threshold = max(
                self.maximum_lookahead_m,
                self.projection_forward_m,
            )
            if local_projection.distance_m >= relocalization_threshold:
                projection = self.route.project(
                    query_position,
                    minimum_progress_m=minimum_progress,
                    maximum_progress_m=self.route.total_length,
                )

        self._route_progress_m = max(self._route_progress_m, projection.progress_m)
        self._last_position = query_position
        self._initialized = True

        lookahead = self.base_lookahead_m + self.speed_gain * speed
        turn_angle = self._turn_angle_ahead(self._route_progress_m)
        lookahead -= self.curvature_gain * turn_angle
        lookahead = max(
            self.minimum_lookahead_m,
            min(lookahead, self.maximum_lookahead_m),
        )

        requested_carrot_progress = min(
            self.route.total_length,
            self._route_progress_m + lookahead,
        )
        carrot_progress, safety_limited = self._safe_carrot_progress(
            self._route_progress_m,
            requested_carrot_progress,
        )
        carrot_position = self.route.sample(carrot_progress)
        yaw = self._carrot_yaw(carrot_progress, lookahead)
        return GuidanceTarget(
            position=carrot_position,
            yaw_rad=yaw,
            route_progress_m=self._route_progress_m,
            carrot_progress_m=carrot_progress,
            lookahead_m=lookahead,
            cross_track_error_m=projection.distance_m,
            safety_limited=safety_limited,
        )

    def _safe_carrot_progress(
        self,
        route_progress_m: float,
        requested_progress_m: float,
    ) -> tuple[float, bool]:
        if not self.obstacles:
            return requested_progress_m, False

        current_progress = route_progress_m
        current_point = self.route.sample(current_progress)
        if any(point_inside_box(current_point, obstacle) for obstacle in self.obstacles):
            return route_progress_m, True

        while current_progress < requested_progress_m:
            next_progress = self._next_safe_sample_progress(
                current_progress,
                requested_progress_m,
            )
            is_safe, last_safe_progress = self._route_interval_is_safe(
                current_progress,
                next_progress,
            )
            if not is_safe:
                return last_safe_progress, True
            current_progress = next_progress
        return requested_progress_m, False

    def _next_safe_sample_progress(
        self,
        current_progress_m: float,
        requested_progress_m: float,
    ) -> float:
        if requested_progress_m <= current_progress_m:
            return requested_progress_m
        next_progress = min(
            requested_progress_m,
            current_progress_m + self.safe_sample_step_m,
        )
        if next_progress <= current_progress_m:
            next_progress = min(
                requested_progress_m,
                math.nextafter(current_progress_m, requested_progress_m),
            )
        if next_progress <= current_progress_m:
            return requested_progress_m
        return next_progress

    def _route_interval_is_safe(
        self,
        start_progress_m: float,
        end_progress_m: float,
    ) -> tuple[bool, float]:
        breakpoints = self.route.breakpoints_between(start_progress_m, end_progress_m)
        last_safe_progress = breakpoints[0]
        for start_progress, end_progress in zip(breakpoints, breakpoints[1:]):
            segment_start = self.route.sample(start_progress)
            segment_end = self.route.sample(end_progress)
            if any(
                point_inside_box(segment_end, obstacle)
                or segment_intersects_box(segment_start, segment_end, obstacle)
                for obstacle in self.obstacles
            ):
                return False, last_safe_progress
            last_safe_progress = end_progress
        return True, last_safe_progress

    def _turn_angle_ahead(self, progress_m: float) -> float:
        sample_distance = self.curvature_sample_m
        if sample_distance <= 0.0:
            return 0.0
        window_end = min(self.route.total_length, progress_m + 2.0 * sample_distance)
        maximum_turn = 0.0
        for vertex_index in range(1, len(self.route.points) - 1):
            vertex_progress = self.route.cumulative_lengths[vertex_index]
            if progress_m <= vertex_progress <= window_end:
                incoming = heading(
                    self.route.points[vertex_index - 1],
                    self.route.points[vertex_index],
                )
                outgoing = heading(
                    self.route.points[vertex_index],
                    self.route.points[vertex_index + 1],
                )
                maximum_turn = max(
                    maximum_turn,
                    abs(wrapped_angle(outgoing - incoming)),
                )
        return maximum_turn

    def _carrot_yaw(self, carrot_progress_m: float, lookahead_m: float) -> float:
        if carrot_progress_m >= self.route.total_length:
            return heading(self.route.points[-2], self.route.points[-1])

        yaw_sample = min(0.5, max(1e-6, lookahead_m * 0.25))
        carrot = self.route.sample(carrot_progress_m)
        ahead_progress = min(self.route.total_length, carrot_progress_m + yaw_sample)
        ahead = self.route.sample(ahead_progress)
        if distance(carrot, ahead) > 0.0:
            return heading(carrot, ahead)
        segment_index = self.route._segment_index(carrot_progress_m)
        return heading(
            self.route.points[segment_index],
            self.route.points[segment_index + 1],
        )

    @staticmethod
    def _nonnegative(value: float, label: str) -> float:
        result = _finite_float(value, label)
        if result < 0.0:
            raise ValueError(f"{label} must be nonnegative")
        return result
