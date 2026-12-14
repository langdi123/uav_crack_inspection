"""Run the compute-matched standard U-Net training and test protocol."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate_segmentation_predictions import (  # noqa: E402
    PACK_DIR,
    evaluate_predictions,
)
from scripts.predict_standard_structure_unet import (  # noqa: E402
    predict_standard_unet,
)
from scripts.train_standard_structure_unet import (  # noqa: E402
    DATASET_DIR,
    train_standard_unet,
)


TRAIN_OUTPUT_DIR = PROJECT_ROOT / "output" / "standard_structure_unet_controlled"
EVALUATION_OUTPUT_DIR = (
    PROJECT_ROOT
    / "output"
    / "segmentation_evaluation"
    / "standard_unet_controlled"
)
PROTOCOL_NAME = "compute_matched_crackmamba_64_8_256_v1"
CONTROLLED_SETTINGS: dict[str, object] = {
    "protocol": PROTOCOL_NAME,
    "train_cases": 64,
    "val_cases": 8,
    "train_split": "train",
    "train_offset": 0,
    "val_split": "train",
    "val_offset": 64,
    "image_size": 256,
    "batch_size": 1,
    "epochs": 20,
    "train_iterations_per_epoch": 8,
    "optimizer_updates": 160,
    "base_channels": 16,
    "normalization": "batch",
    "learning_rate": 1e-3,
    "seed": 42,
    "comparison_scope": (
        "Compute-matched case IDs, input size, batch size, epochs, and optimizer "
        "updates; architecture-native preprocessing and supervision remain different."
    ),
}


def run_controlled_standard_unet(
    phase: str = "all",
    device: str = "auto",
    dataset_dir: Path = DATASET_DIR,
    pack_dir: Path = PACK_DIR,
    train_output_dir: Path = TRAIN_OUTPUT_DIR,
    evaluation_output_dir: Path = EVALUATION_OUTPUT_DIR,
) -> dict[str, object]:
    if phase not in {"train", "predict", "evaluate", "all"}:
        raise ValueError(f"Unsupported phase: {phase}")

    train_output_dir = train_output_dir.resolve()
    evaluation_output_dir = evaluation_output_dir.resolve()
    train_output_dir.mkdir(parents=True, exist_ok=True)
    protocol_path = train_output_dir / "controlled_protocol.json"
    protocol_path.write_text(
        json.dumps(CONTROLLED_SETTINGS, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    result: dict[str, object] = {
        "phase": phase,
        "protocol": CONTROLLED_SETTINGS,
        "training_output_dir": str(train_output_dir),
        "evaluation_output_dir": str(evaluation_output_dir),
    }
    if phase in {"train", "all"}:
        result["training"] = train_standard_unet(
            dataset_dir=dataset_dir,
            output_dir=train_output_dir,
            epochs=int(CONTROLLED_SETTINGS["epochs"]),
            max_train=int(CONTROLLED_SETTINGS["train_cases"]),
            max_val=int(CONTROLLED_SETTINGS["val_cases"]),
            batch_size=int(CONTROLLED_SETTINGS["batch_size"]),
            image_size=int(CONTROLLED_SETTINGS["image_size"]),
            base_channels=int(CONTROLLED_SETTINGS["base_channels"]),
            normalization=str(CONTROLLED_SETTINGS["normalization"]),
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

    checkpoint_path = train_output_dir / "standard_unet.pt"
    prediction_dir = train_output_dir / "test_predictions"
    if phase in {"predict", "all"}:
        result["prediction"] = predict_standard_unet(
            pack_dir=pack_dir,
            checkpoint_path=checkpoint_path,
            output_dir=prediction_dir,
            device=device,
        )
    if phase in {"evaluate", "all"}:
        result["evaluation"] = evaluate_predictions(
            pack_dir=pack_dir,
            prediction_dir=prediction_dir,
            output_dir=evaluation_output_dir,
            source_model="Standard U-Net (controlled)",
            strict=True,
        )

    run_summary_path = train_output_dir / f"{phase}_run_summary.json"
    run_summary_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase",
        choices=["train", "predict", "evaluate", "all"],
        default="all",
    )
    parser.add_argument("--device", default="auto")
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--train-output-dir", type=Path, default=TRAIN_OUTPUT_DIR)
    parser.add_argument(
        "--evaluation-output-dir",
        type=Path,
        default=EVALUATION_OUTPUT_DIR,
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = run_controlled_standard_unet(
        phase=args.phase,
        device=args.device,
        dataset_dir=args.dataset_dir,
        pack_dir=args.pack_dir,
        train_output_dir=args.train_output_dir,
        evaluation_output_dir=args.evaluation_output_dir,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
