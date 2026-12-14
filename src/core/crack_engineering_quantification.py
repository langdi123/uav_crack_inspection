"""Scale-aware crack measurement with explicit calibration guards."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np

from src.evaluation.segmentation_metrics import (
    binary_mask,
    component_count,
    skeletonize,
)


@dataclass(frozen=True)
class PlanarCalibration:
    mm_per_pixel: float
    uncertainty_fraction: float
    source: str

    def __post_init__(self) -> None:
        if self.mm_per_pixel <= 0:
            raise ValueError("mm_per_pixel must be positive")
        if not 0.0 <= self.uncertainty_fraction < 1.0:
            raise ValueError("uncertainty_fraction must be in [0, 1)")
        if not self.source.strip():
            raise ValueError("calibration source must not be empty")

    @classmethod
    def from_pinhole(
        cls,
        image_width_px: int,
        horizontal_fov_deg: float,
        standoff_mm: float,
        uncertainty_fraction: float,
        source: str,
    ) -> "PlanarCalibration":
        if image_width_px < 1:
            raise ValueError("image_width_px must be positive")
        if not 0.0 < horizontal_fov_deg < 180.0:
            raise ValueError("horizontal_fov_deg must be in (0, 180)")
        if standoff_mm <= 0:
            raise ValueError("standoff_mm must be positive")
        scene_width_mm = (
            2.0
            * standoff_mm
            * math.tan(math.radians(horizontal_fov_deg) / 2.0)
        )
        return cls(
            mm_per_pixel=scene_width_mm / image_width_px,
            uncertainty_fraction=uncertainty_fraction,
            source=source,
        )


@dataclass(frozen=True)
class DamageGradeProfile:
    light_max_width_mm: float
    moderate_max_width_mm: float
    source: str
    profile_id: str

    def __post_init__(self) -> None:
        if self.light_max_width_mm <= 0:
            raise ValueError("light_max_width_mm must be positive")
        if self.moderate_max_width_mm <= self.light_max_width_mm:
            raise ValueError(
                "moderate_max_width_mm must exceed light_max_width_mm"
            )
        if not self.source.strip():
            raise ValueError("grade source must not be empty")
        if not self.profile_id.strip():
            raise ValueError("profile_id must not be empty")


@dataclass(frozen=True)
class EngineeringMeasurement:
    area_px: int
    length_px: float
    average_width_px: float
    maximum_width_px: float
    component_count: int
    measurement_status: str
    calibration_source: str
    mm_per_pixel: float | None
    minimum_resolvable_width_mm: float | None
    length_mm: float | None
    length_mm_low: float | None
    length_mm_high: float | None
    average_width_mm: float | None
    average_width_mm_low: float | None
    average_width_mm_high: float | None
    maximum_width_mm: float | None
    maximum_width_mm_low: float | None
    maximum_width_mm_high: float | None
    area_mm2: float | None
    area_mm2_low: float | None
    area_mm2_high: float | None
    grade: str
    grade_status: str
    grade_profile_id: str
    grade_source: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def measure_crack_mask(
    mask: np.ndarray,
    calibration: PlanarCalibration | None = None,
    grade_profile: DamageGradeProfile | None = None,
) -> EngineeringMeasurement:
    binary = binary_mask(mask, "mask")
    area_px = int(np.count_nonzero(binary))
    skeleton = skeletonize(binary)
    length_px = weighted_skeleton_length(skeleton)
    average_width_px = area_px / length_px if length_px else 0.0
    maximum_width_px = chamfer_maximum_width(binary)
    components = component_count(binary)

    if calibration is None:
        physical = _empty_physical_fields()
        measurement_status = "calibration_required"
        calibration_source = ""
        minimum_resolvable_width_mm = None
    else:
        physical = physical_measurements(
            area_px=area_px,
            length_px=length_px,
            average_width_px=average_width_px,
            maximum_width_px=maximum_width_px,
            calibration=calibration,
        )
        measurement_status = "calibrated"
        calibration_source = calibration.source
        minimum_resolvable_width_mm = 2.0 * calibration.mm_per_pixel

    grade, grade_status = classify_damage(
        area_px=area_px,
        maximum_width_mm=physical["maximum_width_mm"],
        minimum_resolvable_width_mm=minimum_resolvable_width_mm,
        calibration=calibration,
        profile=grade_profile,
    )
    return EngineeringMeasurement(
        area_px=area_px,
        length_px=length_px,
        average_width_px=average_width_px,
        maximum_width_px=maximum_width_px,
        component_count=components,
        measurement_status=measurement_status,
        calibration_source=calibration_source,
        mm_per_pixel=(
            calibration.mm_per_pixel if calibration is not None else None
        ),
        minimum_resolvable_width_mm=minimum_resolvable_width_mm,
        **physical,
        grade=grade,
        grade_status=grade_status,
        grade_profile_id=(
            grade_profile.profile_id if grade_profile is not None else ""
        ),
        grade_source=(
            grade_profile.source if grade_profile is not None else ""
        ),
    )


def weighted_skeleton_length(skeleton: np.ndarray) -> float:
    binary = binary_mask(skeleton, "skeleton")
    if not binary.any():
        return 0.0
    length = float(component_count(binary))
    for y, x in np.argwhere(binary):
        for dy, dx, weight in (
            (0, 1, 1.0),
            (1, -1, math.sqrt(2.0)),
            (1, 0, 1.0),
            (1, 1, math.sqrt(2.0)),
        ):
            neighbor_y = int(y + dy)
            neighbor_x = int(x + dx)
            if (
                0 <= neighbor_y < binary.shape[0]
                and 0 <= neighbor_x < binary.shape[1]
                and binary[neighbor_y, neighbor_x]
            ):
                length += weight
    return length


def chamfer_maximum_width(mask: np.ndarray) -> float:
    binary = binary_mask(mask, "mask")
    if not binary.any():
        return 0.0
    padded = np.pad(binary, 1, mode="constant", constant_values=False)
    distance = np.where(padded, np.inf, 0.0)
    diagonal = math.sqrt(2.0)
    for y in range(1, distance.shape[0] - 1):
        for x in range(1, distance.shape[1] - 1):
            if not padded[y, x]:
                continue
            distance[y, x] = min(
                distance[y, x],
                distance[y - 1, x] + 1.0,
                distance[y, x - 1] + 1.0,
                distance[y - 1, x - 1] + diagonal,
                distance[y - 1, x + 1] + diagonal,
            )
    for y in range(distance.shape[0] - 2, 0, -1):
        for x in range(distance.shape[1] - 2, 0, -1):
            if not padded[y, x]:
                continue
            distance[y, x] = min(
                distance[y, x],
                distance[y + 1, x] + 1.0,
                distance[y, x + 1] + 1.0,
                distance[y + 1, x + 1] + diagonal,
                distance[y + 1, x - 1] + diagonal,
            )
    radius = float(np.max(distance[padded]))
    return max(1.0, 2.0 * radius - 1.0)


def physical_measurements(
    area_px: int,
    length_px: float,
    average_width_px: float,
    maximum_width_px: float,
    calibration: PlanarCalibration,
) -> dict[str, float]:
    scale = calibration.mm_per_pixel
    uncertainty = calibration.uncertainty_fraction
    length_mm = length_px * scale
    average_width_mm = average_width_px * scale
    maximum_width_mm = maximum_width_px * scale
    area_mm2 = area_px * scale * scale
    return {
        "length_mm": length_mm,
        "length_mm_low": length_mm * (1.0 - uncertainty),
        "length_mm_high": length_mm * (1.0 + uncertainty),
        "average_width_mm": average_width_mm,
        "average_width_mm_low": average_width_mm * (1.0 - uncertainty),
        "average_width_mm_high": average_width_mm * (1.0 + uncertainty),
        "maximum_width_mm": maximum_width_mm,
        "maximum_width_mm_low": maximum_width_mm * (1.0 - uncertainty),
        "maximum_width_mm_high": maximum_width_mm * (1.0 + uncertainty),
        "area_mm2": area_mm2,
        "area_mm2_low": area_mm2 * (1.0 - uncertainty) ** 2,
        "area_mm2_high": area_mm2 * (1.0 + uncertainty) ** 2,
    }


def classify_damage(
    area_px: int,
    maximum_width_mm: float | None,
    minimum_resolvable_width_mm: float | None,
    calibration: PlanarCalibration | None,
    profile: DamageGradeProfile | None,
) -> tuple[str, str]:
    if area_px == 0:
        return "none", "no_crack"
    if calibration is None or maximum_width_mm is None:
        return "unclassified", "calibration_required"
    if profile is None:
        return "unclassified", "standard_required"
    if (
        minimum_resolvable_width_mm is None
        or minimum_resolvable_width_mm > profile.light_max_width_mm
    ):
        return "unclassified", "insufficient_resolution"
    if maximum_width_mm <= profile.light_max_width_mm:
        return "light", "classified"
    if maximum_width_mm <= profile.moderate_max_width_mm:
        return "moderate", "classified"
    return "severe", "classified"


def _empty_physical_fields() -> dict[str, None]:
    return {
        "length_mm": None,
        "length_mm_low": None,
        "length_mm_high": None,
        "average_width_mm": None,
        "average_width_mm_low": None,
        "average_width_mm_high": None,
        "maximum_width_mm": None,
        "maximum_width_mm_low": None,
        "maximum_width_mm_high": None,
        "area_mm2": None,
        "area_mm2_low": None,
        "area_mm2_high": None,
    }
