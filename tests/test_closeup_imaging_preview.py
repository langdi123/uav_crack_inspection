from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path


class CloseupImagingPreviewTest(unittest.TestCase):
    def test_generates_four_in_view_targets_and_preview_assets(self) -> None:
        from scripts.generate_closeup_imaging_preview import (
            generate_closeup_preview,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            output_dir = Path(temporary_directory) / "preview"

            summary = generate_closeup_preview(output_dir=output_dir)

            self.assertEqual(summary["target_count"], 4)
            self.assertEqual(summary["targets_in_view"], 4)
            for filename in (
                "target_geometry.json",
                "camera_frustum_preview.png",
                "crack_layout_preview.png",
                "verification_summary.json",
            ):
                self.assertTrue((output_dir / filename).is_file())
            geometry = json.loads(
                (output_dir / "target_geometry.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(4, len(geometry["targets"]))
            self.assertEqual(
                [15.0, 11.3, 11.3, 11.3],
                [target["camera_enu"][2] for target in geometry["targets"]],
            )
            self.assertTrue(
                all(target["in_view"] for target in geometry["targets"])
            )
            self.assertEqual(
                [
                    "minor_hairline",
                    "major_branching",
                    "through_support",
                    "mixed_branching",
                ],
                [target["damage_type"] for target in geometry["targets"]],
            )
            self.assertEqual(
                [7, 11, 9, 8],
                [target["segment_count"] for target in geometry["targets"]],
            )
            self.assertTrue(
                all(target["distance_m"] < 8.0 for target in geometry["targets"])
            )
            self.assertTrue(
                all(
                    abs(target["relative_vertical_angle_deg"]) <= 15.0
                    for target in geometry["targets"]
                )
            )


if __name__ == "__main__":
    unittest.main()
