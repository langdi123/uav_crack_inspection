"""Update annotation review states without changing mask pixels."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path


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
MASK_SOURCE_BY_STATUS = {
    "pending": "pseudo_copy_pending_human_review",
    "ai_reviewed": "ai_refined_weak_mask_reviewed",
    "human_spot_checked": "human_spot_checked_ai_refined_weak_mask",
    "verified": "human_corrected",
    "rejected": "rejected_from_formal_evaluation",
}


def update_annotation_status(
    pack_dir: Path = PACK_DIR,
    status: str = "ai_reviewed",
    annotator: str = "Codex-AI",
    case_ids: list[str] | None = None,
    only_from: str | None = None,
    notes: str = "",
) -> dict[str, int | str]:
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"Unsupported annotation status: {status}")
    if only_from is not None and only_from not in ALLOWED_STATUSES:
        raise ValueError(f"Unsupported source status: {only_from}")
    if not annotator.strip():
        raise ValueError("annotator must not be empty")

    pack_dir = pack_dir.resolve()
    manifest_path = pack_dir / "annotation_manifest.csv"
    rows = read_csv(manifest_path)
    requested = set(case_ids) if case_ids is not None else None
    known = {row.get("case_id", "") for row in rows}
    if requested is not None:
        missing = requested - known
        if missing:
            raise ValueError(
                "Unknown annotation case IDs: " + ", ".join(sorted(missing))
            )

    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    updated = 0
    for row in rows:
        case_id = row.get("case_id", "")
        if requested is not None and case_id not in requested:
            continue
        if only_from is not None and row.get("annotation_status") != only_from:
            continue
        row["annotation_status"] = status
        row["mask_source"] = MASK_SOURCE_BY_STATUS[status]
        row["annotator"] = annotator
        row["reviewed_at"] = timestamp
        if notes:
            row["notes"] = notes
        updated += 1

    write_csv(manifest_path, rows)
    return {
        "cases": len(rows),
        "updated": updated,
        "status": status,
        "manifest": str(manifest_path),
    }


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing annotation manifest: {path}")
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    if not rows:
        raise ValueError("Annotation manifest is empty")
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument(
        "--status",
        choices=sorted(ALLOWED_STATUSES),
        default="ai_reviewed",
    )
    parser.add_argument("--annotator", default="Codex-AI")
    parser.add_argument("--case-id", action="append", dest="case_ids")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--only-from", choices=sorted(ALLOWED_STATUSES))
    parser.add_argument("--notes", default="")
    args = parser.parse_args()
    if not args.all and not args.case_ids:
        parser.error("Use --all or provide at least one --case-id")
    if args.all and args.case_ids:
        parser.error("Use either --all or --case-id, not both")
    return args


def main() -> None:
    args = parse_args()
    summary = update_annotation_status(
        pack_dir=args.pack_dir,
        status=args.status,
        annotator=args.annotator,
        case_ids=None if args.all else args.case_ids,
        only_from=args.only_from,
        notes=args.notes,
    )
    print(
        f"Updated {summary['updated']} of {summary['cases']} cases "
        f"to {summary['status']}."
    )


if __name__ == "__main__":
    main()
