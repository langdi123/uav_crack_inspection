"""Select crack-geometry filtering parameters on a validation split."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.crack_geometry_postprocessing import (  # noqa: E402
    AnalyzedMask,
    GeometryFilterConfig,
    analyze_components,
    filter_analyzed_components,
)


@dataclass(frozen=True)
class ValidationCase:
    case_id: str
    prediction: np.ndarray
    target: np.ndarray
    analysis: AnalyzedMask


def candidate_grid() -> list[GeometryFilterConfig]:
    shape_profiles = (
        (1.0, 1.0),
        (1.5, 0.65),
        (2.0, 0.45),
    )
    return [
        GeometryFilterConfig(
            min_area=min_area,
            min_elongation=min_elongation,
            max_fill_ratio=max_fill_ratio,
            max_mean_width=max_mean_width,
        )
        for min_area in (1, 4, 8, 16)
        for min_elongation, max_fill_ratio in shape_profiles
        for max_mean_width in (None, 12.0, 8.0)
    ]


def select_geometry_filter(
    prediction_dir: Path,
    target_dir: Path,
    output_dir: Path,
    recall_tolerance: float = 0.03,
) -> dict[str, object]:
    if not 0.0 <= recall_tolerance < 1.0:
        raise ValueError("recall_tolerance must be in [0, 1)")
    cases = load_validation_cases(prediction_dir, target_dir)
    if not cases:
        raise ValueError("No validation prediction masks were found")
    raw_macro = macro_pixel_metrics(
        [(case.prediction, case.target) for case in cases]
    )
    candidate_rows: list[dict[str, object]] = []
    for candidate_index, config in enumerate(candidate_grid(), start=1):
        pairs: list[tuple[np.ndarray, np.ndarray]] = []
        removed_pixels = 0
        for case in cases:
            cleaned, _ = filter_analyzed_components(case.analysis, config)
            pairs.append((cleaned, case.target))
            removed_pixels += int(
                np.count_nonzero(case.prediction)
                - np.count_nonzero(cleaned)
            )
        metrics = macro_pixel_metrics(pairs)
        candidate_rows.append(
            {
                "candidate": candidate_index,
                **config.to_dict(),
                **{f"macro_{key}": value for key, value in metrics.items()},
                "removed_pixels": removed_pixels,
                "eligible": (
                    metrics["recall"]
                    >= raw_macro["recall"] - recall_tolerance
                ),
            }
        )
    eligible = [row for row in candidate_rows if row["eligible"]]
    if not eligible:
        raise RuntimeError("No geometry candidate satisfies the recall constraint")
    selected_row = max(
        eligible,
        key=lambda row: (
            row["macro_dice"],
            row["macro_precision"],
            row["macro_recall"],
            -row["removed_pixels"],
        ),
    )
    selected_config = GeometryFilterConfig(
        min_area=int(selected_row["min_area"]),
        min_elongation=float(selected_row["min_elongation"]),
        max_fill_ratio=float(selected_row["max_fill_ratio"]),
        max_mean_width=(
            None
            if selected_row["max_mean_width"] is None
            else float(selected_row["max_mean_width"])
        ),
    )
    selected_macro = {
        key.removeprefix("macro_"): float(value)
        for key, value in selected_row.items()
        if key.startswith("macro_")
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    write_candidate_csv(output_dir / "candidate_metrics.csv", candidate_rows)
    config_document = {
        **selected_config.to_dict(),
        "selection_split": "validation",
        "validation_cases": len(cases),
        "recall_tolerance": recall_tolerance,
        "selected_candidate": selected_row["candidate"],
    }
    write_json(output_dir / "selected_config.json", config_document)
    summary: dict[str, object] = {
        "cases": len(cases),
        "candidates": len(candidate_rows),
        "eligible_candidates": len(eligible),
        "selection_metric": "macro_dice",
        "recall_tolerance": recall_tolerance,
        "raw_macro": raw_macro,
        "selected_macro": selected_macro,
        "selected_config": config_document,
    }
    write_json(output_dir / "selection_summary.json", summary)
    return summary


def load_validation_cases(
    prediction_dir: Path,
    target_dir: Path,
) -> list[ValidationCase]:
    cases: list[ValidationCase] = []
    for prediction_path in sorted(prediction_dir.glob("*.png")):
        target_path = target_dir / prediction_path.name
        if not target_path.is_file():
            raise FileNotFoundError(
                f"Missing validation target: {target_path}"
            )
        prediction = load_mask(prediction_path)
        target = load_mask(target_path)
        if prediction.shape != target.shape:
            raise ValueError(
                f"Validation shape mismatch for {prediction_path.stem}: "
                f"{prediction.shape} != {target.shape}"
            )
        cases.append(
            ValidationCase(
                case_id=prediction_path.stem,
                prediction=prediction,
                target=target,
                analysis=analyze_components(prediction),
            )
        )
    return cases


def macro_pixel_metrics(
    pairs: list[tuple[np.ndarray, np.ndarray]],
) -> dict[str, float]:
    per_case = [pixel_metrics(prediction, target) for prediction, target in pairs]
    return {
        key: float(np.mean([row[key] for row in per_case]))
        for key in ("dice", "precision", "recall")
    }


def pixel_metrics(
    prediction: np.ndarray,
    target: np.ndarray,
) -> dict[str, float]:
    true_positive = int(np.count_nonzero(prediction & target))
    prediction_count = int(np.count_nonzero(prediction))
    target_count = int(np.count_nonzero(target))
    dice_denominator = prediction_count + target_count
    dice = (
        1.0
        if dice_denominator == 0
        else 2.0 * true_positive / dice_denominator
    )
    precision = (
        true_positive / prediction_count
        if prediction_count
        else (1.0 if target_count == 0 else 0.0)
    )
    recall = (
        true_positive / target_count
        if target_count
        else (1.0 if prediction_count == 0 else 0.0)
    )
    return {"dice": dice, "precision": precision, "recall": recall}


def load_mask(path: Path) -> np.ndarray:
    with Image.open(path) as image:
        return np.asarray(image.convert("L"), dtype=np.uint8) > 0


def write_candidate_csv(
    path: Path,
    rows: list[dict[str, object]],
) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prediction-dir", type=Path, required=True)
    parser.add_argument("--target-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--recall-tolerance", type=float, default=0.03)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = select_geometry_filter(
        prediction_dir=args.prediction_dir,
        target_dir=args.target_dir,
        output_dir=args.output_dir,
        recall_tolerance=args.recall_tolerance,
    )
    print(
        f"Selected geometry candidate from {summary['cases']} validation "
        f"cases and {summary['candidates']} candidates."
    )
    print(f"Output: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
