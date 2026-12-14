"""Build a unified comparison table from segmentation evaluation summaries."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = (
    PROJECT_ROOT
    / "output"
    / "segmentation_evaluation"
    / "model_comparison"
)
DEFAULT_MODEL_SPECS = [
    (
        "Tiny U-Net",
        PROJECT_ROOT
        / "output"
        / "segmentation_evaluation"
        / "tiny_unet"
        / "summary.json",
        PROJECT_ROOT
        / "output"
        / "tiny_structure_unet"
        / "test_predictions"
        / "prediction_summary.json",
    ),
    (
        "Standard U-Net",
        PROJECT_ROOT
        / "output"
        / "segmentation_evaluation"
        / "standard_unet"
        / "summary.json",
        PROJECT_ROOT
        / "output"
        / "standard_structure_unet"
        / "test_predictions"
        / "prediction_summary.json",
    ),
]
FIELDS = [
    "rank",
    "model",
    "label_quality",
    "evaluated_cases",
    "macro_dice",
    "macro_f1",
    "macro_iou",
    "macro_mean_iou",
    "macro_precision",
    "macro_recall",
    "macro_cldice",
    "macro_boundary_f1",
    "macro_connectivity_score",
    "macro_crack_completeness",
    "micro_dice",
    "milliseconds_per_case",
    "device",
]


def compare_models(
    model_specs: list[tuple[str, Path, Path]] = DEFAULT_MODEL_SPECS,
    output_dir: Path = OUTPUT_DIR,
) -> dict[str, object]:
    rows = [
        load_model_row(name, evaluation_path, prediction_path)
        for name, evaluation_path, prediction_path in model_specs
    ]
    rows.sort(key=lambda row: (-float(row["macro_dice"]), str(row["model"])))
    for index, row in enumerate(rows, start=1):
        row["rank"] = index

    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "comparison.csv", rows)
    summary: dict[str, object] = {
        "models": len(rows),
        "ranking_metric": "macro_dice",
        "label_scope": "human_spot_checked_ai_refined_weak_labels",
        "ranking": rows,
    }
    (output_dir / "comparison.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_markdown(output_dir / "comparison.md", summary)
    return summary


def load_model_row(
    name: str,
    evaluation_path: Path,
    prediction_path: Path,
) -> dict[str, object]:
    evaluation = read_json(evaluation_path)
    prediction = read_json(prediction_path)
    macro = require_dict(evaluation, "macro", evaluation_path)
    micro = require_dict(evaluation, "micro", evaluation_path)
    required_macro = [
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
    missing = [key for key in required_macro if key not in macro]
    if missing:
        raise ValueError(
            f"Evaluation summary is missing {', '.join(missing)}: "
            f"{evaluation_path}"
        )
    if "dice" not in micro:
        raise ValueError(f"Evaluation summary is missing micro Dice: {evaluation_path}")
    if "milliseconds_per_case" not in prediction:
        raise ValueError(
            f"Prediction summary is missing milliseconds_per_case: "
            f"{prediction_path}"
        )
    return {
        "rank": 0,
        "model": name,
        "label_quality": evaluation.get("label_quality", "unknown"),
        "evaluated_cases": int(evaluation.get("evaluated_cases", 0)),
        "macro_dice": float(macro["dice"]),
        "macro_f1": float(macro["f1"]),
        "macro_iou": float(macro["iou"]),
        "macro_mean_iou": float(macro["mean_iou"]),
        "macro_precision": float(macro["precision"]),
        "macro_recall": float(macro["recall"]),
        "macro_cldice": float(macro["cldice"]),
        "macro_boundary_f1": float(macro["boundary_f1"]),
        "macro_connectivity_score": float(macro["connectivity_score"]),
        "macro_crack_completeness": float(macro["crack_completeness"]),
        "micro_dice": float(micro["dice"]),
        "milliseconds_per_case": float(prediction["milliseconds_per_case"]),
        "device": str(prediction.get("device", "unknown")),
    }


def read_json(path: Path) -> dict[str, object]:
    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Missing model summary: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Model summary must be a JSON object: {path}")
    return value


def require_dict(
    parent: dict[str, object],
    key: str,
    path: Path,
) -> dict[str, object]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"Model summary {key!r} must be an object: {path}")
    return value


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def write_markdown(path: Path, summary: dict[str, object]) -> None:
    lines = [
        "# 裂缝分割模型统一对比",
        "",
        "标签范围：人工抽查的 AI 修订弱标签，不是像素级人工真值。",
        "",
        "| Rank | Model | F1 | mIoU | Crack completeness | Dice | "
        "Foreground IoU | clDice | Boundary F1 | ms/case |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in summary["ranking"]:
        lines.append(
            f"| {row['rank']} | {row['model']} | "
            f"{row['macro_f1']:.6f} | {row['macro_mean_iou']:.6f} | "
            f"{row['macro_crack_completeness']:.6f} | "
            f"{row['macro_dice']:.6f} | {row['macro_iou']:.6f} | "
            f"{row['macro_cldice']:.6f} | "
            f"{row['macro_boundary_f1']:.6f} | "
            f"{row['milliseconds_per_case']:.2f} |"
        )
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model",
        action="append",
        nargs=3,
        metavar=("NAME", "EVALUATION_JSON", "PREDICTION_JSON"),
        help="Model name, unified evaluation summary, and prediction summary",
    )
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    model_specs = (
        [
            (name, Path(evaluation), Path(prediction))
            for name, evaluation, prediction in args.model
        ]
        if args.model
        else DEFAULT_MODEL_SPECS
    )
    summary = compare_models(
        model_specs=model_specs,
        output_dir=args.output_dir,
    )
    print(f"Compared {summary['models']} models.")
    print(f"Output: {args.output_dir}")


if __name__ == "__main__":
    main()
