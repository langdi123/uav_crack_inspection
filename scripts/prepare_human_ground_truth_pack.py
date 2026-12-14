"""Prepare Dataset502 test masks for manual ground-truth correction."""

from __future__ import annotations

import argparse
import csv
import shutil
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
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
    / "data"
    / "datasets"
    / "structure_crack"
    / "human_ground_truth"
    / "Dataset502_test"
)

MANIFEST_FIELDS = [
    "case_id",
    "split",
    "domain",
    "label",
    "image_path",
    "pseudo_mask_path",
    "reference_overlay_path",
    "draft_mask_path",
    "annotation_status",
    "mask_source",
    "annotator",
    "reviewed_at",
    "notes",
]
ALLOWED_STATUSES = {
    "pending",
    "ai_reviewed",
    "human_spot_checked",
    "verified",
    "rejected",
}


def prepare_annotation_pack(
    project_root: Path = PROJECT_ROOT,
    dataset_dir: Path = DATASET_DIR,
    output_dir: Path = OUTPUT_DIR,
    split: str = "test",
    overwrite_drafts: bool = False,
) -> dict[str, int | str]:
    project_root = project_root.resolve()
    dataset_dir = resolve_path(project_root, dataset_dir)
    output_dir = resolve_path(project_root, output_dir)
    source_manifest = dataset_dir / "case_manifest.csv"
    source_rows = read_csv(source_manifest)
    selected = [row for row in source_rows if row.get("split") == split]
    if not selected:
        raise ValueError(f"No cases found for split '{split}' in {source_manifest}")

    case_ids = [row.get("case_id", "").strip() for row in selected]
    if any(not case_id for case_id in case_ids):
        raise ValueError("Every selected manifest row must have a case_id")
    if len(case_ids) != len(set(case_ids)):
        raise ValueError(f"Duplicate case_id found in split '{split}'")

    paths = {
        "images": output_dir / "images",
        "pseudo_masks": output_dir / "pseudo_masks",
        "reference_overlays": output_dir / "reference_overlays",
        "masks_draft": output_dir / "masks_draft",
    }
    for directory in paths.values():
        directory.mkdir(parents=True, exist_ok=True)

    existing = {
        row["case_id"]: row
        for row in read_csv(output_dir / "annotation_manifest.csv", missing_ok=True)
        if row.get("case_id")
    }
    output_rows: list[dict[str, str]] = []
    image_dir = dataset_dir / split_image_dir(split)
    label_dir = dataset_dir / split_label_dir(split)

    for source_row in sorted(selected, key=lambda row: row["case_id"]):
        case_id = source_row["case_id"]
        source_image = image_dir / f"{case_id}_0000.png"
        source_mask = label_dir / f"{case_id}.png"
        require_file(source_image, "source image")
        require_file(source_mask, "pseudo mask")

        image_path = paths["images"] / f"{case_id}.png"
        pseudo_path = paths["pseudo_masks"] / f"{case_id}.png"
        overlay_path = paths["reference_overlays"] / f"{case_id}.png"
        draft_path = paths["masks_draft"] / f"{case_id}.png"
        shutil.copy2(source_image, image_path)
        write_binary_mask_copy(source_mask, pseudo_path)
        write_overlay(image_path, pseudo_path, overlay_path)
        if overwrite_drafts or not draft_path.exists():
            shutil.copy2(pseudo_path, draft_path)

        previous = existing.get(case_id, {})
        status = previous.get("annotation_status", "pending")
        if status not in ALLOWED_STATUSES:
            status = "pending"
        output_rows.append(
            {
                "case_id": case_id,
                "split": split,
                "domain": source_row.get("domain", ""),
                "label": source_row.get("label", ""),
                "image_path": relative_to(output_dir, image_path),
                "pseudo_mask_path": relative_to(output_dir, pseudo_path),
                "reference_overlay_path": relative_to(output_dir, overlay_path),
                "draft_mask_path": relative_to(output_dir, draft_path),
                "annotation_status": status,
                "mask_source": previous.get(
                    "mask_source",
                    "pseudo_copy_pending_human_review",
                ),
                "annotator": previous.get("annotator", ""),
                "reviewed_at": previous.get("reviewed_at", ""),
                "notes": previous.get("notes", ""),
            }
        )

    write_manifest(output_dir / "annotation_manifest.csv", output_rows)
    write_readme(output_dir / "README.md", len(output_rows))
    counts = count_statuses(output_rows)
    return {
        "cases": len(output_rows),
        "pending": counts["pending"],
        "ai_reviewed": counts["ai_reviewed"],
        "human_spot_checked": counts["human_spot_checked"],
        "verified": counts["verified"],
        "rejected": counts["rejected"],
        "output_dir": str(output_dir),
        "manifest": str(output_dir / "annotation_manifest.csv"),
    }


