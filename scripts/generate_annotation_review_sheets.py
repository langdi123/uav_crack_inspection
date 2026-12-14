"""Generate compact original/overlay/mask sheets for annotation review."""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACK_DIR = (
    PROJECT_ROOT
    / "data"
    / "datasets"
    / "structure_crack"
    / "human_ground_truth"
    / "Dataset502_test"
)
OUTPUT_DIR = PACK_DIR / "review_sheets"


def generate_review_sheets(
    pack_dir: Path = PACK_DIR,
    output_dir: Path = OUTPUT_DIR,
    cases_per_sheet: int = 10,
    cases_per_row: int = 2,
    panel_size: int = 160,
) -> dict[str, int | str]:
    if cases_per_sheet <= 0 or cases_per_row <= 0 or panel_size <= 0:
        raise ValueError("Sheet layout values must be positive")
    pack_dir = pack_dir.resolve()
    output_dir = output_dir.resolve()
    rows = read_csv(pack_dir / "annotation_manifest.csv")
    output_dir.mkdir(parents=True, exist_ok=True)
    for stale in output_dir.glob("review_*.png"):
        stale.unlink()

    index_rows: list[dict[str, str]] = []
    sheet_count = math.ceil(len(rows) / cases_per_sheet)
    for sheet_index in range(sheet_count):
        page_rows = rows[
            sheet_index * cases_per_sheet : (sheet_index + 1) * cases_per_sheet
        ]
        output_path = output_dir / f"review_{sheet_index + 1:02d}.png"
        write_sheet(
            pack_dir=pack_dir,
            rows=page_rows,
            output_path=output_path,
            cases_per_row=cases_per_row,
            panel_size=panel_size,
        )
        for page_position, row in enumerate(page_rows):
            index_rows.append(
                {
                    "case_id": row["case_id"],
                    "sheet": output_path.name,
                    "position": str(page_position + 1),
                    "annotation_status": row.get("annotation_status", ""),
                }
            )
    write_index(output_dir / "review_index.csv", index_rows)
    return {
        "cases": len(rows),
        "sheets": sheet_count,
        "output_dir": str(output_dir),
    }


def write_sheet(
    pack_dir: Path,
    rows: list[dict[str, str]],
    output_path: Path,
    cases_per_row: int,
    panel_size: int,
) -> None:
    label_height = 42
    case_width = panel_size * 3
    case_height = panel_size + label_height
    page_rows = math.ceil(len(rows) / cases_per_row)
    canvas = Image.new(
        "RGB",
        (case_width * cases_per_row, case_height * page_rows),
        color=(238, 238, 238),
    )
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    for index, row in enumerate(rows):
        block_x = (index % cases_per_row) * case_width
        block_y = (index // cases_per_row) * case_height
        draw.rectangle(
            (block_x, block_y, block_x + case_width - 1, block_y + case_height - 1),
            outline=(90, 90, 90),
            width=1,
        )
        label = f"{index + 1}. {row['case_id']} [{row.get('annotation_status', '')}]"
        draw.text((block_x + 5, block_y + 4), label, fill=(20, 20, 20), font=font)
        draw.text(
            (block_x + 5, block_y + 22),
            "original",
            fill=(30, 30, 30),
            font=font,
        )
        draw.text(
            (block_x + panel_size + 5, block_y + 22),
            "pseudo overlay",
            fill=(30, 30, 30),
            font=font,
        )
        draw.text(
            (block_x + 2 * panel_size + 5, block_y + 22),
            "draft mask",
            fill=(30, 30, 30),
            font=font,
        )
        sources = [
            resolve_pack_path(pack_dir, row["image_path"]),
            resolve_pack_path(pack_dir, row["reference_overlay_path"]),
            resolve_pack_path(pack_dir, row["draft_mask_path"]),
        ]
        for panel_index, source in enumerate(sources):
            with Image.open(source) as image:
                panel = image.convert("RGB").resize(
                    (panel_size, panel_size),
                    resample=Image.Resampling.NEAREST,
                )
            canvas.paste(
                panel,
                (
                    block_x + panel_index * panel_size,
                    block_y + label_height,
                ),
            )
    canvas.save(output_path)


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing annotation manifest: {path}")
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_index(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["case_id", "sheet", "position", "annotation_status"],
        )
        writer.writeheader()
        writer.writerows(rows)


def resolve_pack_path(pack_dir: Path, value: str) -> Path:
    path = Path(value)
    path = path if path.is_absolute() else pack_dir / path
    if not path.is_file():
        raise FileNotFoundError(f"Missing review image: {path}")
    return path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--cases-per-sheet", type=int, default=10)
    parser.add_argument("--cases-per-row", type=int, default=2)
    parser.add_argument("--panel-size", type=int, default=160)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = generate_review_sheets(
        pack_dir=args.pack_dir,
        output_dir=args.output_dir,
        cases_per_sheet=args.cases_per_sheet,
        cases_per_row=args.cases_per_row,
        panel_size=args.panel_size,
    )
    print(f"Generated {summary['sheets']} sheets for {summary['cases']} cases.")
    print(f"Output: {summary['output_dir']}")


if __name__ == "__main__":
    main()
