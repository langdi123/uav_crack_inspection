from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.generate_structure_pseudo_masks import generate_pseudo_masks
from scripts.import_sdnet2018_structure_dataset import import_sdnet2018_structure_dataset
from scripts.audit_structure_crack_dataset import audit_structure_crack_dataset, select_preview_rows
from scripts.prepare_structure_crack_nnunet_dataset import prepare_nnunet_dataset
from scripts.prepare_crackmamba_workspace import prepare_workspace
from scripts.install_crackmamba_smoke_trainer import install_smoke_trainer
from scripts.patch_crackmamba_local import patch_crackmamba_checkout


class StructureCrackDatasetPipelineTest(unittest.TestCase):
    def test_prepares_crackmamba_nnunet_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset = root / "data" / "datasets" / "structure_crack" / "nnunet" / "Dataset999_Tiny"
            (dataset / "imagesTr").mkdir(parents=True)
            (dataset / "labelsTr").mkdir()
            (dataset / "dataset.json").write_text('{"name": "Tiny"}\n', encoding="utf-8")
            workspace = root / "crackmamba_workspace"

            result = prepare_workspace(project_root=root, dataset_dir=dataset, workspace_dir=workspace)

            self.assertTrue((workspace / "nnUNet_raw" / "Dataset999_Tiny").exists())
            self.assertTrue((workspace / "nnUNet_preprocessed").is_dir())
            self.assertTrue((workspace / "nnUNet_results").is_dir())
            self.assertEqual(result["dataset_name"], "Dataset999_Tiny")
            self.assertEqual(result["nnUNet_raw"], str((workspace / "nnUNet_raw").resolve()))

    def test_prepares_crackmamba_workspace_with_real_copy_when_requested(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset = root / "data" / "datasets" / "structure_crack" / "nnunet" / "Dataset998_TinyCopy"
            (dataset / "imagesTr").mkdir(parents=True)
            (dataset / "dataset.json").write_text('{"name": "TinyCopy"}\n', encoding="utf-8")
            workspace = root / "crackmamba_workspace"

            prepare_workspace(project_root=root, dataset_dir=dataset, workspace_dir=workspace, link_mode="copy")

            raw_dataset = workspace / "nnUNet_raw" / "Dataset998_TinyCopy"
            self.assertTrue(raw_dataset.is_dir())
            self.assertFalse(raw_dataset.is_symlink())
            self.assertTrue((raw_dataset / "dataset.json").exists())

    def test_prepares_crackmamba_workspace_replaces_existing_copy(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset = root / "data" / "datasets" / "structure_crack" / "nnunet" / "Dataset997_TinyReplace"
            dataset.mkdir(parents=True)
            (dataset / "dataset.json").write_text('{"name": "new"}\n', encoding="utf-8")
            workspace = root / "crackmamba_workspace"
            stale_dataset = workspace / "nnUNet_raw" / "Dataset997_TinyReplace"
            stale_dataset.mkdir(parents=True)
            (stale_dataset / "stale.txt").write_text("old\n", encoding="utf-8")

            prepare_workspace(project_root=root, dataset_dir=dataset, workspace_dir=workspace, link_mode="copy")

            self.assertTrue((stale_dataset / "dataset.json").exists())
            self.assertFalse((stale_dataset / "stale.txt").exists())

    def test_installs_crackmamba_smoke_trainer_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            trainer_dir = root / "third_party" / "CrackMamba" / "nnunetv2" / "training" / "nnUNetTrainer"

            trainer_path = install_smoke_trainer(project_root=root, trainer_dir=trainer_dir)

            content = trainer_path.read_text(encoding="utf-8")
            self.assertIn("class nnUNetTrainerCrackMambaSmoke", content)
            self.assertIn("plans: dict", content)
            self.assertNotIn("*args", content)
            self.assertIn("base_trainer.GradScaler = lambda: None", content)
            self.assertIn("_original_grad_scaler", content)
            self.assertIn("finally:", content)
            self.assertIn("def build_network_architecture", content)
            self.assertIn("def perform_actual_validation", content)
            self.assertIn("use_pretrain=False", content)
            self.assertNotIn("summary(", content)
            self.assertIn("self.num_epochs = 1", content)
            self.assertIn("self.num_iterations_per_epoch = 1", content)
            self.assertIn("self.num_val_iterations_per_epoch = 1", content)

    def test_installs_crackmamba_tiny_smoke_trainer_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            trainer_dir = root / "third_party" / "CrackMamba" / "nnunetv2" / "training" / "nnUNetTrainer"

            install_smoke_trainer(project_root=root, trainer_dir=trainer_dir)

            trainer_path = trainer_dir / "nnUNetTrainerCrackMambaTinySmoke.py"
            self.assertTrue(trainer_path.exists())
            content = trainer_path.read_text(encoding="utf-8")
            self.assertIn("class nnUNetTrainerCrackMambaTinySmoke", content)
            self.assertIn("nnUNetTrainerCrackMambaSmoke", content)
            self.assertIn("self.batch_size = 1", content)
            self.assertIn("self.num_epochs = 1", content)
            self.assertIn("self.num_iterations_per_epoch = 1", content)
            self.assertIn("self.num_val_iterations_per_epoch = 1", content)

    def test_installs_crackmamba_thesis_short_trainer_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            trainer_dir = (
                root
                / "third_party"
                / "CrackMamba"
                / "nnunetv2"
                / "training"
                / "nnUNetTrainer"
            )

            install_smoke_trainer(project_root=root, trainer_dir=trainer_dir)

            trainer_path = (
                trainer_dir / "nnUNetTrainerCrackMambaThesisShort.py"
            )
            self.assertTrue(trainer_path.exists())
            content = trainer_path.read_text(encoding="utf-8")
            self.assertIn(
                "class nnUNetTrainerCrackMambaThesisShort",
                content,
            )
            self.assertIn("nnUNetTrainerCrackMambaTinySmoke", content)
            self.assertIn("self.batch_size = 1", content)
            self.assertIn("self.num_epochs = 20", content)
            self.assertIn("self.num_iterations_per_epoch = 8", content)
            self.assertIn("self.num_val_iterations_per_epoch = 2", content)
            self.assertIn("self.save_every = 100", content)
            self.assertIn("self.early_stop_epoch = 20", content)
            self.assertIn("case_identifiers[:64]", content)
            self.assertIn("case_identifiers[64:72]", content)
            self.assertIn("def do_split", content)
            self.assertIn("enable_deep_supervision=True", content)

    def test_installs_crackmamba_topology_trainer_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            trainer_dir = (
                root
                / "third_party"
                / "CrackMamba"
                / "nnunetv2"
                / "training"
                / "nnUNetTrainer"
            )

            install_smoke_trainer(project_root=root, trainer_dir=trainer_dir)

            trainer_path = (
                trainer_dir / "nnUNetTrainerCrackMambaTopology.py"
            )
            self.assertTrue(trainer_path.exists())
            content = trainer_path.read_text(encoding="utf-8")
            self.assertIn(
                "class nnUNetTrainerCrackMambaTopology",
                content,
            )
            self.assertIn(
                "nnUNetTrainerCrackMambaThesisShort",
                content,
            )
            self.assertIn("TopologyAwareLoss", content)
            self.assertIn("def _build_loss", content)
            self.assertIn("topology_weight=0.2", content)
            self.assertIn("iterations=5", content)

    def test_installs_crackmamba_topology_boundary_trainer_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            trainer_dir = (
                root
                / "third_party"
                / "CrackMamba"
                / "nnunetv2"
                / "training"
                / "nnUNetTrainer"
            )

            install_smoke_trainer(project_root=root, trainer_dir=trainer_dir)

            boundary_path = (
                trainer_dir / "nnUNetTrainerCrackMambaBoundary.py"
            )
            self.assertTrue(boundary_path.exists())
            boundary_content = boundary_path.read_text(encoding="utf-8")
            self.assertIn(
                "class nnUNetTrainerCrackMambaBoundary",
                boundary_content,
            )
            self.assertIn("BoundaryAwareLoss", boundary_content)
            self.assertIn("boundary_weight=0.1", boundary_content)
            trainer_path = (
                trainer_dir
                / "nnUNetTrainerCrackMambaTopologyBoundary.py"
            )
            self.assertTrue(trainer_path.exists())
            content = trainer_path.read_text(encoding="utf-8")
            self.assertIn(
                "class nnUNetTrainerCrackMambaTopologyBoundary",
                content,
            )
            self.assertIn(
                "nnUNetTrainerCrackMambaThesisShort",
                content,
            )
            self.assertIn("TopologyBoundaryAwareLoss", content)
            self.assertIn("topology_weight=0.2", content)
            self.assertIn("boundary_weight=0.1", content)
            self.assertIn("iterations=5", content)
            self.assertIn("boundary_tolerance=2", content)

    def test_installs_crackmamba_final_trainer_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            trainer_dir = (
                root
                / "third_party"
                / "CrackMamba"
                / "nnunetv2"
                / "training"
                / "nnUNetTrainer"
            )

            install_smoke_trainer(project_root=root, trainer_dir=trainer_dir)

            trainer_path = trainer_dir / "nnUNetTrainerCrackMambaFinal.py"
            self.assertTrue(trainer_path.exists())
            content = trainer_path.read_text(encoding="utf-8")
            self.assertIn(
                "class nnUNetTrainerCrackMambaFinal",
                content,
            )
            self.assertIn(
                "nnUNetTrainerCrackMambaTopologyBoundary",
                content,
            )
            self.assertIn("self.batch_size = 1", content)
            self.assertIn("self.num_epochs = 30", content)
            self.assertIn("self.num_iterations_per_epoch = 16", content)
            self.assertIn("self.num_val_iterations_per_epoch = 4", content)
            self.assertIn("self.early_stop_epoch = 30", content)
            self.assertIn("len(case_identifiers) < 144", content)
            self.assertIn("case_identifiers[:128]", content)
            self.assertIn("case_identifiers[128:144]", content)
            self.assertIn(
                "128 train / 16 validation",
                content,
            )

    def test_patches_crackmamba_training_entry_without_forcing_gpu_one(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            run_training = root / "third_party" / "CrackMamba" / "nnunetv2" / "run" / "run_training.py"
            trainer = root / "third_party" / "CrackMamba" / "nnunetv2" / "training" / "nnUNetTrainer" / "nnUNetTrainer.py"
            preprocessor = root / "third_party" / "CrackMamba" / "nnunetv2" / "preprocessing" / "preprocessors" / "default_preprocessor.py"
            run_training.parent.mkdir(parents=True)
            trainer.parent.mkdir(parents=True)
            preprocessor.parent.mkdir(parents=True)
            run_training.write_text(
                "import os\n"
                "os.environ['CUDA_VISIBLE_DEVICES'] = '1'\n"
                "import torch.cuda\n",
                encoding="utf-8",
            )
            trainer.write_text("# no predictor import in this fixture\n", encoding="utf-8")
            preprocessor.write_text("# no channel fallback in this fixture\n", encoding="utf-8")

            patched = patch_crackmamba_checkout(project_root=root)

            content = run_training.read_text(encoding="utf-8")
            self.assertTrue(patched)
            self.assertNotIn("CUDA_VISIBLE_DEVICES'] = '1'", content)
            self.assertIn("Do not override CUDA_VISIBLE_DEVICES", content)

    def test_patches_crackmamba_training_entry_with_lazy_predictor_import(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            run_entry = root / "third_party" / "CrackMamba" / "nnunetv2" / "run" / "run_training.py"
            run_training = root / "third_party" / "CrackMamba" / "nnunetv2" / "training" / "nnUNetTrainer" / "nnUNetTrainer.py"
            preprocessor = root / "third_party" / "CrackMamba" / "nnunetv2" / "preprocessing" / "preprocessors" / "default_preprocessor.py"
            run_entry.parent.mkdir(parents=True)
            run_entry.write_text("import os\n", encoding="utf-8")
            run_training.parent.mkdir(parents=True)
            preprocessor.parent.mkdir(parents=True)
            run_training.write_text(
                "from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor\n"
                "    def perform_actual_validation(self):\n"
                "        predictor = nnUNetPredictor(tile_step_size=0.5)\n",
                encoding="utf-8",
            )
            preprocessor.write_text("# no channel fallback in this fixture\n", encoding="utf-8")

            patched = patch_crackmamba_checkout(
                project_root=root,
                run_training_path=run_entry,
                trainer_path=run_training,
            )

            content = run_training.read_text(encoding="utf-8")
            self.assertTrue(patched)
            self.assertNotEqual(
                content.splitlines()[0],
                "from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor",
            )
            self.assertIn("nnUNetPredictor = None", content)
            self.assertIn("global nnUNetPredictor", content)
            self.assertIn("from nnunetv2.inference import predict_from_raw_data as _predict_from_raw_data", content)

    def test_patches_crackmamba_preprocessor_channel_property_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            run_entry = root / "third_party" / "CrackMamba" / "nnunetv2" / "run" / "run_training.py"
            trainer = root / "third_party" / "CrackMamba" / "nnunetv2" / "training" / "nnUNetTrainer" / "nnUNetTrainer.py"
            preprocessor = root / "third_party" / "CrackMamba" / "nnunetv2" / "preprocessing" / "preprocessors" / "default_preprocessor.py"
            run_entry.parent.mkdir(parents=True)
            trainer.parent.mkdir(parents=True)
            preprocessor.parent.mkdir(parents=True)
            run_entry.write_text("import os\n", encoding="utf-8")
            trainer.write_text("# no predictor import in this fixture\n", encoding="utf-8")
            preprocessor.write_text(
                "intensityproperties=foreground_intensity_properties_per_channel[str(c)])\n",
                encoding="utf-8",
            )

            patched = patch_crackmamba_checkout(
                project_root=root,
                run_training_path=run_entry,
                trainer_path=trainer,
                preprocessor_path=preprocessor,
            )

            content = preprocessor.read_text(encoding="utf-8")
            self.assertTrue(patched)
            self.assertIn('foreground_intensity_properties_per_channel.get(str(c), foreground_intensity_properties_per_channel["0"])', content)

    def test_patches_crackmamba_predictor_for_trusted_checkpoint_loading(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            base = root / "third_party" / "CrackMamba" / "nnunetv2"
            run_entry = base / "run" / "run_training.py"
            trainer = (
                base
                / "training"
                / "nnUNetTrainer"
                / "nnUNetTrainer.py"
            )
            preprocessor = (
                base
                / "preprocessing"
                / "preprocessors"
                / "default_preprocessor.py"
            )
            predictor = base / "inference" / "predict_from_raw_data.py"
            for path in [run_entry, trainer, preprocessor, predictor]:
                path.parent.mkdir(parents=True, exist_ok=True)
            run_entry.write_text("import os\n", encoding="utf-8")
            trainer.write_text("# trainer fixture\n", encoding="utf-8")
            preprocessor.write_text("# preprocessor fixture\n", encoding="utf-8")
            predictor.write_text(
                "checkpoint = torch.load(path,\n"
                "                        map_location=torch.device('cpu'))\n"
                "        prediction = self.network(x)\n"
                "                prediction += torch.flip("
                "self.network(torch.flip(x, (*axes,))), (*axes,))\n",
                encoding="utf-8",
            )

            patched = patch_crackmamba_checkout(
                project_root=root,
                run_training_path=run_entry,
                trainer_path=trainer,
                preprocessor_path=preprocessor,
                predictor_path=predictor,
            )

            content = predictor.read_text(encoding="utf-8")
            self.assertTrue(patched)
            self.assertIn("weights_only=False", content)
            self.assertIn(
                "if isinstance(prediction, (list, tuple))",
                content,
            )
            self.assertIn(
                "mirrored_prediction = self.network",
                content,
            )

    def test_imports_sdnet2018_structure_domains_and_balanced_sample_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            downloads_root = root / "data" / "downloads" / "SDNET2018"
            manifest_dir = root / "data" / "datasets" / "structure_crack" / "manifests"
            for relative_dir in ["D/CD", "D/UD", "W/CW", "W/UW", "P/CP", "P/UP"]:
                for index in range(3):
                    self._write_sample_image(downloads_root / relative_dir / f"{index:03d}.jpg")

            summary = import_sdnet2018_structure_dataset(
                project_root=root,
                sdnet_root=downloads_root,
                manifest_dir=manifest_dir,
                sample_per_class=2,
                seed=7,
            )

            self.assertEqual(summary["full_count"], 12)
            self.assertEqual(summary["sample_count"], 8)
            self.assertEqual(summary["excluded_count"], 6)
            full_manifest = manifest_dir / "sdnet2018_structure_manifest.csv"
            sample_manifest = manifest_dir / "sdnet2018_structure_sample_manifest.csv"
            self.assertTrue(full_manifest.exists())
            self.assertTrue(sample_manifest.exists())

            with full_manifest.open("r", newline="", encoding="utf-8") as file:
                full_rows = list(csv.DictReader(file))
            self.assertEqual({row["source_class"] for row in full_rows}, {"D/CD", "D/UD", "W/CW", "W/UW"})
            self.assertEqual({row["domain"] for row in full_rows}, {"bridge_deck", "wall_concrete"})
            self.assertEqual({row["label"] for row in full_rows}, {"crack", "no_crack"})

            with sample_manifest.open("r", newline="", encoding="utf-8") as file:
                sample_rows = list(csv.DictReader(file))
            sample_counts: dict[str, int] = {}
            for row in sample_rows:
                sample_counts[row["source_class"]] = sample_counts.get(row["source_class"], 0) + 1
            self.assertEqual(sample_counts, {"D/CD": 2, "D/UD": 2, "W/CW": 2, "W/UW": 2})
            self.assertTrue(all(row["split"] in {"train", "val", "test"} for row in sample_rows))

    def test_generates_pseudo_masks_and_manifest_for_structural_seed_images(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset_root = root / "data" / "datasets" / "structure_crack"
            image_path = dataset_root / "raw" / "bridge_crack" / "sample_bridge_crack.jpg"
            split_manifest = dataset_root / "manifests" / "structural_seed_splits.csv"
            segmentation_root = dataset_root / "segmentation"
            self._write_sample_image(image_path)
            self._write_split_manifest(split_manifest, image_path.relative_to(root), split="train")

            rows = generate_pseudo_masks(
                project_root=root,
                dataset_root=dataset_root,
                split_manifest=split_manifest,
                output_root=segmentation_root,
                max_image_side=256,
            )

            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["split"], "train")
            self.assertEqual(row["domain"], "bridge_crack")
            self.assertTrue((root / row["image_path"]).exists())
            self.assertTrue((root / row["mask_path"]).exists())
            self.assertTrue((root / row["skeleton_path"]).exists())
            self.assertTrue((root / row["overlay_path"]).exists())
            self.assertGreater(int(row["mask_area_px"]), 0)
            manifest_path = segmentation_root / "manifests" / "structure_segmentation_manifest.csv"
            self.assertTrue(manifest_path.exists())
            with manifest_path.open("r", newline="", encoding="utf-8") as file:
                manifest_rows = list(csv.DictReader(file))
            self.assertEqual(manifest_rows[0]["mask_type"], "pseudo_traditional")

    def test_pseudo_mask_generation_can_filter_to_crack_labeled_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset_root = root / "data" / "datasets" / "structure_crack"
            crack_image = dataset_root / "raw" / "bridge_crack" / "crack.jpg"
            no_crack_image = dataset_root / "raw" / "bridge_crack" / "no_crack.jpg"
            split_manifest = dataset_root / "manifests" / "sample.csv"
            output_root = dataset_root / "segmentation_sdnet2018_sample"
            self._write_sample_image(crack_image)
            self._write_sample_image(no_crack_image)
            split_manifest.parent.mkdir(parents=True, exist_ok=True)
            with split_manifest.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=["path", "label", "domain", "split", "source"])
                writer.writeheader()
                writer.writerow(
                    {
                        "path": str(crack_image.relative_to(root)),
                        "label": "crack",
                        "domain": "bridge_deck",
                        "split": "train",
                        "source": "unit_test",
                    }
                )
                writer.writerow(
                    {
                        "path": str(no_crack_image.relative_to(root)),
                        "label": "no_crack",
                        "domain": "bridge_deck",
                        "split": "train",
                        "source": "unit_test",
                    }
                )

            rows = generate_pseudo_masks(
                project_root=root,
                dataset_root=dataset_root,
                split_manifest=split_manifest,
                output_root=output_root,
                max_image_side=256,
                include_labels={"crack"},
            )

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["label"], "crack")
            self.assertTrue((root / rows[0]["mask_path"]).exists())

    def test_pseudo_mask_generation_accepts_project_relative_output_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset_root = root / "data" / "datasets" / "structure_crack"
            image_path = dataset_root / "raw" / "bridge_crack" / "crack.jpg"
            split_manifest = dataset_root / "manifests" / "sample.csv"
            self._write_sample_image(image_path)
            self._write_split_manifest(split_manifest, image_path.relative_to(root), split="train")

            rows = generate_pseudo_masks(
                project_root=root,
                dataset_root=Path("data/datasets/structure_crack"),
                split_manifest=split_manifest.relative_to(root),
                output_root=Path("data/datasets/structure_crack/segmentation_relative_test"),
                max_image_side=256,
            )

            self.assertEqual(len(rows), 1)
            self.assertTrue((root / rows[0]["mask_path"]).exists())
            self.assertFalse(Path(rows[0]["mask_path"]).is_absolute())

    def test_prepares_nnunet_dataset_from_pseudo_mask_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset_root = root / "data" / "datasets" / "structure_crack"
            image_path = dataset_root / "segmentation" / "images" / "train" / "bridge_crack" / "sample.png"
            mask_path = dataset_root / "segmentation" / "masks_pseudo" / "train" / "bridge_crack" / "sample.png"
            manifest_path = dataset_root / "segmentation" / "manifests" / "structure_segmentation_manifest.csv"
            nnunet_root = dataset_root / "nnunet" / "Dataset501_StructureCrack"
            self._write_sample_image(image_path)
            self._write_mask(mask_path)
            manifest_path.parent.mkdir(parents=True, exist_ok=True)
            with manifest_path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "case_id",
                        "split",
                        "domain",
                        "image_path",
                        "mask_path",
                        "skeleton_path",
                        "overlay_path",
                        "mask_type",
                        "mask_area_px",
                        "length_px",
                        "average_width_px",
                        "max_width_px",
                        "component_count",
                        "severity_level",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "case_id": "bridge_crack_0001",
                        "split": "train",
                        "domain": "bridge_crack",
                        "image_path": str(image_path.relative_to(root)),
                        "mask_path": str(mask_path.relative_to(root)),
                        "skeleton_path": "",
                        "overlay_path": "",
                        "mask_type": "pseudo_traditional",
                        "mask_area_px": "4",
                        "length_px": "2",
                        "average_width_px": "2.0",
                        "max_width_px": "2",
                        "component_count": "1",
                        "severity_level": "轻度",
                    }
                )

            summary = prepare_nnunet_dataset(
                project_root=root,
                manifest_path=manifest_path,
                output_root=nnunet_root,
                dataset_id=501,
                dataset_name="StructureCrack",
            )

            self.assertEqual(summary["train"], 1)
            output_image = nnunet_root / "imagesTr" / "bridge_crack_0001_0000.png"
            self.assertTrue(output_image.exists())
            with Image.open(output_image) as image:
                self.assertEqual(image.mode, "RGB")
            self.assertTrue((nnunet_root / "labelsTr" / "bridge_crack_0001.png").exists())
            dataset_json = json.loads((nnunet_root / "dataset.json").read_text(encoding="utf-8"))
            self.assertEqual(dataset_json["name"], "StructureCrack")
            self.assertEqual(dataset_json["channel_names"], {"0": "red", "1": "green", "2": "blue"})
            self.assertEqual(dataset_json["labels"], {"background": 0, "crack": 1})
            self.assertEqual(dataset_json["numTraining"], 1)

    def test_audits_structure_crack_dataset_and_writes_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset_root = root / "data" / "datasets" / "structure_crack"
            sample_manifest = dataset_root / "manifests" / "sdnet2018_structure_sample_manifest.csv"
            segmentation_manifest = dataset_root / "segmentation_sdnet2018_sample" / "manifests" / "structure_segmentation_manifest.csv"
            output_root = root / "output" / "dataset_audit"

            image_path = dataset_root / "segmentation_sdnet2018_sample" / "images" / "train" / "bridge_deck" / "sample.png"
            mask_path = dataset_root / "segmentation_sdnet2018_sample" / "masks_pseudo" / "train" / "bridge_deck" / "sample.png"
            overlay_path = dataset_root / "segmentation_sdnet2018_sample" / "overlays" / "train" / "bridge_deck" / "sample.png"
            self._write_sample_image(image_path)
            self._write_mask(mask_path)
            self._write_sample_image(overlay_path)

            sample_manifest.parent.mkdir(parents=True, exist_ok=True)
            with sample_manifest.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=["case_id", "path", "dataset", "source_class", "domain", "label", "split", "source", "use_for_project", "note"],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "case_id": "sdnet2018_d_cd_0001",
                        "path": str(image_path.relative_to(root)),
                        "dataset": "SDNET2018",
                        "source_class": "D/CD",
                        "domain": "bridge_deck",
                        "label": "crack",
                        "split": "train",
                        "source": "unit_test",
                        "use_for_project": "yes",
                        "note": "structure_direction",
                    }
                )

            segmentation_manifest.parent.mkdir(parents=True, exist_ok=True)
            with segmentation_manifest.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "case_id",
                        "split",
                        "domain",
                        "label",
                        "image_path",
                        "mask_path",
                        "skeleton_path",
                        "overlay_path",
                        "mask_type",
                        "mask_area_px",
                        "length_px",
                        "average_width_px",
                        "max_width_px",
                        "component_count",
                        "severity_level",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "case_id": "sdnet2018_d_cd_0001",
                        "split": "train",
                        "domain": "bridge_deck",
                        "label": "crack",
                        "image_path": str(image_path.relative_to(root)),
                        "mask_path": str(mask_path.relative_to(root)),
                        "skeleton_path": "",
                        "overlay_path": str(overlay_path.relative_to(root)),
                        "mask_type": "pseudo_traditional",
                        "mask_area_px": "10",
                        "length_px": "5",
                        "average_width_px": "2.0",
                        "max_width_px": "3",
                        "component_count": "1",
                        "severity_level": "轻度",
                    }
                )

            summary = audit_structure_crack_dataset(
                project_root=root,
                sample_manifest=sample_manifest,
                segmentation_manifest=segmentation_manifest,
                output_root=output_root,
                preview_limit=1,
            )

            self.assertEqual(summary["sample_rows"], 1)
            self.assertEqual(summary["pseudo_mask_rows"], 1)
            self.assertEqual(summary["missing_files"], 0)
            self.assertTrue((output_root / "structure_crack_dataset_audit.md").exists())
            self.assertTrue((output_root / "structure_crack_dataset_audit.csv").exists())
            self.assertTrue((output_root / "preview_overlays.png").exists())
            report = (output_root / "structure_crack_dataset_audit.md").read_text(encoding="utf-8")
            self.assertIn("SDNET2018 结构裂缝样本体检", report)
            self.assertIn("伪标签，不是人工真值", report)

    def test_preview_selection_balances_domain_and_split(self) -> None:
        rows = [
            {"case_id": "a1", "split": "train", "domain": "bridge_deck", "overlay_path": "a1.png"},
            {"case_id": "a2", "split": "train", "domain": "bridge_deck", "overlay_path": "a2.png"},
            {"case_id": "b1", "split": "train", "domain": "wall_concrete", "overlay_path": "b1.png"},
            {"case_id": "c1", "split": "val", "domain": "bridge_deck", "overlay_path": "c1.png"},
        ]

        selected = select_preview_rows(rows, limit=3)

        self.assertEqual([row["case_id"] for row in selected], ["a1", "c1", "b1"])

    @staticmethod
    def _write_sample_image(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new("RGB", (96, 64), color=(190, 190, 184))
        draw = ImageDraw.Draw(image)
        draw.line([(10, 8), (35, 30), (70, 54)], fill=(18, 18, 18), width=5)
        image.save(path)

    @staticmethod
    def _write_mask(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        mask = Image.new("L", (96, 64), color=0)
        draw = ImageDraw.Draw(mask)
        draw.line([(10, 8), (35, 30), (70, 54)], fill=1, width=3)
        mask.save(path)

    @staticmethod
    def _write_split_manifest(path: Path, image_relative_path: Path, split: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=["path", "label", "domain", "split", "source"])
            writer.writeheader()
            writer.writerow(
                {
                    "path": str(image_relative_path),
                    "label": "crack",
                    "domain": "bridge_crack",
                    "split": split,
                    "source": "unit_test",
                }
            )


if __name__ == "__main__":
    unittest.main()
