"""Optimize controlled CrackMamba inference with validation-only threshold selection."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate_segmentation_predictions import (  # noqa: E402
    evaluate_predictions,
)
from scripts.predict_crackmamba_direct import predict_directory  # noqa: E402
from scripts.prepare_crackmamba_evaluation_pack import (  # noqa: E402
    PACK_DIR,
    finalize_predictions,
    stage_evaluation_inputs,
)
from scripts.run_crackmamba_short_baseline import (  # noqa: E402
    checkpoint_path,
    profile_config,
)
from scripts.run_standard_unet_optimization import (  # noqa: E402
    THRESHOLD_CANDIDATES,
    threshold_metrics,
)


PROFILE = "topology_boundary"
DATASET_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "nnunet"
    / "Dataset502_SDNETStructureCrackSample"
)
OUTPUT_DIR = (
    PROJECT_ROOT
    / "output"
    / "crackmamba_topology_boundary_threshold_optimized"
)
EVALUATION_DIR = (
    PROJECT_ROOT
    / "output"
    / "segmentation_evaluation"
    / "crackmamba_topology_boundary_threshold_optimized"
)
VALIDATION_OFFSET = 64
VALIDATION_CASES = 8

THRESHOLD_PROFILES = {
    "topology_boundary": {
        "validation_offset": VALIDATION_OFFSET,
        "validation_cases": VALIDATION_CASES,
        "output_dir": OUTPUT_DIR,
        "evaluation_dir": EVALUATION_DIR,
        "model_name": "CrackMambaTopologyBoundaryThresholdOptimized",
        "source_model": "CrackMamba (Topology + Boundary, val-threshold)",
    },
    "final": {
        "validation_offset": 128,
        "validation_cases": 16,
        "output_dir": PROJECT_ROOT / "output" / "crackmamba_final_threshold_optimized",
        "evaluation_dir": (
            PROJECT_ROOT
            / "output"
            / "segmentation_evaluation"
            / "crackmamba_final_threshold_optimized"
        ),
        "model_name": "CrackMambaFinalThresholdOptimized",
        "source_model": "CrackMamba Final (val-threshold)",
    },
}


def threshold_profile_config(profile: str) -> dict[str, object]:
    if profile not in THRESHOLD_PROFILES:
        raise ValueError(f"Unknown CrackMamba threshold profile: {profile}")
    return dict(THRESHOLD_PROFILES[profile])


def run_threshold_optimization(
    phase: str = "all",
    device: str = "cuda",
    profile: str = PROFILE,
    dataset_dir: Path = DATASET_DIR,
    pack_dir: Path = PACK_DIR,
    output_dir: Path | None = None,
    evaluation_dir: Path | None = None,
) -> dict[str, object]:
    if phase not in {"select", "predict", "evaluate", "all"}:
        raise ValueError(f"Unsupported phase: {phase}")

    dataset_dir = dataset_dir.resolve()
    pack_dir = pack_dir.resolve()
    threshold_config = threshold_profile_config(profile)
    output_dir = Path(output_dir or threshold_config["output_dir"])
    evaluation_dir = Path(evaluation_dir or threshold_config["evaluation_dir"])
    output_dir = output_dir.resolve()
    evaluation_dir = evaluation_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    config = profile_config(profile)
    checkpoint = checkpoint_path(PROJECT_ROOT, profile=profile)
    if not checkpoint.is_file():
        raise FileNotFoundError(f"Missing CrackMamba checkpoint: {checkpoint}")
    model_dir = checkpoint.parent.parent
    result: dict[str, object] = {
        "phase": phase,
        "profile": profile,
        "trainer": config["trainer"],
        "selection_scope": "validation_only",
        "validation_offset": threshold_config["validation_offset"],
        "validation_cases": threshold_config["validation_cases"],
        "threshold_candidates": list(THRESHOLD_CANDIDATES),
    }

    selection_path = output_dir / "threshold_selection.json"
    if phase in {"select", "all"}:
        validation_input_dir = output_dir / "validation_input"
        validation_native_dir = output_dir / "validation_predictions"
        validation_case_ids = stage_validation_inputs(
            dataset_dir=dataset_dir,
            input_dir=validation_input_dir,
            offset=int(threshold_config["validation_offset"]),
            cases=int(threshold_config["validation_cases"]),
        )
        validation_prediction = predict_directory(
            input_dir=validation_input_dir,
            output_dir=validation_native_dir,
            model_dir=model_dir,
            checkpoint_name=checkpoint.name,
            device=device,
            save_probabilities=True,
        )
        selection = select_validation_threshold(
            probability_dir=validation_native_dir,
            label_dir=dataset_dir / "labelsTr",
            case_ids=validation_case_ids,
            output_dir=output_dir,
        )
        result["validation_prediction"] = validation_prediction
        result["threshold_selection"] = selection

    if phase in {"predict", "all"}:
        selection = read_json(selection_path)
        selected_threshold = float(selection["selected_threshold"])
        test_input_dir = output_dir / "nnunet_input"
        native_dir = output_dir / "nnunet_predictions"
        test_prediction_dir = output_dir / "test_predictions"
        staging = stage_evaluation_inputs(
            pack_dir=pack_dir,
            input_dir=test_input_dir,
        )
        direct_summary = predict_directory(
            input_dir=test_input_dir,
            output_dir=native_dir,
            model_dir=model_dir,
            checkpoint_name=checkpoint.name,
            device=device,
            foreground_threshold=selected_threshold,
        )
        prediction = finalize_predictions(
            pack_dir=pack_dir,
            native_prediction_dir=native_dir,
            output_dir=test_prediction_dir,
            elapsed_seconds=float(direct_summary["elapsed_seconds"]),
            device=device,
            checkpoint_path=checkpoint,
            model_name=str(threshold_config["model_name"]),
            trainer_name=config["trainer"],
        )
        prediction["foreground_threshold"] = selected_threshold
        prediction["selection_scope"] = "validation_only"
        prediction["staged_cases"] = int(staging["cases"])
        (test_prediction_dir / "prediction_summary.json").write_text(
            json.dumps(prediction, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        result["prediction"] = prediction

    if phase in {"evaluate", "all"}:
        result["evaluation"] = evaluate_predictions(
            pack_dir=pack_dir,
            prediction_dir=output_dir / "test_predictions",
            output_dir=evaluation_dir,
            source_model=str(threshold_config["source_model"]),
            strict=True,
        )

    result["output_dir"] = str(output_dir)
    result["evaluation_dir"] = str(evaluation_dir)
    (output_dir / f"{phase}_run_summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return result


def stage_validation_inputs(
    dataset_dir: Path,
    input_dir: Path,
    offset: int = VALIDATION_OFFSET,
    cases: int = VALIDATION_CASES,
) -> list[str]:
    if offset < 0 or cases < 1:
        raise ValueError("Validation offset and case count must be positive")
    image_paths = sorted((dataset_dir / "imagesTr").glob("*_0000.png"))
    selected = image_paths[offset : offset + cases]
    if len(selected) != cases:
        raise ValueError(
            f"Expected {cases} validation images at offset {offset}, got {len(selected)}"
        )
    input_dir.mkdir(parents=True, exist_ok=True)
    for stale_path in input_dir.glob("*_0000.png"):
        stale_path.unlink()
    case_ids: list[str] = []
    for image_path in selected:
        case_id = image_path.name.removesuffix("_0000.png")
        label_path = dataset_dir / "labelsTr" / f"{case_id}.png"
        if not label_path.is_file():
            raise FileNotFoundError(f"Missing validation label: {label_path}")
        shutil.copy2(image_path, input_dir / image_path.name)
        case_ids.append(case_id)
    (input_dir / "validation_cases.json").write_text(
        json.dumps(
            {
                "selection_scope": "validation_only",
                "offset": offset,
                "cases": cases,
                "case_ids": case_ids,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return case_ids


def select_validation_threshold(
    probability_dir: Path,
    label_dir: Path,
    case_ids: list[str],
    output_dir: Path,
) -> dict[str, object]:
    probabilities: list[np.ndarray] = []
    targets: list[np.ndarray] = []
    for case_id in case_ids:
        probability_path = probability_dir / f"{case_id}_probability.npz"
        label_path = label_dir / f"{case_id}.png"
        if not probability_path.is_file():
            raise FileNotFoundError(f"Missing validation probability: {probability_path}")
        if not label_path.is_file():
            raise FileNotFoundError(f"Missing validation label: {label_path}")
        with np.load(probability_path) as archive:
            probability = np.asarray(
                archive["foreground_probability"],
                dtype=np.float32,
            )
        with Image.open(label_path) as image:
            target = np.asarray(image.convert("L"), dtype=np.uint8) > 0
        if probability.shape != target.shape:
            raise ValueError(
                f"Probability/label shape mismatch for {case_id}: "
                f"{probability.shape} != {target.shape}"
            )
        probabilities.append(probability)
        targets.append(target)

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
        "test_set_used_for_selection": False,
        "validation_cases": len(case_ids),
        "validation_case_ids": case_ids,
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


def read_json(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing threshold selection: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Threshold selection must be an object: {path}")
    return value


def write_rows_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase",
        choices=["select", "predict", "evaluate", "all"],
        default="all",
    )
    parser.add_argument("--device", default="cuda")
    parser.add_argument(
        "--profile",
        choices=sorted(THRESHOLD_PROFILES),
        default=PROFILE,
    )
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--evaluation-dir", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = run_threshold_optimization(
        phase=args.phase,
        device=args.device,
        profile=args.profile,
        dataset_dir=args.dataset_dir,
        pack_dir=args.pack_dir,
        output_dir=args.output_dir,
        evaluation_dir=args.evaluation_dir,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
