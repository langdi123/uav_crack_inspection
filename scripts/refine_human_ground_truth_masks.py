"""Increase weak-mask recall using local dark-line evidence."""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.weak_mask_refinement import (  # noqa: E402
    WeakMaskRefinementConfig,
    refine_weak_mask,
)


PACK_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "human_ground_truth"
    / "Dataset502_test"
)
METRIC_FIELDS = [
    "case_id",
    "seed_pixels",
    "refined_pixels",
    "added_pixels",
    "removed_pixels",
    "growth_ratio",
    "refined_mask_path",
    "refined_overlay_path",
    "applied_to_draft",
]

MANUAL_EXCLUSIONS: dict[str, list[tuple[str, tuple[int, int, int, int]]]] = {
    "wall_concrete_0873_7126_96": [
        ("rectangle", (0, 235, 255, 255)),
    ],
    "wall_concrete_0879_7127_9": [
        ("rectangle", (80, 0, 150, 80)),
        ("ellipse", (72, 55, 220, 220)),
    ],
    "wall_concrete_0886_7135_150": [
        ("ellipse", (155, -35, 335, 230)),
    ],
    "wall_concrete_0887_7135_187": [
        ("rectangle", (188, 202, 225, 245)),
    ],
    "wall_concrete_0890_7135_46": [
        ("rectangle", (0, 160, 145, 182)),
        ("rectangle", (176, 160, 255, 182)),
    ],
    "wall_concrete_0900_7140_30_2": [
        ("rectangle", (45, 195, 75, 220)),
    ],
}
MANUAL_ADDITIONS: dict[
    str,
    list[tuple[list[tuple[int, int]], int]],
] = {
    "wall_concrete_0900_7140_30_2": [
        (
            [
                (82, 255),
                (96, 247),
                (110, 238),
                (124, 226),
                (138, 216),
                (151, 202),
            ],
            2,
        ),
    ],
}


def refine_annotation_pack(
    pack_dir: Path = PACK_DIR,
    apply_to_drafts: bool = False,
    config: WeakMaskRefinementConfig = WeakMaskRefinementConfig(),
) -> dict[str, int | float | str | bool]:
    pack_dir = pack_dir.resolve()
    rows = read_csv(pack_dir / "annotation_manifest.csv")
    refined_dir = pack_dir / "masks_refined"
    overlay_dir = pack_dir / "refined_overlays"
    refined_dir.mkdir(parents=True, exist_ok=True)
    overlay_dir.mkdir(parents=True, exist_ok=True)
    metric_rows: list[dict[str, str]] = []

    for row in rows:
        case_id = row["case_id"]
        image_path = resolve_pack_path(pack_dir, row["image_path"])
        seed_path = resolve_pack_path(pack_dir, row["pseudo_mask_path"])
        draft_path = resolve_pack_path(pack_dir, row["draft_mask_path"])
        with Image.open(image_path) as image:
            rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
            gray = np.asarray(image.convert("L"), dtype=np.uint8)
        with Image.open(seed_path) as image:
            seed = np.asarray(image.convert("L"), dtype=np.uint8) > 0
        if seed.shape != gray.shape:
            raise ValueError(
                f"Image/mask size mismatch for {case_id}: "
                f"{gray.shape} != {seed.shape}"
            )

        refined = refine_weak_mask(gray, seed, config)
        refined = apply_exclusions(
            refined,
            MANUAL_EXCLUSIONS.get(case_id, []),
        )
        refined = apply_additions(
            refined,
            MANUAL_ADDITIONS.get(case_id, []),
        )
        refined_path = refined_dir / f"{case_id}.png"
        overlay_path = overlay_dir / f"{case_id}.png"
        save_binary(refined_path, refined)
        save_overlay(overlay_path, rgb, refined)
        if apply_to_drafts:
            shutil.copy2(refined_path, draft_path)

        seed_pixels = int(np.count_nonzero(seed))
        refined_pixels = int(np.count_nonzero(refined))
        added_pixels = int(np.count_nonzero(refined & ~seed))
        removed_pixels = int(np.count_nonzero(seed & ~refined))
        growth_ratio = refined_pixels / max(seed_pixels, 1)
        metric_rows.append(
            {
                "case_id": case_id,
                "seed_pixels": str(seed_pixels),
                "refined_pixels": str(refined_pixels),
                "added_pixels": str(added_pixels),
                "removed_pixels": str(removed_pixels),
                "growth_ratio": f"{growth_ratio:.6f}",
                "refined_mask_path": relative_to(pack_dir, refined_path),
                "refined_overlay_path": relative_to(pack_dir, overlay_path),
                "applied_to_draft": "yes" if apply_to_drafts else "no",
            }
        )

    write_csv(pack_dir / "refinement_metrics.csv", metric_rows)
    total_seed = sum(int(row["seed_pixels"]) for row in metric_rows)
    total_refined = sum(int(row["refined_pixels"]) for row in metric_rows)
    total_added = sum(int(row["added_pixels"]) for row in metric_rows)
    total_removed = sum(int(row["removed_pixels"]) for row in metric_rows)
    return {
        "cases": len(metric_rows),
        "seed_pixels": total_seed,
        "refined_pixels": total_refined,
        "added_pixels": total_added,
        "removed_pixels": total_removed,
        "growth_ratio": total_refined / max(total_seed, 1),
        "applied_to_drafts": apply_to_drafts,
        "pack_dir": str(pack_dir),
    }


