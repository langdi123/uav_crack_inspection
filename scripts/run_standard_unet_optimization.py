"""Optimize the controlled U-Net using validation-only normalization and threshold selection."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import torch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate_segmentation_predictions import (  # noqa: E402
    PACK_DIR,
    evaluate_predictions,
)
from scripts.predict_standard_structure_unet import (  # noqa: E402
    load_checkpoint,
    predict_standard_unet,
)
from scripts.run_standard_unet_controlled import (  # noqa: E402
    CONTROLLED_SETTINGS,
    PROTOCOL_NAME,
    TRAIN_OUTPUT_DIR as BATCH_OUTPUT_DIR,
)
from scripts.train_standard_structure_unet import (  # noqa: E402
    DATASET_DIR,
    NnUNetPngDataset,
    StandardStructureUNet,
    select_device,
    train_standard_unet,
)


ABLATION_OUTPUT_DIR = (
    PROJECT_ROOT / "output" / "standard_structure_unet_normalization_ablation"
)
OPTIMIZED_OUTPUT_DIR = PROJECT_ROOT / "output" / "standard_structure_unet_optimized"
EVALUATION_OUTPUT_DIR = (
    PROJECT_ROOT
    / "output"
    / "segmentation_evaluation"
    / "standard_unet_optimized"
)
NORMALIZATIONS = ("batch", "instance", "group")
THRESHOLD_CANDIDATES = tuple(round(0.30 + 0.05 * index, 2) for index in range(13))


def run_standard_unet_optimization(
    phase: str = "all",
    device: str = "auto",
    dataset_dir: Path = DATASET_DIR,
    pack_dir: Path = PACK_DIR,
    ablation_output_dir: Path = ABLATION_OUTPUT_DIR,
    optimized_output_dir: Path = OPTIMIZED_OUTPUT_DIR,
    evaluation_output_dir: Path = EVALUATION_OUTPUT_DIR,
) -> dict[str, object]:
    if phase not in {"train", "select", "predict", "evaluate", "all"}:
        raise ValueError(f"Unsupported phase: {phase}")

    ablation_output_dir = ablation_output_dir.resolve()
    optimized_output_dir = optimized_output_dir.resolve()
    evaluation_output_dir = evaluation_output_dir.resolve()
    ablation_output_dir.mkdir(parents=True, exist_ok=True)
    optimized_output_dir.mkdir(parents=True, exist_ok=True)
    variant_dirs = {
        "batch": BATCH_OUTPUT_DIR.resolve(),
        "instance": ablation_output_dir / "instance",
        "group": ablation_output_dir / "group",
    }
    result: dict[str, object] = {
        "phase": phase,
        "selection_scope": "validation_only",
        "normalization_selection_metric": "best_validation_dice_bce_loss",
        "threshold_selection_metric": "macro_dice",
        "threshold_candidates": list(THRESHOLD_CANDIDATES),
    }

    if phase in {"train", "all"}:
        training: dict[str, object] = {}
        for normalization, output_dir in variant_dirs.items():
            summary_path = output_dir / "summary.json"
            if summary_path.is_file():
                summary = read_json(summary_path)
                if variant_summary_is_compatible(summary, normalization):
                    training[normalization] = {
                        "status": "reused",
                        "summary": summary,
                    }
                    continue
            summary = train_standard_unet(
                dataset_dir=dataset_dir,
                output_dir=output_dir,
                epochs=int(CONTROLLED_SETTINGS["epochs"]),
                max_train=int(CONTROLLED_SETTINGS["train_cases"]),
                max_val=int(CONTROLLED_SETTINGS["val_cases"]),
                batch_size=int(CONTROLLED_SETTINGS["batch_size"]),
                image_size=int(CONTROLLED_SETTINGS["image_size"]),
                base_channels=int(CONTROLLED_SETTINGS["base_channels"]),
                normalization=normalization,
                learning_rate=float(CONTROLLED_SETTINGS["learning_rate"]),
                device=device,
                seed=int(CONTROLLED_SETTINGS["seed"]),
                protocol=PROTOCOL_NAME,
                train_split=str(CONTROLLED_SETTINGS["train_split"]),
                train_offset=int(CONTROLLED_SETTINGS["train_offset"]),
                val_split=str(CONTROLLED_SETTINGS["val_split"]),
                val_offset=int(CONTROLLED_SETTINGS["val_offset"]),
                max_train_batches=int(
                    CONTROLLED_SETTINGS["train_iterations_per_epoch"]
                ),
            )
            training[normalization] = {
                "status": "trained",
                "summary": summary,
            }
        result["training"] = training

    normalization_selection_path = (
        ablation_output_dir / "normalization_selection.json"
    )
    threshold_selection_path = optimized_output_dir / "threshold_selection.json"
    if phase in {"select", "all"}:
        normalization_selection = select_normalization(
            variant_dirs,
            normalization_selection_path,
        )
        selected_normalization = str(
            normalization_selection["selected_normalization"]
        )
        selected_checkpoint = (
            variant_dirs[selected_normalization] / "standard_unet.pt"
        )
        threshold_selection = select_validation_threshold(
            checkpoint_path=selected_checkpoint,
            dataset_dir=dataset_dir,
            output_dir=optimized_output_dir,
            device=device,
        )
        result["normalization_selection"] = normalization_selection
        result["threshold_selection"] = threshold_selection

    if phase in {"predict", "all"}:
        normalization_selection = read_json(normalization_selection_path)
        threshold_selection = read_json(threshold_selection_path)
        selected_normalization = str(
            normalization_selection["selected_normalization"]
        )
        selected_checkpoint = (
            variant_dirs[selected_normalization] / "standard_unet.pt"
        )
        result["prediction"] = predict_standard_unet(
            pack_dir=pack_dir,
            checkpoint_path=selected_checkpoint,
            output_dir=optimized_output_dir / "test_predictions",
            device=device,
            threshold=float(threshold_selection["selected_threshold"]),
        )

    if phase in {"evaluate", "all"}:
        result["evaluation"] = evaluate_predictions(
            pack_dir=pack_dir,
            prediction_dir=optimized_output_dir / "test_predictions",
            output_dir=evaluation_output_dir,
            source_model="Standard U-Net (validation optimized)",
            strict=True,
        )

    result["normalization_selection_path"] = str(normalization_selection_path)
    result["threshold_selection_path"] = str(threshold_selection_path)
    result["optimized_output_dir"] = str(optimized_output_dir)
    result["evaluation_output_dir"] = str(evaluation_output_dir)
    (optimized_output_dir / f"{phase}_run_summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return result


def variant_summary_is_compatible(
    summary: dict[str, object],
    normalization: str,
) -> bool:
    recorded_normalization = str(summary.get("normalization", "batch"))
    expected = {
        "protocol": PROTOCOL_NAME,
        "train_cases": int(CONTROLLED_SETTINGS["train_cases"]),
        "val_cases": int(CONTROLLED_SETTINGS["val_cases"]),
        "image_size": int(CONTROLLED_SETTINGS["image_size"]),
        "batch_size": int(CONTROLLED_SETTINGS["batch_size"]),
        "optimizer_updates": int(CONTROLLED_SETTINGS["optimizer_updates"]),
    }
    return recorded_normalization == normalization and all(
        summary.get(key) == value for key, value in expected.items()
    )


def select_normalization(
    variant_dirs: dict[str, Path],
    output_path: Path,
) -> dict[str, object]:
    rows: list[dict[str, object]] = []
    reference_train_ids: list[str] | None = None
    reference_val_ids: list[str] | None = None
    for normalization in NORMALIZATIONS:
        summary_path = variant_dirs[normalization] / "summary.json"
        summary = read_json(summary_path)
        if not variant_summary_is_compatible(summary, normalization):
            raise ValueError(f"Incompatible normalization summary: {summary_path}")
        train_ids = require_string_list(summary, "train_case_ids", summary_path)
        val_ids = require_string_list(summary, "val_case_ids", summary_path)
        if reference_train_ids is None:
            reference_train_ids = train_ids
            reference_val_ids = val_ids
        elif train_ids != reference_train_ids or val_ids != reference_val_ids:
            raise ValueError("Normalization variants do not use identical case IDs")
        rows.append(
            {
                "normalization": normalization,
                "best_epoch": int(summary["best_epoch"]),
                "best_val_loss": float(summary["best_val_loss"]),
                "parameter_count": int(summary["parameter_count"]),
                "summary_path": str(summary_path.resolve()),
            }
        )

    selected = min(rows, key=lambda row: float(row["best_val_loss"]))
    result: dict[str, object] = {
        "selection_scope": "validation_only",
        "selection_metric": "best_validation_dice_bce_loss",
        "selected_normalization": selected["normalization"],
        "selected_best_val_loss": selected["best_val_loss"],
        "train_case_ids": reference_train_ids,
        "val_case_ids": reference_val_ids,
        "variants": rows,
    }
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_rows_csv(output_path.with_suffix(".csv"), rows)
    return result


def select_validation_threshold(
    checkpoint_path: Path,
    dataset_dir: Path,
    output_dir: Path,
    device: str,
) -> dict[str, object]:
    torch_device = select_device(device)
    checkpoint = load_checkpoint(checkpoint_path, torch_device)
    image_size = int(checkpoint["image_size"])
    normalization = str(checkpoint.get("normalization", "batch"))
    val_case_ids = checkpoint.get("val_case_ids")
    if not isinstance(val_case_ids, list) or not val_case_ids:
        raise ValueError("Checkpoint does not record validation case IDs")
    dataset = NnUNetPngDataset(
        dataset_dir=dataset_dir.resolve(),
        split=str(checkpoint["val_split"]),
        image_size=image_size,
        limit=len(val_case_ids),
        offset=int(checkpoint["val_offset"]),
    )
    dataset_case_ids = [dataset[index][2] for index in range(len(dataset))]
    if dataset_case_ids != val_case_ids:
        raise ValueError("Validation dataset case IDs do not match the checkpoint")

    model = StandardStructureUNet(
        base_channels=int(checkpoint["base_channels"]),
        normalization=normalization,
    ).to(torch_device)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    probabilities: list[np.ndarray] = []
    targets: list[np.ndarray] = []
    with torch.no_grad():
        for image, mask, _case_id in dataset:
            logits = model(image.unsqueeze(0).to(torch_device))
            probabilities.append(
                torch.sigmoid(logits).squeeze().cpu().numpy()
            )
            targets.append(mask.squeeze().numpy() > 0)

    rows = [
        threshold_metrics(probabilities, targets, threshold)
        for threshold in THRESHOLD_CANDIDATES
    ]
    selected = max(
        rows,
        key=lambda row: (
            float(row["macro_dice"]),
            float(row["macro_precision"]),
            -abs(float(row["threshold"]) - 0.5),
        ),
    )
    result: dict[str, object] = {
        "selection_scope": "validation_only",
        "selection_metric": "macro_dice",
        "normalization": normalization,
        "checkpoint": str(checkpoint_path.resolve()),
        "validation_cases": len(dataset),
        "validation_case_ids": dataset_case_ids,
        "threshold_candidates": list(THRESHOLD_CANDIDATES),
        "selected_threshold": selected["threshold"],
        "selected_macro_dice": selected["macro_dice"],
        "selected_macro_precision": selected["macro_precision"],
        "selected_macro_recall": selected["macro_recall"],
        "candidates": rows,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "threshold_selection.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_rows_csv(output_dir / "threshold_selection.csv", rows)
    return result


def threshold_metrics(
    probabilities: list[np.ndarray],
    targets: list[np.ndarray],
    threshold: float,
) -> dict[str, float]:
    dice_values: list[float] = []
    precision_values: list[float] = []
    recall_values: list[float] = []
    for probability, target in zip(probabilities, targets, strict=True):
        predicted = probability >= threshold
        true_positive = int(np.count_nonzero(predicted & target))
        false_positive = int(np.count_nonzero(predicted & ~target))
        false_negative = int(np.count_nonzero(~predicted & target))
        dice_denominator = 2 * true_positive + false_positive + false_negative
        dice_values.append(
            1.0 if dice_denominator == 0 else 2 * true_positive / dice_denominator
        )
        precision_denominator = true_positive + false_positive
        recall_denominator = true_positive + false_negative
        precision_values.append(
            0.0
            if precision_denominator == 0
            else true_positive / precision_denominator
        )
        recall_values.append(
            0.0 if recall_denominator == 0 else true_positive / recall_denominator
        )
    return {
        "threshold": threshold,
        "macro_dice": float(np.mean(dice_values)),
        "macro_precision": float(np.mean(precision_values)),
        "macro_recall": float(np.mean(recall_values)),
    }


def require_string_list(
    value: dict[str, object],
    key: str,
    path: Path,
) -> list[str]:
    items = value.get(key)
    if not isinstance(items, list) or not all(isinstance(item, str) for item in items):
        raise ValueError(f"{key} must be a string list: {path}")
    return items


def read_json(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing experiment file: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Experiment file must contain an object: {path}")
    return value


def write_rows_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError("Cannot write an empty selection table")
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase",
        choices=["train", "select", "predict", "evaluate", "all"],
        default="all",
    )
    parser.add_argument("--device", default="auto")
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument(
        "--ablation-output-dir",
        type=Path,
        default=ABLATION_OUTPUT_DIR,
    )
    parser.add_argument(
        "--optimized-output-dir",
        type=Path,
        default=OPTIMIZED_OUTPUT_DIR,
    )
    parser.add_argument(
        "--evaluation-output-dir",
        type=Path,
        default=EVALUATION_OUTPUT_DIR,
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = run_standard_unet_optimization(
        phase=args.phase,
        device=args.device,
        dataset_dir=args.dataset_dir,
        pack_dir=args.pack_dir,
        ablation_output_dir=args.ablation_output_dir,
        optimized_output_dir=args.optimized_output_dir,
        evaluation_output_dir=args.evaluation_output_dir,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
