from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image


class CrackEngineeringQuantificationTest(unittest.TestCase):
    def test_bundled_cpu_example_matches_reference_and_writes_outputs(self) -> None:
        from scripts.run_crack_measurement_demo import SAMPLE_DIR, run_demo

        expected = json.loads((SAMPLE_DIR / "expected.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory)
            result = run_demo(output)
            for field, value in expected.items():
                with self.subTest(field=field):
                    if isinstance(value, float):
                        self.assertAlmostEqual(result[field], value, places=9)
                    else:
                        self.assertEqual(result[field], value)
            saved = json.loads((output / "measurement.json").read_text(encoding="utf-8"))
            self.assertEqual(saved, result)
            with (output / "measurement.csv").open(newline="", encoding="utf-8") as stream:
                [row] = list(csv.DictReader(stream))
            self.assertEqual(row["area_px"], str(expected["area_px"]))
            self.assertEqual(row["length_mm"], "")
            with Image.open(output / "overlay.png") as overlay:
                self.assertEqual(overlay.width, 848)
                self.assertGreater(overlay.height, 480)

    def test_measures_one_pixel_horizontal_crack(self) -> None:
        from src.core.crack_engineering_quantification import (
            measure_crack_mask,
        )

        mask = np.zeros((24, 24), dtype=bool)
        mask[12, 5:15] = True

        result = measure_crack_mask(mask)

        self.assertEqual(result.area_px, 10)
        self.assertAlmostEqual(result.length_px, 10.0)
        self.assertAlmostEqual(result.average_width_px, 1.0)
        self.assertAlmostEqual(result.maximum_width_px, 1.0)
        self.assertEqual(result.component_count, 1)
        self.assertEqual(result.measurement_status, "calibration_required")
        self.assertIsNone(result.length_mm)
        self.assertEqual(result.grade, "unclassified")
        self.assertEqual(result.grade_status, "calibration_required")

    def test_converts_scale_uncertainty_and_grade(self) -> None:
        from src.core.crack_engineering_quantification import (
            DamageGradeProfile,
            PlanarCalibration,
            measure_crack_mask,
        )

        mask = np.zeros((24, 24), dtype=bool)
        mask[10:13, 5:15] = True
        calibration = PlanarCalibration(
            mm_per_pixel=0.1,
            uncertainty_fraction=0.05,
            source="synthetic calibration board",
        )
        grade_profile = DamageGradeProfile(
            light_max_width_mm=0.4,
            moderate_max_width_mm=0.8,
            source="synthetic test standard",
            profile_id="synthetic",
        )

        result = measure_crack_mask(
            mask,
            calibration=calibration,
            grade_profile=grade_profile,
        )

        self.assertEqual(result.measurement_status, "calibrated")
        self.assertAlmostEqual(result.area_mm2, result.area_px * 0.01)
        self.assertAlmostEqual(result.length_mm, result.length_px * 0.1)
        self.assertAlmostEqual(
            result.average_width_mm,
            result.average_width_px * 0.1,
        )
        self.assertAlmostEqual(
            result.maximum_width_mm,
            result.maximum_width_px * 0.1,
        )
        self.assertAlmostEqual(
            result.maximum_width_mm_low,
            result.maximum_width_mm * 0.95,
        )
        self.assertAlmostEqual(
            result.maximum_width_mm_high,
            result.maximum_width_mm * 1.05,
        )
        self.assertEqual(result.grade, "light")
        self.assertEqual(result.grade_status, "classified")

    def test_refuses_grade_when_resolution_is_insufficient(self) -> None:
        from src.core.crack_engineering_quantification import (
            DamageGradeProfile,
            PlanarCalibration,
            measure_crack_mask,
        )

        mask = np.zeros((24, 24), dtype=bool)
        mask[10:13, 5:15] = True
        calibration = PlanarCalibration(
            mm_per_pixel=0.3,
            uncertainty_fraction=0.0,
            source="coarse synthetic camera",
        )
        grade_profile = DamageGradeProfile(
            light_max_width_mm=0.4,
            moderate_max_width_mm=0.8,
            source="synthetic test standard",
            profile_id="synthetic",
        )

        result = measure_crack_mask(
            mask,
            calibration=calibration,
            grade_profile=grade_profile,
        )

        self.assertEqual(result.grade, "unclassified")
        self.assertEqual(result.grade_status, "insufficient_resolution")
        self.assertAlmostEqual(result.minimum_resolvable_width_mm, 0.6)

    def test_builds_pinhole_scale(self) -> None:
        from src.core.crack_engineering_quantification import (
            PlanarCalibration,
        )

        calibration = PlanarCalibration.from_pinhole(
            image_width_px=640,
            horizontal_fov_deg=68.0,
            standoff_mm=1000.0,
            uncertainty_fraction=0.02,
            source="Gazebo camera",
        )

        expected = (
            2.0 * 1000.0 * np.tan(np.deg2rad(68.0) / 2.0) / 640.0
        )
        self.assertAlmostEqual(calibration.mm_per_pixel, expected)

    def test_quantifies_prediction_pack_without_fabricating_scale(self) -> None:
        from scripts.quantify_final_crack_masks import (
            quantify_prediction_pack,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            pack_dir = root / "pack"
            prediction_dir = root / "predictions"
            output_dir = root / "engineering"
            (pack_dir / "images").mkdir(parents=True)
            prediction_dir.mkdir()

            case_id = "case_001"
            image = np.full((32, 32, 3), 180, dtype=np.uint8)
            mask = np.zeros((32, 32), dtype=np.uint8)
            mask[16, 8:24] = 255
            Image.fromarray(image, mode="RGB").save(
                pack_dir / "images" / f"{case_id}.png"
            )
            Image.fromarray(mask, mode="L").save(
                prediction_dir / f"{case_id}_mask.png"
            )
            with (pack_dir / "annotation_manifest.csv").open(
                "w",
                newline="",
                encoding="utf-8",
            ) as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "case_id",
                        "image_path",
                        "annotation_status",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "case_id": case_id,
                        "image_path": f"images/{case_id}.png",
                        "annotation_status": "human_spot_checked",
                    }
                )

            summary = quantify_prediction_pack(
                pack_dir=pack_dir,
                prediction_dir=prediction_dir,
                output_dir=output_dir,
            )

            self.assertEqual(summary["cases"], 1)
            self.assertEqual(summary["calibrated_cases"], 0)
            self.assertEqual(summary["calibration_required_cases"], 1)
            with (output_dir / "measurements.csv").open(
                newline="",
                encoding="utf-8",
            ) as file:
                row = next(csv.DictReader(file))
            self.assertEqual(row["case_id"], case_id)
            self.assertEqual(row["measurement_status"], "calibration_required")
            self.assertEqual(row["length_mm"], "")
            self.assertEqual(row["grade_status"], "calibration_required")
            self.assertTrue(
                (output_dir / "overlays" / f"{case_id}_measurement.png").is_file()
            )
            self.assertTrue((output_dir / "measurements.json").is_file())
            self.assertTrue((output_dir / "engineering_report.md").is_file())
            self.assertTrue((output_dir / "calibration_template.json").is_file())
            self.assertTrue((output_dir / "damage_grade_template.json").is_file())
            saved_summary = json.loads(
                (output_dir / "summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(saved_summary["cases"], 1)


if __name__ == "__main__":
    unittest.main()
