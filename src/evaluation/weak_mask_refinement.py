"""High-recall refinement for weak crack masks using local dark-line evidence."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

from .segmentation_metrics import dilate, erode


@dataclass(frozen=True)
class WeakMaskRefinementConfig:
    blur_radius: float = 3.0
    response_percentile: float = 55.0
    dark_percentile: float = 68.0
    closing_radius: int = 0
    growth_iterations: int = 96
    minimum_component_area: int = 6
    minimum_component_span: int = 7
    maximum_fill_ratio: float = 0.58


def refine_weak_mask(
    grayscale: np.ndarray,
    seed_mask: np.ndarray,
    config: WeakMaskRefinementConfig = WeakMaskRefinementConfig(),
) -> np.ndarray:
    gray = validate_grayscale(grayscale)
    seed = validate_seed(seed_mask, gray.shape)
    validate_config(config)

    background = np.asarray(
        Image.fromarray(gray, mode="L").filter(
            ImageFilter.GaussianBlur(radius=config.blur_radius)
        ),
        dtype=np.float32,
    )
    response = background - gray.astype(np.float32)
    positive_response = response[response > 0.0]
    if positive_response.size == 0:
        return seed.copy()

    response_threshold = float(
        np.percentile(positive_response, config.response_percentile)
    )
    dark_limit = float(np.percentile(gray, config.dark_percentile))
    candidate = (response >= response_threshold) & (gray <= dark_limit)
    candidate = close_mask(candidate, config.closing_radius)

    seed_connected = grow_seed_into_candidate(
        seed,
        candidate,
        config.growth_iterations,
    )
    return seed | seed_connected


def validate_grayscale(value: np.ndarray) -> np.ndarray:
    array = np.asarray(value)
    if array.ndim != 2:
        raise ValueError("grayscale image must be two-dimensional")
    if not np.issubdtype(array.dtype, np.number):
        raise ValueError("grayscale image must contain numeric values")
    if not np.all(np.isfinite(array)):
        raise ValueError("grayscale image contains non-finite values")
    return np.clip(array, 0, 255).astype(np.uint8)


def validate_seed(value: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    array = np.asarray(value)
    if array.ndim != 2 or array.shape != shape:
        raise ValueError(f"seed mask shape must be {shape}, got {array.shape}")
    return array.astype(bool)


def validate_config(config: WeakMaskRefinementConfig) -> None:
    if config.blur_radius <= 0:
        raise ValueError("blur_radius must be positive")
    for value, label in [
        (config.response_percentile, "response_percentile"),
        (config.dark_percentile, "dark_percentile"),
    ]:
        if not 0.0 <= value <= 100.0:
            raise ValueError(f"{label} must be between 0 and 100")
    if config.closing_radius < 0 or config.growth_iterations < 0:
        raise ValueError("closing_radius and growth_iterations must be nonnegative")


def close_mask(mask: np.ndarray, radius: int) -> np.ndarray:
    if radius == 0:
        return mask.copy()
    return erode(dilate(mask, radius))


def grow_seed_into_candidate(
    seed: np.ndarray,
    candidate: np.ndarray,
    iterations: int,
) -> np.ndarray:
    grown = seed.copy()
    for _ in range(iterations):
        expanded = grown | (dilate(grown, 1) & candidate)
        if np.array_equal(expanded, grown):
            break
        grown = expanded
    return grown


def select_crack_like_components(
    candidate: np.ndarray,
    config: WeakMaskRefinementConfig,
) -> np.ndarray:
    selected = np.zeros_like(candidate, dtype=bool)
    for component in connected_components(candidate):
        if len(component) < config.minimum_component_area:
            continue
        ys = [point[0] for point in component]
        xs = [point[1] for point in component]
        height = max(ys) - min(ys) + 1
        width = max(xs) - min(xs) + 1
        span = max(height, width)
        fill_ratio = len(component) / (height * width)
        aspect_ratio = span / max(1, min(height, width))
        if (
            span >= config.minimum_component_span
            and (
                aspect_ratio >= 2.0
                or fill_ratio <= config.maximum_fill_ratio
            )
        ):
            for y, x in component:
                selected[y, x] = True
    return selected


def connected_components(mask: np.ndarray) -> list[list[tuple[int, int]]]:
    visited = np.zeros_like(mask, dtype=bool)
    components: list[list[tuple[int, int]]] = []
    height, width = mask.shape
    for y in range(height):
        for x in range(width):
            if visited[y, x] or not mask[y, x]:
                continue
            visited[y, x] = True
            queue: deque[tuple[int, int]] = deque([(y, x)])
            component: list[tuple[int, int]] = []
            while queue:
                current_y, current_x = queue.popleft()
                component.append((current_y, current_x))
                for neighbor_y in range(
                    max(0, current_y - 1),
                    min(height, current_y + 2),
                ):
                    for neighbor_x in range(
                        max(0, current_x - 1),
                        min(width, current_x + 2),
                    ):
                        if (
                            not visited[neighbor_y, neighbor_x]
                            and mask[neighbor_y, neighbor_x]
                        ):
                            visited[neighbor_y, neighbor_x] = True
                            queue.append((neighbor_y, neighbor_x))
            components.append(component)
    return components
