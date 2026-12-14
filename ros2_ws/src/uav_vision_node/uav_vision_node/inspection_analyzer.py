"""Analyze UAV inspection captures and write crack damage metrics."""

from __future__ import annotations

import csv
import json
import sys
from collections import deque
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from .project_paths import find_project_root


PROJECT_ROOT = find_project_root(__file__)
SRC_ROOT = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))

from core.crack_detector import CrackDetector  # noqa: E402

try:
    import rclpy
    from rclpy.node import Node
except ImportError:
    rclpy = None
    Node = object


DEFAULT_CAPTURE_DIR = PROJECT_ROOT / "output" / "uav_inspection_captures"
ANALYSIS_FILENAME = "inspection_analysis_metrics.csv"
SOURCE_MODEL = "CrackDetectorBaseline"
ANALYSIS_SCHEMA_VERSION = "simple_effect_v12"
DISPLAY_CRACK_OUTLINE_COLOR = (255, 140, 0)
DISPLAY_GROUP_PADDING_PX = 12
DISPLAY_GROUP_MERGE_GAP_PX = 24
DISPLAY_GROUP_MIN_AREA_PX = 120

FIELDNAMES = [
    "analysis_schema_version",
    "capture_key",
    "waypoint_id",
    "stamp_ns",
    "source_model",
    "image_path",
    "preview_path",
    "mask_path",
    "skeleton_path",
    "overlay_path",
    "annotated_path",
    "effect_path",
    "accepted_mask_path",
    "chain_path",
    "component_report_path",
    "x_ned",
    "y_ned",
    "z_ned",
    "qw",
    "qx",
    "qy",
    "qz",
    "mask_area_px",
    "length_px",
    "average_width_px",
    "max_width_px",
    "component_count",
    "accepted_component_count",
    "review_component_count",
    "severity_level",
]

COMPONENT_FIELDNAMES = [
    "component_id",
    "severity_level",
    "review_reason",
    "confidence",
    "area_px",
    "length_px",
    "average_width_px",
    "bbox_x_min",
    "bbox_y_min",
    "bbox_x_max",
    "bbox_y_max",
    "bbox_width",
    "bbox_height",
    "aspect_ratio",
    "fill_ratio",
]


def get_lanczos_resample(image_module=Image):
    resampling = getattr(image_module, "Resampling", image_module)
    return resampling.LANCZOS


