from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path


class SegmentationModelComparisonTest(unittest.TestCase):
    def test_writes_ranked_csv_json_and_markdown(self) -> None:
        try:
            from scripts.compare_segmentation_models import compare_models
        except ImportError as exc:
            self.fail(f"model-comparison feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            tiny_eval = root / "tiny_eval.json"
            tiny_pred = root / "tiny_pred.json"
            standard_eval = root / "standard_eval.json"
            standard_pred = root / "standard_pred.json"
            self._write_evaluation(tiny_eval, dice=0.30, iou=0.20)
            self._write_prediction(tiny_pred, milliseconds=10.0)
            self._write_evaluation(standard_eval, dice=0.45, iou=0.31)
            self._write_prediction(standard_pred, milliseconds=20.0)
            output_dir = root / "comparison"

            summary = compare_models(
                model_specs=[
                    ("Tiny U-Net", tiny_eval, tiny_pred),
                    ("Standard U-Net", standard_eval, standard_pred),
                ],
                output_dir=output_dir,
            )

            self.assertEqual(summary["models"], 2)
            self.assertEqual(summary["ranking"][0]["model"], "Standard U-Net")
            self.assertEqual(summary["ranking"][0]["rank"], 1)
            self.assertEqual(summary["ranking"][1]["macro_dice"], 0.30)
            self.assertEqual(summary["ranking"][0]["macro_f1"], 0.45)
            self.assertEqual(summary["ranking"][0]["macro_mean_iou"], 0.55)
            self.assertEqual(summary["ranking"][0]["macro_crack_completeness"], 0.62)
            with (output_dir / "comparison.csv").open(
                "r",
                newline="",
                encoding="utf-8",
            ) as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(
                [row["model"] for row in rows],
                ["Standard U-Net", "Tiny U-Net"],
            )
            self.assertTrue((output_dir / "comparison.json").exists())
            markdown = (output_dir / "comparison.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("Standard U-Net", markdown)
            self.assertIn("0.450000", markdown)

    def test_benchmark_registers_required_ablation_and_sota_models(self) -> None:
        from scripts.run_segmentation_benchmark import (
            BENCHMARK_MODELS,
            summary_supports_core_metrics,
        )

        self.assertEqual(
            [model.key for model in BENCHMARK_MODELS],
            [
                "unet",
                "ussa_net",
                "scsegamba",
                "mamba",
                "mamba_boundary",
                "mamba_topology",
                "crackmamba",
            ],
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            summary_path = Path(temp_dir) / "summary.json"
            summary_path.write_text(
                json.dumps(
                    {"macro": {"f1": 0.5, "mean_iou": 0.6, "crack_completeness": 0.7}}
                ),
                encoding="utf-8",
            )
            self.assertTrue(summary_supports_core_metrics(summary_path))

    @staticmethod
    def _write_evaluation(path: Path, dice: float, iou: float) -> None:
        path.write_text(
            json.dumps(
                {
                    "label_quality": (
                        "human_spot_checked_ai_refined_weak_labels"
                    ),
                    "evaluated_cases": 60,
                    "macro": {
                        "dice": dice,
                        "f1": dice,
                        "iou": iou,
                        "mean_iou": 0.55,
                        "precision": 0.5,
                        "recall": 0.4,
                        "cldice": 0.35,
                        "boundary_f1": 0.36,
                        "connectivity_score": 0.37,
                        "crack_completeness": 0.62,
                    },
                    "micro": {"dice": dice + 0.01},
                }
            ),
            encoding="utf-8",
        )

    @staticmethod
    def _write_prediction(path: Path, milliseconds: float) -> None:
        path.write_text(
            json.dumps(
                {
                    "cases": 60,
                    "device": "cuda",
                    "milliseconds_per_case": milliseconds,
                }
            ),
            encoding="utf-8",
        )


if __name__ == "__main__":
    unittest.main()
