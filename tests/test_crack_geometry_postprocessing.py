from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image


class CrackGeometryPostprocessingTest(unittest.TestCase):
    def test_batch_postprocessing_preserves_raw_masks_and_writes_outputs(
        self,
    ) -> None:
        from scripts.postprocess_crack_predictions import (
            postprocess_predictions,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pack_dir = root / "pack"
            image_dir = pack_dir / "images"
            target_dir = pack_dir / "masks_draft"
            source_dir = root / "raw_predictions"
            output_dir = root / "cleaned_predictions"
            image_dir.mkdir(parents=True)
            target_dir.mkdir()
            source_dir.mkdir()
            case_id = "bridge_case"
            image = np.full((64, 64, 3), 180, dtype=np.uint8)
            Image.fromarray(image, mode="RGB").save(
                image_dir / f"{case_id}.png"
            )
            target = np.zeros((64, 64), dtype=bool)
            target[8:56, 31:33] = True
            self._save_mask(target_dir / f"{case_id}.png", target)
            prediction = target.copy()
            yy, xx = np.ogrid[:64, :64]
            prediction |= (yy - 42) ** 2 + (xx - 14) ** 2 <= 7**2
            raw_path = source_dir / f"{case_id}_mask.png"
            self._save_mask(raw_path, prediction)
            raw_bytes = raw_path.read_bytes()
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
                        "draft_mask_path",
                        "annotation_status",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "case_id": case_id,
                        "image_path": f"images/{case_id}.png",
                        "draft_mask_path": f"masks_draft/{case_id}.png",
                        "annotation_status": "human_spot_checked",
                    }
                )
            config_path = root / "selected_config.json"
            config_path.write_text(
                json.dumps(
                    {
                        "min_area": 8,
                        "min_elongation": 2.0,
                        "max_fill_ratio": 0.45,
                        "max_mean_width": 8.0,
                        "selection_split": "validation",
                    }
                ),
                encoding="utf-8",
            )

            summary = postprocess_predictions(
                source_prediction_dir=source_dir,
                pack_dir=pack_dir,
                config_path=config_path,
                output_dir=output_dir,
            )

            self.assertEqual(raw_path.read_bytes(), raw_bytes)
            self.assertEqual(summary["cases"], 1)
            self.assertEqual(
                summary["model"],
                "CrackMambaTopologyBoundaryGeometry",
            )
            cleaned_path = output_dir / f"{case_id}_mask.png"
            overlay_path = output_dir / f"{case_id}_overlay.png"
            self.assertTrue(cleaned_path.is_file())
            self.assertTrue(overlay_path.is_file())
            with Image.open(cleaned_path) as cleaned_image:
                cleaned = np.asarray(cleaned_image, dtype=np.uint8) > 0
            self.assertLess(
                int(np.count_nonzero(cleaned)),
                int(np.count_nonzero(prediction)),
            )
            with (output_dir / "component_audit.csv").open(
                newline="",
                encoding="utf-8",
            ) as file:
                audit_rows = list(csv.DictReader(file))
            self.assertEqual(len(audit_rows), 2)
            self.assertTrue(
                (output_dir / "prediction_summary.json").is_file()
            )

    def test_selects_from_fixed_validation_grid_and_writes_audit(self) -> None:
        from scripts.select_crack_geometry_filter import (
            select_geometry_filter,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            prediction_dir = root / "predictions"
            target_dir = root / "targets"
            output_dir = root / "selection"
            prediction_dir.mkdir()
            target_dir.mkdir()
            for index in range(2):
                target = np.zeros((64, 64), dtype=bool)
                target[8:56, 30 + index : 32 + index] = True
                prediction = target.copy()
                prediction[4:7, 4:7] = True
                yy, xx = np.ogrid[:64, :64]
                prediction |= (yy - 42) ** 2 + (xx - 14) ** 2 <= 7**2
                self._save_mask(
                    prediction_dir / f"case_{index}.png",
                    prediction,
                )
                self._save_mask(target_dir / f"case_{index}.png", target)

            summary = select_geometry_filter(
                prediction_dir=prediction_dir,
                target_dir=target_dir,
                output_dir=output_dir,
                recall_tolerance=0.03,
            )

            self.assertEqual(summary["cases"], 2)
            self.assertEqual(summary["candidates"], 36)
            self.assertGreater(
                summary["selected_macro"]["dice"],
                summary["raw_macro"]["dice"],
            )
            self.assertGreaterEqual(
                summary["selected_macro"]["recall"],
                summary["raw_macro"]["recall"] - 0.03,
            )
            selected = json.loads(
                (output_dir / "selected_config.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(selected["selection_split"], "validation")
            with (output_dir / "candidate_metrics.csv").open(
                newline="",
                encoding="utf-8",
            ) as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 36)
            self.assertTrue(
                (output_dir / "selection_summary.json").is_file()
            )

    def test_retains_thin_diagonal_crack(self) -> None:
        from src.evaluation.crack_geometry_postprocessing import (
            GeometryFilterConfig,
            filter_crack_components,
        )

        mask = np.zeros((64, 64), dtype=bool)
        for index in range(8, 54):
            mask[index, index] = True
            mask[index, index + 1] = True
        config = GeometryFilterConfig(
            min_area=8,
            min_elongation=2.0,
            max_fill_ratio=0.45,
            max_mean_width=8.0,
        )

        cleaned, decisions = filter_crack_components(mask, config)

        np.testing.assert_array_equal(cleaned, mask)
        self.assertEqual(len(decisions), 1)
        self.assertTrue(decisions[0].retained)

    def test_retains_branching_crack(self) -> None:
        from src.evaluation.crack_geometry_postprocessing import (
            GeometryFilterConfig,
            filter_crack_components,
        )

        mask = np.zeros((64, 64), dtype=bool)
        mask[8:55, 31:33] = True
        for offset in range(18):
            mask[24 + offset, 31 - offset : 33 - offset] = True
            mask[24 + offset, 32 + offset : 34 + offset] = True
        config = GeometryFilterConfig(
            min_area=8,
            min_elongation=2.0,
            max_fill_ratio=0.45,
            max_mean_width=8.0,
        )

        cleaned, decisions = filter_crack_components(mask, config)

        np.testing.assert_array_equal(cleaned, mask)
        self.assertEqual(len(decisions), 1)
        self.assertTrue(decisions[0].retained)

    def test_removes_small_blob(self) -> None:
        from src.evaluation.crack_geometry_postprocessing import (
            GeometryFilterConfig,
            filter_crack_components,
        )

        mask = np.zeros((32, 32), dtype=bool)
        mask[10:12, 10:12] = True
        config = GeometryFilterConfig(
            min_area=8,
            min_elongation=2.0,
            max_fill_ratio=0.45,
            max_mean_width=8.0,
        )

        cleaned, decisions = filter_crack_components(mask, config)

        self.assertFalse(cleaned.any())
        self.assertEqual(decisions[0].reason, "area")

    def test_removes_compact_circular_component(self) -> None:
        from src.evaluation.crack_geometry_postprocessing import (
            GeometryFilterConfig,
            filter_crack_components,
        )

        yy, xx = np.ogrid[:64, :64]
        mask = (yy - 32) ** 2 + (xx - 32) ** 2 <= 10**2
        config = GeometryFilterConfig(
            min_area=8,
            min_elongation=2.0,
            max_fill_ratio=0.45,
            max_mean_width=8.0,
        )

        cleaned, decisions = filter_crack_components(mask, config)

        self.assertFalse(cleaned.any())
        self.assertEqual(len(decisions), 1)
        self.assertFalse(decisions[0].retained)
        self.assertIn(decisions[0].reason, {"shape", "width"})

    @staticmethod
    def _save_mask(path: Path, mask: np.ndarray) -> None:
        Image.fromarray(mask.astype(np.uint8) * 255, mode="L").save(path)


if __name__ == "__main__":
    unittest.main()
