"""Audit structural crack dataset manifests and build quick previews."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = PROJECT_ROOT / "data" / "datasets" / "structure_crack"
SAMPLE_MANIFEST = DATASET_ROOT / "manifests" / "sdnet2018_structure_sample_manifest.csv"
SEGMENTATION_MANIFEST = (
    DATASET_ROOT / "segmentation_sdnet2018_sample" / "manifests" / "structure_segmentation_manifest.csv"
)
OUTPUT_ROOT = PROJECT_ROOT / "output" / "structure_crack_dataset_audit"


def audit_structure_crack_dataset(
    project_root: Path = PROJECT_ROOT,
    sample_manifest: Path = SAMPLE_MANIFEST,
    segmentation_manifest: Path = SEGMENTATION_MANIFEST,
    output_root: Path = OUTPUT_ROOT,
    preview_limit: int = 24,
) -> dict[str, int]:
    project_root = project_root.resolve()
    sample_manifest = resolve_path(project_root, sample_manifest)
    segmentation_manifest = resolve_path(project_root, segmentation_manifest)
    output_root = resolve_path(project_root, output_root)
    output_root.mkdir(parents=True, exist_ok=True)

    sample_rows = read_csv(sample_manifest)
    segmentation_rows = read_csv(segmentation_manifest)

    audit_rows = build_file_audit_rows(project_root, sample_rows, segmentation_rows)
    missing_files = sum(1 for row in audit_rows if row["exists"] == "no")

    write_audit_csv(output_root / "structure_crack_dataset_audit.csv", audit_rows)
    write_report(
        output_root / "structure_crack_dataset_audit.md",
        sample_rows=sample_rows,
        segmentation_rows=segmentation_rows,
        missing_files=missing_files,
    )
    write_preview(
        project_root=project_root,
        segmentation_rows=segmentation_rows,
        output_path=output_root / "preview_overlays.png",
        limit=preview_limit,
    )

    return {
        "sample_rows": len(sample_rows),
        "pseudo_mask_rows": len(segmentation_rows),
        "missing_files": missing_files,
    }


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"Missing manifest: {path}")
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def build_file_audit_rows(
    project_root: Path,
    sample_rows: list[dict[str, str]],
    segmentation_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for item in sample_rows:
        rows.append(file_audit_row(project_root, item.get("case_id", ""), "source_image", item.get("path", "")))
    for item in segmentation_rows:
        case_id = item.get("case_id", "")
        for role, field in [
            ("segmentation_image", "image_path"),
            ("pseudo_mask", "mask_path"),
            ("overlay", "overlay_path"),
            ("skeleton", "skeleton_path"),
        ]:
            value = item.get(field, "")
            if value:
                rows.append(file_audit_row(project_root, case_id, role, value))
    return rows


def file_audit_row(project_root: Path, case_id: str, role: str, path_value: str) -> dict[str, str]:
    path = resolve_path(project_root, Path(path_value))
    exists = path.exists()
    return {
        "case_id": case_id,
        "role": role,
        "path": path_value,
        "exists": "yes" if exists else "no",
        "bytes": str(path.stat().st_size) if exists and path.is_file() else "0",
    }


def write_audit_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["case_id", "role", "path", "exists", "bytes"])
        writer.writeheader()
        writer.writerows(rows)


def write_report(
    path: Path,
    sample_rows: list[dict[str, str]],
    segmentation_rows: list[dict[str, str]],
    missing_files: int,
) -> None:
    source_counts = Counter(row.get("source_class", "") for row in sample_rows)
    domain_counts = Counter(row.get("domain", "") for row in sample_rows)
    label_counts = Counter(row.get("label", "") for row in sample_rows)
    split_counts = Counter(row.get("split", "") for row in sample_rows)
    segmentation_split_counts = Counter(row.get("split", "") for row in segmentation_rows)

    content = [
        "# SDNET2018 结构裂缝样本体检",
        "",
        "说明：当前 mask 是传统算法生成的伪标签，不是人工真值；可以用于流程验证和弱监督启动。",
        "",
        "## 总览",
        "",
        f"- 样本清单：{len(sample_rows)} 张",
        f"- 伪标签清单：{len(segmentation_rows)} 张",
        f"- 缺失文件：{missing_files} 个",
        "",
        "## 样本分布",
        "",
        counter_table("source_class", source_counts),
        "",
        counter_table("domain", domain_counts),
        "",
        counter_table("label", label_counts),
        "",
        counter_table("split", split_counts),
        "",
        "## 伪标签拆分",
        "",
        counter_table("split", segmentation_split_counts),
        "",
        "## 下一步",
        "",
        "先用这批数据跑通 CrackMamba 最小训练/推理闭环；真实高边坡图片到位后，按同样格式导入并替换弱标签。",
        "",
    ]
    path.write_text("\n".join(content), encoding="utf-8")


def counter_table(name: str, counts: Counter[str]) -> str:
    lines = [f"| {name} | count |", "| --- | ---: |"]
    for key in sorted(counts):
        lines.append(f"| {key or '(empty)'} | {counts[key]} |")
    return "\n".join(lines)


def write_preview(
    project_root: Path,
    segmentation_rows: list[dict[str, str]],
    output_path: Path,
    limit: int,
    thumb_size: tuple[int, int] = (160, 160),
    columns: int = 6,
) -> None:
    rows = select_preview_rows(segmentation_rows, limit=limit)
    if not rows:
        return

    label_height = 28
    tile_w, tile_h = thumb_size[0], thumb_size[1] + label_height
    preview_rows = (len(rows) + columns - 1) // columns
    canvas = Image.new("RGB", (columns * tile_w, preview_rows * tile_h), color=(245, 245, 245))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    for index, row in enumerate(rows):
        overlay_path = resolve_path(project_root, Path(row["overlay_path"]))
        if not overlay_path.exists():
            continue
        with Image.open(overlay_path) as image:
            thumb = image.convert("RGB")
            thumb.thumbnail(thumb_size)
            x = (index % columns) * tile_w + (tile_w - thumb.width) // 2
            y = (index // columns) * tile_h
            canvas.paste(thumb, (x, y))
        label = f"{row.get('split', '')}/{row.get('domain', '')}"
        draw.text(((index % columns) * tile_w + 4, (index // columns) * tile_h + thumb_size[1] + 6), label[:28], fill=(30, 30, 30), font=font)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path)


def select_preview_rows(rows: list[dict[str, str]], limit: int) -> list[dict[str, str]]:
    grouped: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in rows:
        if not row.get("overlay_path"):
            continue
        key = (row.get("domain", ""), row.get("split", ""))
        grouped.setdefault(key, []).append(row)

    selected: list[dict[str, str]] = []
    keys = sorted(grouped)
    while len(selected) < limit and keys:
        next_keys: list[tuple[str, str]] = []
        for key in keys:
            group = grouped[key]
            if group and len(selected) < limit:
                selected.append(group.pop(0))
            if group:
                next_keys.append(key)
        keys = next_keys
    return selected


def resolve_path(project_root: Path, path: Path) -> Path:
    return path if path.is_absolute() else project_root / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample-manifest", type=Path, default=SAMPLE_MANIFEST)
    parser.add_argument("--segmentation-manifest", type=Path, default=SEGMENTATION_MANIFEST)
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    parser.add_argument("--preview-limit", type=int, default=24)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = audit_structure_crack_dataset(
        sample_manifest=args.sample_manifest,
        segmentation_manifest=args.segmentation_manifest,
        output_root=args.output_root,
        preview_limit=args.preview_limit,
    )
    print("Audited structural crack dataset.")
    print(f"Sample rows: {summary['sample_rows']}")
    print(f"Pseudo-mask rows: {summary['pseudo_mask_rows']}")
    print(f"Missing files: {summary['missing_files']}")
    print(f"Output: {args.output_root}")


if __name__ == "__main__":
    main()
