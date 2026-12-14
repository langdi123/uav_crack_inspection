from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    importlib.util.find_spec("torch"),
    "PyTorch is required for standard U-Net tests",
)
class StandardStructureUNetTest(unittest.TestCase):
    def test_prediction_cli_entrypoint_loads_project_modules(self) -> None:
        completed = subprocess.run(
            [
                sys.executable,
                str(
                    PROJECT_ROOT
                    / "scripts"
                    / "predict_standard_structure_unet.py"
                ),
                "--help",
            ],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("--checkpoint", completed.stdout)

    def test_model_preserves_spatial_shape_with_four_encoder_levels(self) -> None:
        import torch

        from scripts.train_standard_structure_unet import StandardStructureUNet

        model = StandardStructureUNet(base_channels=4)
        output = model(torch.zeros(1, 3, 64, 64))

        self.assertEqual(tuple(output.shape), (1, 1, 64, 64))
        self.assertTrue(hasattr(model, "enc4"))

    def test_trains_one_batch_and_writes_standard_checkpoint(self) -> None:
        from scripts.train_standard_structure_unet import train_standard_unet

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset = root / "Dataset999_StandardStructure"
            output = root / "output"
            self._write_tiny_dataset(dataset)

            summary = train_standard_unet(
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

            self.assertEqual(summary["model"], "StandardStructureUNet")
            self.assertEqual(summary["train_cases"], 2)
            self.assertEqual(summary["val_cases"], 1)
            self.assertEqual(summary["best_epoch"], 1)
            self.assertEqual(
                summary["best_val_loss"],
                summary["final_val_loss"],
            )
            self.assertTrue((output / "standard_unet.pt").exists())
            self.assertTrue((output / "training_metrics.csv").exists())
            self.assertTrue(
                (output / "predictions" / "standard_val_0000_overlay.png").exists()
            )
            saved = json.loads(
                (output / "summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(saved["base_channels"], 4)
            checkpoint = torch_load_checkpoint(output / "standard_unet.pt")
            self.assertEqual(checkpoint["best_epoch"], 1)
            self.assertEqual(
                checkpoint["best_val_loss"],
                summary["best_val_loss"],
            )

    def test_predicts_pack_images_at_original_resolution(self) -> None:
        import torch

        from scripts.predict_standard_structure_unet import predict_standard_unet
        from scripts.train_standard_structure_unet import StandardStructureUNet

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pack_dir = root / "pack"
            image_dir = pack_dir / "images"
            mask_dir = pack_dir / "masks_draft"
            image_dir.mkdir(parents=True)
            mask_dir.mkdir()
            case_id = "standard_test_0001"
            self._write_image(image_dir / f"{case_id}.png")
            self._write_mask(mask_dir / f"{case_id}.png")
            self._write_manifest(pack_dir / "annotation_manifest.csv", case_id)

            checkpoint_path = root / "standard_unet.pt"
            model = StandardStructureUNet(base_channels=4)
            torch.save(
                {
                    "model_state": model.state_dict(),
                    "model": "StandardStructureUNet",
                    "architecture": "four_level_bilinear_unet",
                    "base_channels": 4,
                    "image_size": 64,
                },
                checkpoint_path,
            )
            output_dir = root / "predictions"

            summary = predict_standard_unet(
                pack_dir=pack_dir,
                checkpoint_path=checkpoint_path,
                output_dir=output_dir,
                device="cpu",
            )

            self.assertEqual(summary["cases"], 1)
            self.assertEqual(summary["model"], "StandardStructureUNet")
            mask_path = output_dir / f"{case_id}_mask.png"
            overlay_path = output_dir / f"{case_id}_overlay.png"
            self.assertTrue(mask_path.exists())
            self.assertTrue(overlay_path.exists())
            with Image.open(mask_path) as mask:
                self.assertEqual(mask.size, (80, 80))
                self.assertTrue(
                    set(np.unique(np.asarray(mask)).tolist()).issubset({0, 255})
                )
            saved = json.loads(
                (output_dir / "prediction_summary.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(saved["cases"], 1)

    @staticmethod
    def _write_tiny_dataset(dataset: Path) -> None:
        for folder in ["imagesTr", "labelsTr", "imagesVal", "labelsVal"]:
            (dataset / folder).mkdir(parents=True, exist_ok=True)
        for index in range(2):
            StandardStructureUNetTest._write_image(
                dataset / "imagesTr" / f"standard_train_{index:04d}_0000.png"
            )
            StandardStructureUNetTest._write_mask(
                dataset / "labelsTr" / f"standard_train_{index:04d}.png"
            )
        StandardStructureUNetTest._write_image(
            dataset / "imagesVal" / "standard_val_0000_0000.png"
        )
        StandardStructureUNetTest._write_mask(
            dataset / "labelsVal" / "standard_val_0000.png"
        )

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

    @staticmethod
    def _write_manifest(path: Path, case_id: str) -> None:
        with path.open("w", newline="", encoding="utf-8") as file:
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

def torch_load_checkpoint(path: Path) -> dict[str, object]:
    import torch

    try:
        return torch.load(path, map_location="cpu", weights_only=True)
    except TypeError:
        return torch.load(path, map_location="cpu")


if __name__ == "__main__":
    unittest.main()
