from __future__ import annotations

import csv
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


class CrackMambaShortBaselineTest(unittest.TestCase):
    def test_builds_bounded_local_train_and_predict_commands(self) -> None:
        try:
            from scripts.run_crackmamba_short_baseline import (
                build_environment,
                build_predict_command,
                build_train_command,
                cleanup_redundant_checkpoints,
                execution_workdir,
                profile_config,
                read_direct_prediction_timing,
                training_protocol,
            )
        except ImportError as exc:
            self.fail(f"CrackMamba short runner is missing: {exc}")

        project_root = Path("/project")
        environment = build_environment(project_root)
        train_command = build_train_command(project_root)
        predict_command = build_predict_command(project_root)

        workspace = project_root / "crackmamba_workspace"
        self.assertEqual(
            environment["nnUNet_preprocessed"],
            str(workspace / "nnUNet_preprocessed"),
        )
        self.assertEqual(
            environment["PYTHONPATH"].split(os.pathsep)[0],
            str(project_root),
        )
        self.assertEqual(
            training_protocol(),
            {
                "train_cases": 64,
                "val_cases": 8,
                "epochs": 20,
                "batch_size": 1,
                "train_iterations_per_epoch": 8,
                "val_iterations_per_epoch": 2,
                "optimizer_updates": 160,
            },
        )
        self.assertEqual(execution_workdir(project_root), workspace)
        self.assertEqual(
            train_command,
            [
                "/home/gty/miniconda3/envs/uav_vision/bin/nnUNetv2_train",
                "502",
                "2d",
                "0",
                "-tr",
                "nnUNetTrainerCrackMambaThesisShort",
            ],
        )
        self.assertEqual(
            predict_command[:2],
            [
                "/home/gty/miniconda3/envs/uav_vision/bin/python",
                "/project/scripts/predict_crackmamba_direct.py",
            ],
        )
        self.assertEqual(
            predict_command[
                predict_command.index("--checkpoint-name") + 1
            ],
            "checkpoint_best.pth",
        )
        self.assertIn("--model-dir", predict_command)
        self.assertIn("--input-dir", predict_command)
        self.assertIn("--output-dir", predict_command)
        self.assertNotIn("nnUNetv2_predict", " ".join(predict_command))
        topology = profile_config("topology")
        self.assertEqual(
            topology["trainer"],
            "nnUNetTrainerCrackMambaTopology",
        )
        self.assertEqual(topology["output_name"], "crackmamba_topology")
        topology_train = build_train_command(
            project_root,
            profile="topology",
        )
        self.assertEqual(
            topology_train[-1],
            "nnUNetTrainerCrackMambaTopology",
        )
        topology_predict = build_predict_command(
            project_root,
            profile="topology",
        )
        self.assertIn(
            "/project/output/crackmamba_topology/nnunet_input",
            topology_predict,
        )
        self.assertIn(
            "nnUNetTrainerCrackMambaTopology__nnUNetPlans__2d",
            " ".join(topology_predict),
        )
        boundary = profile_config("boundary")
        self.assertEqual(boundary["model"], "CrackMambaBoundary")
        self.assertEqual(
            boundary["trainer"],
            "nnUNetTrainerCrackMambaBoundary",
        )
        self.assertEqual(boundary["output_name"], "crackmamba_boundary")
        boundary_train = build_train_command(
            project_root,
            profile="boundary",
        )
        self.assertEqual(
            boundary_train[-1],
            "nnUNetTrainerCrackMambaBoundary",
        )
        topology_boundary = profile_config("topology_boundary")
        self.assertEqual(
            topology_boundary["model"],
            "CrackMambaTopologyBoundary",
        )
        self.assertEqual(
            topology_boundary["trainer"],
            "nnUNetTrainerCrackMambaTopologyBoundary",
        )
        self.assertEqual(
            topology_boundary["output_name"],
            "crackmamba_topology_boundary",
        )
        topology_boundary_train = build_train_command(
            project_root,
            profile="topology_boundary",
        )
        self.assertEqual(
            topology_boundary_train[-1],
            "nnUNetTrainerCrackMambaTopologyBoundary",
        )
        topology_boundary_predict = build_predict_command(
            project_root,
            profile="topology_boundary",
        )
        self.assertIn(
            "/project/output/crackmamba_topology_boundary/nnunet_input",
            topology_boundary_predict,
        )
        self.assertIn(
            "nnUNetTrainerCrackMambaTopologyBoundary__nnUNetPlans__2d",
            " ".join(topology_boundary_predict),
        )
        final = profile_config("final")
        self.assertEqual(
            final["model"],
            "CrackMambaTopologyBoundaryFinal",
        )
        self.assertEqual(
            final["trainer"],
            "nnUNetTrainerCrackMambaFinal",
        )
        self.assertEqual(final["output_name"], "crackmamba_final")
        self.assertEqual(
            training_protocol("final"),
            {
                "train_cases": 128,
                "val_cases": 16,
                "epochs": 30,
                "batch_size": 1,
                "train_iterations_per_epoch": 16,
                "val_iterations_per_epoch": 4,
                "optimizer_updates": 480,
            },
        )
        final_train = build_train_command(project_root, profile="final")
        self.assertEqual(
            final_train[-1],
            "nnUNetTrainerCrackMambaFinal",
        )
        final_predict = build_predict_command(
            project_root,
            profile="final",
        )
        self.assertIn(
            "/project/output/crackmamba_final/nnunet_input",
            final_predict,
        )
        self.assertIn(
            "nnUNetTrainerCrackMambaFinal__nnUNetPlans__2d",
            " ".join(final_predict),
        )

        fold_dir = Path(tempfile.mkdtemp())
        try:
            for name in [
                "checkpoint_best.pth",
                "checkpoint_final.pth",
                "checkpoint_best_500.pth",
                "checkpoint_0.pth",
            ]:
                (fold_dir / name).write_bytes(b"checkpoint")
            removed = cleanup_redundant_checkpoints(fold_dir)
            self.assertEqual(
                removed,
                [
                    "checkpoint_0.pth",
                    "checkpoint_best_500.pth",
                    "checkpoint_final.pth",
                ],
            )
            self.assertTrue((fold_dir / "checkpoint_best.pth").exists())
        finally:
            for path in fold_dir.iterdir():
                path.unlink()
            fold_dir.rmdir()

        timing_path = Path(tempfile.mktemp(suffix=".json"))
        try:
            timing_path.write_text(
                json.dumps({"cases": 60, "elapsed_seconds": 12.0}),
                encoding="utf-8",
            )
            self.assertEqual(
                read_direct_prediction_timing(timing_path, expected_cases=60),
                12.0,
            )
        finally:
            timing_path.unlink(missing_ok=True)

    @unittest.skipUnless(
        importlib.util.find_spec("torch"),
        "PyTorch is required for CrackMamba output tests",
    )
    def test_selects_full_resolution_deep_supervision_output(self) -> None:
        import torch

        try:
            from scripts.predict_crackmamba_direct import select_main_output
        except ImportError as exc:
            self.fail(f"direct CrackMamba predictor is missing: {exc}")

        full = torch.zeros(1, 2, 32, 32)
        half = torch.ones(1, 2, 16, 16)

        selected = select_main_output([full, half])

        self.assertIs(selected, full)
        self.assertIs(select_main_output(full), full)

    def test_stages_and_finalizes_accepted_evaluation_case(self) -> None:
        try:
            from scripts.prepare_crackmamba_evaluation_pack import (
                finalize_predictions,
                stage_evaluation_inputs,
            )
        except ImportError as exc:
            self.fail(f"CrackMamba evaluation adapter is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pack_dir = root / "pack"
            case_id = "bridge_test_0001"
            self._write_pack(pack_dir, case_id)
            input_dir = root / "native_input"

            staged = stage_evaluation_inputs(
                pack_dir=pack_dir,
                input_dir=input_dir,
            )

            self.assertEqual(staged["cases"], 1)
            self.assertTrue((input_dir / f"{case_id}_0000.png").exists())
            native_dir = root / "native_predictions"
            native_dir.mkdir()
            native_mask = np.zeros((40, 48), dtype=np.uint8)
            native_mask[8:32, 22:25] = 1
            Image.fromarray(native_mask, mode="L").save(
                native_dir / f"{case_id}.png"
            )
            output_dir = root / "predictions"

            summary = finalize_predictions(
                pack_dir=pack_dir,
                native_prediction_dir=native_dir,
                output_dir=output_dir,
                elapsed_seconds=2.0,
                device="cuda",
                checkpoint_path=root / "checkpoint_best.pth",
                model_name="CrackMambaTopology",
                trainer_name="nnUNetTrainerCrackMambaTopology",
            )

            self.assertEqual(summary["cases"], 1)
            self.assertEqual(summary["model"], "CrackMambaTopology")
            self.assertEqual(
                summary["trainer"],
                "nnUNetTrainerCrackMambaTopology",
            )
            self.assertEqual(summary["milliseconds_per_case"], 2000.0)
            mask_path = output_dir / f"{case_id}_mask.png"
            overlay_path = output_dir / f"{case_id}_overlay.png"
            self.assertTrue(mask_path.exists())
            self.assertTrue(overlay_path.exists())
            with Image.open(mask_path) as mask:
                self.assertEqual(mask.mode, "L")
                self.assertEqual(mask.size, (48, 40))
                self.assertEqual(
                    set(np.unique(np.asarray(mask)).tolist()),
                    {0, 255},
                )
            saved = json.loads(
                (output_dir / "prediction_summary.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(saved["cases"], 1)

    @staticmethod
    def _write_pack(pack_dir: Path, case_id: str) -> None:
        image_dir = pack_dir / "images"
        mask_dir = pack_dir / "masks_draft"
        image_dir.mkdir(parents=True)
        mask_dir.mkdir()
        image = Image.new("RGB", (48, 40), color=(180, 180, 176))
        draw = ImageDraw.Draw(image)
        draw.line([(23, 8), (23, 31)], fill=(20, 20, 20), width=3)
        image.save(image_dir / f"{case_id}.png")
        mask = Image.new("L", (48, 40), color=0)
        draw = ImageDraw.Draw(mask)
        draw.line([(23, 8), (23, 31)], fill=255, width=3)
        mask.save(mask_dir / f"{case_id}.png")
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


if __name__ == "__main__":
    unittest.main()
