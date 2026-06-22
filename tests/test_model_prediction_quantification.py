from __future__ import annotations

import csv
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.core.crack_detector import CrackDetector


class ModelPredictionQuantificationTest(unittest.TestCase):
    def test_crack_detector_quantifies_external_mask(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image_path = root / "image.png"
            mask_path = root / "mask.png"
            self._write_image(image_path)
            self._write_mask(mask_path)

            detector = CrackDetector(min_component_area=4, max_image_side=None)
            self.assertTrue(
                hasattr(detector, "quantify_mask"),
                "CrackDetector should expose quantify_mask for model prediction masks",
            )

            result = detector.quantify_mask(image_path=image_path, mask_path=mask_path)

            self.assertEqual(result.image_path, image_path)
            self.assertEqual(result.mask.shape, (80, 96))
            self.assertGreater(result.metrics.area_px, 0)
            self.assertGreater(result.metrics.length_px, 0)
            self.assertGreater(result.metrics.average_width_px, 0.0)
            self.assertIn(result.metrics.severity_level, {"轻度", "中度", "重度"})

    def test_evaluates_prediction_mask_directory_and_writes_quantification_outputs(self) -> None:
        spec = importlib.util.find_spec("scripts.evaluate_model_predictions")
        self.assertIsNotNone(spec, "scripts.evaluate_model_predictions should exist")
        from scripts.evaluate_model_predictions import evaluate_prediction_masks

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset = root / "Dataset999_TinyPredictions"
            predictions = root / "predictions"
            output = root / "quantified"
            case_id = "tiny_case_0001"
            image_path = dataset / "imagesVal" / f"{case_id}_0000.png"
            mask_path = predictions / f"{case_id}_mask.png"
            self._write_image(image_path)
            self._write_mask(mask_path)

            summary = evaluate_prediction_masks(
                dataset_dir=dataset,
                prediction_dir=predictions,
                output_dir=output,
                split="val",
                source_model="TinyStructureUNet",
                min_component_area=4,
            )

            self.assertEqual(summary["processed_cases"], 1)
            metrics_csv = output / "model_prediction_metrics.csv"
            self.assertTrue(metrics_csv.exists())
            self.assertTrue((output / "masks" / f"{case_id}_mask.png").exists())
            self.assertTrue((output / "skeletons" / f"{case_id}_skeleton.png").exists())
            self.assertTrue((output / "overlays" / f"{case_id}_overlay.png").exists())

            with metrics_csv.open("r", newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["case_id"], case_id)
            self.assertEqual(rows[0]["source_model"], "TinyStructureUNet")
            self.assertGreater(int(rows[0]["mask_area_px"]), 0)
            self.assertGreater(int(rows[0]["length_px"]), 0)
            self.assertIn(rows[0]["severity_level"], {"轻度", "中度", "重度"})

    @staticmethod
    def _write_image(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new("RGB", (96, 80), color=(178, 178, 172))
        draw = ImageDraw.Draw(image)
        draw.line([(10, 12), (38, 28), (72, 64)], fill=(22, 22, 22), width=5)
        image.save(path)

    @staticmethod
    def _write_mask(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        mask = Image.new("L", (96, 80), color=0)
        draw = ImageDraw.Draw(mask)
        draw.line([(10, 12), (38, 28), (72, 64)], fill=255, width=5)
        mask.save(path)


if __name__ == "__main__":
    unittest.main()
