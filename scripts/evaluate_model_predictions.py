"""Quantify model-predicted crack masks with the baseline damage metrics."""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))

from core.crack_detector import CrackDetector  # noqa: E402


DATASET_DIR = PROJECT_ROOT / "data" / "datasets" / "structure_crack" / "nnunet" / "Dataset502_SDNETStructureCrackSample"
PREDICTION_DIR = PROJECT_ROOT / "output" / "tiny_structure_unet" / "predictions"
OUTPUT_DIR = PROJECT_ROOT / "output" / "model_prediction_quantification"

FIELDNAMES = [
    "case_id",
    "split",
    "source_model",
    "image_path",
    "mask_path",
    "skeleton_path",
    "overlay_path",
    "mask_area_px",
    "length_px",
    "average_width_px",
    "max_width_px",
    "component_count",
    "severity_level",
]


def evaluate_prediction_masks(
    dataset_dir: Path = DATASET_DIR,
    prediction_dir: Path = PREDICTION_DIR,
    output_dir: Path = OUTPUT_DIR,
    split: str = "val",
    source_model: str = "TinyStructureUNet",
    min_component_area: int = 20,
    max_image_side: int | None = None,
    max_cases: int | None = None,
) -> dict[str, int | str]:
    project_root = PROJECT_ROOT.resolve()
    dataset_dir = resolve_path(project_root, dataset_dir)
    prediction_dir = resolve_path(project_root, prediction_dir)
    output_dir = resolve_path(project_root, output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not prediction_dir.exists():
        raise FileNotFoundError(f"Missing prediction directory: {prediction_dir}")

    image_dir = dataset_dir / split_image_dir(split)
    if not image_dir.exists():
        raise FileNotFoundError(f"Missing nnU-Net image directory: {image_dir}")

    detector = CrackDetector(min_component_area=min_component_area, max_image_side=max_image_side)
    rows: list[dict[str, str]] = []
    skipped_missing_images = 0

    mask_paths = sorted(prediction_dir.glob("*_mask.png"))
    if max_cases is not None:
        mask_paths = mask_paths[:max_cases]

    for prediction_mask_path in mask_paths:
        case_id = prediction_mask_path.name.removesuffix("_mask.png")
        image_path = image_dir / f"{case_id}_0000.png"
        if not image_path.exists():
            skipped_missing_images += 1
            continue

        result = detector.quantify_mask(image_path=image_path, mask_path=prediction_mask_path)
        mask_path = output_dir / "masks" / f"{case_id}_mask.png"
        skeleton_path = output_dir / "skeletons" / f"{case_id}_skeleton.png"
        overlay_path = output_dir / "overlays" / f"{case_id}_overlay.png"

        save_binary(result.mask, mask_path)
        save_binary(result.skeleton, skeleton_path)
        save_overlay(result.original_rgb, result.mask, result.skeleton, overlay_path)

        metrics = asdict(result.metrics)
        rows.append(
            {
                "case_id": case_id,
                "split": split,
                "source_model": source_model,
                "image_path": relative_or_absolute(project_root, image_path),
                "mask_path": relative_or_absolute(project_root, mask_path),
                "skeleton_path": relative_or_absolute(project_root, skeleton_path),
                "overlay_path": relative_or_absolute(project_root, overlay_path),
                "mask_area_px": str(metrics["area_px"]),
                "length_px": str(metrics["length_px"]),
                "average_width_px": f"{metrics['average_width_px']:.4f}",
                "max_width_px": str(metrics["max_width_px"]),
                "component_count": str(metrics["component_count"]),
                "severity_level": metrics["severity_level"],
            }
        )

    write_csv(output_dir / "model_prediction_metrics.csv", rows)
    return {
        "processed_cases": len(rows),
        "prediction_masks": len(mask_paths),
        "skipped_missing_images": skipped_missing_images,
        "metrics_csv": str(output_dir / "model_prediction_metrics.csv"),
    }


def split_image_dir(split: str) -> str:
    if split == "train":
        return "imagesTr"
    if split == "val":
        return "imagesVal"
    if split == "test":
        return "imagesTs"
    raise ValueError(f"Unsupported split: {split}")


def save_binary(mask: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((mask.astype(np.uint8) * 255), mode="L").save(path)


def save_overlay(original_rgb: np.ndarray, mask: np.ndarray, skeleton: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    overlay = original_rgb.copy().astype(np.float32)
    overlay[mask] = overlay[mask] * 0.35 + np.array([239, 68, 68], dtype=np.float32) * 0.65
    overlay[skeleton] = np.array([37, 99, 235], dtype=np.float32)
    Image.fromarray(np.clip(overlay, 0, 255).astype(np.uint8), mode="RGB").save(path)


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


def relative_or_absolute(root: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(root))
    except ValueError:
        return str(path.resolve())


def resolve_path(project_root: Path, path: Path) -> Path:
    return path if path.is_absolute() else project_root / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    parser.add_argument("--prediction-dir", type=Path, default=PREDICTION_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--split", choices=["train", "val", "test"], default="val")
    parser.add_argument("--source-model", default="TinyStructureUNet")
    parser.add_argument("--min-component-area", type=int, default=20)
    parser.add_argument("--max-image-side", type=int, default=None)
    parser.add_argument("--max-cases", type=int, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = evaluate_prediction_masks(
        dataset_dir=args.dataset_dir,
        prediction_dir=args.prediction_dir,
        output_dir=args.output_dir,
        split=args.split,
        source_model=args.source_model,
        min_component_area=args.min_component_area,
        max_image_side=args.max_image_side,
        max_cases=args.max_cases,
    )
    print(f"Processed {summary['processed_cases']} prediction masks.")
    print(f"Metrics: {summary['metrics_csv']}")


if __name__ == "__main__":
    main()
