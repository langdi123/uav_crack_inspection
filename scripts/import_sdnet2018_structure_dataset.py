"""Import SDNET2018 metadata for the project structural crack direction.

This script indexes SDNET2018 without copying the downloaded images. It keeps
bridge deck (D) and wall/concrete (W) classes for the project direction and
excludes pavement (P) from the structural crack training manifests.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SDNET_ROOT = PROJECT_ROOT / "data" / "downloads" / "SDNET2018"
MANIFEST_DIR = PROJECT_ROOT / "data" / "datasets" / "structure_crack" / "manifests"
FULL_MANIFEST = MANIFEST_DIR / "sdnet2018_structure_manifest.csv"
SAMPLE_MANIFEST = MANIFEST_DIR / "sdnet2018_structure_sample_manifest.csv"
EXCLUDED_MANIFEST = MANIFEST_DIR / "sdnet2018_excluded_pavement_manifest.csv"


INCLUDED_CLASSES = {
    "D/CD": {"domain": "bridge_deck", "label": "crack", "split_seed": "bridge_deck_crack"},
    "D/UD": {"domain": "bridge_deck", "label": "no_crack", "split_seed": "bridge_deck_no_crack"},
    "W/CW": {"domain": "wall_concrete", "label": "crack", "split_seed": "wall_concrete_crack"},
    "W/UW": {"domain": "wall_concrete", "label": "no_crack", "split_seed": "wall_concrete_no_crack"},
}

EXCLUDED_CLASSES = {
    "P/CP": {"domain": "pavement", "label": "crack", "reason": "pavement_not_main_project_direction"},
    "P/UP": {"domain": "pavement", "label": "no_crack", "reason": "pavement_not_main_project_direction"},
}

FIELDNAMES = [
    "case_id",
    "path",
    "dataset",
    "source_class",
    "domain",
    "label",
    "split",
    "source",
    "use_for_project",
    "note",
]


def import_sdnet2018_structure_dataset(
    project_root: Path = PROJECT_ROOT,
    sdnet_root: Path = SDNET_ROOT,
    manifest_dir: Path = MANIFEST_DIR,
    sample_per_class: int = 300,
    seed: int = 42,
) -> dict[str, int]:
    if not sdnet_root.exists():
        raise FileNotFoundError(f"Missing SDNET2018 directory: {sdnet_root}")

    full_rows = collect_rows(project_root, sdnet_root, INCLUDED_CLASSES, include=True)
    excluded_rows = collect_rows(project_root, sdnet_root, EXCLUDED_CLASSES, include=False)
    sample_rows = build_balanced_sample(full_rows, sample_per_class=sample_per_class, seed=seed)

    manifest_dir.mkdir(parents=True, exist_ok=True)
    write_csv(manifest_dir / FULL_MANIFEST.name, full_rows)
    write_csv(manifest_dir / SAMPLE_MANIFEST.name, sample_rows)
    write_csv(manifest_dir / EXCLUDED_MANIFEST.name, excluded_rows)

    return {
        "full_count": len(full_rows),
        "sample_count": len(sample_rows),
        "excluded_count": len(excluded_rows),
    }


def collect_rows(
    project_root: Path,
    sdnet_root: Path,
    class_map: dict[str, dict[str, str]],
    include: bool,
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for source_class, metadata in class_map.items():
        class_dir = sdnet_root / source_class
        if not class_dir.exists():
            raise FileNotFoundError(f"Missing SDNET2018 class directory: {class_dir}")
        for index, image_path in enumerate(sorted(class_dir.glob("*.jpg")), start=1):
            case_id = build_case_id(source_class, image_path.stem, index)
            rows.append(
                {
                    "case_id": case_id,
                    "path": str(image_path.relative_to(project_root)),
                    "dataset": "SDNET2018",
                    "source_class": source_class,
                    "domain": metadata["domain"],
                    "label": metadata["label"],
                    "split": "",
                    "source": "sdnet2018_download",
                    "use_for_project": "yes" if include else "no",
                    "note": "structure_direction" if include else metadata["reason"],
                }
            )
    return rows


def build_balanced_sample(rows: list[dict[str, str]], sample_per_class: int, seed: int) -> list[dict[str, str]]:
    rng = random.Random(seed)
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row["source_class"], []).append(row)

    sampled: list[dict[str, str]] = []
    for source_class in sorted(grouped):
        candidates = list(grouped[source_class])
        rng.shuffle(candidates)
        selected = sorted(candidates[: min(sample_per_class, len(candidates))], key=lambda item: item["path"])
        sampled.extend(assign_splits(selected))

    return sorted(sampled, key=lambda item: (item["source_class"], item["path"]))


def assign_splits(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    total = len(rows)
    train_cutoff = max(1, int(total * 0.8))
    val_cutoff = max(train_cutoff + 1, int(total * 0.9)) if total > 1 else total
    assigned: list[dict[str, str]] = []
    for index, row in enumerate(rows):
        copied = dict(row)
        if index < train_cutoff:
            copied["split"] = "train"
        elif index < val_cutoff:
            copied["split"] = "val"
        else:
            copied["split"] = "test"
        assigned.append(copied)
    return assigned


def build_case_id(source_class: str, stem: str, index: int) -> str:
    prefix = source_class.replace("/", "_").lower()
    safe_stem = "".join(char if char.isalnum() else "_" for char in stem.lower()).strip("_")
    return f"sdnet2018_{prefix}_{index:05d}_{safe_stem}"


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    summary = import_sdnet2018_structure_dataset()
    print("Imported SDNET2018 structural manifests.")
    print(f"Full structural rows: {summary['full_count']}")
    print(f"Balanced sample rows: {summary['sample_count']}")
    print(f"Excluded pavement rows: {summary['excluded_count']}")
    print(f"Full manifest: {FULL_MANIFEST}")
    print(f"Sample manifest: {SAMPLE_MANIFEST}")
    print(f"Excluded manifest: {EXCLUDED_MANIFEST}")


if __name__ == "__main__":
    main()
