from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass
from typing import Iterable, TypeAlias


Point3: TypeAlias = tuple[float, float, float]


@dataclass(frozen=True)
class RouteProjection:
    point: Point3
    progress_m: float
    distance_m: float
    segment_index: int


def distance(first: Point3, second: Point3) -> float:
    return math.sqrt(sum((left - right) ** 2 for left, right in zip(first, second)))


def interpolate(start: Point3, end: Point3, ratio: float) -> Point3:
    return tuple(
        start_coordinate + ratio * (end_coordinate - start_coordinate)
        for start_coordinate, end_coordinate in zip(start, end)
    )


class PolylineRoute:
    def __init__(self, points: Iterable[Point3]) -> None:
        cleaned_points: list[Point3] = []
        for point in points:
            normalized = tuple(float(coordinate) for coordinate in point)
            if not cleaned_points or normalized != cleaned_points[-1]:
                cleaned_points.append(normalized)

        if len(set(cleaned_points)) < 2:
            raise ValueError("PolylineRoute requires at least two distinct points")

        self.points = tuple(cleaned_points)
        cumulative_lengths = [0.0]
        for start, end in zip(self.points, self.points[1:]):
            cumulative_lengths.append(cumulative_lengths[-1] + distance(start, end))
        self.cumulative_lengths = tuple(cumulative_lengths)
        self.total_length = self.cumulative_lengths[-1]

    def sample(self, progress_m: float) -> Point3:
        progress = max(0.0, min(float(progress_m), self.total_length))
        if progress == self.total_length:
            return self.points[-1]

        segment_index = bisect_right(self.cumulative_lengths, progress) - 1
        segment_start = self.cumulative_lengths[segment_index]
        segment_length = self.cumulative_lengths[segment_index + 1] - segment_start
        ratio = (progress - segment_start) / segment_length
        return interpolate(self.points[segment_index], self.points[segment_index + 1], ratio)

    def project(
        self,
        point: Point3,
        minimum_progress_m: float = 0.0,
        maximum_progress_m: float | None = None,
    ) -> RouteProjection:
        lower = max(0.0, min(float(minimum_progress_m), self.total_length))
        requested_upper = self.total_length if maximum_progress_m is None else float(maximum_progress_m)
        upper = max(lower, min(requested_upper, self.total_length))

        best_projection: RouteProjection | None = None
        for segment_index, (start, end) in enumerate(zip(self.points, self.points[1:])):
            segment_start = self.cumulative_lengths[segment_index]
            segment_end = self.cumulative_lengths[segment_index + 1]
            if segment_end < lower or segment_start > upper:
                continue

            direction = tuple(end_coordinate - start_coordinate for start_coordinate, end_coordinate in zip(start, end))
            squared_length = sum(coordinate**2 for coordinate in direction)
            offset = tuple(point_coordinate - start_coordinate for point_coordinate, start_coordinate in zip(point, start))
            ratio = max(0.0, min(sum(a * b for a, b in zip(offset, direction)) / squared_length, 1.0))
            progress = segment_start + ratio * (segment_end - segment_start)
            progress = max(lower, min(progress, upper))
            projected_point = self.sample(progress)
            projected_distance = distance(point, projected_point)

            candidate = RouteProjection(
                point=projected_point,
                progress_m=progress,
                distance_m=projected_distance,
                segment_index=segment_index,
            )
            if best_projection is None or candidate.distance_m < best_projection.distance_m:
                best_projection = candidate

        if best_projection is None:
            raise RuntimeError("Route projection window does not intersect the route")
        return best_projection
