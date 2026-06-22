"""Generate pseudo segmentation masks for structural crack seed images.

The generated masks are weak labels from the traditional image-processing
baseline. They are useful for pipeline verification and bootstrapping, but they
must not be described as manually annotated ground truth.
"""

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


DATASET_ROOT = PROJECT_ROOT / "data" / "datasets" / "structure_crack"
SPLIT_MANIFEST = DATASET_ROOT / "manifests" / "structural_seed_splits.csv"
OUTPUT_ROOT = DATASET_ROOT / "segmentation"
MANIFEST_PATH = OUTPUT_ROOT / "manifests" / "structure_segmentation_manifest.csv"
METRICS_PATH = OUTPUT_ROOT / "manifests" / "pseudo_mask_metrics.csv"


FIELDNAMES = [
    "case_id",
    "split",
    "domain",
    "label",
    "image_path",
    "mask_path",
    "skeleton_path",
    "overlay_path",
    "mask_type",
    "mask_area_px",
    "length_px",
    "average_width_px",
    "max_width_px",
    "component_count",
    "severity_level",
]


def generate_pseudo_masks(
    project_root: Path = PROJECT_ROOT,
    dataset_root: Path = DATASET_ROOT,
    split_manifest: Path = SPLIT_MANIFEST,
    output_root: Path = OUTPUT_ROOT,
    max_image_side: int | None = 1200,
    include_labels: set[str] | None = None,
) -> list[dict[str, str]]:
    project_root = project_root.resolve()
    dataset_root = resolve_project_path(project_root, dataset_root)
    split_manifest = resolve_project_path(project_root, split_manifest)
    output_root = resolve_project_path(project_root, output_root)

    if not split_manifest.exists():
        raise FileNotFoundError(
            f"Missing structural seed manifest: {split_manifest}. "
            "Run scripts/download_structure_crack_seed_images.py first."
        )

    detector = CrackDetector(max_image_side=max_image_side)
    rows: list[dict[str, str]] = []

    with split_manifest.open("r", newline="", encoding="utf-8") as file:
        for index, item in enumerate(csv.DictReader(file), start=1):
            label = item.get("label", "crack")
            if include_labels is not None and label not in include_labels:
                continue
            source_image = project_root / item["path"]
            if not source_image.exists():
                raise FileNotFoundError(f"Missing seed image: {source_image}")

            split = item["split"]
            domain = item["domain"]
            case_id = build_case_id(domain, source_image.stem, index)
            result = detector.detect(source_image)

            image_path = output_root / "images" / split / domain / f"{case_id}.png"
            mask_path = output_root / "masks_pseudo" / split / domain / f"{case_id}.png"
            skeleton_path = output_root / "skeletons" / split / domain / f"{case_id}.png"
            overlay_path = output_root / "overlays" / split / domain / f"{case_id}.png"

            save_rgb(result.original_rgb, image_path)
            save_binary(result.mask, mask_path, foreground_value=1)
            save_binary(result.skeleton, skeleton_path, foreground_value=255)
            save_overlay(result.original_rgb, result.mask, result.skeleton, overlay_path)

            metrics = asdict(result.metrics)
            rows.append(
                {
                    "case_id": case_id,
                    "split": split,
                    "domain": domain,
                    "label": label,
                    "image_path": relative_to(project_root, image_path),
                    "mask_path": relative_to(project_root, mask_path),
                    "skeleton_path": relative_to(project_root, skeleton_path),
                    "overlay_path": relative_to(project_root, overlay_path),
                    "mask_type": "pseudo_traditional",
                    "mask_area_px": str(metrics["area_px"]),
                    "length_px": str(metrics["length_px"]),
                    "average_width_px": f"{metrics['average_width_px']:.4f}",
                    "max_width_px": str(metrics["max_width_px"]),
                    "component_count": str(metrics["component_count"]),
                    "severity_level": metrics["severity_level"],
                }
            )

    write_csv(output_root / "manifests" / "structure_segmentation_manifest.csv", rows)
    write_csv(output_root / "manifests" / "pseudo_mask_metrics.csv", rows)
    return rows


def build_case_id(domain: str, stem: str, index: int) -> str:
    safe_stem = "".join(char if char.isalnum() else "_" for char in stem.lower()).strip("_")
    return f"{domain}_{index:04d}_{safe_stem}"


def save_rgb(array: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(array.astype(np.uint8), mode="RGB").save(path)


def save_binary(mask: np.ndarray, path: Path, foreground_value: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((mask.astype(np.uint8) * foreground_value), mode="L").save(path)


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


def relative_to(root: Path, path: Path) -> str:
    return str(path.relative_to(root))


def resolve_project_path(project_root: Path, path: Path) -> Path:
    return path if path.is_absolute() else project_root / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split-manifest", type=Path, default=SPLIT_MANIFEST)
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    parser.add_argument("--max-image-side", type=int, default=1200)
    parser.add_argument(
        "--include-label",
        action="append",
        default=None,
        help="Only process rows with this label. Can be repeated, for example --include-label crack.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    include_labels = set(args.include_label) if args.include_label else None
    rows = generate_pseudo_masks(
        split_manifest=args.split_manifest,
        output_root=args.output_root,
        max_image_side=args.max_image_side,
        include_labels=include_labels,
    )
    print(f"Generated {len(rows)} structural crack pseudo masks.")
    print(f"Manifest: {args.output_root / 'manifests' / 'structure_segmentation_manifest.csv'}")
    print(f"Metrics: {args.output_root / 'manifests' / 'pseudo_mask_metrics.csv'}")


if __name__ == "__main__":
    main()
