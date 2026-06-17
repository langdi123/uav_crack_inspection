"""Import the METU building concrete crack dataset into wall_crack layout.

Dataset:
Concrete Crack Images for Classification
https://data.mendeley.com/datasets/5y9wdsg2zt/2

The dataset contains building concrete surface images from METU campus,
organized as Positive/Negative samples. This script accepts either extracted
folders or downloaded zip archives and builds a manifest for local training.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = PROJECT_ROOT / "data" / "datasets" / "wall_crack"
METU_RAW_ROOT = DATASET_ROOT / "raw" / "metu_building_cracks"
MANIFEST_DIR = DATASET_ROOT / "manifests"
METU_MANIFEST = MANIFEST_DIR / "metu_building_cracks.csv"
DATASET_SOURCES = MANIFEST_DIR / "dataset_sources.csv"

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


@dataclass(frozen=True)
class ImportedItem:
    path: Path
    label: str
    split: str
    source: str


def main() -> None:
    args = parse_args()
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    (METU_RAW_ROOT / "crack").mkdir(parents=True, exist_ok=True)
    (METU_RAW_ROOT / "no_crack").mkdir(parents=True, exist_ok=True)

    import_roots: list[Path] = []
    temp_dirs: list[TemporaryDirectory] = []

    try:
        for archive in args.archive:
            temp_dir = TemporaryDirectory()
            temp_dirs.append(temp_dir)
            extract_root = Path(temp_dir.name)
            with zipfile.ZipFile(archive) as zip_file:
                zip_file.extractall(extract_root)
            import_roots.append(extract_root)

        import_roots.extend(args.source_dir)

        if not import_roots:
            raise SystemExit(
                "No input provided. Use --archive dataset.zip or --source-dir extracted_dataset_dir."
            )

        copied = copy_images(import_roots, limit_per_class=args.limit_per_class)
        items = build_manifest_items()
        write_manifest(items)
        update_dataset_sources()

        print(f"Copied {copied} images into {METU_RAW_ROOT}")
        print(f"Manifest rows: {len(items)}")
        print(f"Manifest saved to {METU_MANIFEST}")
    finally:
        for temp_dir in temp_dirs:
            temp_dir.cleanup()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import METU building crack dataset.")
    parser.add_argument(
        "--archive",
        type=Path,
        action="append",
        default=[],
        help="Path to a downloaded zip archive. Can be supplied multiple times.",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        action="append",
        default=[],
        help="Path to an extracted dataset directory. Can be supplied multiple times.",
    )
    parser.add_argument(
        "--limit-per-class",
        type=int,
        default=0,
        help="Optional max images per class for quick local experiments. 0 means no limit.",
    )
    return parser.parse_args()


def copy_images(import_roots: list[Path], limit_per_class: int = 0) -> int:
    copied = 0
    class_counts = {"crack": 0, "no_crack": 0}

    for root in import_roots:
        for image_path in sorted(root.rglob("*")):
            if image_path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            label = infer_label(image_path)
            if label is None:
                continue
            if limit_per_class and class_counts[label] >= limit_per_class:
                continue

            target_name = normalize_name(image_path)
            target_path = METU_RAW_ROOT / label / target_name
            if not target_path.exists():
                shutil.copy2(image_path, target_path)
                copied += 1
            class_counts[label] += 1

    return copied


def infer_label(path: Path) -> str | None:
    parts = {part.lower() for part in path.parts}
    stem = path.stem.lower()

    if "positive" in parts or "positives" in parts or stem.startswith("positive"):
        return "crack"
    if "negative" in parts or "negatives" in parts or stem.startswith("negative"):
        return "no_crack"
    if "crack" in parts or "cracked" in parts:
        return "crack"
    if "no_crack" in parts or "uncracked" in parts or "noncrack" in parts:
        return "no_crack"
    return None


def normalize_name(path: Path) -> str:
    digest = hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:10]
    safe_stem = "".join(ch if ch.isalnum() else "_" for ch in path.stem)[:80]
    return f"{safe_stem}_{digest}{path.suffix.lower()}"


def build_manifest_items() -> list[ImportedItem]:
    items: list[ImportedItem] = []
    for label in ("crack", "no_crack"):
        for image_path in sorted((METU_RAW_ROOT / label).glob("*")):
            if image_path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            items.append(
                ImportedItem(
                    path=image_path.relative_to(PROJECT_ROOT),
                    label=label,
                    split=assign_split(image_path),
                    source="metu_building_cracks",
                )
            )
    return items


def assign_split(path: Path) -> str:
    digest = hashlib.sha1(str(path).encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) % 100
    if bucket < 70:
        return "train"
    if bucket < 85:
        return "val"
    return "test"


def write_manifest(items: list[ImportedItem]) -> None:
    with METU_MANIFEST.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["path", "label", "split", "source"])
        writer.writeheader()
        for item in items:
            writer.writerow(
                {
                    "path": str(item.path),
                    "label": item.label,
                    "split": item.split,
                    "source": item.source,
                }
            )


def update_dataset_sources() -> None:
    rows = []
    if DATASET_SOURCES.exists():
        with DATASET_SOURCES.open("r", newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))

    rows = [row for row in rows if row.get("dataset") != "METU_building_concrete_cracks"]
    rows.append(
        {
            "dataset": "METU_building_concrete_cracks",
            "status": "planned_external_download",
            "scope": "building concrete surface crack / no-crack classification images",
            "location": "data/datasets/wall_crack/raw/metu_building_cracks",
            "note": "Concrete Crack Images for Classification, Mendeley Data, CC BY 4.0, https://data.mendeley.com/datasets/5y9wdsg2zt/2",
        }
    )

    with DATASET_SOURCES.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["dataset", "status", "scope", "location", "note"],
        )
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
