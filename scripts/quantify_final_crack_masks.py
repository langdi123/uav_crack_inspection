"""Generate calibration-aware crack measurements from final prediction masks."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.prepare_crackmamba_evaluation_pack import (  # noqa: E402
    accepted_rows,
    resolve_pack_path,
)
from src.core.crack_engineering_quantification import (  # noqa: E402
    DamageGradeProfile,
    PlanarCalibration,
    measure_crack_mask,
)


PACK_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "human_ground_truth"
    / "Dataset502_test"
)
PREDICTION_DIR = (
    PROJECT_ROOT
    / "output"
    / "crackmamba_final_geometry"
    / "test_predictions"
)
OUTPUT_DIR = PROJECT_ROOT / "output" / "engineering_quantification"


def quantify_prediction_pack(
    pack_dir: Path = PACK_DIR,
    prediction_dir: Path = PREDICTION_DIR,
    output_dir: Path = OUTPUT_DIR,
    calibration_path: Path | None = None,
    grade_profile_path: Path | None = None,
    source_model: str = "CrackMambaFinalTopologyBoundaryGeometry",
) -> dict[str, Any]:
    pack_dir = pack_dir.resolve()
    prediction_dir = prediction_dir.resolve()
    output_dir = output_dir.resolve()
    rows = accepted_rows(pack_dir)
    calibration_config = load_optional_json(calibration_path)
    grade_profile = load_grade_profile(grade_profile_path)

    output_dir.mkdir(parents=True, exist_ok=True)
    overlay_dir = output_dir / "overlays"
    overlay_dir.mkdir(parents=True, exist_ok=True)
    for stale_path in overlay_dir.glob("*_measurement.png"):
        stale_path.unlink()

    measurement_rows: list[dict[str, Any]] = []
    missing_masks: list[str] = []
    for manifest_row in rows:
        case_id = manifest_row["case_id"]
        mask_path = prediction_dir / f"{case_id}_mask.png"
        if not mask_path.is_file():
            missing_masks.append(case_id)
            continue
        image_path = resolve_pack_path(pack_dir, manifest_row["image_path"])
        original, mask = load_case(image_path, mask_path)
        calibration = calibration_for_case(calibration_config, case_id)
        measurement = measure_crack_mask(
            mask,
            calibration=calibration,
            grade_profile=grade_profile,
        )
        overlay_path = overlay_dir / f"{case_id}_measurement.png"
        save_measurement_overlay(
            overlay_path,
            original,
            mask,
            measurement.to_dict(),
        )
        measurement_rows.append(
            {
                "case_id": case_id,
                "source_model": source_model,
                "image_path": relative_or_absolute(image_path),
                "mask_path": relative_or_absolute(mask_path),
                "overlay_path": relative_or_absolute(overlay_path),
                **measurement.to_dict(),
            }
        )

    if missing_masks:
        raise FileNotFoundError(
            "Missing final prediction masks: " + ", ".join(missing_masks)
        )

    calibrated_cases = sum(
        row["measurement_status"] == "calibrated"
        for row in measurement_rows
    )
    status_counts = count_values(measurement_rows, "grade_status")
    summary: dict[str, Any] = {
        "source_model": source_model,
        "pack_dir": str(pack_dir),
        "prediction_dir": str(prediction_dir),
        "output_dir": str(output_dir),
        "cases": len(measurement_rows),
        "calibrated_cases": calibrated_cases,
        "calibration_required_cases": (
            len(measurement_rows) - calibrated_cases
        ),
        "grade_status_counts": status_counts,
        "physical_result_policy": (
            "Millimetre values are emitted only with an explicit calibration."
        ),
        "damage_grade_policy": (
            "Damage grades require calibration, a sourced threshold profile, "
            "and sufficient image resolution."
        ),
    }
    write_csv(output_dir / "measurements.csv", measurement_rows)
    write_json(output_dir / "measurements.json", measurement_rows)
    write_json(output_dir / "summary.json", summary)
    write_templates(output_dir)
    write_report(output_dir / "engineering_report.md", summary)
    return summary


def load_case(
    image_path: Path,
    mask_path: Path,
) -> tuple[np.ndarray, np.ndarray]:
    with Image.open(image_path) as image:
        original = np.asarray(image.convert("RGB"), dtype=np.uint8)
        size = image.size
    with Image.open(mask_path) as image:
        mask_image = image.convert("L")
        if mask_image.size != size:
            mask_image = mask_image.resize(
                size,
                resample=Image.Resampling.NEAREST,
            )
        mask = np.asarray(mask_image, dtype=np.uint8) > 0
    return original, mask


def load_optional_json(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Missing configuration: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def calibration_for_case(
    config: dict[str, Any] | None,
    case_id: str,
) -> PlanarCalibration | None:
    if config is None:
        return None
    values = config.get("cases", {}).get(case_id, config.get("default"))
    if not values or values.get("mm_per_pixel") is None:
        return None
    return PlanarCalibration(
        mm_per_pixel=float(values["mm_per_pixel"]),
        uncertainty_fraction=float(values.get("uncertainty_fraction", 0.0)),
        source=str(values["source"]),
    )


def load_grade_profile(path: Path | None) -> DamageGradeProfile | None:
    values = load_optional_json(path)
    if values is None or values.get("light_max_width_mm") is None:
        return None
    return DamageGradeProfile(
        light_max_width_mm=float(values["light_max_width_mm"]),
        moderate_max_width_mm=float(values["moderate_max_width_mm"]),
        source=str(values["source"]),
        profile_id=str(values["profile_id"]),
    )


def save_measurement_overlay(
    path: Path,
    original: np.ndarray,
    mask: np.ndarray,
    measurement: dict[str, Any],
) -> None:
    overlay = original.astype(np.float32)
    overlay[mask] = (
        overlay[mask] * 0.35
        + np.array([239, 68, 68], dtype=np.float32) * 0.65
    )
    image = Image.fromarray(
        np.clip(overlay, 0, 255).astype(np.uint8),
        mode="RGB",
    )
    panel_height = 82
    canvas = Image.new("RGB", (image.width, image.height + panel_height), "white")
    canvas.paste(image, (0, 0))
    draw = ImageDraw.Draw(canvas)
    lines = [
        (
            f"pixel: length={measurement['length_px']:.2f}px, "
            f"avg/max width={measurement['average_width_px']:.2f}/"
            f"{measurement['maximum_width_px']:.2f}px"
        ),
        (
            "physical: calibration required"
            if measurement["length_mm"] is None
            else (
                f"physical: length={measurement['length_mm']:.3f}mm, "
                f"max width={measurement['maximum_width_mm']:.3f}mm"
            )
        ),
        (
            f"grade: {measurement['grade']} "
            f"({measurement['grade_status']})"
        ),
    ]
    for index, line in enumerate(lines):
        draw.text((8, image.height + 7 + index * 23), line, fill="black")
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError("No measurements were generated")
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(
            {
                key: "" if value is None else value
                for key, value in row.items()
            }
            for row in rows
        )


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def write_templates(output_dir: Path) -> None:
    write_json(
        output_dir / "calibration_template.json",
        {
            "default": {
                "mm_per_pixel": None,
                "uncertainty_fraction": None,
                "source": (
                    "Fill with calibration-board or validated camera-distance "
                    "calibration provenance"
                ),
            },
            "cases": {},
        },
    )
    write_json(
        output_dir / "damage_grade_template.json",
        {
            "profile_id": None,
            "source": (
                "Fill with the exact standard or peer-reviewed reference"
            ),
            "light_max_width_mm": None,
            "moderate_max_width_mm": None,
        },
    )


def write_report(path: Path, summary: dict[str, Any]) -> None:
    grade_counts = ", ".join(
        f"{key}={value}"
        for key, value in sorted(summary["grade_status_counts"].items())
    )
    path.write_text(
        "\n".join(
            [
                "# 裂缝工程量化报告",
                "",
                f"- 输入模型：`{summary['source_model']}`",
                f"- 处理样本：`{summary['cases']}`",
                f"- 已标定样本：`{summary['calibrated_cases']}`",
                (
                    "- 待标定样本："
                    f"`{summary['calibration_required_cases']}`"
                ),
                f"- 分级状态：`{grade_counts}`",
                "",
                "## 结果边界",
                "",
                "当前结果完整保留像素长度、宽度、面积和连通分量。",
                "只有提供可追溯的像素—毫米标定后才输出物理尺度；",
                "只有再提供有来源的分级阈值且图像分辨率足够时才输出损伤等级。",
                "因此未标定数据不会被包装成毫米级工程结论。",
                "",
                "请填写 `calibration_template.json` 和",
                "`damage_grade_template.json` 后重新运行本脚本。",
                "",
            ]
        ),
        encoding="utf-8",
    )


def count_values(
    rows: list[dict[str, Any]],
    key: str,
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        value = str(row[key])
        counts[value] = counts.get(value, 0) + 1
    return counts


def relative_or_absolute(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT.resolve()))
    except ValueError:
        return str(path.resolve())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--prediction-dir", type=Path, default=PREDICTION_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--calibration", type=Path, default=None)
    parser.add_argument("--grade-profile", type=Path, default=None)
    parser.add_argument(
        "--source-model",
        default="CrackMambaFinalTopologyBoundaryGeometry",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = quantify_prediction_pack(
        pack_dir=args.pack_dir,
        prediction_dir=args.prediction_dir,
        output_dir=args.output_dir,
        calibration_path=args.calibration,
        grade_profile_path=args.grade_profile,
        source_model=args.source_model,
    )
    print(
        f"Generated {summary['cases']} measurements in "
        f"{summary['output_dir']}"
    )


if __name__ == "__main__":
    main()
