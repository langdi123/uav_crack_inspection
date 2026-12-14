from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image


@unittest.skipUnless(
    importlib.util.find_spec("torch") and importlib.util.find_spec("nnunetv2"),
    "PyTorch and nnU-Net are required for CrackMamba threshold tests",
)
class CrackMambaThresholdOptimizationTest(unittest.TestCase):
    def test_threshold_profiles_keep_validation_and_outputs_separate(self) -> None:
        from scripts.run_crackmamba_threshold_optimization import (
            threshold_profile_config,
        )

        controlled = threshold_profile_config("topology_boundary")
        final = threshold_profile_config("final")

        self.assertEqual(controlled["validation_offset"], 64)
        self.assertEqual(controlled["validation_cases"], 8)
        self.assertEqual(final["validation_offset"], 128)
        self.assertEqual(final["validation_cases"], 16)
        self.assertNotEqual(controlled["output_dir"], final["output_dir"])
        self.assertNotEqual(controlled["evaluation_dir"], final["evaluation_dir"])
        self.assertIn("crackmamba_final_threshold_optimized", final["output_dir"].parts)

    def test_rejects_invalid_threshold_before_loading_model(self) -> None:
        from scripts.predict_crackmamba_direct import predict_directory

        with self.assertRaises(ValueError):
            predict_directory(foreground_threshold=0.0)
        with self.assertRaises(ValueError):
            predict_directory(foreground_threshold=1.0)

    def test_stages_exact_sorted_validation_slice(self) -> None:
        from scripts.run_crackmamba_threshold_optimization import (
            stage_validation_inputs,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset_dir = root / "dataset"
            input_dir = root / "validation_input"
            (dataset_dir / "imagesTr").mkdir(parents=True)
            (dataset_dir / "labelsTr").mkdir()
            for index in range(4):
                case_id = f"case_{index:02d}"
                Image.new("RGB", (8, 8), color=(index, index, index)).save(
                    dataset_dir / "imagesTr" / f"{case_id}_0000.png"
                )
                Image.new("L", (8, 8), color=index % 2).save(
                    dataset_dir / "labelsTr" / f"{case_id}.png"
                )

            case_ids = stage_validation_inputs(
                dataset_dir=dataset_dir,
                input_dir=input_dir,
                offset=1,
                cases=2,
            )

            self.assertEqual(case_ids, ["case_01", "case_02"])
            self.assertTrue((input_dir / "case_01_0000.png").exists())
            self.assertFalse((input_dir / "case_00_0000.png").exists())

    def test_selects_threshold_from_validation_probabilities_only(self) -> None:
        from scripts.run_crackmamba_threshold_optimization import (
            select_validation_threshold,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            probability_dir = root / "probabilities"
            label_dir = root / "labels"
            output_dir = root / "selection"
            probability_dir.mkdir()
            label_dir.mkdir()
            case_id = "case_a"
            probability = np.asarray(
                [[0.1, 0.4], [0.6, 0.9]],
                dtype=np.float32,
            )
            target = np.asarray(
                [[0, 0], [1, 1]],
                dtype=np.uint8,
            )
            np.savez_compressed(
                probability_dir / f"{case_id}_probability.npz",
                foreground_probability=probability,
            )
            Image.fromarray(target, mode="L").save(label_dir / f"{case_id}.png")

            selection = select_validation_threshold(
                probability_dir=probability_dir,
                label_dir=label_dir,
                case_ids=[case_id],
                output_dir=output_dir,
            )

            self.assertEqual(selection["selected_threshold"], 0.5)
            self.assertEqual(selection["selected_macro_dice"], 1.0)
            self.assertFalse(selection["test_set_used_for_selection"])
            self.assertTrue((output_dir / "threshold_selection.csv").exists())

    def test_benchmark_uses_validation_threshold_output(self) -> None:
        from scripts.run_segmentation_benchmark import BENCHMARK_MODELS

        model = next(
            item for item in BENCHMARK_MODELS if item.key == "crackmamba"
        )
        self.assertIn("val-threshold", model.name)
        self.assertIn(
            "crackmamba_topology_boundary_threshold_optimized",
            model.prediction_dir.parts,
        )
        self.assertIn(
            "crackmamba_topology_boundary_threshold_optimized",
            model.evaluation_dir.parts,
        )


if __name__ == "__main__":
    unittest.main()
