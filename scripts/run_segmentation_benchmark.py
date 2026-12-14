"""Run the adviser-requested CrackMamba ablation and SOTA benchmark."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.compare_segmentation_models import compare_models  # noqa: E402
from scripts.evaluate_segmentation_predictions import (  # noqa: E402
    PACK_DIR,
    evaluate_predictions,
)


OUTPUT_DIR = (
    PROJECT_ROOT / "output" / "segmentation_evaluation" / "thesis_benchmark"
)
CORE_METRICS = {"f1", "mean_iou", "crack_completeness"}


@dataclass(frozen=True)
class BenchmarkModel:
    key: str
    name: str
    experiment: str
    prediction_dir: Path
    evaluation_dir: Path
    prediction_summary: Path


def _model(
    key: str,
    name: str,
    experiment: str,
    prediction_root: str,
    evaluation_name: str,
) -> BenchmarkModel:
    prediction_dir = PROJECT_ROOT / "output" / prediction_root / "test_predictions"
    return BenchmarkModel(
        key=key,
        name=name,
        experiment=experiment,
        prediction_dir=prediction_dir,
        evaluation_dir=(
            PROJECT_ROOT
            / "output"
            / "segmentation_evaluation"
            / evaluation_name
        ),
        prediction_summary=prediction_dir / "prediction_summary.json",
    )


BENCHMARK_MODELS = [
    _model(
        "unet",
        "U-Net (val-optimized)",
        "compute_matched_val_selected_baseline",
        "standard_structure_unet_optimized",
        "standard_unet_optimized",
    ),
    _model(
        "ussa_net",
        "USSA-Net",
        "sota_baseline",
        "ussa_net",
        "ussa_net",
    ),
    _model(
        "scsegamba",
        "SCSegamba",
        "sota_baseline",
        "scsegamba",
        "scsegamba",
    ),
    _model(
        "mamba",
        "Mamba",
        "controlled_ablation",
        "crackmamba_short_baseline",
        "crackmamba",
    ),
    _model(
        "mamba_boundary",
        "Mamba + Boundary",
        "controlled_ablation",
        "crackmamba_boundary",
        "crackmamba_boundary",
    ),
    _model(
        "mamba_topology",
        "Mamba + Topology",
        "controlled_ablation",
        "crackmamba_topology",
        "crackmamba_topology",
    ),
    _model(
        "crackmamba",
        "CrackMamba (Topology + Boundary, val-threshold)",
        "controlled_val_selected",
        "crackmamba_topology_boundary_threshold_optimized",
        "crackmamba_topology_boundary_threshold_optimized",
    ),
]


def run_benchmark(
    models: list[BenchmarkModel] = BENCHMARK_MODELS,
    output_dir: Path = OUTPUT_DIR,
    pack_dir: Path = PACK_DIR,
    refresh_evaluation: bool = False,
) -> dict[str, object]:
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    ready_specs: list[tuple[str, Path, Path]] = []

    for model in models:
        mask_count = len(list(model.prediction_dir.glob("*_mask.png")))
        evaluation_path = model.evaluation_dir / "summary.json"
        if mask_count and (
            refresh_evaluation or not summary_supports_core_metrics(evaluation_path)
        ):
            evaluate_predictions(
                pack_dir=pack_dir,
                prediction_dir=model.prediction_dir,
                output_dir=model.evaluation_dir,
                source_model=model.name,
                strict=True,
            )

        evaluation_ready = summary_supports_core_metrics(evaluation_path)
        timing_ready = model.prediction_summary.is_file()
        if evaluation_ready and timing_ready:
            status = "ready"
            ready_specs.append(
                (model.name, evaluation_path, model.prediction_summary)
            )
        elif not mask_count:
            status = "predictions_required"
        elif not timing_ready:
            status = "prediction_summary_required"
        else:
            status = "evaluation_required"
        rows.append(
            {
                "key": model.key,
                "model": model.name,
                "experiment": model.experiment,
                "status": status,
                "prediction_masks": mask_count,
                "prediction_dir": str(model.prediction_dir),
                "evaluation_summary": str(evaluation_path),
                "prediction_summary": str(model.prediction_summary),
            }
        )

    comparison = (
        compare_models(
            model_specs=ready_specs,
            output_dir=output_dir / "comparison",
        )
        if ready_specs
        else {
            "models": 0,
            "ranking_metric": "macro_dice",
            "ranking": [],
        }
    )
    summary: dict[str, object] = {
        "protocol": {
            "dataset": "Dataset502_test",
            "label_scope": "human_spot_checked_ai_refined_weak_labels",
            "unet_training_protocol": "compute_matched_crackmamba_64_8_256_v1",
            "unet_validation_selection": {
                "normalization_candidates": ["batch", "instance", "group"],
                "selected_normalization": "group",
                "selected_threshold": 0.7,
                "test_set_used_for_selection": False,
            },
            "crackmamba_validation_selection": {
                "threshold_grid": "0.30:0.05:0.90",
                "selected_threshold": 0.6,
                "selection_metric": "macro_dice",
                "test_set_used_for_selection": False,
            },
            "training_comparison_scope": (
                "Matched case IDs, image size, batch size, epochs, and optimizer "
                "updates; architecture-native preprocessing remains different."
            ),
            "boundary_and_completeness_tolerance_px": 2,
            "crack_completeness_definition": (
                "harmonic mean of tolerant predicted-centerline precision "
                "and target-centerline recall"
            ),
            "core_metrics": [
                "macro_mean_iou",
                "macro_f1",
                "macro_crack_completeness",
            ],
            "ranking_metric": "macro_dice",
        },
        "registered_models": len(models),
        "ready_models": len(ready_specs),
        "pending_models": len(models) - len(ready_specs),
        "models": rows,
        "comparison": comparison,
    }
    (output_dir / "benchmark_status.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_status_csv(output_dir / "benchmark_status.csv", rows)
    write_status_markdown(output_dir / "benchmark_status.md", summary)
    return summary


def summary_supports_core_metrics(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    macro = value.get("macro")
    return isinstance(macro, dict) and CORE_METRICS.issubset(macro)


def write_status_csv(path: Path, rows: list[dict[str, object]]) -> None:
    fields = [
        "key",
        "model",
        "experiment",
        "status",
        "prediction_masks",
        "prediction_dir",
        "evaluation_summary",
        "prediction_summary",
    ]
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_status_markdown(path: Path, summary: dict[str, object]) -> None:
    lines = [
        "# Thesis segmentation benchmark",
        "",
        "Weak-label results only; they are not pixel-verified research accuracy.",
        "",
        "| Model | Group | Status | Prediction masks |",
        "| --- | --- | --- | ---: |",
    ]
    for row in summary["models"]:
        lines.append(
            f"| {row['model']} | {row['experiment']} | "
            f"{row['status']} | {row['prediction_masks']} |"
        )
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--refresh-evaluation", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = run_benchmark(
        output_dir=args.output_dir,
        pack_dir=args.pack_dir,
        refresh_evaluation=args.refresh_evaluation,
    )
    print(
        f"Benchmark ready: {summary['ready_models']}/"
        f"{summary['registered_models']} models"
    )
    print(f"Output: {args.output_dir}")


if __name__ == "__main__":
    main()
