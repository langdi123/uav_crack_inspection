"""Simulation-domain crack refinement for Gazebo bridge captures.

This module is intentionally separate from the Dataset502 evaluation path.
It fuses the neural mask with interpretable synthetic-scene cues, then
suppresses bridge members that look crack-like in rendered images.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from src.evaluation.crack_geometry_postprocessing import analyze_components


@dataclass(frozen=True)
class SimulatedBridgeRefinementConfig:
    dark_luminance_threshold: float = 80.0
    dark_channel_max_threshold: float = 120.0
    colored_surface_saturation: float = 0.35
    colored_surface_luminance: float = 95.0
    bright_surface_luminance: float = 150.0
    min_component_area: int = 4
    vertical_structure_height_ratio: float = 0.10
    vertical_structure_width_ratio: float = 0.12
    horizontal_structure_width_ratio: float = 0.18
    horizontal_structure_height_ratio: float = 0.12
    edge_margin_px: int = 1


@dataclass(frozen=True)
class SimulatedComponentDecision:
    component_id: int
    area: int
    box_width: int
    box_height: int
    median_luminance: float
    median_saturation: float
    model_support_ratio: float
    dark_support_ratio: float
    crack_confidence: float
    retained: bool
    reason: str

    def to_dict(self) -> dict[str, int | float | bool | str]:
        return {
            "component_id": self.component_id,
            "area": self.area,
            "box_width": self.box_width,
            "box_height": self.box_height,
            "median_luminance": self.median_luminance,
            "median_saturation": self.median_saturation,
            "model_support_ratio": self.model_support_ratio,
            "dark_support_ratio": self.dark_support_ratio,
            "crack_confidence": self.crack_confidence,
            "retained": self.retained,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class SimulatedBridgeRefinementResult:
    mask: np.ndarray
    decisions: tuple[SimulatedComponentDecision, ...]
    summary: dict[str, object]


def refine_simulated_bridge_mask(
    original: np.ndarray,
    candidate_mask: np.ndarray,
    config: SimulatedBridgeRefinementConfig | None = None,
) -> SimulatedBridgeRefinementResult:
    if config is None:
        config = SimulatedBridgeRefinementConfig()
    if original.ndim != 3 or original.shape[2] != 3:
        raise ValueError("original must be an RGB image array")
    if candidate_mask.shape != original.shape[:2]:
        raise ValueError("candidate mask and image size must match")

    image = original.astype(np.float32)
    luminance = (
        0.2126 * image[:, :, 0]
        + 0.7152 * image[:, :, 1]
        + 0.0722 * image[:, :, 2]
    )
    channel_max = image.max(axis=2)
    channel_min = image.min(axis=2)
    saturation = np.divide(
        channel_max - channel_min,
        np.maximum(channel_max, 1.0),
    )
    candidate = candidate_mask.astype(bool)
    dark_line_prior = (
        (luminance < config.dark_luminance_threshold)
        & (channel_max < config.dark_channel_max_threshold)
    )
    supported, erased_axis_runs = _remove_axis_aligned_runs(
        candidate | dark_line_prior
    )

    analysis = analyze_components(supported)
    refined = np.zeros_like(supported, dtype=bool)
    decisions: list[SimulatedComponentDecision] = []
    reasons: dict[str, int] = {}
    if erased_axis_runs:
        reasons["long_axis_aligned_structure"] = erased_axis_runs

    height, width = supported.shape
    for component in analysis.components:
        ys, xs = zip(*component.pixels)
        component_luma = luminance[ys, xs]
        component_saturation = saturation[ys, xs]
        component_model = candidate[ys, xs]
        component_dark = dark_line_prior[ys, xs]
        box_width = component.max_x - component.min_x + 1
        box_height = component.max_y - component.min_y + 1
        median_luminance = float(np.median(component_luma))
        median_saturation = float(np.median(component_saturation))
        model_support_ratio = float(np.mean(component_model))
        dark_support_ratio = float(np.mean(component_dark))
        reason = _component_rejection_reason(
            area=component.area,
            fill_ratio=component.fill_ratio,
            box_width=box_width,
            box_height=box_height,
            min_x=component.min_x,
            min_y=component.min_y,
            max_x=component.max_x,
            max_y=component.max_y,
            image_width=width,
            image_height=height,
            median_luminance=median_luminance,
            median_saturation=median_saturation,
            config=config,
        )
        confidence = _crack_confidence(
            model_support_ratio=model_support_ratio,
            dark_support_ratio=dark_support_ratio,
            median_luminance=median_luminance,
            median_saturation=median_saturation,
            reason=reason,
            config=config,
        )
        retained = reason == "retained"
        decisions.append(
            SimulatedComponentDecision(
                component_id=component.component_id,
                area=component.area,
                box_width=box_width,
                box_height=box_height,
                median_luminance=median_luminance,
                median_saturation=median_saturation,
                model_support_ratio=model_support_ratio,
                dark_support_ratio=dark_support_ratio,
                crack_confidence=confidence,
                retained=retained,
                reason=reason,
            )
        )
        reasons[reason] = reasons.get(reason, 0) + 1
        if retained:
            for y, x in component.pixels:
                refined[y, x] = True

    retained_count = sum(decision.retained for decision in decisions)
    return SimulatedBridgeRefinementResult(
        mask=refined,
        decisions=tuple(decisions),
        summary={
            "postprocessor": "gazebo_sim_crack_assist_v2",
            "input_foreground_pixels": int(np.count_nonzero(candidate)),
            "dark_prior_pixels": int(np.count_nonzero(dark_line_prior)),
            "output_foreground_pixels": int(np.count_nonzero(refined)),
            "total_components": len(decisions),
            "retained_components": retained_count,
            "removed_components": len(decisions) - retained_count,
            "removed_axis_runs": erased_axis_runs,
            "reasons": reasons,
            "mean_retained_confidence": _mean_confidence(
                decisions,
                retained=True,
            ),
            "mean_rejected_confidence": _mean_confidence(
                decisions,
                retained=False,
            ),
        },
    )


def _component_rejection_reason(
    *,
    area: int,
    fill_ratio: float,
    box_width: int,
    box_height: int,
    min_x: int,
    min_y: int,
    max_x: int,
    max_y: int,
    image_width: int,
    image_height: int,
    median_luminance: float,
    median_saturation: float,
    config: SimulatedBridgeRefinementConfig,
) -> str:
    if area < config.min_component_area:
        return "small_speckle"
    touches_image_edge = (
        min_x <= config.edge_margin_px
        or min_y <= config.edge_margin_px
        or max_x >= image_width - config.edge_margin_px - 1
        or max_y >= image_height - config.edge_margin_px - 1
    )
    if touches_image_edge:
        return "edge_attached_bridge_structure"
    if (
        box_height >= image_height * config.vertical_structure_height_ratio
        and box_width <= image_width * config.vertical_structure_width_ratio
    ):
        return "long_axis_aligned_structure"
    if (
        box_width >= image_width * config.horizontal_structure_width_ratio
        and box_height <= image_height * config.horizontal_structure_height_ratio
    ):
        return "long_axis_aligned_structure"
    if area >= image_width * image_height * 0.02 and fill_ratio > 0.35:
        return "solid_surface_patch"
    if (
        median_saturation > config.colored_surface_saturation
        and median_luminance > config.colored_surface_luminance
    ):
        return "colored_display_surface"
    if median_luminance > config.bright_surface_luminance:
        return "bright_non_crack_surface"
    return "retained"


def _crack_confidence(
    *,
    model_support_ratio: float,
    dark_support_ratio: float,
    median_luminance: float,
    median_saturation: float,
    reason: str,
    config: SimulatedBridgeRefinementConfig,
) -> float:
    darkness = max(
        0.0,
        min(1.0, 1.0 - median_luminance / config.dark_luminance_threshold),
    )
    color_penalty = max(
        0.0,
        min(1.0, median_saturation - config.colored_surface_saturation),
    )
    score = (
        0.45 * model_support_ratio
        + 0.35 * dark_support_ratio
        + 0.20 * darkness
        - 0.25 * color_penalty
    )
    if reason != "retained":
        score -= 0.50
    return max(0.0, min(1.0, score))


def _mean_confidence(
    decisions: list[SimulatedComponentDecision],
    *,
    retained: bool,
) -> float:
    values = [
        decision.crack_confidence
        for decision in decisions
        if decision.retained == retained
    ]
    if not values:
        return 0.0
    return float(np.mean(values))


def _remove_axis_aligned_runs(mask: np.ndarray) -> tuple[np.ndarray, int]:
    cleaned = mask.copy()
    height, width = cleaned.shape
    horizontal_min = max(24, int(width * 0.28))
    vertical_min = max(24, int(height * 0.28))
    erased_runs = 0
    for y in range(height):
        erased_runs += _erase_long_runs_in_vector(
            cleaned[y, :],
            horizontal_min,
        )
    for x in range(width):
        erased_runs += _erase_long_runs_in_vector(
            cleaned[:, x],
            vertical_min,
        )
    dense_horizontal_min = max(24, int(width * 0.20))
    dense_vertical_min = max(24, int(height * 0.20))
    for y in np.flatnonzero(cleaned.sum(axis=1) >= dense_horizontal_min):
        cleaned[y, :] = False
        erased_runs += 1
    for x in np.flatnonzero(cleaned.sum(axis=0) >= dense_vertical_min):
        cleaned[:, x] = False
        erased_runs += 1
    return cleaned, erased_runs


def _erase_long_runs_in_vector(
    vector: np.ndarray,
    minimum_length: int,
) -> int:
    start: int | None = None
    erased_runs = 0
    for index, value in enumerate(np.r_[vector, False]):
        if value and start is None:
            start = index
        elif not value and start is not None:
            if index - start >= minimum_length:
                vector[start:index] = False
                erased_runs += 1
            start = None
    return erased_runs