def split_image_dir(split: str) -> str:
    mapping = {"train": "imagesTr", "val": "imagesVal", "test": "imagesTs"}
    if split not in mapping:
        raise ValueError(f"Unsupported split: {split}")
    return mapping[split]


def split_label_dir(split: str) -> str:
    mapping = {"train": "labelsTr", "val": "labelsVal", "test": "labelsTs"}
    if split not in mapping:
        raise ValueError(f"Unsupported split: {split}")
    return mapping[split]


def write_overlay(image_path: Path, mask_path: Path, output_path: Path) -> None:
    with Image.open(image_path) as image:
        rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    with Image.open(mask_path) as image:
        mask = np.asarray(image.convert("L"), dtype=np.uint8) > 0
    if rgb.shape[:2] != mask.shape:
        raise ValueError(
            f"Image/mask size mismatch for overlay: {image_path.name} and {mask_path.name}"
        )
    overlay = rgb.copy()
    overlay[mask] = overlay[mask] * 0.35 + np.array(
        [239, 68, 68],
        dtype=np.float32,
    ) * 0.65
    Image.fromarray(np.clip(overlay, 0, 255).astype(np.uint8), mode="RGB").save(
        output_path
    )


def write_binary_mask_copy(source_path: Path, output_path: Path) -> None:
    with Image.open(source_path) as image:
        mask = np.asarray(image.convert("L"), dtype=np.uint8) > 0
    Image.fromarray(mask.astype(np.uint8) * 255, mode="L").save(output_path)


def write_manifest(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path, missing_ok: bool = False) -> list[dict[str, str]]:
    if not path.exists():
        if missing_ok:
            return []
        raise FileNotFoundError(f"Missing manifest: {path}")
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def count_statuses(rows: list[dict[str, str]]) -> dict[str, int]:
    return {
        status: sum(row.get("annotation_status") == status for row in rows)
        for status in sorted(ALLOWED_STATUSES)
    }


def write_readme(path: Path, case_count: int) -> None:
    path.write_text(
        "\n".join(
            [
                "# Dataset502 人工真值标注包",
                "",
                f"本目录包含固定 test split 的 {case_count} 个样本。",
                "",
                "## 目录",
                "",
                "- `images/`：原图，只读参考。",
                "- `pseudo_masks/`：传统算法伪标签，只读参考。",
                "- `reference_overlays/`：红色伪标签叠加，只读参考。",
                "- `masks_draft/`：需要人工修正的黑底白色 PNG mask。",
                "- `annotation_manifest.csv`：人工审核状态。",
                "",
                "## 修改规则",
                "",
                "1. 只编辑 `masks_draft/` 中的同名 PNG。",
                "2. 白色 255 表示裂缝，黑色 0 表示背景。",
                "3. 删除阴影、污渍和接缝误检，补全真实裂缝及分支。",
                "4. 标注裂缝完整宽度，不要只画中心线。",
                "5. 不缩放、不裁剪、不改文件名。",
                "6. 先完成 5 张并交给 Codex 审核，再继续其余样本。",
                "",
                "复制的初始 mask 仍是伪标签草稿。只有人工检查后明确标记为 "
                "`verified` 的样本才能用于正式评价。",
                "",
            ]
        ),
        encoding="utf-8",
    )


def require_file(path: Path, label: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Missing {label}: {path}")


def relative_to(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def resolve_path(project_root: Path, path: Path) -> Path:
    return path if path.is_absolute() else project_root / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--split", choices=["train", "val", "test"], default="test")
    parser.add_argument("--overwrite-drafts", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = prepare_annotation_pack(
        dataset_dir=args.dataset_dir,
        output_dir=args.output_dir,
        split=args.split,
        overwrite_drafts=args.overwrite_drafts,
    )
    print(f"Prepared {summary['cases']} annotation cases.")
    print(
        f"Pending: {summary['pending']}; ai_reviewed: {summary['ai_reviewed']}; "
        f"human_spot_checked: {summary['human_spot_checked']}; "
        f"verified: {summary['verified']}."
    )
    print(f"Output: {summary['output_dir']}")


if __name__ == "__main__":
    main()