def save_binary(path: Path, mask: np.ndarray) -> None:
    Image.fromarray(mask.astype(np.uint8) * 255, mode="L").save(path)


def apply_exclusions(
    mask: np.ndarray,
    operations: list[tuple[str, tuple[int, int, int, int]]],
) -> np.ndarray:
    image = Image.fromarray(mask.astype(np.uint8) * 255, mode="L")
    draw = ImageDraw.Draw(image)
    for shape, bounds in operations:
        if shape == "ellipse":
            draw.ellipse(bounds, fill=0)
        elif shape == "rectangle":
            draw.rectangle(bounds, fill=0)
        else:
            raise ValueError(f"Unsupported exclusion shape: {shape}")
    return np.asarray(image, dtype=np.uint8) > 0


def apply_additions(
    mask: np.ndarray,
    lines: list[tuple[list[tuple[int, int]], int]],
) -> np.ndarray:
    image = Image.fromarray(mask.astype(np.uint8) * 255, mode="L")
    draw = ImageDraw.Draw(image)
    for points, width in lines:
        if len(points) < 2:
            raise ValueError("Manual crack addition needs at least two points")
        if width <= 0:
            raise ValueError("Manual crack addition width must be positive")
        draw.line(points, fill=255, width=width, joint="curve")
    return np.asarray(image, dtype=np.uint8) > 0


def save_overlay(path: Path, rgb: np.ndarray, mask: np.ndarray) -> None:
    overlay = rgb.astype(np.float32)
    overlay[mask] = overlay[mask] * 0.35 + np.array(
        [239, 68, 68],
        dtype=np.float32,
    ) * 0.65
    Image.fromarray(np.clip(overlay, 0, 255).astype(np.uint8), mode="RGB").save(path)


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing annotation manifest: {path}")
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=METRIC_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def resolve_pack_path(pack_dir: Path, value: str) -> Path:
    path = Path(value)
    path = path if path.is_absolute() else pack_dir / path
    if not path.is_file():
        raise FileNotFoundError(f"Missing annotation file: {path}")
    return path


def relative_to(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--apply-to-drafts", action="store_true")
    parser.add_argument("--response-percentile", type=float, default=55.0)
    parser.add_argument("--dark-percentile", type=float, default=68.0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = WeakMaskRefinementConfig(
        response_percentile=args.response_percentile,
        dark_percentile=args.dark_percentile,
    )
    summary = refine_annotation_pack(
        pack_dir=args.pack_dir,
        apply_to_drafts=args.apply_to_drafts,
        config=config,
    )
    print(
        f"Refined {summary['cases']} cases; added {summary['added_pixels']} pixels "
        f"(growth ratio {summary['growth_ratio']:.3f})."
    )
    print(f"Applied to drafts: {summary['applied_to_drafts']}.")


if __name__ == "__main__":
    main()
