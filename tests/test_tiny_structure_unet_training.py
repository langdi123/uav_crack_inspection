from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch is required for tiny U-Net training tests")
class TinyStructureUNetTrainingTest(unittest.TestCase):
    def test_trains_one_tiny_batch_and_writes_outputs(self) -> None:
        from scripts.train_tiny_structure_unet import train_tiny_unet

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset = root / "Dataset999_TinyStructure"
            output = root / "output"
            self._write_tiny_dataset(dataset)

            summary = train_tiny_unet(
                dataset_dir=dataset,
                output_dir=output,
                epochs=1,
                max_train=2,
                max_val=1,
                batch_size=1,
                image_size=64,
                base_channels=4,
                device="cpu",
                seed=11,
            )

            self.assertEqual(summary["train_cases"], 2)
            self.assertEqual(summary["val_cases"], 1)
            self.assertEqual(summary["epochs"], 1)
            self.assertTrue((output / "tiny_unet.pt").exists())
            self.assertTrue((output / "training_metrics.csv").exists())
            self.assertTrue((output / "predictions" / "tiny_val_0000_overlay.png").exists())
            self.assertTrue((output / "summary.json").exists())
            data = json.loads((output / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(data["model"], "TinyStructureUNet")

    @staticmethod
    def _write_tiny_dataset(dataset: Path) -> None:
        for folder in ["imagesTr", "labelsTr", "imagesVal", "labelsVal"]:
            (dataset / folder).mkdir(parents=True, exist_ok=True)
        for index in range(2):
            TinyStructureUNetTrainingTest._write_image(dataset / "imagesTr" / f"tiny_train_{index:04d}_0000.png")
            TinyStructureUNetTrainingTest._write_mask(dataset / "labelsTr" / f"tiny_train_{index:04d}.png")
        TinyStructureUNetTrainingTest._write_image(dataset / "imagesVal" / "tiny_val_0000_0000.png")
        TinyStructureUNetTrainingTest._write_mask(dataset / "labelsVal" / "tiny_val_0000.png")

    @staticmethod
    def _write_image(path: Path) -> None:
        image = Image.new("RGB", (80, 80), color=(180, 180, 176))
        draw = ImageDraw.Draw(image)
        draw.line([(12, 12), (35, 30), (64, 68)], fill=(20, 20, 20), width=4)
        image.save(path)

    @staticmethod
    def _write_mask(path: Path) -> None:
        mask = Image.new("L", (80, 80), color=0)
        draw = ImageDraw.Draw(mask)
        draw.line([(12, 12), (35, 30), (64, 68)], fill=1, width=4)
        mask.save(path)


if __name__ == "__main__":
    unittest.main()
