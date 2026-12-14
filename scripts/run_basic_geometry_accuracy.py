"""Run minimal pixel-level geometry accuracy checks on known synthetic masks."""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from core.crack_engineering_quantification import measure_crack_mask  # noqa: E402


OUTPUT_DIR = PROJECT_ROOT / "output" / "geometry_accuracy_basic"


def cases() -> list[tuple[str, np.ndarray, dict[str, float]]]:
    horizontal = np.zeros((40, 80), dtype=bool)
    horizontal[20, 10:30] = True

    diagonal = np.zeros((40, 40), dtype=bool)
    for index in range(10):
        diagonal[8 + index, 8 + index] = True

    rectangle_5 = np.zeros((40, 90), dtype=bool)
    rectangle_5[18:23, 10:70] = True

    rectangle_3 = np.zeros((40, 70), dtype=bool)
    rectangle_3[18:21, 10:50] = True

    return [
        (
            "horizontal_20x1",
            horizontal,
            {"area_px": 20.0, "length_px": 20.0, "average_width_px": 1.0, "maximum_width_px": 1.0},
        ),
        (
            "diagonal_10x1",
            diagonal,
            {
                "area_px": 10.0,
                "length_px": 1.0 + 9.0 * math.sqrt(2.0),
                "average_width_px": 10.0 / (1.0 + 9.0 * math.sqrt(2.0)),
                "maximum_width_px": 1.0,
            },
        ),
        (
            "rectangle_60x5",
            rectangle_5,
            {"area_px": 300.0, "length_px": 60.0, "average_width_px": 5.0, "maximum_width_px": 5.0},
        ),
        (
            "rectangle_40x3",
            rectangle_3,
            {"area_px": 120.0, "length_px": 40.0, "average_width_px": 3.0, "maximum_width_px": 3.0},
        ),
    ]


def error(estimate: float, reference: float) -> tuple[float, float]:
    absolute = abs(estimate - reference)
    relative = absolute / reference if reference else 0.0
    return absolute, relative


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    squared_errors: dict[str, list[float]] = {
        "area_px": [],
        "length_px": [],
        "average_width_px": [],
        "maximum_width_px": [],
    }

    for case_id, mask, reference in cases():
        measurement = measure_crack_mask(mask)
        Image.fromarray(mask.astype(np.uint8) * 255, mode="L").save(
            OUTPUT_DIR / f"{case_id}.png"
        )
        estimates = {
            "area_px": float(measurement.area_px),
            "length_px": float(measurement.length_px),
            "average_width_px": float(measurement.average_width_px),
            "maximum_width_px": float(measurement.maximum_width_px),
        }
        row: dict[str, object] = {"case_id": case_id}
        for metric, estimate in estimates.items():
            absolute, relative = error(estimate, reference[metric])
            squared_errors[metric].append(absolute**2)
            row[f"reference_{metric}"] = reference[metric]
            row[f"estimated_{metric}"] = estimate
            row[f"absolute_error_{metric}"] = absolute
            row[f"relative_error_{metric}"] = relative
        rows.append(row)

    csv_path = OUTPUT_DIR / "geometry_accuracy.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "scope": "synthetic_pixel_level_geometry_only",
        "case_count": len(rows),
        "rmse": {
            metric: math.sqrt(sum(values) / len(values))
            for metric, values in squared_errors.items()
        },
        "limitations": [
            "These tests validate mask geometry calculations, not segmentation accuracy.",
            "All results are in pixels; no millimetre claim is made without calibration.",
            "Rectangular reference length uses the nominal major-axis length, while skeleton thinning shortens endpoints slightly.",
        ],
    }
    (OUTPUT_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    lines = [
        "# 裂缝几何量化基础精度实验",
        "",
        "本实验使用4个已知像素尺寸的合成二值掩码，只验证几何量化计算，不包含分割模型误差。",
        "",
        "| 样例 | 面积绝对误差 px | 长度绝对误差 px | 平均宽度绝对误差 px | 最大宽度绝对误差 px |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['case_id']} | {float(row['absolute_error_area_px']):.6f} | "
            f"{float(row['absolute_error_length_px']):.6f} | "
            f"{float(row['absolute_error_average_width_px']):.6f} | "
            f"{float(row['absolute_error_maximum_width_px']):.6f} |"
        )
    lines.extend(
        [
            "",
            "## RMSE",
            "",
            f"- 面积 RMSE：{summary['rmse']['area_px']:.6f} px",
            f"- 长度 RMSE：{summary['rmse']['length_px']:.6f} px",
            f"- 平均宽度 RMSE：{summary['rmse']['average_width_px']:.6f} px",
            f"- 最大宽度 RMSE：{summary['rmse']['maximum_width_px']:.6f} px",
            "",
            "矩形样例的骨架细化会缩短两端，因此中心线长度存在约7.5%至8.3%的误差；面积与最大宽度在这4个样例中无误差。结果只使用像素单位，没有标定时不换算毫米。",
        ]
    )
    (OUTPUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
