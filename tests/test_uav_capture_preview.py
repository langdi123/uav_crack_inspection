from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


class UavCapturePreviewTest(unittest.TestCase):
    def test_converts_rgb8_raw_captures_to_png_previews(self) -> None:
        from scripts.convert_uav_captures_to_png import convert_capture_directory

        with tempfile.TemporaryDirectory() as temp_dir:
            capture_dir = Path(temp_dir) / "captures"
            image_dir = capture_dir / "images"
            image_dir.mkdir(parents=True)
            raw_path = image_dir / "wp_008_01_100.raw"
            raw_path.write_bytes(bytes([255, 0, 0] * 4))
            index_path = capture_dir / "capture_index.csv"
            with index_path.open("w", encoding="utf-8", newline="") as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=["waypoint_id", "stamp_ns", "image_path", "x_ned", "y_ned", "z_ned"])
                writer.writeheader()
                writer.writerow(
                    {
                        "waypoint_id": "wp_008_01",
                        "stamp_ns": "100",
                        "image_path": str(raw_path),
                        "x_ned": "17.000",
                        "y_ned": "50.000",
                        "z_ned": "-12.000",
                    }
                )

            summary = convert_capture_directory(capture_dir, width=2, height=2)

            self.assertEqual(1, summary["converted_count"])
            preview_path = capture_dir / "previews" / "wp_008_01_100.png"
            self.assertTrue(preview_path.exists())
            preview_index = capture_dir / "capture_preview_index.csv"
            self.assertIn(str(preview_path), preview_index.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
