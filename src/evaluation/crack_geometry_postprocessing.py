"""Interpretable geometry filtering for binary crack predictions."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from math import sqrt

import numpy as np

from src.evaluation.segmentation_metrics import binary_mask, skeletonize


@dataclass(frozen=True)
class GeometryFilterConfig:
    min_area: int
    min_elongation: float
    max_fill_ratio: float
    max_mean_width: float | None

    def __post_init__(self) -> None:
        if self.min_area < 1:
            raise ValueError("min_area must be positive")
        if self.min_elongation < 1.0:
            raise ValueError("min_elongation must be at least 1")
        if not 0.0 < self.max_fill_ratio <= 1.0:
            raise ValueError("max_fill_ratio must be in (0, 1]")
        if self.max_mean_width is not None and self.max_mean_width <= 0:
            raise ValueError("max_mean_width must be positive or None")

    def to_dict(self) -> dict[str, int | float | None]:
        return {
            "min_area": self.min_area,
            "min_elongation": self.min_elongation,
            "max_fill_ratio": self.max_fill_ratio,
            "max_mean_width": self.max_mean_width,
        }


@dataclass(frozen=True)
class ComponentGeometry:
    component_id: int
    area: int
    min_y: int
    min_x: int
    max_y: int
    max_x: int
    fill_ratio: float
    elongation: float
    major_axis_length: float
    skeleton_length: int
    mean_width: float
    pixels: tuple[tuple[int, int], ...]

    def to_dict(self) -> dict[str, int | float]:
        return {
            "component_id": self.component_id,
            "area": self.area,
            "min_y": self.min_y,
            "min_x": self.min_x,
            "max_y": self.max_y,
            "max_x": self.max_x,
            "fill_ratio": self.fill_ratio,
            "elongation": self.elongation,
            "major_axis_length": self.major_axis_length,
            "skeleton_length": self.skeleton_length,
            "mean_width": self.mean_width,
        }


@dataclass(frozen=True)
class AnalyzedMask:
    shape: tuple[int, int]
    components: tuple[ComponentGeometry, ...]


@dataclass(frozen=True)
class ComponentDecision:
    geometry: ComponentGeometry
    retained: bool
    reason: str

    def to_dict(self) -> dict[str, int | float | bool | str]:
        return {
            **self.geometry.to_dict(),
            "retained": self.retained,
            "reason": self.reason,
        }


def analyze_components(mask: np.ndarray) -> AnalyzedMask:
    source = binary_mask(mask, "mask")
    visited = np.zeros_like(source, dtype=bool)
    components: list[ComponentGeometry] = []
    height, width = source.shape
    for y in range(height):
        for x in range(width):
            if visited[y, x] or not source[y, x]:
                continue
            pixels = _collect_component(source, visited, y, x)
            components.append(_component_geometry(len(components) + 1, pixels))
    return AnalyzedMask(source.shape, tuple(components))


def filter_crack_components(
    mask: np.ndarray,
    config: GeometryFilterConfig,
) -> tuple[np.ndarray, list[ComponentDecision]]:
    return filter_analyzed_components(analyze_components(mask), config)


def filter_analyzed_components(
    analysis: AnalyzedMask,
    config: GeometryFilterConfig,
) -> tuple[np.ndarray, list[ComponentDecision]]:
    cleaned = np.zeros(analysis.shape, dtype=bool)
    decisions: list[ComponentDecision] = []
    for geometry in analysis.components:
        reason = component_rejection_reason(geometry, config)
        retained = reason == "retained"
        decisions.append(ComponentDecision(geometry, retained, reason))
        if retained:
            for y, x in geometry.pixels:
                cleaned[y, x] = True
    return cleaned, decisions


def component_rejection_reason(
    geometry: ComponentGeometry,
    config: GeometryFilterConfig,
) -> str:
    if geometry.area < config.min_area:
        return "area"
    if (
        config.max_mean_width is not None
        and geometry.mean_width > config.max_mean_width
    ):
        return "width"
    if (
        geometry.elongation < config.min_elongation
        and geometry.fill_ratio > config.max_fill_ratio
    ):
        return "shape"
    return "retained"


def _collect_component(
    mask: np.ndarray,
    visited: np.ndarray,
    start_y: int,
    start_x: int,
) -> tuple[tuple[int, int], ...]:
    queue: deque[tuple[int, int]] = deque([(start_y, start_x)])
    visited[start_y, start_x] = True
    pixels: list[tuple[int, int]] = []
    while queue:
        y, x = queue.popleft()
        pixels.append((y, x))
        for neighbor_y in range(max(0, y - 1), min(mask.shape[0], y + 2)):
            for neighbor_x in range(
                max(0, x - 1),
                min(mask.shape[1], x + 2),
            ):
                if (
                    not visited[neighbor_y, neighbor_x]
                    and mask[neighbor_y, neighbor_x]
                ):
                    visited[neighbor_y, neighbor_x] = True
                    queue.append((neighbor_y, neighbor_x))
    return tuple(pixels)


def _component_geometry(
    component_id: int,
    pixels: tuple[tuple[int, int], ...],
) -> ComponentGeometry:
    coordinates = np.asarray(pixels, dtype=np.int32)
    ys = coordinates[:, 0]
    xs = coordinates[:, 1]
    min_y = int(ys.min())
    min_x = int(xs.min())
    max_y = int(ys.max())
    max_x = int(xs.max())
    area = len(pixels)
    box_area = (max_y - min_y + 1) * (max_x - min_x + 1)
    fill_ratio = area / box_area
    elongation, major_axis_length = _covariance_axes(coordinates)
    component_mask = np.zeros(
        (max_y - min_y + 3, max_x - min_x + 3),
        dtype=bool,
    )
    component_mask[ys - min_y + 1, xs - min_x + 1] = True
    skeleton_length = int(np.count_nonzero(skeletonize(component_mask)))
    mean_width = area / max(major_axis_length, 1.0)
    return ComponentGeometry(
        component_id=component_id,
        area=area,
        min_y=min_y,
        min_x=min_x,
        max_y=max_y,
        max_x=max_x,
        fill_ratio=fill_ratio,
        elongation=elongation,
        major_axis_length=major_axis_length,
        skeleton_length=skeleton_length,
        mean_width=mean_width,
        pixels=pixels,
    )


def _covariance_axes(coordinates: np.ndarray) -> tuple[float, float]:
    if len(coordinates) < 2:
        return 1.0, 1.0
    centered = coordinates.astype(np.float64) - coordinates.mean(axis=0)
    covariance = centered.T @ centered / len(coordinates)
    eigenvalues = np.linalg.eigvalsh(covariance)
    minor = max(float(eigenvalues[0]), 0.0)
    major = max(float(eigenvalues[-1]), 0.0)
    pixel_variance = 1.0 / 12.0
    elongation = sqrt(
        (major + pixel_variance) / (minor + pixel_variance)
    )
    major_axis_length = 4.0 * sqrt(major + pixel_variance)
    return elongation, major_axis_length
