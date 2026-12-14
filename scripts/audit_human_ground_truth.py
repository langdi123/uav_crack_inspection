"""Audit manually corrected crack masks before formal evaluation."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACK_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "human_ground_truth"
    / "Dataset502_test"
)
ALLOWED_STATUSES = {
    "pending",
    "ai_reviewed",
    "human_spot_checked",
    "verified",
    "rejected",
}
AUDIT_FIELDS = [
    "case_id",
    "annotation_status",
    "valid",
    "image_size",
    "mask_size",
    "mask_mode",
    "mask_values",
    "foreground_pixels",
    "issues",
]


def audit_annotation_pack(
    pack_dir: Path = PACK_DIR,
    expected_cases: int | None = 60,
) -> dict[str, int | bool | str]:
    pack_dir = pack_dir.resolve()
    manifest_path = pack_dir / "annotation_manifest.csv"
    rows = read_csv(manifest_path)
    duplicate_ids = duplicate_case_ids(rows)
    audit_rows = [
        audit_case(pack_dir, row, row.get("case_id", "") in duplicate_ids)
        for row in rows
    ]

    status_counts = {
        status: sum(row.get("annotation_status") == status for row in rows)
        for status in sorted(ALLOWED_STATUSES)
    }
    invalid_cases = sum(row["valid"] == "no" for row in audit_rows)
    valid_cases = len(audit_rows) - invalid_cases
    expected_count_ok = expected_cases is None or len(rows) == expected_cases
    formal_ready = (
        expected_count_ok
        and bool(rows)
        and invalid_cases == 0
        and status_counts["verified"] == len(rows)
    )
    evaluation_ready = (
        expected_count_ok
        and bool(rows)
        and invalid_cases == 0
        and status_counts["human_spot_checked"] + status_counts["verified"]
        == len(rows)
    )
    summary: dict[str, int | bool | str] = {
        "cases": len(rows),
        "valid_cases": valid_cases,
        "invalid_cases": invalid_cases,
        "pending": status_counts["pending"],
        "ai_reviewed": status_counts["ai_reviewed"],
        "human_spot_checked": status_counts["human_spot_checked"],
        "verified": status_counts["verified"],
        "rejected": status_counts["rejected"],
        "expected_cases": expected_cases if expected_cases is not None else len(rows),
        "expected_count_ok": expected_count_ok,
        "evaluation_ready": evaluation_ready,
        "formal_ready": formal_ready,
        "pack_dir": str(pack_dir),
    }

    audit_dir = pack_dir / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    write_csv(audit_dir / "annotation_audit.csv", audit_rows)
    (audit_dir / "annotation_audit.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_markdown(audit_dir / "annotation_audit.md", summary, audit_rows)
    return summary


def audit_case(
    pack_dir: Path,
    row: dict[str, str],
    duplicate_id: bool,
) -> dict[str, str]:
    issues: list[str] = []
    case_id = row.get("case_id", "").strip()
    status = row.get("annotation_status", "").strip()
    if not case_id:
        issues.append("missing_case_id")
    if duplicate_id:
        issues.append("duplicate_case_id")
    if status not in ALLOWED_STATUSES:
        issues.append("invalid_annotation_status")

    paths = {
        "image": resolve_pack_path(pack_dir, row.get("image_path", "")),
        "pseudo_mask": resolve_pack_path(pack_dir, row.get("pseudo_mask_path", "")),
        "reference_overlay": resolve_pack_path(
            pack_dir,
            row.get("reference_overlay_path", ""),
        ),
        "draft_mask": resolve_pack_path(pack_dir, row.get("draft_mask_path", "")),
    }
    for role, path in paths.items():
        if path is None or not path.is_file():
            issues.append(f"missing_{role}")

    image_size = ""
    mask_size = ""
    mask_mode = ""
    mask_values = ""
    foreground_pixels = 0
    if paths["image"] is not None and paths["image"].is_file():
        with Image.open(paths["image"]) as image:
            image_size_tuple = image.size
            image_size = format_size(image.size)
    else:
        image_size_tuple = None

    draft_path = paths["draft_mask"]
    if draft_path is not None and draft_path.is_file():
        with Image.open(draft_path) as mask_image:
            mask_size_tuple = mask_image.size
            mask_size = format_size(mask_image.size)
            mask_mode = mask_image.mode
            mask_array = np.asarray(mask_image)
        if mask_array.ndim != 2:
            issues.append("mask_not_grayscale")
            flattened_values = np.unique(mask_array)
        else:
            flattened_values = np.unique(mask_array)
        values = [int(value) for value in flattened_values]
        mask_values = "|".join(str(value) for value in values)
        foreground_pixels = int(np.count_nonzero(mask_array))
        if mask_mode != "L":
            issues.append("mask_mode_not_L")
        if not set(values).issubset({0, 255}):
            issues.append("non_binary_mask")
        if foreground_pixels == 0:
            issues.append("empty_mask")
        if image_size_tuple is not None and mask_size_tuple != image_size_tuple:
            issues.append("size_mismatch")

    issues = list(dict.fromkeys(issues))
    return {
        "case_id": case_id,
        "annotation_status": status,
        "valid": "yes" if not issues else "no",
        "image_size": image_size,
        "mask_size": mask_size,
        "mask_mode": mask_mode,
        "mask_values": mask_values,
        "foreground_pixels": str(foreground_pixels),
        "issues": "|".join(issues),
    }


def duplicate_case_ids(rows: list[dict[str, str]]) -> set[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for row in rows:
        case_id = row.get("case_id", "").strip()
        if case_id in seen:
            duplicates.add(case_id)
        seen.add(case_id)
    return duplicates


def resolve_pack_path(pack_dir: Path, value: str) -> Path | None:
    if not value.strip():
        return None
    path = Path(value)
    return path if path.is_absolute() else pack_dir / path


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing annotation manifest: {path}")
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=AUDIT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def write_markdown(
    path: Path,
    summary: dict[str, int | bool | str],
    rows: list[dict[str, str]],
) -> None:
    invalid_rows = [row for row in rows if row["valid"] == "no"]
    lines = [
        "# 人工真值标注检查",
        "",
        f"- 样本数：{summary['cases']}",
        f"- 有效文件：{summary['valid_cases']}",
        f"- 无效文件：{summary['invalid_cases']}",
        f"- pending：{summary['pending']}",
        f"- ai_reviewed：{summary['ai_reviewed']}",
        f"- human_spot_checked：{summary['human_spot_checked']}",
        f"- verified：{summary['verified']}",
        f"- 弱标签评价就绪：{'是' if summary['evaluation_ready'] else '否'}",
        f"- rejected：{summary['rejected']}",
        f"- 正式评价就绪：{'是' if summary['formal_ready'] else '否'}",
        "",
    ]
    if invalid_rows:
        lines.extend(
            [
                "## 需要修复",
                "",
                "| case_id | status | issues |",
                "| --- | --- | --- |",
            ]
        )
        lines.extend(
            f"| {row['case_id']} | {row['annotation_status']} | {row['issues']} |"
            for row in invalid_rows
        )
        lines.append("")
    elif summary["evaluation_ready"] and not summary["formal_ready"]:
        lines.extend(
            [
                "全部 mask 已完成人工抽查，可用于弱标签评价，但不属于像素级正式真值。",
                "",
            ]
        )
    elif not summary["formal_ready"]:
        lines.extend(
            [
                "文件结构有效，但仍有未完成人工确认的 mask；当前不能称为正式人工真值集。",
                "",
            ]
        )
    else:
        lines.extend(["全部 mask 已通过检查并标记为 verified。", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def format_size(size: tuple[int, int]) -> str:
    return f"{size[0]}x{size[1]}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--expected-cases", type=int, default=60)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = audit_annotation_pack(args.pack_dir, args.expected_cases)
    print(
        f"Audited {summary['cases']} cases: "
        f"{summary['valid_cases']} valid, {summary['invalid_cases']} invalid."
    )
    print(
        f"Pending: {summary['pending']}; ai_reviewed: {summary['ai_reviewed']}; "
        f"human_spot_checked: {summary['human_spot_checked']}; "
        f"verified: {summary['verified']}; "
        f"formal ready: {summary['formal_ready']}."
    )


if __name__ == "__main__":
    main()