def analyze_capture_index(
    capture_dir: str | Path = DEFAULT_CAPTURE_DIR,
    output_dir: str | Path | None = None,
    image_width: int = 640,
    image_height: int = 480,
    min_component_area: int = 20,
    max_image_side: int | None = 1200,
) -> dict[str, int | str]:
    capture_dir = Path(capture_dir).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve() if output_dir else capture_dir / "analysis"
    index_path = capture_dir / "capture_index.csv"
    if not index_path.exists():
        raise FileNotFoundError(f"Missing capture index: {index_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    preview_dir = output_dir / "previews"
    mask_dir = output_dir / "masks"
    skeleton_dir = output_dir / "skeletons"
    overlay_dir = output_dir / "overlays"
    annotated_dir = output_dir / "annotated"
    effect_dir = output_dir / "effects"
    accepted_mask_dir = output_dir / "accepted_masks"
    chain_dir = output_dir / "chains"
    component_report_dir = output_dir / "component_reports"
    metrics_path = output_dir / ANALYSIS_FILENAME

    existing_rows = read_existing_metrics(metrics_path)
    existing_rows_by_key = {
        row["capture_key"]: row
        for row in existing_rows
        if row.get("capture_key")
    }
    detector = CrackDetector(min_component_area=min_component_area, max_image_side=max_image_side)

    processed_rows: list[dict[str, str]] = []
    skipped_existing = 0
    skipped_missing_images = 0
    skipped_invalid_raw = 0

    for capture_row in read_capture_index(index_path):
        capture_key = build_capture_key(capture_row)
        existing_row = existing_rows_by_key.get(capture_key)
        if existing_row is not None and analysis_outputs_exist(existing_row):
            skipped_existing += 1
            continue

        image_path = resolve_capture_path(capture_dir, capture_row.get("image_path", ""))
        if not image_path.exists():
            skipped_missing_images += 1
            continue

        preview_path = prepare_analysis_image(image_path, preview_dir, image_width, image_height)
        if preview_path is None:
            skipped_invalid_raw += 1
            continue

        result = detector.detect(preview_path)
        output_stem = f"{sanitize_stem(capture_row.get('waypoint_id', 'wp'))}_{capture_row.get('stamp_ns', '0')}"
        mask_path = mask_dir / f"{output_stem}_mask.png"
        skeleton_path = skeleton_dir / f"{output_stem}_skeleton.png"
        overlay_path = overlay_dir / f"{output_stem}_overlay.png"
        annotated_path = annotated_dir / f"{output_stem}_annotated.png"
        effect_path = effect_dir / f"{output_stem}_effect.png"
        accepted_mask_path = accepted_mask_dir / f"{output_stem}_accepted_mask.png"
        chain_path = chain_dir / f"{output_stem}_analysis_chain.png"
        component_report_path = component_report_dir / f"{output_stem}_components.csv"
        metrics = asdict(result.metrics)
        component_reports = component_reports_from_mask(result.mask, result.skeleton)
        accepted_mask = component_mask_from_reports(result.mask, component_reports, skeleton=result.skeleton)
        save_binary(result.mask, mask_path)
        save_binary(result.skeleton, skeleton_path)
        save_binary(accepted_mask, accepted_mask_path)
        save_overlay(result.original_rgb, result.mask, result.skeleton, overlay_path)
        save_component_report(component_reports, component_report_path)
        save_annotated_result(result.original_rgb, component_reports, annotated_path)
        save_simple_effect_view(
            original_rgb=result.original_rgb,
            accepted_mask=accepted_mask,
            component_reports=component_reports,
            effect_path=effect_path,
        )
        save_analysis_chain(
            preview_path=preview_path,
            mask_path=accepted_mask_path,
            skeleton_path=skeleton_path,
            overlay_path=overlay_path,
            annotated_path=effect_path,
            chain_path=chain_path,
            waypoint_id=capture_row.get("waypoint_id", ""),
            stamp_ns=capture_row.get("stamp_ns", ""),
            metrics=metrics,
            component_reports=component_reports,
        )
        accepted_component_count = sum(1 for report in component_reports if report["severity_level"] != "待复核")
        review_component_count = sum(1 for report in component_reports if report["severity_level"] == "待复核")
        overall_severity = overall_severity_level(component_reports, metrics["severity_level"])

        processed_rows.append(
            {
                "analysis_schema_version": ANALYSIS_SCHEMA_VERSION,
                "capture_key": capture_key,
                "waypoint_id": capture_row.get("waypoint_id", ""),
                "stamp_ns": capture_row.get("stamp_ns", ""),
                "source_model": SOURCE_MODEL,
                "image_path": str(image_path),
                "preview_path": str(preview_path),
                "mask_path": str(mask_path),
                "skeleton_path": str(skeleton_path),
                "overlay_path": str(overlay_path),
                "annotated_path": str(annotated_path),
                "effect_path": str(effect_path),
                "accepted_mask_path": str(accepted_mask_path),
                "chain_path": str(chain_path),
                "component_report_path": str(component_report_path),
                "x_ned": capture_row.get("x_ned", ""),
                "y_ned": capture_row.get("y_ned", ""),
                "z_ned": capture_row.get("z_ned", ""),
                "qw": capture_row.get("qw", ""),
                "qx": capture_row.get("qx", ""),
                "qy": capture_row.get("qy", ""),
                "qz": capture_row.get("qz", ""),
                "mask_area_px": str(metrics["area_px"]),
                "length_px": str(metrics["length_px"]),
                "average_width_px": f"{metrics['average_width_px']:.4f}",
                "max_width_px": str(metrics["max_width_px"]),
                "component_count": str(metrics["component_count"]),
                "accepted_component_count": str(accepted_component_count),
                "review_component_count": str(review_component_count),
                "severity_level": overall_severity,
            }
        )
        existing_rows_by_key[capture_key] = processed_rows[-1]

    merged_rows_by_key = {
        row["capture_key"]: row
        for row in existing_rows
        if row.get("capture_key") and analysis_outputs_exist(row)
    }
    for row in processed_rows:
        merged_rows_by_key[row["capture_key"]] = row
    write_metrics(metrics_path, list(merged_rows_by_key.values()))
    summary = {
        "capture_dir": str(capture_dir),
        "output_dir": str(output_dir),
        "metrics_csv": str(metrics_path),
        "processed_count": len(processed_rows),
        "skipped_existing": skipped_existing,
        "skipped_missing_images": skipped_missing_images,
        "skipped_invalid_raw": skipped_invalid_raw,
    }
    (output_dir / "inspection_analysis_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary


def read_capture_index(index_path: Path) -> list[dict[str, str]]:
    with index_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        return [dict(row) for row in csv.DictReader(csv_file)]


def read_existing_metrics(metrics_path: Path) -> list[dict[str, str]]:
    if not metrics_path.exists():
        return []
    with metrics_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        return [dict(row) for row in csv.DictReader(csv_file)]


def write_metrics(metrics_path: Path, rows: list[dict[str, str]]) -> None:
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    with metrics_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


def analysis_outputs_exist(row: dict[str, str]) -> bool:
    if row.get("analysis_schema_version") != ANALYSIS_SCHEMA_VERSION:
        return False
    required_fields = (
        "preview_path",
        "mask_path",
        "skeleton_path",
        "overlay_path",
        "annotated_path",
        "effect_path",
        "accepted_mask_path",
        "chain_path",
        "component_report_path",
    )
    return all(row.get(field) and Path(row[field]).exists() for field in required_fields)


def build_capture_key(row: dict[str, str]) -> str:
    return "|".join([row.get("waypoint_id", ""), row.get("stamp_ns", ""), row.get("image_path", "")])


def resolve_capture_path(capture_dir: Path, image_path: str) -> Path:
    path = Path(image_path)
    return path if path.is_absolute() else capture_dir / path


def prepare_analysis_image(image_path: Path, preview_dir: Path, image_width: int, image_height: int) -> Path | None:
    if image_path.suffix.lower() != ".raw":
        return image_path

    expected_size = image_width * image_height * 3
    raw_bytes = image_path.read_bytes()
    if len(raw_bytes) < expected_size:
        return None

    preview_dir.mkdir(parents=True, exist_ok=True)
    preview_path = preview_dir / f"{image_path.stem}.png"
    image = Image.frombytes("RGB", (image_width, image_height), raw_bytes[:expected_size])
    image.save(preview_path)
    return preview_path


def save_binary(mask: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((mask.astype(np.uint8) * 255), mode="L").save(path)


def save_overlay(original_rgb: np.ndarray, mask: np.ndarray, skeleton: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    overlay = original_rgb.copy().astype(np.float32)
    overlay[mask] = overlay[mask] * 0.35 + np.array([239, 68, 68], dtype=np.float32) * 0.65
    overlay[skeleton] = np.array([37, 99, 235], dtype=np.float32)
    Image.fromarray(np.clip(overlay, 0, 255).astype(np.uint8), mode="RGB").save(path)


def component_reports_from_mask(mask: np.ndarray, skeleton: np.ndarray) -> list[dict[str, str]]:
    height, width = mask.shape
    reports: list[dict[str, str]] = []
    for index, component in enumerate(connected_components(mask), start=1):
        ys = [point[0] for point in component]
        xs = [point[1] for point in component]
        y_min, y_max = min(ys), max(ys)
        x_min, x_max = min(xs), max(xs)
        bbox_width = x_max - x_min + 1
        bbox_height = y_max - y_min + 1
        area_px = len(component)
        component_skeleton_length = int(sum(1 for y, x in component if skeleton[y, x]))
        length_px = max(1, component_skeleton_length)
        average_width_px = area_px / length_px
        aspect_ratio = max(bbox_width, bbox_height) / max(1, min(bbox_width, bbox_height))
        fill_ratio = area_px / max(1, bbox_width * bbox_height)
        review_reason = component_review_reason(
            image_width=width,
            image_height=height,
            bbox_x_min=x_min,
            bbox_y_min=y_min,
            bbox_x_max=x_max,
            bbox_y_max=y_max,
            bbox_width=bbox_width,
            bbox_height=bbox_height,
            aspect_ratio=aspect_ratio,
            fill_ratio=fill_ratio,
            area_px=area_px,
            length_px=length_px,
        )
        severity_level = (
            "待复核"
            if review_reason
            else classify_component_severity(area_px, length_px, average_width_px)
        )
        confidence = "low" if review_reason else "medium"
        reports.append(
            {
                "component_id": f"C{index:02d}",
                "severity_level": severity_level,
                "review_reason": review_reason,
                "confidence": confidence,
                "area_px": str(area_px),
                "length_px": str(length_px),
                "average_width_px": f"{average_width_px:.4f}",
                "bbox_x_min": str(x_min),
                "bbox_y_min": str(y_min),
                "bbox_x_max": str(x_max),
                "bbox_y_max": str(y_max),
                "bbox_width": str(bbox_width),
                "bbox_height": str(bbox_height),
                "aspect_ratio": f"{aspect_ratio:.4f}",
                "fill_ratio": f"{fill_ratio:.4f}",
            }
        )
    return reports


def component_mask_from_reports(
    mask: np.ndarray,
    component_reports: list[dict[str, str]],
    skeleton: np.ndarray | None = None,
) -> np.ndarray:
    accepted_mask = np.zeros_like(mask, dtype=bool)
    components = connected_components(mask)
    for component, report in zip(components, component_reports):
        if report["severity_level"] == "待复核":
            if skeleton is not None:
                accepted_mask |= recover_crack_skeleton_from_review_component(mask.shape, component, skeleton)
            continue
        for y, x in component:
            accepted_mask[y, x] = True
    return accepted_mask


def recover_crack_skeleton_from_review_component(
    image_shape: tuple[int, int],
    component: list[tuple[int, int]],
    skeleton: np.ndarray,
) -> np.ndarray:
    image_height, image_width = image_shape
    ys = [point[0] for point in component]
    xs = [point[1] for point in component]
    y_min, y_max = min(ys), max(ys)
    x_min, x_max = min(xs), max(xs)
    if (
        x_min <= image_width * 0.04
        or x_max >= image_width * 0.96
        or y_min <= image_height * 0.08
        or y_max >= image_height * 0.84
    ):
        return np.zeros(image_shape, dtype=bool)

    component_mask = np.zeros(image_shape, dtype=bool)
    for y, x in component:
        component_mask[y, x] = True

    component_skeleton = skeleton.astype(bool) & component_mask
    if int(component_skeleton.sum()) < 20:
        return np.zeros(image_shape, dtype=bool)

    bbox_height = y_max - y_min + 1
    col_counts = component_mask.sum(axis=0)
    structure_columns = col_counts >= max(18, int(bbox_height * 0.25))
    if not bool(structure_columns.any()):
        return np.zeros(image_shape, dtype=bool)
    structure_columns = expand_boolean_line(structure_columns, radius=3)
    cleaned_skeleton = component_skeleton & ~structure_columns[np.newaxis, :]

    recovered = np.zeros(image_shape, dtype=bool)
    for skeleton_component in connected_components(cleaned_skeleton):
        if len(skeleton_component) < 18:
            continue
        sub_ys = [point[0] for point in skeleton_component]
        sub_xs = [point[1] for point in skeleton_component]
        sub_width = max(sub_xs) - min(sub_xs) + 1
        sub_height = max(sub_ys) - min(sub_ys) + 1
        if sub_width < 12:
            continue
        if sub_height > sub_width * 0.80:
            continue
        if sub_height > image_height * 0.30 and sub_width < image_width * 0.10:
            continue
        for y, x in skeleton_component:
            for yy in range(max(0, y - 1), min(image_height, y + 2)):
                for xx in range(max(0, x - 1), min(image_width, x + 2)):
                    recovered[yy, xx] = True
    return recovered


def expand_boolean_line(values: np.ndarray, radius: int) -> np.ndarray:
    expanded = values.copy()
    true_indices = np.where(values)[0]
    for index in true_indices:
        start = max(0, index - radius)
        end = min(len(values), index + radius + 1)
        expanded[start:end] = True
    return expanded


def connected_components(mask: np.ndarray) -> list[list[tuple[int, int]]]:
    height, width = mask.shape
    visited = np.zeros_like(mask, dtype=bool)
    components: list[list[tuple[int, int]]] = []
    for y in range(height):
        for x in range(width):
            if visited[y, x] or not mask[y, x]:
                continue
            queue: deque[tuple[int, int]] = deque([(y, x)])
            visited[y, x] = True
            component: list[tuple[int, int]] = []
            while queue:
                cy, cx = queue.popleft()
                component.append((cy, cx))
                for ny in range(max(0, cy - 1), min(height, cy + 2)):
                    for nx in range(max(0, cx - 1), min(width, cx + 2)):
                        if not visited[ny, nx] and mask[ny, nx]:
                            visited[ny, nx] = True
                            queue.append((ny, nx))
            components.append(component)
    components.sort(
        key=lambda points: (
            min(point[0] for point in points),
            min(point[1] for point in points),
        )
    )
    return components


def component_review_reason(
    image_width: int,
    image_height: int,
    bbox_x_min: int,
    bbox_y_min: int,
    bbox_x_max: int,
    bbox_y_max: int,
    bbox_width: int,
    bbox_height: int,
    aspect_ratio: float,
    fill_ratio: float,
    area_px: int,
    length_px: int,
) -> str:
    touches_border = (
        bbox_x_min <= 1
        or bbox_y_min <= 1
        or bbox_x_max >= image_width - 2
        or bbox_y_max >= image_height - 2
    )
    near_border = (
        bbox_x_min <= image_width * 0.04
        or bbox_y_min <= image_height * 0.04
        or bbox_x_max >= image_width * 0.96
        or bbox_y_max >= image_height * 0.96
    )
    spans_most_width = bbox_width >= image_width * 0.80 and (
        bbox_x_min <= 2 or bbox_x_max >= image_width - 3
    )
    spans_most_height = bbox_height >= image_height * 0.80 and (
        bbox_y_min <= 2 or bbox_y_max >= image_height - 3
    )
    horizontal_structure = bbox_width >= image_width * 0.55 and bbox_height <= image_height * 0.20
    vertical_structure = bbox_height >= image_height * 0.55 and bbox_width <= image_width * 0.20
    partial_horizontal_structure = bbox_width >= image_width * 0.35 and bbox_height <= image_height * 0.25
    partial_vertical_structure = bbox_height >= image_height * 0.45 and bbox_width <= image_width * 0.25
    narrow_vertical_support = (
        bbox_width <= image_width * 0.05
        and bbox_height >= image_height * 0.20
        and fill_ratio >= 0.18
    )
    inset_vertical_support = (
        bbox_width <= image_width * 0.16
        and bbox_height >= image_height * 0.42
        and length_px >= ((image_width ** 2 + image_height ** 2) ** 0.5) * 0.35
        and fill_ratio >= 0.06
    )
    border_block = (
        near_border
        and area_px >= 300
        and fill_ratio >= 0.16
        and (bbox_width >= image_width * 0.08 or bbox_height >= image_height * 0.08)
    )
    clipped_top_or_side_block = (
        near_border
        and area_px >= 100
        and fill_ratio >= 0.40
        and bbox_width >= image_width * 0.04
        and bbox_height >= image_height * 0.02
    )
    near_top_vertical_support = (
        bbox_y_min <= image_height * 0.04
        and bbox_height >= image_height * 0.22
        and bbox_width <= image_width * 0.08
        and aspect_ratio >= 2.5
        and fill_ratio >= 0.10
    )
    large_near_border_support = (
        near_border
        and area_px >= 800
        and length_px >= ((image_width ** 2 + image_height ** 2) ** 0.5) * 0.25
        and fill_ratio >= 0.06
    )
    side_support_fragment = (
        near_border
        and area_px >= 700
        and bbox_height >= image_height * 0.30
        and bbox_width <= image_width * 0.12
        and aspect_ratio >= 2.0
        and fill_ratio >= 0.06
    )
    deck_edge_near_top_or_bottom = (
        bbox_width >= image_width * 0.22
        and bbox_height <= image_height * 0.10
        and (bbox_y_min <= image_height * 0.08 or bbox_y_max >= image_height * 0.84)
    )
    long_low_render_edge = (
        bbox_width >= image_width * 0.25
        and bbox_height <= image_height * 0.05
        and length_px >= ((image_width ** 2 + image_height ** 2) ** 0.5) * 0.18
        and fill_ratio >= 0.10
    )
    low_internal_render_edge = (
        bbox_y_min >= image_height * 0.78
        and bbox_width >= image_width * 0.12
        and bbox_height <= image_height * 0.08
        and aspect_ratio >= 4.0
        and fill_ratio <= 0.12
    )
    interior_slanted_support = (
        bbox_width <= image_width * 0.14
        and bbox_height >= image_height * 0.50
        and aspect_ratio >= 2.2
        and length_px >= ((image_width ** 2 + image_height ** 2) ** 0.5) * 0.30
        and fill_ratio >= 0.08
    )
    low_thick_internal_render_edge = (
        bbox_y_min >= image_height * 0.78
        and bbox_width >= image_width * 0.12
        and bbox_height <= image_height * 0.08
        and aspect_ratio >= 4.0
        and fill_ratio >= 0.20
        and length_px <= image_width * 0.22
    )
    short_thick_render_cap = (
        bbox_width >= image_width * 0.07
        and bbox_height <= image_height * 0.05
        and aspect_ratio >= 4.5
        and fill_ratio >= 0.45
        and length_px <= image_width * 0.15
    )
    thick_long_render_component = (
        area_px >= 3000
        and length_px >= ((image_width ** 2 + image_height ** 2) ** 0.5) * 0.35
        and area_px / max(1, length_px) >= 6.0
        and fill_ratio >= 0.06
    )
    small_isolated_artifact = (
        area_px <= 250
        and length_px <= 90
        and (
            bbox_y_max >= image_height * 0.88
            or bbox_y_min <= image_height * 0.08
            or bbox_x_min <= image_width * 0.04
            or bbox_x_max >= image_width * 0.96
        )
    )
    clipped_straight_border_fragment = (
        near_border
        and aspect_ratio >= 4.0
        and fill_ratio >= 0.25
        and area_px >= 30
        and (bbox_width <= image_width * 0.12 or bbox_height <= image_height * 0.12)
    )
    straight_render_line = (
        aspect_ratio >= 8.0
        and fill_ratio >= 0.30
        and (
            bbox_height <= max(12, int(image_height * 0.03))
            or bbox_width <= max(12, int(image_width * 0.03))
        )
    )
    diagonal_length = (image_width ** 2 + image_height ** 2) ** 0.5
    structural_rule_enabled = image_width >= 80 and image_height >= 32
    if structural_rule_enabled and (
        narrow_vertical_support
        or inset_vertical_support
        or border_block
        or clipped_top_or_side_block
        or near_top_vertical_support
        or large_near_border_support
        or side_support_fragment
        or deck_edge_near_top_or_bottom
        or long_low_render_edge
        or low_internal_render_edge
        or interior_slanted_support
        or low_thick_internal_render_edge
        or short_thick_render_cap
        or thick_long_render_component
        or clipped_straight_border_fragment
        or small_isolated_artifact
    ):
        return "structural_edge_like"
    if structural_rule_enabled and (spans_most_width or spans_most_height):
        return "structural_edge_like"
    if structural_rule_enabled and (horizontal_structure or vertical_structure) and (
        touches_border or aspect_ratio >= 8.0 or length_px >= diagonal_length * 0.45
    ):
        return "structural_edge_like"
    if structural_rule_enabled and (partial_horizontal_structure or partial_vertical_structure) and (
        near_border
        or straight_render_line
        or (fill_ratio >= 0.12 and aspect_ratio >= 2.5 and length_px >= diagonal_length * 0.22)
    ):
        return "structural_edge_like"
    if structural_rule_enabled and straight_render_line:
        return "structural_edge_like"
    return ""


def classify_component_severity(area_px: int, length_px: int, average_width_px: float) -> str:
    if length_px >= 500 or area_px >= 6000 or average_width_px >= 8.0:
        return "重度"
    if length_px >= 180 or area_px >= 1800 or average_width_px >= 4.0:
        return "中度"
    if length_px > 0:
        return "轻度"
    return "未检出"


def overall_severity_level(component_reports: list[dict[str, str]], fallback: str) -> str:
    accepted = [report["severity_level"] for report in component_reports if report["severity_level"] != "待复核"]
    if "重度" in accepted:
        return "重度"
    if "中度" in accepted:
        return "中度"
    if "轻度" in accepted:
        return "轻度"
    if any(report["severity_level"] == "待复核" for report in component_reports):
        return "待复核"
    return fallback


def save_component_report(component_reports: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=COMPONENT_FIELDNAMES)
        writer.writeheader()
        writer.writerows(component_reports)


def save_annotated_result(original_rgb: np.ndarray, component_reports: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.fromarray(original_rgb.astype(np.uint8), mode="RGB").convert("RGBA")
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw_overlay = ImageDraw.Draw(overlay)
    draw = ImageDraw.Draw(image)
    for report in component_reports:
        x_min = int(report["bbox_x_min"])
        y_min = int(report["bbox_y_min"])
        x_max = int(report["bbox_x_max"])
        y_max = int(report["bbox_y_max"])
        color = component_color(report["severity_level"])
        draw_overlay.rectangle([x_min, y_min, x_max, y_max], outline=color, width=3)
        draw.rectangle([x_min, y_min, x_max, y_max], outline=color[:3], width=2)
        label = f"{report['component_id']} {component_label(report['severity_level'])}"
        label_y = max(0, y_min - 14)
        label_width = max(62, len(label) * 6)
        draw.rectangle([x_min, label_y, x_min + label_width, label_y + 13], fill=(255, 255, 255))
        draw.text((x_min + 2, label_y + 1), label, fill=color[:3])
    combined = Image.alpha_composite(image, overlay)
    legend = build_component_legend(combined.convert("RGB"), component_reports)
    legend.save(path)


def save_simple_effect_view(
    original_rgb: np.ndarray,
    accepted_mask: np.ndarray,
    component_reports: list[dict[str, str]],
    effect_path: Path,
) -> None:
    effect_path.parent.mkdir(parents=True, exist_ok=True)
    original = Image.fromarray(original_rgb.astype(np.uint8), mode="RGB")
    circled = original.copy()
    draw = ImageDraw.Draw(circled)
    display_groups = crack_display_groups_from_mask(accepted_mask)
    if not display_groups:
        display_groups = crack_display_groups_from_reports(component_reports, original.width, original.height)
    for group in display_groups:
        draw.ellipse(group["bbox"], outline=DISPLAY_CRACK_OUTLINE_COLOR, width=5)

    mask_image = Image.fromarray((accepted_mask.astype(np.uint8) * 255), mode="L").convert("RGB")
    panels = [
        ("Original", original),
        ("Crack location", circled),
        ("Binary mask", mask_image),
    ]
    label_height = 28
    gap = 12
    width = original.width * 3 + gap * 2
    height = original.height + label_height
    canvas = Image.new("RGB", (width, height), "white")
    draw_canvas = ImageDraw.Draw(canvas)
    x = 0
    for label, image in panels:
        draw_canvas.text((x + 8, 8), label, fill=(15, 23, 42))
        canvas.paste(image, (x, label_height))
        x += original.width + gap
    canvas.save(effect_path)


def crack_display_groups_from_mask(accepted_mask: np.ndarray) -> list[dict[str, Any]]:
    image_height, image_width = accepted_mask.shape
    groups: list[dict[str, Any]] = []
    for component in connected_components(accepted_mask.astype(bool)):
        if len(component) < DISPLAY_GROUP_MIN_AREA_PX:
            continue
        ys = [point[0] for point in component]
        xs = [point[1] for point in component]
        bbox = (
            max(0, min(xs) - DISPLAY_GROUP_PADDING_PX),
            max(0, min(ys) - DISPLAY_GROUP_PADDING_PX),
            min(image_width - 1, max(xs) + DISPLAY_GROUP_PADDING_PX),
            min(image_height - 1, max(ys) + DISPLAY_GROUP_PADDING_PX),
        )
        groups.append({"bbox": bbox, "component_count": 1})

    return merge_display_groups(groups)


def crack_display_groups_from_reports(
    component_reports: list[dict[str, str]],
    image_width: int,
    image_height: int,
) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    for report in component_reports:
        if report["severity_level"] == "待复核":
            continue
        bbox = (
            max(0, int(report["bbox_x_min"]) - DISPLAY_GROUP_PADDING_PX),
            max(0, int(report["bbox_y_min"]) - DISPLAY_GROUP_PADDING_PX),
            min(image_width - 1, int(report["bbox_x_max"]) + DISPLAY_GROUP_PADDING_PX),
            min(image_height - 1, int(report["bbox_y_max"]) + DISPLAY_GROUP_PADDING_PX),
        )
        groups.append({"bbox": bbox, "component_count": 1})

    return merge_display_groups(groups)


def merge_display_groups(groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged = True
    while merged:
        merged = False
        next_groups: list[dict[str, Any]] = []
        for group in groups:
            for existing in next_groups:
                if padded_bboxes_intersect(group["bbox"], existing["bbox"], DISPLAY_GROUP_MERGE_GAP_PX):
                    existing["bbox"] = merge_bboxes(existing["bbox"], group["bbox"])
                    existing["component_count"] += int(group["component_count"])
                    merged = True
                    break
            else:
                next_groups.append(dict(group))
        groups = next_groups

    groups.sort(key=lambda group: (group["bbox"][1], group["bbox"][0]))
    return groups


def padded_bboxes_intersect(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
    padding: int,
) -> bool:
    return not (
        first[2] + padding < second[0]
        or second[2] + padding < first[0]
        or first[3] + padding < second[1]
        or second[3] + padding < first[1]
    )


def merge_bboxes(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    return (
        min(first[0], second[0]),
        min(first[1], second[1]),
        max(first[2], second[2]),
        max(first[3], second[3]),
    )


def component_color(severity_level: str) -> tuple[int, int, int, int]:
    return {
        "轻度": (34, 197, 94, 180),
        "中度": (245, 158, 11, 190),
        "重度": (239, 68, 68, 200),
        "待复核": (147, 51, 234, 210),
    }.get(severity_level, (59, 130, 246, 180))


def component_label(severity_level: str) -> str:
    return {
        "轻度": "mild",
        "中度": "moderate",
        "重度": "severe",
        "待复核": "review",
    }.get(severity_level, "unknown")


def build_component_legend(image: Image.Image, component_reports: list[dict[str, str]]) -> Image.Image:
    panel_width = 260
    margin = 12
    output = Image.new("RGB", (image.width + panel_width, image.height), "white")
    output.paste(image, (0, 0))
    draw = ImageDraw.Draw(output)
    x = image.width + margin
    y = margin
    draw.text((x, y), "Crack assessment", fill=(15, 23, 42))
    y += 22
    draw.text((x, y), "mild/moderate/severe/review", fill=(71, 85, 105))
    y += 24
    if not component_reports:
        draw.text((x, y), "No crack component detected", fill=(71, 85, 105))
        return output
    for report in component_reports[:10]:
        color = component_color(report["severity_level"])[:3]
        draw.rectangle([x, y + 3, x + 10, y + 13], fill=color)
        line = (
            f"{report['component_id']} {component_label(report['severity_level'])} "
            f"L={report['length_px']} W={float(report['average_width_px']):.1f}"
        )
        draw.text((x + 16, y), line[:38], fill=(15, 23, 42))
        y += 18
        if report["review_reason"]:
            draw.text((x + 16, y), f"reason: {report['review_reason']}"[:38], fill=(100, 116, 139))
            y += 16
    return output


def save_analysis_chain(
    preview_path: Path,
    mask_path: Path,
    skeleton_path: Path,
    overlay_path: Path,
    annotated_path: Path,
    chain_path: Path,
    waypoint_id: str,
    stamp_ns: str,
    metrics: dict[str, Any],
    component_reports: list[dict[str, str]],
) -> None:
    chain_path.parent.mkdir(parents=True, exist_ok=True)
    panel_width = 180
    panel_height = 150
    label_height = 28
    margin = 18
    gap = 14
    metrics_width = 250
    width = margin * 2 + panel_width * 5 + metrics_width + gap * 5
    height = margin * 2 + label_height + panel_height
    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)

    panels = [
        ("1 Capture", preview_path),
        ("2 Annotated result", annotated_path),
        ("3 Crack mask", mask_path),
        ("4 Skeleton", skeleton_path),
        ("5 Overlay", overlay_path),
    ]
    x = margin
    for label, path in panels:
        draw.text((x, margin), label, fill=(31, 41, 55))
        image = Image.open(path).convert("RGB")
        image.thumbnail((panel_width, panel_height), get_lanczos_resample())
        y = margin + label_height + (panel_height - image.height) // 2
        canvas.paste(image, (x + (panel_width - image.width) // 2, y))
        draw.rectangle(
            [x, margin + label_height, x + panel_width, margin + label_height + panel_height],
            outline=(203, 213, 225),
            width=1,
        )
        x += panel_width + gap

    accepted_count = sum(1 for report in component_reports if report["severity_level"] != "待复核")
    review_count = sum(1 for report in component_reports if report["severity_level"] == "待复核")
    draw.text((x, margin), "6 Damage metrics", fill=(31, 41, 55))
    metric_lines = [
        f"waypoint: {waypoint_id}",
        f"stamp_ns: {stamp_ns}",
        f"area_px: {metrics['area_px']}",
        f"length_px: {metrics['length_px']}",
        f"avg_width_px: {metrics['average_width_px']:.2f}",
        f"max_width_px: {metrics['max_width_px']}",
        f"components: {metrics['component_count']}",
        f"accepted: {accepted_count}, review: {review_count}",
    ]
    metrics_box = [x, margin + label_height, x + metrics_width, margin + label_height + panel_height]
    draw.rectangle(metrics_box, fill=(248, 250, 252), outline=(203, 213, 225), width=1)
    text_y = margin + label_height + 14
    for line in metric_lines:
        draw.text((x + 12, text_y), line, fill=(15, 23, 42))
        text_y += 18

    canvas.save(chain_path)


def sanitize_stem(value: str) -> str:
    return "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in str(value))


class InspectionAnalyzerNode(Node):
    def __init__(self):
        if rclpy is None:
            raise RuntimeError("rclpy is required to run InspectionAnalyzerNode")
        super().__init__("inspection_analyzer")
        self.declare_parameter("capture_dir", str(DEFAULT_CAPTURE_DIR))
        self.declare_parameter("output_dir", "")
        self.declare_parameter("image_width", 640)
        self.declare_parameter("image_height", 480)
        self.declare_parameter("min_component_area", 20)
        self.declare_parameter("max_image_side", 1200)
        self.declare_parameter("check_interval_s", 2.0)

        self.timer = self.create_timer(float(self.get_parameter("check_interval_s").value), self.check_new_captures)
        self.get_logger().info("Inspection analyzer started; waiting for UAV capture_index.csv updates.")

    def check_new_captures(self) -> None:
        capture_dir = Path(str(self.get_parameter("capture_dir").value)).expanduser()
        output_dir_raw = str(self.get_parameter("output_dir").value).strip()
        output_dir = Path(output_dir_raw).expanduser() if output_dir_raw else None
        max_image_side = int(self.get_parameter("max_image_side").value)
        try:
            summary = analyze_capture_index(
                capture_dir=capture_dir,
                output_dir=output_dir,
                image_width=int(self.get_parameter("image_width").value),
                image_height=int(self.get_parameter("image_height").value),
                min_component_area=int(self.get_parameter("min_component_area").value),
                max_image_side=max_image_side if max_image_side > 0 else None,
            )
        except FileNotFoundError:
            return
        except Exception as exc:
            self.get_logger().error(f"Inspection analysis failed: {exc}")
            return

        if int(summary["processed_count"]) > 0:
            self.get_logger().info(
                f"Analyzed {summary['processed_count']} new UAV captures; metrics: {summary['metrics_csv']}"
            )


def main(args: Any = None) -> None:
    if rclpy is None:
        raise RuntimeError("rclpy is required to run inspection_analyzer")
    rclpy.init(args=args)
    node = InspectionAnalyzerNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
