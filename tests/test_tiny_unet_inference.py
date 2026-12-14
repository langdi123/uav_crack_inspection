from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

try:
    import torch
except ImportError:  # pragma: no cover - expected in lightweight .venv
    torch = None


@unittest.skipIf(torch is None, "PyTorch is required for Tiny U-Net inference tests")
class TinyUNetInferenceTest(unittest.TestCase):
    def test_cli_entrypoint_loads_project_modules(self) -> None:
        completed = subprocess.run(
            [
                sys.executable,
                str(PROJECT_ROOT / "scripts" / "predict_tiny_structure_unet.py"),
                "--help",
            ],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("--checkpoint", completed.stdout)

    def test_predicts_pack_images_at_original_resolution(self) -> None:
        try:
            from scripts.predict_tiny_structure_unet import predict_tiny_unet
        except ImportError as exc:
            self.fail(f"Tiny U-Net inference feature is missing: {exc}")
        from scripts.train_tiny_structure_unet import TinyStructureUNet

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pack_dir = root / "pack"
            image_dir = pack_dir / "images"
            image_dir.mkdir(parents=True)
            case_id = "tiny_test_0001"
            image_array = np.full((24, 32, 3), 180, dtype=np.uint8)
            image_array[6:18, 15:17] = 30
            Image.fromarray(image_array, mode="RGB").save(
                image_dir / f"{case_id}.png"
            )
            self._write_manifest(pack_dir / "annotation_manifest.csv", case_id)

            checkpoint_path = root / "tiny_unet.pt"
            model = TinyStructureUNet(base_channels=4)
            torch.save(
                {
                    "model_state": model.state_dict(),
                    "base_channels": 4,
                    "image_size": 16,
                },
                checkpoint_path,
            )
            output_dir = root / "predictions"

            summary = predict_tiny_unet(
                pack_dir=pack_dir,
                checkpoint_path=checkpoint_path,
                output_dir=output_dir,
                device="cpu",
                threshold=0.5,
            )

            self.assertEqual(summary["cases"], 1)
            self.assertEqual(summary["device"], "cpu")
            mask_path = output_dir / f"{case_id}_mask.png"
            overlay_path = output_dir / f"{case_id}_overlay.png"
            self.assertTrue(mask_path.exists())
            self.assertTrue(overlay_path.exists())
            with Image.open(mask_path) as mask:
                self.assertEqual(mask.mode, "L")
                self.assertEqual(mask.size, (32, 24))
                self.assertTrue(
                    set(np.unique(np.asarray(mask)).tolist()).issubset({0, 255})
                )
            saved_summary = json.loads(
                (output_dir / "prediction_summary.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(saved_summary["cases"], 1)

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
                    "draft_mask_path": "",
                    "annotation_status": "human_spot_checked",
                }
            )


if __name__ == "__main__":
    unittest.main()
