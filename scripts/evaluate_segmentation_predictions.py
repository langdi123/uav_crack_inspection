"""Evaluate crack-segmentation predictions against verified human masks."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.audit_human_ground_truth import audit_annotation_pack  # noqa: E402
from src.evaluation.segmentation_metrics import (  # noqa: E402
    SegmentationMetrics,
    compute_segmentation_metrics,
)


PACK_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "human_ground_truth"
    / "Dataset502_test"
)
PREDICTION_DIR = PROJECT_ROOT / "output" / "model_predictions"
OUTPUT_DIR = PROJECT_ROOT / "output" / "segmentation_evaluation"
FLOAT_METRICS = [
    "dice",
    "f1",
    "iou",
    "mean_iou",
    "precision",
    "recall",
    "cldice",
    "boundary_f1",
    "connectivity_score",
    "crack_completeness",
]
ACCEPTED_STATUSES = {"human_spot_checked", "verified"}
PER_CASE_FIELDS = [
    "case_id",
    "source_model",
    "prediction_path",
    "target_path",
    "true_positive",
    "false_positive",
    "false_negative",
    "true_negative",
    "prediction_foreground_px",
    "target_foreground_px",
    *FLOAT_METRICS,
    "prediction_component_count",
    "target_component_count",
    "component_count_error",
]


def evaluate_predictions(
    pack_dir: Path = PACK_DIR,
    prediction_dir: Path = PREDICTION_DIR,
    output_dir: Path = OUTPUT_DIR,
    source_model: str = "unknown",
    boundary_tolerance_px: int = 2,
    strict: bool = True,
) -> dict[str, object]:
    pack_dir = pack_dir.resolve()
    prediction_dir = prediction_dir.resolve()
    output_dir = output_dir.resolve()
    manifest_rows = read_csv(pack_dir / "annotation_manifest.csv")
    accepted_rows = [
        row
        for row in manifest_rows
        if row.get("annotation_status") in ACCEPTED_STATUSES
    ]
    if strict and not accepted_rows:
        raise ValueError(
            "No human-accepted weak or verified masks are available for evaluation"
        )

    audit_annotation_pack(pack_dir, expected_cases=None)
    audit_rows = {
        row["case_id"]: row
        for row in read_csv(pack_dir / "audit" / "annotation_audit.csv")
    }
    invalid_accepted = [
        row["case_id"]
        for row in accepted_rows
        if audit_rows.get(row["case_id"], {}).get("valid") != "yes"
    ]
    if strict and invalid_accepted:
        raise ValueError(
            "Accepted masks failed audit: " + ", ".join(sorted(invalid_accepted))
        )

    missing_predictions: list[str] = []
    results: list[tuple[dict[str, str], SegmentationMetrics]] = []
    for row in accepted_rows:
        case_id = row["case_id"]
        prediction_path = prediction_dir / f"{case_id}_mask.png"
        if not prediction_path.is_file():
            missing_predictions.append(case_id)
            continue
        target_path = resolve_pack_path(pack_dir, row["draft_mask_path"])
        prediction = load_binary_png(prediction_path, "prediction")
        target = load_binary_png(target_path, "target")
        metrics = compute_segmentation_metrics(
            prediction,
            target,
            boundary_tolerance_px=boundary_tolerance_px,
        )
        result_row = {
            "case_id": case_id,
            "source_model": source_model,
            "prediction_path": str(prediction_path),
            "target_path": str(target_path),
        }
        results.append((result_row, metrics))

    if strict and missing_predictions:
        raise FileNotFoundError(
            "Missing predictions for accepted cases: "
            + ", ".join(sorted(missing_predictions))
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    per_case_rows = [
        serialize_metrics(metadata, metrics)
        for metadata, metrics in results
    ]
    write_csv(output_dir / "per_case_metrics.csv", per_case_rows)
    summary = build_summary(
        source_model=source_model,
        accepted_rows=accepted_rows,
        results=[metrics for _, metrics in results],
        per_case_rows=per_case_rows,
        missing_predictions=missing_predictions,
        boundary_tolerance_px=boundary_tolerance_px,
    )
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_markdown(output_dir / "summary.md", summary)
    return summary


def build_summary(
    source_model: str,
    accepted_rows: list[dict[str, str]],
    results: list[SegmentationMetrics],
    per_case_rows: list[dict[str, str]],
    missing_predictions: list[str],
    boundary_tolerance_px: int,
) -> dict[str, object]:
    macro = {
        metric: mean([float(getattr(result, metric)) for result in results])
        for metric in FLOAT_METRICS
    }
    true_positive = sum(result.true_positive for result in results)
    false_positive = sum(result.false_positive for result in results)
    false_negative = sum(result.false_negative for result in results)
    true_negative = sum(result.true_negative for result in results)
    micro_dice = safe_overlap(
        2 * true_positive,
        2 * true_positive + false_positive + false_negative,
    )
    micro_iou = safe_overlap(
        true_positive,
        true_positive + false_positive + false_negative,
    )
    micro_background_iou = safe_overlap(
        true_negative,
        true_negative + false_positive + false_negative,
    )
    micro = {
        "dice": micro_dice,
        "f1": micro_dice,
        "iou": micro_iou,
        "mean_iou": (micro_iou + micro_background_iou) / 2.0,
        "precision": safe_conditional(
            true_positive,
            true_positive + false_positive,
            true_positive + false_negative,
        ),
        "recall": safe_conditional(
            true_positive,
            true_positive + false_negative,
            true_positive + false_positive,
        ),
    }
    human_spot_checked_cases = sum(
        row.get("annotation_status") == "human_spot_checked"
        for row in accepted_rows
    )
    verified_cases = sum(
        row.get("annotation_status") == "verified"
        for row in accepted_rows
    )
    label_quality = (
        "human_spot_checked_ai_refined_weak_labels"
        if human_spot_checked_cases
        else "pixel_verified_human_masks"
    )
    worst_cases = sorted(
        [
            {
                "case_id": row["case_id"],
                "dice": float(row["dice"]),
                "iou": float(row["iou"]),
                "cldice": float(row["cldice"]),
                "boundary_f1": float(row["boundary_f1"]),
            }
            for row in per_case_rows
        ],
        key=lambda row: (row["dice"], row["case_id"]),
    )[:10]
    return {
        "source_model": source_model,
        "accepted_cases": len(accepted_rows),
        "human_spot_checked_cases": human_spot_checked_cases,
        "verified_cases": verified_cases,
        "label_quality": label_quality,
        "evaluated_cases": len(results),
        "missing_predictions": len(missing_predictions),
        "missing_case_ids": sorted(missing_predictions),
        "boundary_tolerance_px": boundary_tolerance_px,
        "macro": macro,
        "micro": micro,
        "worst_cases": worst_cases,
    }


def serialize_metrics(
    metadata: dict[str, str],
    metrics: SegmentationMetrics,
) -> dict[str, str]:
    raw = metrics.to_dict()
    row = dict(metadata)
    for field in PER_CASE_FIELDS:
        if field in row:
            continue
        value = raw[field]
        row[field] = f"{value:.6f}" if isinstance(value, float) else str(value)
    return row


def load_binary_png(path: Path, label: str) -> np.ndarray:
    if not path.is_file():
        raise FileNotFoundError(f"Missing {label} mask: {path}")
    with Image.open(path) as image:
        if image.mode != "L":
            raise ValueError(f"{label} mask must use grayscale L mode: {path}")
        array = np.asarray(image)
    values = set(int(value) for value in np.unique(array))
    if not values.issubset({0, 255}):
        raise ValueError(
            f"{label} mask must contain only 0 and 255; got {sorted(values)}: {path}"
        )
    return array == 255


def resolve_pack_path(pack_dir: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else pack_dir / path


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing CSV: {path}")
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=PER_CASE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def write_markdown(path: Path, summary: dict[str, object]) -> None:
    macro = summary["macro"]
    micro = summary["micro"]
    lines = [
        "# 裂缝分割人工真值评价",
        "",
        f"- 模型：{summary['source_model']}",
        f"- 标签质量：{summary['label_quality']}",
        f"- 接受评价样本：{summary['accepted_cases']}",
        f"- 人工抽查弱标签：{summary['human_spot_checked_cases']}",
        f"- verified 样本：{summary['verified_cases']}",
        f"- 已评价：{summary['evaluated_cases']}",
        f"- 缺失预测：{summary['missing_predictions']}",
        f"- Boundary F1 容差：{summary['boundary_tolerance_px']} px",
        "",
        "| metric | macro | micro |",
        "| --- | ---: | ---: |",
    ]
    for metric in FLOAT_METRICS:
        macro_value = float(macro[metric])
        micro_value = micro.get(metric)
        micro_text = (
            f"{float(micro_value):.6f}"
            if micro_value is not None
            else "-"
        )
        lines.append(f"| {metric} | {macro_value:.6f} | {micro_text} |")
    lines.extend(
        [
            "",
            "## Dice 最低样本",
            "",
            "| case_id | Dice | IoU | clDice | Boundary F1 |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in summary["worst_cases"]:
        lines.append(
            f"| {row['case_id']} | {row['dice']:.6f} | {row['iou']:.6f} | "
            f"{row['cldice']:.6f} | {row['boundary_f1']:.6f} |"
        )
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def safe_overlap(numerator: int, denominator: int) -> float:
    return 1.0 if denominator == 0 else numerator / denominator


def safe_conditional(numerator: int, denominator: int, other: int) -> float:
    if denominator:
        return numerator / denominator
    return 1.0 if other == 0 else 0.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--prediction-dir", type=Path, default=PREDICTION_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--source-model", required=True)
    parser.add_argument("--boundary-tolerance-px", type=int, default=2)
    parser.add_argument("--allow-missing", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = evaluate_predictions(
        pack_dir=args.pack_dir,
        prediction_dir=args.prediction_dir,
        output_dir=args.output_dir,
        source_model=args.source_model,
        boundary_tolerance_px=args.boundary_tolerance_px,
        strict=not args.allow_missing,
    )
    print(
        f"Evaluated {summary['evaluated_cases']} of "
        f"{summary['accepted_cases']} accepted cases."
    )
    print(f"Output: {args.output_dir}")


if __name__ == "__main__":
    main()
