"""Download seed images for slope-retaining and bridge crack inspection.

The seed set is not a full training dataset. It is a traceable local sample
set used to verify the data layout, visualization, and detector pipeline before
larger bridge/slope datasets are added.
"""

from __future__ import annotations

import csv
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = PROJECT_ROOT / "data" / "datasets" / "structure_crack"
RAW_ROOT = DATASET_ROOT / "raw"
MANIFEST_DIR = DATASET_ROOT / "manifests"
SOURCE_MANIFEST = MANIFEST_DIR / "structural_seed_sources.csv"
SPLIT_MANIFEST = MANIFEST_DIR / "structural_seed_splits.csv"


@dataclass(frozen=True)
class ImageSource:
    filename: str
    category: str
    split: str
    source_page: str
    direct_url: str
    license: str
    description: str


SOURCES = [
    ImageSource(
        filename="bridge_pier_crack_nara_294289.jpg",
        category="bridge_crack",
        split="train",
        source_page="https://commons.wikimedia.org/wiki/File:Close_view_of_crack_in_concrete_on_east_side_at_base_of_highway_bridge_pier_no._2_-_NARA_-_294289.jpg",
        direct_url="https://upload.wikimedia.org/wikipedia/commons/0/07/Close_view_of_crack_in_concrete_on_east_side_at_base_of_highway_bridge_pier_no._2_-_NARA_-_294289.jpg",
        license="Public domain",
        description="高速公路桥墩底部混凝土裂缝近景",
    ),
    ImageSource(
        filename="bridge_pier_crack_nara_294290.jpg",
        category="bridge_crack",
        split="val",
        source_page="https://commons.wikimedia.org/wiki/File:Close_view_of_crack_in_concrete_on_east_side_of_highway_bridge_pier_no._2_-_NARA_-_294290.jpg",
        direct_url="https://upload.wikimedia.org/wikipedia/commons/d/dd/Close_view_of_crack_in_concrete_on_east_side_of_highway_bridge_pier_no._2_-_NARA_-_294290.jpg",
        license="Public domain",
        description="桥墩东侧混凝土裂缝近景",
    ),
    ImageSource(
        filename="bridge_deck_crack_ohio_district_3.jpg",
        category="bridge_crack",
        split="train",
        source_page="https://commons.wikimedia.org/wiki/File:Quantification_of_cracks_in_concrete_bridge_decks_in_Ohio_District_3_-_DPLA_-_fb0a75156c8404c82c6ecb88dbb5f525.jpg",
        direct_url="https://upload.wikimedia.org/wikipedia/commons/c/c1/Quantification_of_cracks_in_concrete_bridge_decks_in_Ohio_District_3_-_DPLA_-_fb0a75156c8404c82c6ecb88dbb5f525.jpg",
        license="Public domain",
        description="桥面混凝土裂缝量化检测图像",
    ),
    ImageSource(
        filename="retaining_wall_vertical_crack_medway.jpg",
        category="slope_retaining_crack",
        split="test",
        source_page="https://commons.wikimedia.org/wiki/File:Detail_of_vertical_crack_in_concrete_retaining_wall_at_Medway_Park_Sports_Centre,_Gillingham,_Kent,_England.jpg",
        direct_url="https://upload.wikimedia.org/wikipedia/commons/d/df/Detail_of_vertical_crack_in_concrete_retaining_wall_at_Medway_Park_Sports_Centre%2C_Gillingham%2C_Kent%2C_England.jpg",
        license="CC0",
        description="混凝土挡墙竖向裂缝细节",
    ),
    ImageSource(
        filename="concrete_wall_rebar_corrosion_crack.jpg",
        category="slope_retaining_crack",
        split="train",
        source_page="https://commons.wikimedia.org/wiki/File:Concrete_wall_cracking_as_steel_reinforcing_corrodes_and_swells_9058.jpg",
        direct_url="https://upload.wikimedia.org/wikipedia/commons/8/80/Concrete_wall_cracking_as_steel_reinforcing_corrodes_and_swells_9058.jpg",
        license="CC BY-SA 3.0",
        description="钢筋锈胀导致混凝土墙体开裂",
    ),
    ImageSource(
        filename="retaining_wall_failure.jpg",
        category="slope_retaining_crack",
        split="train",
        source_page="https://commons.wikimedia.org/wiki/File:Retaining_wall_failure.jpeg",
        direct_url="https://upload.wikimedia.org/wikipedia/commons/9/9e/Retaining_wall_failure.jpeg",
        license="Public domain",
        description="挡土墙破坏与开裂场景",
    ),
]


def main() -> None:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for source in SOURCES:
        target = RAW_ROOT / source.category / source.filename
        target.parent.mkdir(parents=True, exist_ok=True)
        download_file(source.direct_url, target)
        rows.append(
            {
                "path": str(target.relative_to(PROJECT_ROOT)),
                "category": source.category,
                "split": source.split,
                "source_page": source.source_page,
                "direct_url": source.direct_url,
                "license": source.license,
                "description": source.description,
            }
        )

    write_csv(SOURCE_MANIFEST, rows)
    write_csv(
        SPLIT_MANIFEST,
        [
            {
                "path": row["path"],
                "label": "crack",
                "domain": row["category"],
                "split": row["split"],
                "source": "wikimedia_commons_seed",
            }
            for row in rows
        ],
    )
    print(f"Downloaded/verified {len(rows)} structural crack seed images.")
    print(f"Source manifest: {SOURCE_MANIFEST}")
    print(f"Split manifest: {SPLIT_MANIFEST}")


def download_file(url: str, target: Path) -> None:
    if target.exists() and target.stat().st_size > 0:
        return
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; uav-crack-inspection-research/0.3; +https://github.com/langdi123/uav_crack_inspection)",
        "Referer": "https://commons.wikimedia.org/",
    }
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=90) as response:
                target.write_bytes(response.read())
            time.sleep(1.5)
            return
        except Exception as exc:  # pragma: no cover - network dependent
            last_error = exc
            time.sleep(5 + attempt * 5)
    raise RuntimeError(f"Failed to download {url}") from last_error


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
