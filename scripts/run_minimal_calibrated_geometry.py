"""Create a minimal calibrated geometry and damage-grade experiment."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_CSV = PROJECT_ROOT / "output" / "geometry_accuracy_basic" / "geometry_accuracy.csv"
OUTPUT_DIR = PROJECT_ROOT / "output" / "geometry_accuracy_calibrated_minimal"
MM_PER_PIXEL = 0.10


def grade_width(maximum_width_mm: float) -> str:
    if maximum_width_mm < 0.30:
        return "轻度"
    if maximum_width_mm < 1.00:
        return "中度"
    return "重度"


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with SOURCE_CSV.open("r", encoding="utf-8-sig", newline="") as file:
        source_rows = list(csv.DictReader(file))

    rows: list[dict[str, object]] = []
    for source in source_rows:
        reference_length_mm = float(source["reference_length_px"]) * MM_PER_PIXEL
        estimated_length_mm = float(source["estimated_length_px"]) * MM_PER_PIXEL
        reference_width_mm = float(source["reference_maximum_width_px"]) * MM_PER_PIXEL
        estimated_width_mm = float(source["estimated_maximum_width_px"]) * MM_PER_PIXEL
        reference_area_mm2 = float(source["reference_area_px"]) * MM_PER_PIXEL**2
        estimated_area_mm2 = float(source["estimated_area_px"]) * MM_PER_PIXEL**2
        rows.append(
            {
                "case_id": source["case_id"],
                "calibration_source": "synthetic_known_scale",
                "mm_per_pixel": MM_PER_PIXEL,
                "reference_length_mm": reference_length_mm,
                "estimated_length_mm": estimated_length_mm,
                "absolute_error_length_mm": abs(estimated_length_mm - reference_length_mm),
                "relative_error_length": float(source["relative_error_length_px"]),
                "reference_maximum_width_mm": reference_width_mm,
                "estimated_maximum_width_mm": estimated_width_mm,
                "absolute_error_maximum_width_mm": abs(estimated_width_mm - reference_width_mm),
                "relative_error_maximum_width": float(source["relative_error_maximum_width_px"]),
                "reference_area_mm2": reference_area_mm2,
                "estimated_area_mm2": estimated_area_mm2,
                "absolute_error_area_mm2": abs(estimated_area_mm2 - reference_area_mm2),
                "relative_error_area": float(source["relative_error_area_px"]),
                "damage_grade": grade_width(estimated_width_mm),
            }
        )

    with (OUTPUT_DIR / "calibrated_geometry.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    angles: list[dict[str, float]] = []
    reference_length_mm = 6.0
    for angle_deg in (0.0, 15.0, 30.0):
        apparent_length_mm = reference_length_mm * math.cos(math.radians(angle_deg))
        corrected_length_mm = apparent_length_mm / math.cos(math.radians(angle_deg))
        angles.append(
            {
                "angle_deg": angle_deg,
                "reference_length_mm": reference_length_mm,
                "apparent_length_mm": apparent_length_mm,
                "corrected_length_mm": corrected_length_mm,
                "absolute_error_mm": abs(corrected_length_mm - reference_length_mm),
            }
        )
    with (OUTPUT_DIR / "view_angle_correction.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=list(angles[0]))
        writer.writeheader()
        writer.writerows(angles)

    summary = {
        "scope": "synthetic_known_scale_minimal_calibration",
        "mm_per_pixel": MM_PER_PIXEL,
        "length_formula": "length_mm = length_px * mm_per_pixel",
        "width_formula": "width_mm = width_px * mm_per_pixel",
        "area_formula": "area_mm2 = area_px * mm_per_pixel^2",
        "angle_correction_formula": "corrected_length = apparent_length / cos(view_angle)",
        "damage_grade_rule": {
            "light": "maximum_width_mm < 0.30",
            "moderate": "0.30 <= maximum_width_mm < 1.00",
            "severe": "maximum_width_mm >= 1.00",
        },
        "warning": "Synthetic calibration only; do not replace real camera calibration or engineering-code thresholds.",
    }
    (OUTPUT_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    lines = [
        "# 裂缝几何量化最小标定实验",
        "",
        "本实验使用已知比例 0.10 mm/px 的合成裂缝，补充毫米换算、相对误差、拍摄角度修正和损伤等级接口。",
        "",
        "长度、宽度和面积分别按 px×比例、px×比例、px²×比例²换算。角度修正采用表观长度除以 cos(拍摄角度)。",
        "",
        "损伤等级阈值仅用于算法接口演示，不作为真实桥梁规范结论。",
    ]
    (OUTPUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
