from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


class HumanGroundTruthPipelineTest(unittest.TestCase):
    def test_prepares_annotation_pack_and_preserves_drafts(self) -> None:
        try:
            from scripts.prepare_human_ground_truth_pack import prepare_annotation_pack
        except ImportError as exc:
            self.fail(f"annotation-pack feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset = root / "Dataset502_Tiny"
            image_dir = dataset / "imagesTs"
            label_dir = dataset / "labelsTs"
            image_dir.mkdir(parents=True)
            label_dir.mkdir()
            case_id = "bridge_deck_test_0001"
            self._write_rgb(image_dir / f"{case_id}_0000.png")
            self._write_binary_mask(label_dir / f"{case_id}.png")
            self._write_case_manifest(dataset / "case_manifest.csv", case_id)
            pack_dir = root / "human_ground_truth"

            summary = prepare_annotation_pack(
                project_root=root,
                dataset_dir=dataset,
                output_dir=pack_dir,
            )

            self.assertEqual(summary["cases"], 1)
            self.assertEqual(summary["pending"], 1)
            self.assertEqual(summary.get("ai_reviewed"), 0)
            self.assertEqual(summary["human_spot_checked"], 0)
            expected = [
                pack_dir / "images" / f"{case_id}.png",
                pack_dir / "pseudo_masks" / f"{case_id}.png",
                pack_dir / "reference_overlays" / f"{case_id}.png",
                pack_dir / "masks_draft" / f"{case_id}.png",
                pack_dir / "annotation_manifest.csv",
                pack_dir / "README.md",
            ]
            self.assertTrue(all(path.exists() for path in expected))
            rows = self._read_csv(pack_dir / "annotation_manifest.csv")
            self.assertEqual(rows[0]["annotation_status"], "pending")
            self.assertEqual(rows[0]["mask_source"], "pseudo_copy_pending_human_review")

            draft_path = pack_dir / "masks_draft" / f"{case_id}.png"
            Image.new("L", (8, 8), color=0).save(draft_path)
            prepare_annotation_pack(
                project_root=root,
                dataset_dir=dataset,
                output_dir=pack_dir,
            )

            with Image.open(draft_path) as preserved:
                self.assertEqual(preserved.getpixel((3, 3)), 0)

    def test_preparation_normalizes_nnunet_zero_one_labels_to_zero_255(self) -> None:
        from scripts.prepare_human_ground_truth_pack import prepare_annotation_pack

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            dataset = root / "Dataset502_Tiny"
            (dataset / "imagesTs").mkdir(parents=True)
            (dataset / "labelsTs").mkdir()
            case_id = "bridge_deck_test_0001"
            self._write_rgb(dataset / "imagesTs" / f"{case_id}_0000.png")
            mask = Image.new("L", (8, 8), color=0)
            mask.putpixel((3, 3), 1)
            mask.save(dataset / "labelsTs" / f"{case_id}.png")
            self._write_case_manifest(dataset / "case_manifest.csv", case_id)
            pack_dir = root / "human_ground_truth"

            prepare_annotation_pack(
                project_root=root,
                dataset_dir=dataset,
                output_dir=pack_dir,
            )

            for path in [
                pack_dir / "pseudo_masks" / f"{case_id}.png",
                pack_dir / "masks_draft" / f"{case_id}.png",
            ]:
                with Image.open(path) as prepared:
                    self.assertEqual(
                        set(np.unique(np.asarray(prepared)).tolist()),
                        {0, 255},
                    )

    def test_audit_reports_valid_pending_pack_as_incomplete(self) -> None:
        try:
            from scripts.audit_human_ground_truth import audit_annotation_pack
        except ImportError as exc:
            self.fail(f"annotation-audit feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            pack_dir, _ = self._prepare_tiny_pack(Path(temp_dir))

            summary = audit_annotation_pack(pack_dir, expected_cases=1)

            self.assertEqual(summary["valid_cases"], 1)
            self.assertEqual(summary["pending"], 1)
            self.assertEqual(summary["verified"], 0)
            self.assertFalse(summary["formal_ready"])
            self.assertTrue((pack_dir / "audit" / "annotation_audit.csv").exists())
            self.assertTrue((pack_dir / "audit" / "annotation_audit.json").exists())
            self.assertTrue((pack_dir / "audit" / "annotation_audit.md").exists())

    def test_audit_accepts_ai_reviewed_mask_without_formal_ready(self) -> None:
        from scripts.audit_human_ground_truth import audit_annotation_pack

        with tempfile.TemporaryDirectory() as temp_dir:
            pack_dir, case_id = self._prepare_tiny_pack(Path(temp_dir))
            self._set_annotation_status(pack_dir, case_id, "ai_reviewed")

            summary = audit_annotation_pack(pack_dir, expected_cases=1)

            self.assertEqual(summary["valid_cases"], 1)
            self.assertEqual(summary["ai_reviewed"], 1)
            self.assertEqual(summary["verified"], 0)
            self.assertFalse(summary["formal_ready"])

    def test_human_spot_checked_pack_is_evaluation_ready_not_formal_ready(self) -> None:
        from scripts.audit_human_ground_truth import audit_annotation_pack

        with tempfile.TemporaryDirectory() as temp_dir:
            pack_dir, case_id = self._prepare_tiny_pack(Path(temp_dir))
            self._set_annotation_status(
                pack_dir,
                case_id,
                "human_spot_checked",
            )

            summary = audit_annotation_pack(pack_dir, expected_cases=1)

            self.assertEqual(summary["valid_cases"], 1)
            self.assertEqual(summary["human_spot_checked"], 1)
            self.assertTrue(summary["evaluation_ready"])
            self.assertFalse(summary["formal_ready"])

    def test_audit_rejects_verified_nonbinary_mask(self) -> None:
        try:
            from scripts.audit_human_ground_truth import audit_annotation_pack
        except ImportError as exc:
            self.fail(f"annotation-audit feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            pack_dir, case_id = self._prepare_tiny_pack(Path(temp_dir))
            self._set_annotation_status(pack_dir, case_id, "verified")
            Image.new("L", (8, 8), color=128).save(
                pack_dir / "masks_draft" / f"{case_id}.png"
            )

            summary = audit_annotation_pack(pack_dir, expected_cases=1)

            self.assertEqual(summary["invalid_cases"], 1)
            rows = self._read_csv(pack_dir / "audit" / "annotation_audit.csv")
            self.assertIn("non_binary_mask", rows[0]["issues"])
            self.assertFalse(summary["formal_ready"])

    def test_audit_rejects_mask_size_mismatch(self) -> None:
        try:
            from scripts.audit_human_ground_truth import audit_annotation_pack
        except ImportError as exc:
            self.fail(f"annotation-audit feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            pack_dir, case_id = self._prepare_tiny_pack(Path(temp_dir))
            Image.new("L", (4, 4), color=255).save(
                pack_dir / "masks_draft" / f"{case_id}.png"
            )

            summary = audit_annotation_pack(pack_dir, expected_cases=1)

            self.assertEqual(summary["invalid_cases"], 1)
            rows = self._read_csv(pack_dir / "audit" / "annotation_audit.csv")
            self.assertIn("size_mismatch", rows[0]["issues"])

    def test_segmentation_metrics_are_one_for_identical_masks(self) -> None:
        compute = self._metric_function()
        target = np.zeros((9, 9), dtype=bool)
        target[2:7, 4] = True

        metrics = compute(target, target, boundary_tolerance_px=1)

        self.assertEqual(metrics.dice, 1.0)
        self.assertEqual(metrics.f1, 1.0)
        self.assertEqual(metrics.iou, 1.0)
        self.assertEqual(metrics.mean_iou, 1.0)
        self.assertEqual(metrics.precision, 1.0)
        self.assertEqual(metrics.recall, 1.0)
        self.assertEqual(metrics.cldice, 1.0)
        self.assertEqual(metrics.boundary_f1, 1.0)
        self.assertEqual(metrics.connectivity_score, 1.0)
        self.assertEqual(metrics.crack_completeness, 1.0)

    def test_segmentation_metrics_are_zero_for_disjoint_masks(self) -> None:
        compute = self._metric_function()
        target = np.zeros((9, 9), dtype=bool)
        prediction = np.zeros((9, 9), dtype=bool)
        target[1:4, 1] = True
        prediction[5:8, 7] = True

        metrics = compute(prediction, target, boundary_tolerance_px=1)

        self.assertEqual(metrics.dice, 0.0)
        self.assertEqual(metrics.f1, 0.0)
        self.assertEqual(metrics.iou, 0.0)
        self.assertEqual(metrics.precision, 0.0)
        self.assertEqual(metrics.recall, 0.0)
        self.assertEqual(metrics.cldice, 0.0)
        self.assertEqual(metrics.boundary_f1, 0.0)
        self.assertEqual(metrics.crack_completeness, 0.0)

    def test_boundary_f1_accepts_one_pixel_shift_with_tolerance(self) -> None:
        compute = self._metric_function()
        target = np.zeros((9, 9), dtype=bool)
        prediction = np.zeros((9, 9), dtype=bool)
        target[2:7, 4] = True
        prediction[2:7, 5] = True

        metrics = compute(prediction, target, boundary_tolerance_px=1)

        self.assertEqual(metrics.dice, 0.0)
        self.assertEqual(metrics.boundary_f1, 1.0)
    def test_crack_completeness_penalizes_spurious_centerline(self) -> None:
        compute = self._metric_function()
        target = np.zeros((15, 15), dtype=bool)
        prediction = np.zeros((15, 15), dtype=bool)
        target[2:13, 7] = True
        prediction[2:13, 7] = True
        prediction[2, 1:6] = True

        metrics = compute(prediction, target, boundary_tolerance_px=1)

        self.assertEqual(metrics.recall, 1.0)
        self.assertLess(metrics.crack_completeness, 1.0)


    def test_connectivity_score_penalizes_fragmented_prediction(self) -> None:
        compute = self._metric_function()
        target = np.zeros((7, 11), dtype=bool)
        prediction = np.zeros((7, 11), dtype=bool)
        target[3, 1:10] = True
        prediction[3, 1:5] = True
        prediction[3, 6:10] = True

        metrics = compute(prediction, target)

        self.assertEqual(metrics.target_component_count, 1)
        self.assertEqual(metrics.prediction_component_count, 2)
        self.assertEqual(metrics.component_count_error, 1)
        self.assertEqual(metrics.connectivity_score, 0.5)

    def test_empty_masks_score_as_agreement(self) -> None:
        compute = self._metric_function()
        empty = np.zeros((5, 5), dtype=bool)

        metrics = compute(empty, empty)

        self.assertEqual(metrics.dice, 1.0)
        self.assertEqual(metrics.f1, 1.0)
        self.assertEqual(metrics.iou, 1.0)
        self.assertEqual(metrics.mean_iou, 1.0)
        self.assertEqual(metrics.cldice, 1.0)
        self.assertEqual(metrics.boundary_f1, 1.0)
        self.assertEqual(metrics.crack_completeness, 1.0)

    def test_evaluation_uses_only_verified_annotations(self) -> None:
        try:
            from scripts.evaluate_segmentation_predictions import (
                evaluate_predictions,
            )
        except ImportError as exc:
            self.fail(f"prediction-evaluation feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            case_ids = ["bridge_deck_test_0001", "bridge_deck_test_0002"]
            pack_dir = self._prepare_pack_with_cases(root, case_ids)
            self._set_annotation_status(pack_dir, case_ids[0], "verified")
            prediction_dir = root / "predictions"
            prediction_dir.mkdir()
            self._write_binary_mask(
                prediction_dir / f"{case_ids[0]}_mask.png"
            )
            output_dir = root / "evaluation"

            summary = evaluate_predictions(
                pack_dir=pack_dir,
                prediction_dir=prediction_dir,
                output_dir=output_dir,
                source_model="UnitTestModel",
                strict=True,
            )

            self.assertEqual(summary["verified_cases"], 1)
            self.assertEqual(summary["evaluated_cases"], 1)
            self.assertEqual(summary["missing_predictions"], 0)
            self.assertEqual(summary["macro"]["dice"], 1.0)
            self.assertEqual(
                summary["worst_cases"],
                [
                    {
                        "case_id": case_ids[0],
                        "dice": 1.0,
                        "iou": 1.0,
                        "cldice": 1.0,
                        "boundary_f1": 1.0,
                    }
                ],
            )
            rows = self._read_csv(output_dir / "per_case_metrics.csv")
            self.assertEqual([row["case_id"] for row in rows], [case_ids[0]])
            self.assertTrue((output_dir / "summary.json").exists())
            self.assertTrue((output_dir / "summary.md").exists())

    def test_strict_evaluation_rejects_missing_verified_prediction(self) -> None:
        try:
            from scripts.evaluate_segmentation_predictions import (
                evaluate_predictions,
            )
        except ImportError as exc:
            self.fail(f"prediction-evaluation feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pack_dir, case_id = self._prepare_tiny_pack(root)
            self._set_annotation_status(pack_dir, case_id, "verified")
            prediction_dir = root / "predictions"
            prediction_dir.mkdir()

            with self.assertRaises(FileNotFoundError):
                evaluate_predictions(
                    pack_dir=pack_dir,
                    prediction_dir=prediction_dir,
                    output_dir=root / "evaluation",
                    source_model="UnitTestModel",
                    strict=True,
                )

    def test_evaluation_accepts_human_spot_checked_weak_labels(self) -> None:
        from scripts.evaluate_segmentation_predictions import evaluate_predictions

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pack_dir, case_id = self._prepare_tiny_pack(root)
            self._set_annotation_status(
                pack_dir,
                case_id,
                "human_spot_checked",
            )
            prediction_dir = root / "predictions"
            prediction_dir.mkdir()
            self._write_binary_mask(prediction_dir / f"{case_id}_mask.png")

            summary = evaluate_predictions(
                pack_dir=pack_dir,
                prediction_dir=prediction_dir,
                output_dir=root / "evaluation",
                source_model="UnitTestModel",
                strict=True,
            )

            self.assertEqual(summary["accepted_cases"], 1)
            self.assertEqual(
                summary["label_quality"],
                "human_spot_checked_ai_refined_weak_labels",
            )

    def test_generates_paginated_annotation_review_sheets(self) -> None:
        try:
            from scripts.generate_annotation_review_sheets import (
                generate_review_sheets,
            )
        except ImportError as exc:
            self.fail(f"annotation-review-sheet feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pack_dir = self._prepare_pack_with_cases(
                root,
                ["bridge_deck_test_0001", "bridge_deck_test_0002"],
            )

            summary = generate_review_sheets(
                pack_dir=pack_dir,
                output_dir=pack_dir / "review_sheets",
                cases_per_sheet=1,
            )

            self.assertEqual(summary["cases"], 2)
            self.assertEqual(summary["sheets"], 2)
            self.assertTrue((pack_dir / "review_sheets" / "review_01.png").exists())
            self.assertTrue((pack_dir / "review_sheets" / "review_02.png").exists())
            self.assertTrue((pack_dir / "review_sheets" / "review_index.csv").exists())

    def test_updates_pending_annotations_to_ai_reviewed(self) -> None:
        try:
            from scripts.update_annotation_status import update_annotation_status
        except ImportError as exc:
            self.fail(f"annotation-status feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pack_dir = self._prepare_pack_with_cases(
                root,
                ["bridge_deck_test_0001", "bridge_deck_test_0002"],
            )

            summary = update_annotation_status(
                pack_dir=pack_dir,
                status="ai_reviewed",
                annotator="Codex-AI",
                only_from="pending",
            )

            self.assertEqual(summary["updated"], 2)
            rows = self._read_csv(pack_dir / "annotation_manifest.csv")
            self.assertEqual(
                {row["annotation_status"] for row in rows},
                {"ai_reviewed"},
            )
            self.assertEqual({row["annotator"] for row in rows}, {"Codex-AI"})
            self.assertEqual(
                {row["mask_source"] for row in rows},
                {"ai_refined_weak_mask_reviewed"},
            )

    def test_high_recall_refinement_extends_seed_along_dark_line(self) -> None:
        try:
            from src.evaluation.weak_mask_refinement import (
                WeakMaskRefinementConfig,
                refine_weak_mask,
            )
        except ImportError as exc:
            self.fail(f"weak-mask-refinement feature is missing: {exc}")

        gray = np.full((31, 31), 210, dtype=np.uint8)
        gray[15, 3:28] = 45
        seed = np.zeros_like(gray, dtype=bool)
        seed[15, 13:18] = True

        refined = refine_weak_mask(
            gray,
            seed,
            WeakMaskRefinementConfig(
                response_percentile=45.0,
                dark_percentile=72.0,
            ),
        )

        self.assertGreater(np.count_nonzero(refined), np.count_nonzero(seed))
        self.assertTrue(refined[15, 5])
        self.assertTrue(refined[15, 25])

    def test_high_recall_refinement_does_not_grow_on_uniform_background(self) -> None:
        try:
            from src.evaluation.weak_mask_refinement import refine_weak_mask
        except ImportError as exc:
            self.fail(f"weak-mask-refinement feature is missing: {exc}")

        gray = np.full((21, 21), 180, dtype=np.uint8)
        seed = np.zeros_like(gray, dtype=bool)
        seed[10, 10] = True

        refined = refine_weak_mask(gray, seed)

        self.assertTrue(np.array_equal(refined, seed))

    def test_high_recall_refinement_ignores_unseeded_dark_texture(self) -> None:
        from src.evaluation.weak_mask_refinement import (
            WeakMaskRefinementConfig,
            refine_weak_mask,
        )

        gray = np.full((31, 31), 210, dtype=np.uint8)
        gray[8, 3:28] = 45
        gray[23, 3:28] = 45
        seed = np.zeros_like(gray, dtype=bool)
        seed[8, 13:18] = True

        refined = refine_weak_mask(
            gray,
            seed,
            WeakMaskRefinementConfig(
                response_percentile=45.0,
                dark_percentile=72.0,
            ),
        )

        self.assertTrue(refined[8, 5])
        self.assertFalse(refined[23, 15])

    def test_refines_annotation_pack_and_can_apply_to_drafts(self) -> None:
        try:
            from scripts.refine_human_ground_truth_masks import (
                refine_annotation_pack,
            )
            from src.evaluation.weak_mask_refinement import (
                WeakMaskRefinementConfig,
            )
        except ImportError as exc:
            self.fail(f"annotation-refinement feature is missing: {exc}")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pack_dir, case_id = self._prepare_tiny_pack(root)
            gray = np.full((31, 31), 210, dtype=np.uint8)
            gray[15, 3:28] = 45
            Image.fromarray(gray, mode="L").convert("RGB").save(
                pack_dir / "images" / f"{case_id}.png"
            )
            seed = np.zeros((31, 31), dtype=np.uint8)
            seed[15, 13:18] = 255
            for directory in ["pseudo_masks", "masks_draft"]:
                Image.fromarray(seed, mode="L").save(
                    pack_dir / directory / f"{case_id}.png"
                )

            summary = refine_annotation_pack(
                pack_dir,
                apply_to_drafts=True,
                config=WeakMaskRefinementConfig(
                    response_percentile=45.0,
                    dark_percentile=72.0,
                ),
            )

            self.assertEqual(summary["cases"], 1)
            self.assertGreater(summary["added_pixels"], 0)
            refined_path = pack_dir / "masks_refined" / f"{case_id}.png"
            self.assertTrue(refined_path.exists())
            with Image.open(pack_dir / "masks_draft" / f"{case_id}.png") as draft:
                draft_array = np.asarray(draft)
            self.assertTrue(draft_array[15, 5] > 0)
            self.assertTrue(draft_array[15, 25] > 0)

    def test_manual_exclusions_erase_known_noncrack_regions(self) -> None:
        try:
            from scripts.refine_human_ground_truth_masks import apply_exclusions
        except ImportError as exc:
            self.fail(f"manual-exclusion feature is missing: {exc}")

        mask = np.ones((20, 20), dtype=bool)

        corrected = apply_exclusions(
            mask,
            [
                ("ellipse", (2, 2, 10, 10)),
                ("rectangle", (12, 0, 19, 5)),
            ],
        )

        self.assertFalse(corrected[6, 6])
        self.assertFalse(corrected[3, 15])
        self.assertTrue(corrected[15, 15])

    def test_manual_additions_draw_confirmed_crack_centerline_width(self) -> None:
        try:
            from scripts.refine_human_ground_truth_masks import apply_additions
        except ImportError as exc:
            self.fail(f"manual-addition feature is missing: {exc}")

        mask = np.zeros((20, 20), dtype=bool)

        corrected = apply_additions(
            mask,
            [([(2, 17), (8, 11), (16, 3)], 3)],
        )

        self.assertTrue(corrected[17, 2])
        self.assertTrue(corrected[11, 8])
        self.assertTrue(corrected[3, 16])
        self.assertGreater(np.count_nonzero(corrected), 15)

    @staticmethod
    def _write_rgb(path: Path) -> None:
        Image.new("RGB", (8, 8), color=(170, 170, 170)).save(path)

    @staticmethod
    def _write_binary_mask(path: Path) -> None:
        image = Image.new("L", (8, 8), color=0)
        for index in range(2, 6):
            image.putpixel((index, index), 255)
        image.save(path)

    @staticmethod
    def _write_case_manifest(path: Path, case_id: str) -> None:
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=["case_id", "split", "domain", "label"],
            )
            writer.writeheader()
            writer.writerow(
                {
                    "case_id": case_id,
                    "split": "test",
                    "domain": "bridge_deck",
                    "label": "crack",
                }
            )

    def _prepare_tiny_pack(self, root: Path) -> tuple[Path, str]:
        case_id = "bridge_deck_test_0001"
        pack_dir = self._prepare_pack_with_cases(root, [case_id])
        return pack_dir, case_id

    def _prepare_pack_with_cases(
        self,
        root: Path,
        case_ids: list[str],
    ) -> Path:
        from scripts.prepare_human_ground_truth_pack import prepare_annotation_pack

        dataset = root / "Dataset502_Tiny"
        image_dir = dataset / "imagesTs"
        label_dir = dataset / "labelsTs"
        image_dir.mkdir(parents=True)
        label_dir.mkdir()
        for case_id in case_ids:
            self._write_rgb(image_dir / f"{case_id}_0000.png")
            self._write_binary_mask(label_dir / f"{case_id}.png")
        self._write_case_manifest_rows(dataset / "case_manifest.csv", case_ids)
        pack_dir = root / "human_ground_truth"
        prepare_annotation_pack(
            project_root=root,
            dataset_dir=dataset,
            output_dir=pack_dir,
        )
        return pack_dir

    def _set_annotation_status(
        self,
        pack_dir: Path,
        case_id: str,
        status: str,
    ) -> None:
        manifest_path = pack_dir / "annotation_manifest.csv"
        rows = self._read_csv(manifest_path)
        for row in rows:
            if row["case_id"] == case_id:
                row["annotation_status"] = status
                row["mask_source"] = "human_corrected"
        with manifest_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    @staticmethod
    def _write_case_manifest_rows(path: Path, case_ids: list[str]) -> None:
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=["case_id", "split", "domain", "label"],
            )
            writer.writeheader()
            for case_id in case_ids:
                writer.writerow(
                    {
                        "case_id": case_id,
                        "split": "test",
                        "domain": "bridge_deck",
                        "label": "crack",
                    }
                )

    def _metric_function(self):
        try:
            from src.evaluation.segmentation_metrics import (
                compute_segmentation_metrics,
            )
        except ImportError as exc:
            self.fail(f"segmentation-metrics feature is missing: {exc}")
        return compute_segmentation_metrics

    @staticmethod
    def _read_csv(path: Path) -> list[dict[str, str]]:
        with path.open("r", newline="", encoding="utf-8") as file:
            return list(csv.DictReader(file))


if __name__ == "__main__":
    unittest.main()
