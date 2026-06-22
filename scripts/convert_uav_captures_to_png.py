"""Convert raw UAV camera captures to PNG preview images."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CAPTURE_DIR = PROJECT_ROOT / "output" / "uav_inspection_captures"


def convert_capture_directory(capture_dir: Path, width: int = 640, height: int = 480) -> dict[str, int | str]:
    capture_dir = capture_dir.resolve()
    index_path = capture_dir / "capture_index.csv"
    if not index_path.exists():
        raise FileNotFoundError(f"Missing capture index: {index_path}")

    preview_dir = capture_dir / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    preview_index_path = capture_dir / "capture_preview_index.csv"

    converted_rows = []
    with index_path.open(encoding="utf-8", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            raw_path = Path(row.get("image_path", ""))
            if not raw_path.exists():
                continue
            expected_size = width * height * 3
            raw_bytes = raw_path.read_bytes()
            if len(raw_bytes) < expected_size:
                continue
            image = Image.frombytes("RGB", (width, height), raw_bytes[:expected_size])
            preview_path = preview_dir / f"{raw_path.stem}.png"
            image.save(preview_path)
            converted = dict(row)
            converted["preview_path"] = str(preview_path)
            converted_rows.append(converted)

    fieldnames = list(converted_rows[0].keys()) if converted_rows else ["waypoint_id", "stamp_ns", "image_path", "preview_path"]
    with preview_index_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(converted_rows)

    return {
        "capture_dir": str(capture_dir),
        "preview_dir": str(preview_dir),
        "preview_index_path": str(preview_index_path),
        "converted_count": len(converted_rows),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", type=Path, default=DEFAULT_CAPTURE_DIR)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = convert_capture_directory(args.capture_dir, width=args.width, height=args.height)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
