"""Run the offline PX4/Gazebo crack-inspection analysis closed loop."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.core.crack_engineering_quantification import (  # noqa: E402
    measure_crack_mask,
)
from src.evaluation.simulated_bridge_crack_refinement import (  # noqa: E402
    refine_simulated_bridge_mask,
)
from src.evaluation.segmentation_metrics import skeletonize  # noqa: E402


FINAL_MODEL_DIR = (
    PROJECT_ROOT
    / "crackmamba_workspace"
    / "nnUNet_results"
    / "Dataset502_SDNETStructureCrackSample"
    / "nnUNetTrainerCrackMambaFinal__nnUNetPlans__2d"
)
GEOMETRY_CONFIG_PATH = (
    PROJECT_ROOT
    / "configs"
    / "crackmamba_final_geometry.json"
)
DEFAULT_CAPTURE_DIR = (
    PROJECT_ROOT / "output" / "uav_inspection_captures_px4_sitl"
)
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output" / "inspection_closed_loop"
DEFAULT_INSPECTION_ROI = (0.20, 0.10, 0.80, 0.90)


@dataclass(frozen=True)
class SelectedCapture:
    waypoint_id: str
    stamp_ns: int
    image_path: Path
    position_ned: tuple[float, float, float]
    quaternion_wxyz: tuple[float, float, float, float]

    @property
    def case_id(self) -> str:
        return f"{self.waypoint_id}_{self.stamp_ns}"


@dataclass(frozen=True)
class ClosedLoopConfig:
    capture_dir: Path
    output_dir: Path
    image_width: int = 848
    image_height: int = 480
    expected_waypoints: int = 4
    model_input_size: int = 256
    max_foreground_ratio: float = 0.05
    min_normalized_skeleton_length: float = 0.08
    max_normalized_skeleton_length: float = 0.80
    inspection_roi: tuple[float, float, float, float] = (
        DEFAULT_INSPECTION_ROI
    )
    inference_python: Path = Path(sys.executable)
    model_dir: Path = FINAL_MODEL_DIR

    @property
    def checkpoint_path(self) -> Path:
        return self.model_dir.expanduser().resolve() / "fold_0" / "checkpoint_best.pth"


@dataclass(frozen=True)
class PipelineContext:
    config: ClosedLoopConfig
    captures: tuple[SelectedCapture, ...]
    input_dir: Path
    pack_dir: Path


StageFunction = Callable[[PipelineContext], dict[str, object]]


@dataclass(frozen=True)
class PipelineStages:
    infer: StageFunction
    postprocess: StageFunction
    quantify: StageFunction
    project: StageFunction
    report: StageFunction


def read_capture_index(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing capture index: {path}")
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def select_stable_captures(
    rows: list[dict[str, str]],
    image_width: int,
    image_height: int,
    expected_waypoints: int,
) -> list[SelectedCapture]:
    if image_width < 1 or image_height < 1:
        raise ValueError("Image dimensions must be positive")
    if expected_waypoints < 1:
        raise ValueError("expected_waypoints must be positive")
    expected_bytes = image_width * image_height * 3
    latest_by_waypoint: dict[str, SelectedCapture] = {}
    for row in rows:
        capture = parse_valid_capture(row, expected_bytes)
        if capture is None:
            continue
        current = latest_by_waypoint.get(capture.waypoint_id)
        if current is None or capture.stamp_ns > current.stamp_ns:
            latest_by_waypoint[capture.waypoint_id] = capture
    selected = sorted(
        latest_by_waypoint.values(),
        key=lambda capture: capture.waypoint_id,
    )
    if len(selected) != expected_waypoints:
        raise ValueError(
            f"Expected {expected_waypoints} valid inspection waypoints, "
            f"found {len(selected)}"
        )
    return selected


def parse_valid_capture(
    row: dict[str, str],
    expected_bytes: int,
) -> SelectedCapture | None:
    waypoint_id = row.get("waypoint_id", "").strip()
    try:
        stamp_ns = int(row.get("stamp_ns", ""))
        image_path = Path(row.get("image_path", "")).expanduser().resolve()
        position = tuple(
            float(row.get(field, ""))
            for field in ("x_ned", "y_ned", "z_ned")
        )
        quaternion = tuple(
            float(row.get(field, ""))
            for field in ("qw", "qx", "qy", "qz")
        )
    except (TypeError, ValueError, OSError):
        return None
    if (
        not waypoint_id
        or stamp_ns < 0
        or not image_path.is_file()
        or image_path.stat().st_size < expected_bytes
        or not all(math.isfinite(value) for value in position + quaternion)
    ):
        return None
    return SelectedCapture(
        waypoint_id=waypoint_id,
        stamp_ns=stamp_ns,
        image_path=image_path,
        position_ned=(position[0], position[1], position[2]),
        quaternion_wxyz=(
            quaternion[0],
            quaternion[1],
            quaternion[2],
            quaternion[3],
        ),
    )


def normalized_roi_bounds(
    image_width: int,
    image_height: int,
    roi: tuple[float, float, float, float] = DEFAULT_INSPECTION_ROI,
) -> tuple[int, int, int, int]:
    if image_width < 1 or image_height < 1:
        raise ValueError("Image dimensions must be positive")
    left_ratio, top_ratio, right_ratio, bottom_ratio = roi
    if not (
        0.0 <= left_ratio < right_ratio <= 1.0
        and 0.0 <= top_ratio < bottom_ratio <= 1.0
    ):
        raise ValueError("ROI ratios must define a non-empty unit rectangle")
    left = round(image_width * left_ratio)
    top = round(image_height * top_ratio)
    right = round(image_width * right_ratio)
    bottom = round(image_height * bottom_ratio)
    if right <= left or bottom <= top:
        raise ValueError("ROI is empty at the requested image resolution")
    return left, top, right, bottom


def stage_selected_captures(
    captures: list[SelectedCapture],
    output_dir: Path,
    image_width: int,
    image_height: int,
    model_input_size: int,
    inspection_roi: tuple[float, float, float, float] = (
        DEFAULT_INSPECTION_ROI
    ),
) -> tuple[Path, Path]:
    output_dir = output_dir.resolve()
    input_dir = output_dir / "input"
    pack_dir = output_dir / "pack"
    pack_image_dir = pack_dir / "images"
    input_dir.mkdir(parents=True, exist_ok=True)
    pack_image_dir.mkdir(parents=True, exist_ok=True)
    for directory in (input_dir, pack_image_dir):
        for stale_path in directory.glob("*.png"):
            stale_path.unlink()

    manifest_rows: list[dict[str, str]] = []
    selected_rows: list[dict[str, str]] = []
    expected_bytes = image_width * image_height * 3
    roi_bounds = normalized_roi_bounds(
        image_width,
        image_height,
        inspection_roi,
    )
    roi_left, roi_top, roi_right, roi_bottom = roi_bounds
    for capture in captures:
        raw_bytes = capture.image_path.read_bytes()
        image = Image.frombytes(
            "RGB",
            (image_width, image_height),
            raw_bytes[:expected_bytes],
        )
        input_path = input_dir / f"{capture.case_id}_0000.png"
        pack_path = pack_image_dir / f"{capture.case_id}.png"
        roi_image = image.crop(roi_bounds)
        letterbox_image(roi_image, model_input_size).save(input_path)
        image.save(pack_path)
        manifest_rows.append(
            {
                "case_id": capture.case_id,
                "image_path": f"images/{capture.case_id}.png",
                "draft_mask_path": "",
                "annotation_status": "human_spot_checked",
            }
        )
        selected_rows.append(
            {
                "case_id": capture.case_id,
                "waypoint_id": capture.waypoint_id,
                "stamp_ns": str(capture.stamp_ns),
                "source_image_path": str(capture.image_path),
                "input_path": str(input_path),
                "x_ned": str(capture.position_ned[0]),
                "y_ned": str(capture.position_ned[1]),
                "z_ned": str(capture.position_ned[2]),
                "qw": str(capture.quaternion_wxyz[0]),
                "qx": str(capture.quaternion_wxyz[1]),
                "qy": str(capture.quaternion_wxyz[2]),
                "qz": str(capture.quaternion_wxyz[3]),
                "selection_reason": "latest_valid_stamp_per_waypoint",
                "model_transform": (
                    f"surface_roi_{roi_left}_{roi_top}_"
                    f"{roi_right}_{roi_bottom}_then_letterbox_"
                    f"{model_input_size}x{model_input_size}"
                ),
                "roi_left": str(roi_left),
                "roi_top": str(roi_top),
                "roi_right": str(roi_right),
                "roi_bottom": str(roi_bottom),
            }
        )
    write_rows(
        pack_dir / "annotation_manifest.csv",
        manifest_rows,
        ["case_id", "image_path", "draft_mask_path", "annotation_status"],
    )
    write_rows(
        output_dir / "selected_captures.csv",
        selected_rows,
        [
            "case_id",
            "waypoint_id",
            "stamp_ns",
            "source_image_path",
            "input_path",
            "x_ned",
            "y_ned",
            "z_ned",
            "qw",
            "qx",
            "qy",
            "qz",
            "selection_reason",
            "model_transform",
            "roi_left",
            "roi_top",
            "roi_right",
            "roi_bottom",
        ],
    )
    return input_dir, pack_dir


def write_rows(
    path: Path,
    rows: list[dict[str, str]],
    fieldnames: list[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run_closed_loop(
    config: ClosedLoopConfig,
    stages: PipelineStages,
) -> dict[str, object]:
    capture_dir = config.capture_dir.resolve()
    output_dir = config.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    capture_rows = read_capture_index(capture_dir / "capture_index.csv")
    captures = select_stable_captures(
        capture_rows,
        image_width=config.image_width,
        image_height=config.image_height,
        expected_waypoints=config.expected_waypoints,
    )
    input_dir, pack_dir = stage_selected_captures(
        captures,
        output_dir=output_dir,
        image_width=config.image_width,
        image_height=config.image_height,
        model_input_size=config.model_input_size,
        inspection_roi=config.inspection_roi,
    )
    context = PipelineContext(
        config=replace(config, capture_dir=capture_dir, output_dir=output_dir),
        captures=tuple(captures),
        input_dir=input_dir,
        pack_dir=pack_dir,
    )
    stage_names = ("infer", "postprocess", "quantify", "project", "report")
    summary: dict[str, object] = {
        "status": "running",
        "capture_index_count": len(capture_rows),
        "selected_capture_count": len(captures),
        "selected_case_ids": [capture.case_id for capture in captures],
        "output_dir": str(output_dir),
        "stages": {
            name: {"status": "pending"}
            for name in stage_names
        },
    }
    summary_path = output_dir / "pipeline_summary.json"
    write_json(summary_path, summary)
    for name in stage_names:
        stage_state = summary["stages"][name]
        stage_state["status"] = "running"
        write_json(summary_path, summary)
        try:
            result = getattr(stages, name)(context)
        except Exception as error:
            stage_state["status"] = "failed"
            summary["status"] = "failed"
            summary["failed_stage"] = name
            summary["error"] = {
                "type": type(error).__name__,
                "message": str(error),
            }
            write_json(summary_path, summary)
            raise
        stage_state["status"] = "completed"
        stage_state["result"] = result
        write_json(summary_path, summary)
    summary["status"] = "completed"
    write_json(summary_path, summary)
    return summary


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def build_inference_command(context: PipelineContext) -> list[str]:
    return [
        # Preserve the virtual environment's Python symlink.
        str(context.config.inference_python.expanduser().absolute()),
        str(PROJECT_ROOT / "scripts" / "predict_crackmamba_direct.py"),
        "--input-dir",
        str(context.input_dir),
        "--output-dir",
        str(context.config.output_dir / "native_predictions"),
        "--model-dir",
        str(context.config.checkpoint_path.parent.parent),
        "--checkpoint-name",
        "checkpoint_best.pth",
        "--device",
        "cuda",
    ]


def quantify_cleaned_predictions(
    context: PipelineContext,
) -> dict[str, object]:
    output_dir = context.config.output_dir
    final_dir = output_dir / "final_predictions"
    analysis_dir = output_dir / "analysis"
    skeleton_dir = analysis_dir / "skeletons"
    overlay_dir = analysis_dir / "overlays"
    skeleton_dir.mkdir(parents=True, exist_ok=True)
    overlay_dir.mkdir(parents=True, exist_ok=True)
    measurements: list[dict[str, object]] = []
    projection_rows: list[dict[str, object]] = []
    for capture in context.captures:
        mask_path = final_dir / f"{capture.case_id}_mask.png"
        image_path = context.pack_dir / "images" / f"{capture.case_id}.png"
        if not mask_path.is_file():
            raise FileNotFoundError(f"Missing cleaned mask: {mask_path}")
        with Image.open(mask_path) as image:
            mask = np.asarray(image.convert("L"), dtype=np.uint8) > 0
        with Image.open(image_path) as image:
            original = np.asarray(image.convert("RGB"), dtype=np.uint8)
        if mask.shape != original.shape[:2]:
            raise ValueError(
                f"Mask/image size mismatch for {capture.case_id}"
            )
        measurement = measure_crack_mask(mask)
        foreground_ratio = measurement.area_px / mask.size
        normalized_skeleton_length = (
            measurement.length_px
            / math.hypot(mask.shape[1], mask.shape[0])
        )
        mask_quality_status = "accepted"
        mask_quality_reason = ""
        if measurement.area_px == 0:
            mask_quality_status = "no_crack"
            mask_quality_reason = "empty_mask"
        elif foreground_ratio > context.config.max_foreground_ratio:
            mask_quality_status = "review_required"
            mask_quality_reason = "excessive_foreground_ratio"
        elif (
            normalized_skeleton_length
            < context.config.min_normalized_skeleton_length
        ):
            mask_quality_status = "review_required"
            mask_quality_reason = "insufficient_normalized_skeleton_length"
        elif (
            normalized_skeleton_length
            > context.config.max_normalized_skeleton_length
        ):
            mask_quality_status = "review_required"
            mask_quality_reason = (
                "excessive_normalized_skeleton_length"
            )
        skeleton = skeletonize(mask)
        skeleton_path = (
            skeleton_dir / f"{capture.case_id}_skeleton.png"
        )
        overlay_path = overlay_dir / f"{capture.case_id}_measurement.png"
        Image.fromarray(
            skeleton.astype(np.uint8) * 255,
            mode="L",
        ).save(skeleton_path)
        save_mask_overlay(original, mask, overlay_path)
        measurement_row: dict[str, object] = {
            "case_id": capture.case_id,
            "waypoint_id": capture.waypoint_id,
            "stamp_ns": capture.stamp_ns,
            "source_model": (
                "CrackMambaFinalTopologyBoundaryGeometry"
            ),
            "image_path": str(image_path),
            "mask_path": str(mask_path),
            "skeleton_path": str(skeleton_path),
            "overlay_path": str(overlay_path),
            "foreground_ratio": foreground_ratio,
            "normalized_skeleton_length": (
                normalized_skeleton_length
            ),
            "mask_quality_status": mask_quality_status,
            "mask_quality_reason": mask_quality_reason,
            **measurement.to_dict(),
        }
        measurements.append(measurement_row)
        if mask_quality_status == "accepted":
            projection_rows.append(
                {
                    "waypoint_id": capture.waypoint_id,
                    "stamp_ns": str(capture.stamp_ns),
                    "skeleton_path": str(skeleton_path),
                    "mask_path": str(mask_path),
                    "x_ned": capture.position_ned[0],
                    "y_ned": capture.position_ned[1],
                    "z_ned": capture.position_ned[2],
                    "qw": capture.quaternion_wxyz[0],
                    "qx": capture.quaternion_wxyz[1],
                    "qy": capture.quaternion_wxyz[2],
                    "qz": capture.quaternion_wxyz[3],
                    "severity_level": measurement.grade,
                }
            )
    write_object_rows(
        analysis_dir / "measurements.csv",
        measurements,
    )
    write_json(analysis_dir / "measurements.json", measurements)
    write_object_rows(
        analysis_dir / "inspection_analysis_metrics.csv",
        projection_rows,
        fieldnames=[
            "waypoint_id",
            "stamp_ns",
            "skeleton_path",
            "mask_path",
            "x_ned",
            "y_ned",
            "z_ned",
            "qw",
            "qx",
            "qy",
            "qz",
            "severity_level",
        ],
    )
    contact_sheet_path = analysis_dir / "inspection_demo_contact_sheet.png"
    build_inspection_demo_contact_sheet(
        measurements,
        contact_sheet_path,
    )
    summary = {
        "cases": len(measurements),
        "calibrated_cases": sum(
            row["measurement_status"] == "calibrated"
            for row in measurements
        ),
        "calibration_required_cases": sum(
            row["measurement_status"] == "calibration_required"
            for row in measurements
        ),
        "accepted_mask_cases": len(projection_rows),
        "no_crack_cases": sum(
            row["mask_quality_status"] == "no_crack"
            for row in measurements
        ),
        "review_required_cases": (
            sum(
                row["mask_quality_status"] == "review_required"
                for row in measurements
            )
        ),
        "max_foreground_ratio": (
            context.config.max_foreground_ratio
        ),
        "min_normalized_skeleton_length": (
            context.config.min_normalized_skeleton_length
        ),
        "max_normalized_skeleton_length": (
            context.config.max_normalized_skeleton_length
        ),
        "measurements_csv": str(analysis_dir / "measurements.csv"),
        "projection_metrics_csv": str(
            analysis_dir / "inspection_analysis_metrics.csv"
        ),
        "demo_contact_sheet": str(contact_sheet_path),
    }
    write_json(analysis_dir / "quantification_summary.json", summary)
    return summary


def build_inspection_demo_contact_sheet(
    measurements: list[dict[str, object]],
    output_path: Path,
    thumbnail_size: tuple[int, int] = (240, 136),
) -> None:
    if not measurements:
        raise ValueError("No measurements available for contact sheet")
    thumb_width, thumb_height = thumbnail_size
    label_height = 44
    padding = 12
    columns = 3
    rows = len(measurements)
    canvas_width = (
        columns * thumb_width
        + (columns + 1) * padding
    )
    canvas_height = rows * (thumb_height + label_height + padding) + padding
    canvas = Image.new("RGB", (canvas_width, canvas_height), "white")
    draw = ImageDraw.Draw(canvas)
    headers = ("original", "overlay", "mask")
    for column, header in enumerate(headers):
        x = padding + column * (thumb_width + padding)
        draw.text((x, 4), header, fill=(31, 41, 55))
    for row_index, row in enumerate(measurements):
        y = padding + row_index * (thumb_height + label_height + padding)
        image_paths = (
            Path(str(row["image_path"])),
            Path(str(row["overlay_path"])),
            Path(str(row["mask_path"])),
        )
        for column, path in enumerate(image_paths):
            x = padding + column * (thumb_width + padding)
            with Image.open(path) as image:
                tile = image.convert("RGB")
                tile.thumbnail(thumbnail_size)
                framed = Image.new("RGB", thumbnail_size, (245, 245, 245))
                offset = (
                    (thumb_width - tile.width) // 2,
                    (thumb_height - tile.height) // 2,
                )
                framed.paste(tile, offset)
            canvas.paste(framed, (x, y + 18))
        status = str(row["mask_quality_status"])
        reason = str(row["mask_quality_reason"])
        status_color = {
            "accepted": (22, 163, 74),
            "review_required": (220, 38, 38),
            "no_crack": (75, 85, 99),
        }.get(status, (31, 41, 55))
        label = (
            f"{row['case_id']} | {status}"
            + (f" / {reason}" if reason else "")
        )
        draw.text((padding, y + thumb_height + 22), label, fill=status_color)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path)


def save_mask_overlay(
    original: np.ndarray,
    mask: np.ndarray,
    path: Path,
) -> None:
    overlay = original.astype(np.float32)
    overlay[mask] = (
        overlay[mask] * 0.35
        + np.array([239, 68, 68], dtype=np.float32) * 0.65
    )
    Image.fromarray(
        np.clip(overlay, 0, 255).astype(np.uint8),
        mode="RGB",
    ).save(path)


def write_object_rows(
    path: Path,
    rows: list[dict[str, object]],
    fieldnames: list[str] | None = None,
) -> None:
    if not rows and fieldnames is None:
        raise ValueError(f"No rows available for {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames or list(rows[0]),
        )
        writer.writeheader()
        writer.writerows(
            {
                key: "" if value is None else value
                for key, value in row.items()
            }
            for row in rows
        )


def run_final_inference(
    context: PipelineContext,
    command_runner: Callable[..., object] = subprocess.run,
) -> dict[str, object]:
    command = build_inference_command(context)
    command_runner(
        command,
        check=True,
        cwd=PROJECT_ROOT,
        env=build_inference_environment(),
    )
    native_dir = context.config.output_dir / "native_predictions"
    summary_path = native_dir / "direct_prediction_summary.json"
    if not summary_path.is_file():
        raise FileNotFoundError(
            f"Missing inference summary: {summary_path}"
        )
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    raw_dir = context.config.output_dir / "raw_predictions"
    raw_dir.mkdir(parents=True, exist_ok=True)
    for stale_path in raw_dir.glob("*_mask.png"):
        stale_path.unlink()
    foreground_pixels = 0
    for capture in context.captures:
        native_path = native_dir / f"{capture.case_id}.png"
        if not native_path.is_file():
            raise FileNotFoundError(
                f"Missing native prediction: {native_path}"
            )
        with Image.open(native_path) as image:
            native_mask = image.convert("L")
            roi_bounds = normalized_roi_bounds(
                context.config.image_width,
                context.config.image_height,
                context.config.inspection_roi,
            )
            roi_width = roi_bounds[2] - roi_bounds[0]
            roi_height = roi_bounds[3] - roi_bounds[1]
            restored_roi_mask = restore_letterbox_mask(
                native_mask,
                original_size=(roi_width, roi_height),
                model_input_size=context.config.model_input_size,
            )
            restored_mask = Image.new(
                "L",
                (
                    context.config.image_width,
                    context.config.image_height,
                ),
                color=0,
            )
            restored_mask.paste(
                restored_roi_mask,
                (roi_bounds[0], roi_bounds[1]),
            )
            mask = np.asarray(restored_mask, dtype=np.uint8) > 0
        foreground_pixels += int(np.count_nonzero(mask))
        Image.fromarray(mask.astype(np.uint8) * 255, mode="L").save(
            raw_dir / f"{capture.case_id}_mask.png"
        )
    if int(summary.get("cases", -1)) != len(context.captures):
        raise ValueError(
            "Inference summary case count does not match selected captures"
        )
    return {
        **summary,
        "checkpoint": str(context.config.checkpoint_path),
        "raw_prediction_dir": str(raw_dir),
        "normalized_foreground_pixels": foreground_pixels,
    }


def build_inference_environment() -> dict[str, str]:
    environment = os.environ.copy()
    existing_pythonpath = environment.get("PYTHONPATH", "")
    pythonpath = str(PROJECT_ROOT)
    if existing_pythonpath:
        pythonpath += os.pathsep + existing_pythonpath
    workspace = PROJECT_ROOT / "crackmamba_workspace"
    environment.update(
        {
            "PYTHONPATH": pythonpath,
            "PYTHONUNBUFFERED": "1",
            "nnUNet_raw": str(workspace / "nnUNet_raw"),
            "nnUNet_preprocessed": str(
                workspace / "nnUNet_preprocessed"
            ),
            "nnUNet_results": str(workspace / "nnUNet_results"),
        }
    )
    return environment


def letterbox_image(
    image: Image.Image,
    model_input_size: int,
) -> Image.Image:
    if model_input_size < 1:
        raise ValueError("model_input_size must be positive")
    resized_width, resized_height, left, top = letterbox_geometry(
        image.size,
        model_input_size,
    )
    resized = image.resize(
        (resized_width, resized_height),
        resample=Image.Resampling.BILINEAR,
    )
    canvas = Image.new(
        "RGB",
        (model_input_size, model_input_size),
        color=(192, 192, 192),
    )
    canvas.paste(resized, (left, top))
    return canvas


def restore_letterbox_mask(
    mask: Image.Image,
    original_size: tuple[int, int],
    model_input_size: int,
) -> Image.Image:
    if mask.size != (model_input_size, model_input_size):
        raise ValueError(
            f"Expected {model_input_size}x{model_input_size} native mask, "
            f"got {mask.width}x{mask.height}"
        )
    resized_width, resized_height, left, top = letterbox_geometry(
        original_size,
        model_input_size,
    )
    cropped = mask.crop(
        (left, top, left + resized_width, top + resized_height)
    )
    return cropped.resize(
        original_size,
        resample=Image.Resampling.NEAREST,
    )


def letterbox_geometry(
    original_size: tuple[int, int],
    model_input_size: int,
) -> tuple[int, int, int, int]:
    width, height = original_size
    if width < 1 or height < 1 or model_input_size < 1:
        raise ValueError("Image dimensions must be positive")
    scale = min(model_input_size / width, model_input_size / height)
    resized_width = max(1, round(width * scale))
    resized_height = max(1, round(height * scale))
    left = (model_input_size - resized_width) // 2
    top = (model_input_size - resized_height) // 2
    return resized_width, resized_height, left, top


def apply_simulated_bridge_refinement(
    context: PipelineContext,
) -> dict[str, object]:
    final_dir = context.config.output_dir / "final_predictions"
    audit_rows: list[dict[str, object]] = []
    component_rows: list[dict[str, object]] = []
    input_foreground_pixels = 0
    output_foreground_pixels = 0
    for capture in context.captures:
        image_path = context.pack_dir / "images" / f"{capture.case_id}.png"
        mask_path = final_dir / f"{capture.case_id}_mask.png"
        if not image_path.is_file() or not mask_path.is_file():
            raise FileNotFoundError(
                f"Missing image or mask for {capture.case_id}"
            )
        with Image.open(image_path) as image:
            original = np.asarray(image.convert("RGB"), dtype=np.uint8)
        with Image.open(mask_path) as image:
            candidate = np.asarray(image.convert("L"), dtype=np.uint8) > 0
        result = refine_simulated_bridge_mask(original, candidate)
        refined = result.mask
        audit = result.summary
        input_foreground_pixels += int(audit["input_foreground_pixels"])
        output_foreground_pixels += int(audit["output_foreground_pixels"])
        Image.fromarray(refined.astype(np.uint8) * 255, mode="L").save(
            mask_path
        )
        save_mask_overlay(
            original,
            refined,
            final_dir / f"{capture.case_id}_overlay.png",
        )
        audit_rows.append({"case_id": capture.case_id, **audit})
        for decision in result.decisions:
            component_rows.append(
                {"case_id": capture.case_id, **decision.to_dict()}
            )
    write_object_rows(final_dir / "sim_assist_audit.csv", audit_rows)
    write_object_rows(
        final_dir / "sim_assist_component_audit.csv",
        component_rows,
    )
    summary = {
        "postprocessor": "gazebo_sim_crack_assist_v2",
        "cases": len(audit_rows),
        "input_foreground_pixels": input_foreground_pixels,
        "output_foreground_pixels": output_foreground_pixels,
        "removed_foreground_pixels": (
            input_foreground_pixels - output_foreground_pixels
        ),
        "audit_csv": str(final_dir / "sim_assist_audit.csv"),
        "component_audit_csv": str(
            final_dir / "sim_assist_component_audit.csv"
        ),
    }
    write_json(final_dir / "sim_assist_summary.json", summary)
    return summary


def run_geometry_postprocessing(
    context: PipelineContext,
) -> dict[str, object]:
    from scripts.postprocess_crack_predictions import (
        postprocess_predictions,
    )

    summary = postprocess_predictions(
        source_prediction_dir=(
            context.config.output_dir / "raw_predictions"
        ),
        pack_dir=context.pack_dir,
        config_path=GEOMETRY_CONFIG_PATH,
        output_dir=context.config.output_dir / "final_predictions",
        source_model="CrackMambaFinalTopologyBoundary",
    )
    return {
        **summary,
        "sim_assist": apply_simulated_bridge_refinement(context),
    }


def run_projection(context: PipelineContext) -> dict[str, object]:
    from scripts.project_crack_masks_to_3d import project_analysis_to_3d

    return project_analysis_to_3d(
        metrics_csv=(
            context.config.output_dir
            / "analysis"
            / "inspection_analysis_metrics.csv"
        ),
        output_dir=context.config.output_dir / "projection",
        image_width=context.config.image_width,
        image_height=context.config.image_height,
        max_points_per_capture=500,
    )


def run_report(context: PipelineContext) -> dict[str, object]:
    from scripts.generate_bridge_defect_report import (
        generate_bridge_defect_report,
    )

    projection_dir = context.config.output_dir / "projection"
    result = generate_bridge_defect_report(
        defect_map_path=projection_dir / "defect_map_3d.json",
        projection_summary_path=projection_dir / "projection_summary.json",
        output_dir=context.config.output_dir / "report",
    )
    quantification_summary = json.loads(
        (
            context.config.output_dir
            / "analysis"
            / "quantification_summary.json"
        ).read_text(encoding="utf-8")
    )
    report_path = Path(str(result["report_md"]))
    with report_path.open("a", encoding="utf-8") as file:
        file.write(
            "\n## Mask Quality Gate\n\n"
            f"- accepted_mask_cases: "
            f"`{quantification_summary['accepted_mask_cases']}`\n"
            f"- no_crack_cases: "
            f"`{quantification_summary['no_crack_cases']}`\n"
            f"- review_required_cases: "
            f"`{quantification_summary['review_required_cases']}`\n"
            f"- max_foreground_ratio: "
            f"`{quantification_summary['max_foreground_ratio']}`\n"
            f"- min_normalized_skeleton_length: "
            f"`{quantification_summary['min_normalized_skeleton_length']}`\n"
            f"- max_normalized_skeleton_length: "
            f"`{quantification_summary['max_normalized_skeleton_length']}`\n"
            "- 只有通过质量门的 mask 才进入三维缺陷统计；"
            "被拦截结果仍保留在 analysis 与 final_predictions 中供人工复核。\n"
        )
    return {
        **result,
        "accepted_mask_cases": quantification_summary[
            "accepted_mask_cases"
        ],
        "no_crack_cases": quantification_summary["no_crack_cases"],
        "review_required_cases": quantification_summary[
            "review_required_cases"
        ],
    }


def production_stages() -> PipelineStages:
    return PipelineStages(
        infer=run_final_inference,
        postprocess=run_geometry_postprocessing,
        quantify=quantify_cleaned_predictions,
        project=run_projection,
        report=run_report,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--capture-dir",
        type=Path,
        default=DEFAULT_CAPTURE_DIR,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )
    parser.add_argument(
        "--inference-python",
        type=Path,
        default=Path(sys.executable),
        help="Path to the CrackMamba environment's Python (default: current Python).",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=FINAL_MODEL_DIR,
        help="Model directory containing dataset.json, plans.json, and fold_0/checkpoint_best.pth.",
    )
    parser.add_argument("--image-width", type=int, default=848)
    parser.add_argument("--image-height", type=int, default=480)
    parser.add_argument("--expected-waypoints", type=int, default=4)
    parser.add_argument("--model-input-size", type=int, default=256)
    parser.add_argument(
        "--max-foreground-ratio",
        type=float,
        default=0.05,
    )
    parser.add_argument(
        "--max-normalized-skeleton-length",
        type=float,
        default=0.80,
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = run_closed_loop(
        ClosedLoopConfig(
            capture_dir=args.capture_dir,
            output_dir=args.output_dir,
            image_width=args.image_width,
            image_height=args.image_height,
            expected_waypoints=args.expected_waypoints,
            model_input_size=args.model_input_size,
            inference_python=args.inference_python,
            model_dir=args.model_dir,
            max_foreground_ratio=args.max_foreground_ratio,
            max_normalized_skeleton_length=(
                args.max_normalized_skeleton_length
            ),
        ),
        stages=production_stages(),
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
