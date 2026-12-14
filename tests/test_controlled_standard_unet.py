from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw


@unittest.skipUnless(
    importlib.util.find_spec("torch"),
    "PyTorch is required for controlled U-Net tests",
)
class ControlledStandardUNetTest(unittest.TestCase):
    def test_normalization_variants_preserve_shape_and_use_requested_layer(self) -> None:
        import torch
        import torch.nn as nn

        from scripts.train_standard_structure_unet import StandardStructureUNet

        expected_types = {
            "batch": nn.BatchNorm2d,
            "instance": nn.InstanceNorm2d,
            "group": nn.GroupNorm,
        }
        for normalization, expected_type in expected_types.items():
            with self.subTest(normalization=normalization):
                model = StandardStructureUNet(
                    base_channels=4,
                    normalization=normalization,
                )
                output = model(torch.zeros(1, 3, 32, 32))
                self.assertEqual(tuple(output.shape), (1, 1, 32, 32))
                self.assertIsInstance(model.enc1.block[1], expected_type)
        with self.assertRaises(ValueError):
            StandardStructureUNet(base_channels=4, normalization="unknown")

    def test_dataset_offset_selects_exact_sorted_cases(self) -> None:
        from scripts.train_tiny_structure_unet import NnUNetPngDataset

        with tempfile.TemporaryDirectory() as temp_dir:
            dataset_dir = Path(temp_dir) / "dataset"
            self._write_train_dataset(dataset_dir, cases=5)
            dataset = NnUNetPngDataset(
                dataset_dir,
                split="train",
                image_size=32,
                limit=2,
                offset=2,
            )

            case_ids = [dataset[index][2] for index in range(len(dataset))]
            self.assertEqual(case_ids, ["controlled_0002", "controlled_0003"])

    def test_train_batch_cap_uses_actual_processed_samples(self) -> None:
        import torch
        import torch.nn as nn
        from torch.utils.data import DataLoader

        from scripts.train_tiny_structure_unet import train_one_epoch

        samples = [
            (
                torch.zeros(1, 1, 1),
                torch.full((1, 1, 1), float(value)),
                f"case_{value}",
            )
            for value in (1, 2, 3)
        ]
        loader = DataLoader(samples, batch_size=1, shuffle=False)
        model = nn.Conv2d(1, 1, kernel_size=1, bias=False)
        nn.init.zeros_(model.weight)
        optimizer = torch.optim.SGD(model.parameters(), lr=0.0)

        loss = train_one_epoch(
            model,
            loader,
            optimizer,
            nn.MSELoss(),
            torch.device("cpu"),
            max_batches=2,
        )

        self.assertAlmostEqual(loss, 2.5)

    def test_controlled_training_summary_records_protocol_and_case_ids(self) -> None:
        from scripts.train_standard_structure_unet import train_standard_unet

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset_dir = root / "dataset"
            output_dir = root / "output"
            self._write_train_dataset(dataset_dir, cases=4)

            summary = train_standard_unet(
                dataset_dir=dataset_dir,
                output_dir=output_dir,
                epochs=1,
                max_train=2,
                max_val=2,
                batch_size=1,
                image_size=32,
                base_channels=2,
                device="cpu",
                protocol="controlled_test",
                train_split="train",
                train_offset=0,
                val_split="train",
                val_offset=2,
                max_train_batches=1,
            )

            self.assertEqual(summary["normalization"], "batch")
            self.assertEqual(summary["protocol"], "controlled_test")
            self.assertEqual(
                summary["train_case_ids"],
                ["controlled_0000", "controlled_0001"],
            )
            self.assertEqual(
                summary["val_case_ids"],
                ["controlled_0002", "controlled_0003"],
            )
            self.assertEqual(summary["train_iterations_per_epoch"], 1)
            self.assertEqual(summary["optimizer_updates"], 1)

    def test_threshold_metrics_penalize_oversegmentation(self) -> None:
        import numpy as np

        from scripts.run_standard_unet_optimization import threshold_metrics

        target = np.asarray([[False, True]])
        probability = np.asarray([[0.4, 0.6]], dtype=np.float32)
        exact = threshold_metrics([probability], [target], threshold=0.5)
        oversegmented = threshold_metrics([probability], [target], threshold=0.3)

        self.assertEqual(exact["macro_dice"], 1.0)
        self.assertAlmostEqual(oversegmented["macro_dice"], 2.0 / 3.0)
        self.assertEqual(oversegmented["macro_precision"], 0.5)
        self.assertEqual(oversegmented["macro_recall"], 1.0)

    def test_normalization_selection_uses_validation_loss(self) -> None:
        import json

        from scripts.run_standard_unet_controlled import (
            CONTROLLED_SETTINGS,
            PROTOCOL_NAME,
        )
        from scripts.run_standard_unet_optimization import (
            NORMALIZATIONS,
            select_normalization,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            variant_dirs = {
                normalization: root / normalization
                for normalization in NORMALIZATIONS
            }
            losses = {"batch": 1.2, "instance": 0.9, "group": 1.0}
            for normalization, output_dir in variant_dirs.items():
                output_dir.mkdir()
                summary = {
                    "protocol": PROTOCOL_NAME,
                    "normalization": normalization,
                    "train_cases": CONTROLLED_SETTINGS["train_cases"],
                    "val_cases": CONTROLLED_SETTINGS["val_cases"],
                    "image_size": CONTROLLED_SETTINGS["image_size"],
                    "batch_size": CONTROLLED_SETTINGS["batch_size"],
                    "optimizer_updates": CONTROLLED_SETTINGS["optimizer_updates"],
                    "train_case_ids": ["train_a", "train_b"],
                    "val_case_ids": ["val_a"],
                    "best_epoch": 3,
                    "best_val_loss": losses[normalization],
                    "parameter_count": 100,
                }
                (output_dir / "summary.json").write_text(
                    json.dumps(summary),
                    encoding="utf-8",
                )

            selection = select_normalization(
                variant_dirs,
                root / "selection.json",
            )

            self.assertEqual(selection["selected_normalization"], "instance")
            self.assertEqual(selection["selection_scope"], "validation_only")
            self.assertTrue((root / "selection.csv").exists())

    def test_benchmark_uses_controlled_unet_outputs(self) -> None:
        from scripts.run_segmentation_benchmark import BENCHMARK_MODELS
        from scripts.run_standard_unet_controlled import CONTROLLED_SETTINGS

        unet = next(model for model in BENCHMARK_MODELS if model.key == "unet")
        self.assertEqual(unet.name, "U-Net (val-optimized)")
        self.assertIn("standard_structure_unet_optimized", unet.prediction_dir.parts)
        self.assertIn("standard_unet_optimized", unet.evaluation_dir.parts)
        self.assertEqual(CONTROLLED_SETTINGS["optimizer_updates"], 160)
        self.assertEqual(CONTROLLED_SETTINGS["val_split"], "train")
        self.assertEqual(CONTROLLED_SETTINGS["val_offset"], 64)

    @staticmethod
    def _write_train_dataset(dataset_dir: Path, cases: int) -> None:
        image_dir = dataset_dir / "imagesTr"
        label_dir = dataset_dir / "labelsTr"
        image_dir.mkdir(parents=True)
        label_dir.mkdir(parents=True)
        for index in range(cases):
            case_id = f"controlled_{index:04d}"
            image = Image.new("RGB", (40, 40), color=(180, 180, 176))
            image_draw = ImageDraw.Draw(image)
            image_draw.line([(5, 5), (34, 34)], fill=(20, 20, 20), width=2)
            image.save(image_dir / f"{case_id}_0000.png")

            mask = Image.new("L", (40, 40), color=0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.line([(5, 5), (34, 34)], fill=1, width=2)
            mask.save(label_dir / f"{case_id}.png")


if __name__ == "__main__":
    unittest.main()
