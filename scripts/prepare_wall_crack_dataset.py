"""Prepare a wall/building crack dataset with a stable directory layout."""

from __future__ import annotations

import csv
import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_WALL_CRACKS = PROJECT_ROOT / "data" / "images" / "raw" / "wall_cracks"
DATASET_ROOT = PROJECT_ROOT / "data" / "datasets" / "wall_crack"
PUBLIC_CRACK_DIR = DATASET_ROOT / "raw" / "public_wall_cracks" / "crack"
SDNET_ROOT = DATASET_ROOT / "raw" / "sdnet2018"
MANIFEST_DIR = DATASET_ROOT / "manifests"
SAMPLES_MANIFEST = MANIFEST_DIR / "wall_crack_samples.csv"
SOURCES_MANIFEST = MANIFEST_DIR / "dataset_sources.csv"

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


@dataclass(frozen=True)
class DatasetItem:
    source_path: Path
    dataset_path: Path
    label: str
    source: str
    split: str


def main() -> None:
    create_directories()
    copy_public_wall_crack_samples()
    items = collect_dataset_items()
    write_sample_manifest(items)
    write_source_manifest()

    print(f"Prepared {len(items)} wall-crack dataset records.")
    print(f"Samples manifest: {SAMPLES_MANIFEST}")
    print(f"Dataset source manifest: {SOURCES_MANIFEST}")


def create_directories() -> None:
    dirs = [
        PUBLIC_CRACK_DIR,
        SDNET_ROOT / "CW",
        SDNET_ROOT / "UW",
        MANIFEST_DIR,
    ]
    for split in ("train", "val", "test"):
        dirs.extend(
            [
                DATASET_ROOT / "classification" / split / "crack",
                DATASET_ROOT / "classification" / split / "no_crack",
                DATASET_ROOT / "segmentation" / "images" / split,
                DATASET_ROOT / "segmentation" / "masks_pseudo" / split,
            ]
        )
    for directory in dirs:
        directory.mkdir(parents=True, exist_ok=True)


def copy_public_wall_crack_samples() -> None:
    if not SOURCE_WALL_CRACKS.exists():
        return
    for image_path in sorted(SOURCE_WALL_CRACKS.glob("*")):
        if image_path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        target_path = PUBLIC_CRACK_DIR / image_path.name
        if not target_path.exists():
            shutil.copy2(image_path, target_path)


def collect_dataset_items() -> list[DatasetItem]:
    items: list[DatasetItem] = []
    items.extend(collect_labeled_images(PUBLIC_CRACK_DIR, label="crack", source="public_wall_cracks"))
    items.extend(collect_labeled_images(SDNET_ROOT / "CW", label="crack", source="sdnet2018_CW"))
    items.extend(collect_labeled_images(SDNET_ROOT / "UW", label="no_crack", source="sdnet2018_UW"))
    return assign_splits(items)


def collect_labeled_images(directory: Path, label: str, source: str) -> list[DatasetItem]:
    if not directory.exists():
        return []
    items: list[DatasetItem] = []
    for image_path in sorted(directory.rglob("*")):
        if image_path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        items.append(
            DatasetItem(
                source_path=image_path,
                dataset_path=image_path.relative_to(PROJECT_ROOT),
                label=label,
                source=source,
                split="",
            )
        )
    return items


def assign_splits(items: list[DatasetItem]) -> list[DatasetItem]:
    assigned: list[DatasetItem] = []
    for item in items:
        digest = hashlib.sha1(str(item.dataset_path).encode("utf-8")).hexdigest()
        bucket = int(digest[:8], 16) % 100
        if bucket < 70:
            split = "train"
        elif bucket < 85:
            split = "val"
        else:
            split = "test"
        assigned.append(
            DatasetItem(
                source_path=item.source_path,
                dataset_path=item.dataset_path,
                label=item.label,
                source=item.source,
                split=split,
            )
        )
    return assigned


def write_sample_manifest(items: list[DatasetItem]) -> None:
    with SAMPLES_MANIFEST.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["path", "label", "split", "source"],
        )
        writer.writeheader()
        for item in items:
            writer.writerow(
                {
                    "path": str(item.dataset_path),
                    "label": item.label,
                    "split": item.split,
                    "source": item.source,
                }
            )


def write_source_manifest() -> None:
    rows = [
        {
            "dataset": "public_wall_cracks",
            "status": "included",
            "scope": "真实墙体/混凝土裂缝样例图",
            "location": "data/datasets/wall_crack/raw/public_wall_cracks/crack",
            "note": "来源见 data/manifests/image_sources.csv",
        },
        {
            "dataset": "SDNET2018_CW",
            "status": "planned",
            "scope": "cracked wall images",
            "location": "data/datasets/wall_crack/raw/sdnet2018/CW",
            "note": "下载 SDNET2018 后放入该目录",
        },
        {
            "dataset": "SDNET2018_UW",
            "status": "planned",
            "scope": "uncracked wall images",
            "location": "data/datasets/wall_crack/raw/sdnet2018/UW",
            "note": "下载 SDNET2018 后放入该目录",
        },
    ]
    with SOURCES_MANIFEST.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["dataset", "status", "scope", "location", "note"],
        )
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
