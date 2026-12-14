"""Dependency-light pixel, topology, boundary, and connectivity metrics."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class SegmentationMetrics:
    true_positive: int
    false_positive: int
    false_negative: int
    true_negative: int
    prediction_foreground_px: int
    target_foreground_px: int
    dice: float
    f1: float
    iou: float
    mean_iou: float
    precision: float
    recall: float
    cldice: float
    boundary_f1: float
    prediction_component_count: int
    target_component_count: int
    component_count_error: int
    connectivity_score: float
    crack_completeness: float

    def to_dict(self) -> dict[str, int | float]:
        return asdict(self)


def compute_segmentation_metrics(
    prediction: np.ndarray,
    target: np.ndarray,
    boundary_tolerance_px: int = 2,
) -> SegmentationMetrics:
    prediction_mask = binary_mask(prediction, "prediction")
    target_mask = binary_mask(target, "target")
    if prediction_mask.shape != target_mask.shape:
        raise ValueError(
            f"Prediction and target shapes differ: "
            f"{prediction_mask.shape} != {target_mask.shape}"
        )
    if not isinstance(boundary_tolerance_px, int) or boundary_tolerance_px < 0:
        raise ValueError("boundary_tolerance_px must be a nonnegative integer")

    true_positive = int(np.count_nonzero(prediction_mask & target_mask))
    false_positive = int(np.count_nonzero(prediction_mask & ~target_mask))
    false_negative = int(np.count_nonzero(~prediction_mask & target_mask))
    true_negative = int(np.count_nonzero(~prediction_mask & ~target_mask))
    prediction_count = int(np.count_nonzero(prediction_mask))
    target_count = int(np.count_nonzero(target_mask))

    dice = overlap_score(2 * true_positive, prediction_count + target_count)
    f1 = dice
    iou = overlap_score(
        true_positive,
        true_positive + false_positive + false_negative,
    )
    background_iou = overlap_score(
        true_negative,
        true_negative + false_positive + false_negative,
    )
    mean_iou = (iou + background_iou) / 2.0
    precision = conditional_ratio(true_positive, prediction_count, target_count)
    recall = conditional_ratio(true_positive, target_count, prediction_count)
    prediction_skeleton = skeletonize(prediction_mask)
    target_skeleton = skeletonize(target_mask)
    cldice = topology_cldice(
        prediction_mask,
        target_mask,
        prediction_skeleton=prediction_skeleton,
        target_skeleton=target_skeleton,
    )
    boundary_f1 = boundary_f1_score(
        prediction_mask,
        target_mask,
        boundary_tolerance_px,
    )
    prediction_components = component_count(prediction_mask)
    target_components = component_count(target_mask)
    component_error = abs(prediction_components - target_components)
    component_denominator = max(prediction_components, target_components, 1)
    connectivity_score = max(
        0.0,
        1.0 - component_error / component_denominator,
    )
    crack_completeness = crack_skeleton_completeness(
        prediction_mask,
        target_mask,
        tolerance_px=boundary_tolerance_px,
        prediction_skeleton=prediction_skeleton,
        target_skeleton=target_skeleton,
    )

    return SegmentationMetrics(
        true_positive=true_positive,
        false_positive=false_positive,
        false_negative=false_negative,
        true_negative=true_negative,
        prediction_foreground_px=prediction_count,
        target_foreground_px=target_count,
        dice=dice,
        f1=f1,
        iou=iou,
        mean_iou=mean_iou,
        precision=precision,
        recall=recall,
        cldice=cldice,
        boundary_f1=boundary_f1,
        prediction_component_count=prediction_components,
        target_component_count=target_components,
        component_count_error=component_error,
        connectivity_score=connectivity_score,
        crack_completeness=crack_completeness,
    )


def binary_mask(value: np.ndarray, label: str) -> np.ndarray:
    array = np.asarray(value)
    if array.ndim != 2:
        raise ValueError(f"{label} must be a two-dimensional mask")
    if not np.issubdtype(array.dtype, np.bool_) and not np.issubdtype(
        array.dtype,
        np.number,
    ):
        raise ValueError(f"{label} must contain boolean or numeric values")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{label} contains non-finite values")
    return array.astype(bool)


def overlap_score(numerator: int, denominator: int) -> float:
    return 1.0 if denominator == 0 else numerator / denominator


def conditional_ratio(numerator: int, denominator: int, other_count: int) -> float:
    if denominator:
        return numerator / denominator
    return 1.0 if other_count == 0 else 0.0


def topology_cldice(
    prediction: np.ndarray,
    target: np.ndarray,
    *,
    prediction_skeleton: np.ndarray | None = None,
    target_skeleton: np.ndarray | None = None,
) -> float:
    prediction_count = int(np.count_nonzero(prediction))
    target_count = int(np.count_nonzero(target))
    if prediction_count == 0 and target_count == 0:
        return 1.0
    if prediction_count == 0 or target_count == 0:
        return 0.0

    if prediction_skeleton is None:
        prediction_skeleton = skeletonize(prediction)
    if target_skeleton is None:
        target_skeleton = skeletonize(target)
    prediction_skeleton_count = int(np.count_nonzero(prediction_skeleton))
    target_skeleton_count = int(np.count_nonzero(target_skeleton))
    if prediction_skeleton_count == 0 or target_skeleton_count == 0:
        return 0.0
    topology_precision = (
        np.count_nonzero(prediction_skeleton & target)
        / prediction_skeleton_count
    )
    topology_sensitivity = (
        np.count_nonzero(target_skeleton & prediction)
        / target_skeleton_count
    )
    return harmonic_mean(topology_precision, topology_sensitivity)


def crack_skeleton_completeness(
    prediction: np.ndarray,
    target: np.ndarray,
    tolerance_px: int = 2,
    *,
    prediction_skeleton: np.ndarray | None = None,
    target_skeleton: np.ndarray | None = None,
) -> float:
    """Balanced tolerant agreement of predicted and target crack centerlines."""

    if tolerance_px < 0:
        raise ValueError("tolerance_px must not be negative")
    prediction_count = int(np.count_nonzero(prediction))
    target_count = int(np.count_nonzero(target))
    if prediction_count == 0 and target_count == 0:
        return 1.0
    if target_count == 0 or prediction_count == 0:
        return 0.0
    if prediction_skeleton is None:
        prediction_skeleton = skeletonize(prediction)
    if target_skeleton is None:
        target_skeleton = skeletonize(target)
    prediction_skeleton_count = int(np.count_nonzero(prediction_skeleton))
    target_skeleton_count = int(np.count_nonzero(target_skeleton))
    if prediction_skeleton_count == 0 or target_skeleton_count == 0:
        return 0.0
    tolerated_prediction = dilate(prediction, tolerance_px)
    tolerated_target = dilate(target, tolerance_px)
    precision = (
        np.count_nonzero(prediction_skeleton & tolerated_target)
        / prediction_skeleton_count
    )
    recall = (
        np.count_nonzero(target_skeleton & tolerated_prediction)
        / target_skeleton_count
    )
    return harmonic_mean(precision, recall)


def boundary_f1_score(
    prediction: np.ndarray,
    target: np.ndarray,
    tolerance_px: int,
) -> float:
    prediction_count = int(np.count_nonzero(prediction))
    target_count = int(np.count_nonzero(target))
    if prediction_count == 0 and target_count == 0:
        return 1.0
    if prediction_count == 0 or target_count == 0:
        return 0.0

    prediction_boundary = boundary(prediction)
    target_boundary = boundary(target)
    dilated_prediction = dilate(prediction_boundary, tolerance_px)
    dilated_target = dilate(target_boundary, tolerance_px)
    prediction_boundary_count = int(np.count_nonzero(prediction_boundary))
    target_boundary_count = int(np.count_nonzero(target_boundary))
    precision = (
        np.count_nonzero(prediction_boundary & dilated_target)
        / prediction_boundary_count
    )
    recall = (
        np.count_nonzero(target_boundary & dilated_prediction)
        / target_boundary_count
    )
    return harmonic_mean(precision, recall)


def harmonic_mean(first: float, second: float) -> float:
    denominator = first + second
    return 0.0 if denominator == 0.0 else 2.0 * first * second / denominator


def boundary(mask: np.ndarray) -> np.ndarray:
    return mask & ~erode(mask)


def erode(mask: np.ndarray) -> np.ndarray:
    padded = np.pad(mask, 1, mode="constant", constant_values=False)
    result = np.ones_like(mask, dtype=bool)
    for dy in range(3):
        for dx in range(3):
            result &= padded[dy : dy + mask.shape[0], dx : dx + mask.shape[1]]
    return result


def dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    result = mask.copy()
    for _ in range(radius):
        padded = np.pad(result, 1, mode="constant", constant_values=False)
        expanded = np.zeros_like(result, dtype=bool)
        for dy in range(3):
            for dx in range(3):
                expanded |= padded[
                    dy : dy + result.shape[0],
                    dx : dx + result.shape[1],
                ]
        result = expanded
    return result


def component_count(mask: np.ndarray) -> int:
    visited = np.zeros_like(mask, dtype=bool)
    count = 0
    height, width = mask.shape
    for y in range(height):
        for x in range(width):
            if visited[y, x] or not mask[y, x]:
                continue
            count += 1
            visited[y, x] = True
            queue: deque[tuple[int, int]] = deque([(y, x)])
            while queue:
                current_y, current_x = queue.popleft()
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
    return count


def skeletonize(mask: np.ndarray) -> np.ndarray:
    image = mask.copy().astype(np.uint8)
    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            to_remove: list[tuple[int, int]] = []
            for y in range(1, image.shape[0] - 1):
                for x in range(1, image.shape[1] - 1):
                    if image[y, x] == 0:
                        continue
                    neighbors = [
                        image[y - 1, x],
                        image[y - 1, x + 1],
                        image[y, x + 1],
                        image[y + 1, x + 1],
                        image[y + 1, x],
                        image[y + 1, x - 1],
                        image[y, x - 1],
                        image[y - 1, x - 1],
                    ]
                    neighbor_count = int(sum(neighbors))
                    transitions = sum(
                        neighbors[index] == 0
                        and neighbors[(index + 1) % 8] == 1
                        for index in range(8)
                    )
                    if not 2 <= neighbor_count <= 6 or transitions != 1:
                        continue
                    p2, p4, p6, p8 = (
                        neighbors[0],
                        neighbors[2],
                        neighbors[4],
                        neighbors[6],
                    )
                    if step == 0:
                        condition_one = p2 * p4 * p6 == 0
                        condition_two = p4 * p6 * p8 == 0
                    else:
                        condition_one = p2 * p4 * p8 == 0
                        condition_two = p2 * p6 * p8 == 0
                    if condition_one and condition_two:
                        to_remove.append((y, x))
            if to_remove:
                changed = True
                for y, x in to_remove:
                    image[y, x] = 0
    return image.astype(bool)
