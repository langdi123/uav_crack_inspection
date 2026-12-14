from __future__ import annotations

import math
import csv
import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image


class InspectionClosedLoopTest(unittest.TestCase):
    def test_computes_auditable_center_surface_roi(self) -> None:
        from scripts.run_inspection_closed_loop import (
            normalized_roi_bounds,
        )

        self.assertEqual(
            (170, 48, 678, 432),
            normalized_roi_bounds(
                image_width=848,
                image_height=480,
            ),
        )

    def test_selects_latest_valid_capture_per_waypoint(self) -> None:
        from scripts.run_inspection_closed_loop import select_stable_captures

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            first = self._write_raw(root / "first.raw")
            latest = self._write_raw(root / "latest.raw")
            other = self._write_raw(root / "other.raw")

            selected = select_stable_captures(
                [
                    self._capture("wp_005_01", "100", first),
                    self._capture("wp_005_01", "200", latest),
                    self._capture("wp_007_01", "300", other),
                ],
                image_width=4,
                image_height=3,
                expected_waypoints=2,
            )

            self.assertEqual(
                [
                    (capture.waypoint_id, capture.stamp_ns)
                    for capture in selected
                ],
                [("wp_005_01", 200), ("wp_007_01", 300)],
            )

    def test_ignores_invalid_rows_when_a_valid_capture_remains(self) -> None:
        from scripts.run_inspection_closed_loop import select_stable_captures

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            valid = self._write_raw(root / "valid.raw")
            short = root / "short.raw"
            short.write_bytes(b"short")
            missing = root / "missing.raw"
            invalid_pose = self._capture("wp_005_01", "400", valid)
            invalid_pose["x_ned"] = str(math.nan)

            selected = select_stable_captures(
                [
                    self._capture("wp_005_01", "100", valid),
                    self._capture("wp_005_01", "200", short),
                    self._capture("wp_005_01", "300", missing),
                    invalid_pose,
                    self._capture("wp_005_01", "not-a-number", valid),
                ],
                image_width=4,
                image_height=3,
                expected_waypoints=1,
            )

            self.assertEqual(selected[0].stamp_ns, 100)

    def test_rejects_unexpected_valid_waypoint_count(self) -> None:
        from scripts.run_inspection_closed_loop import select_stable_captures

        with tempfile.TemporaryDirectory() as temporary_directory:
            raw_path = self._write_raw(Path(temporary_directory) / "one.raw")

            with self.assertRaisesRegex(
                ValueError,
                "Expected 2 valid inspection waypoints, found 1",
            ):
                select_stable_captures(
                    [self._capture("wp_005_01", "100", raw_path)],
                    image_width=4,
                    image_height=3,
                    expected_waypoints=2,
                )

    def test_stages_selected_raw_capture_and_manifest(self) -> None:
        from scripts.run_inspection_closed_loop import (
            select_stable_captures,
            stage_selected_captures,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            raw_path = self._write_raw(root / "capture.raw")
            selected = select_stable_captures(
                [self._capture("wp_005_01", "100", raw_path)],
                image_width=4,
                image_height=3,
                expected_waypoints=1,
            )

            input_dir, pack_dir = stage_selected_captures(
                selected,
                output_dir=root / "closed_loop",
                image_width=4,
                image_height=3,
                model_input_size=8,
            )

            case_id = "wp_005_01_100"
            input_path = input_dir / f"{case_id}_0000.png"
            pack_image = pack_dir / "images" / f"{case_id}.png"
            self.assertTrue(input_path.is_file())
            self.assertTrue(pack_image.is_file())
            with Image.open(input_path) as image:
                self.assertEqual(image.size, (8, 8))
            with Image.open(pack_image) as image:
                self.assertEqual(image.size, (4, 3))
            with (pack_dir / "annotation_manifest.csv").open(
                newline="",
                encoding="utf-8",
            ) as file:
                row = next(csv.DictReader(file))
            self.assertEqual(row["case_id"], case_id)
            self.assertEqual(row["annotation_status"], "human_spot_checked")
            with (root / "closed_loop" / "selected_captures.csv").open(
                newline="",
                encoding="utf-8",
            ) as file:
                selected_row = next(csv.DictReader(file))
            self.assertEqual(
                (
                    selected_row["roi_left"],
                    selected_row["roi_top"],
                    selected_row["roi_right"],
                    selected_row["roi_bottom"],
                ),
                ("1", "0", "3", "3"),
            )
            self.assertEqual(
                selected_row["model_transform"],
                "surface_roi_1_0_3_3_then_letterbox_8x8",
            )

    def test_runs_stages_in_order_and_writes_completed_summary(self) -> None:
        from scripts.run_inspection_closed_loop import (
            ClosedLoopConfig,
            PipelineStages,
            run_closed_loop,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            capture_dir = self._write_capture_directory(root)
            output_dir = root / "closed_loop"
            calls: list[str] = []

            def infer(context):
                self.assertEqual(context.config.inference_python, root / "env" / "python")
                self.assertEqual(context.config.model_dir, root / "model")
                calls.append("infer")
                return {"cases": 1}

            stages = PipelineStages(
                infer=infer,
                postprocess=lambda context: calls.append("postprocess")
                or {"cases": 1},
                quantify=lambda context: calls.append("quantify")
                or {"cases": 1},
                project=lambda context: calls.append("project")
                or {"point_count": 3},
                report=lambda context: calls.append("report")
                or {"defect_count": 1},
            )

            summary = run_closed_loop(
                ClosedLoopConfig(
                    capture_dir=capture_dir,
                    output_dir=output_dir,
                    image_width=4,
                    image_height=3,
                    expected_waypoints=1,
                    inference_python=root / "env" / "python",
                    model_dir=root / "model",
                ),
                stages=stages,
            )

            self.assertEqual(
                calls,
                ["infer", "postprocess", "quantify", "project", "report"],
            )
            self.assertEqual(summary["status"], "completed")
            self.assertEqual(summary["selected_capture_count"], 1)
            saved = json.loads(
                (output_dir / "pipeline_summary.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(saved["stages"]["report"]["status"], "completed")

    def test_stops_after_failed_stage_and_records_error(self) -> None:
        from scripts.run_inspection_closed_loop import (
            ClosedLoopConfig,
            PipelineStages,
            run_closed_loop,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            capture_dir = self._write_capture_directory(root)
            output_dir = root / "closed_loop"

            def fail_postprocess(context):
                raise RuntimeError("bad mask")

            def must_not_run(context):
                self.fail("stage after failure must not run")

            stages = PipelineStages(
                infer=lambda context: {"cases": 1},
                postprocess=fail_postprocess,
                quantify=must_not_run,
                project=must_not_run,
                report=must_not_run,
            )
            with self.assertRaisesRegex(RuntimeError, "bad mask"):
                run_closed_loop(
                    ClosedLoopConfig(
                        capture_dir=capture_dir,
                        output_dir=output_dir,
                        image_width=4,
                        image_height=3,
                        expected_waypoints=1,
                    ),
                    stages=stages,
                )

            saved = json.loads(
                (output_dir / "pipeline_summary.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(saved["status"], "failed")
            self.assertEqual(saved["failed_stage"], "postprocess")
            self.assertEqual(saved["error"]["message"], "bad mask")
            self.assertEqual(saved["stages"]["quantify"]["status"], "pending")

    def test_builds_final_crackmamba_inference_command(self) -> None:
        from scripts.run_inspection_closed_loop import (
            build_inference_command,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            context = self._build_context(Path(temporary_directory))

            command = build_inference_command(context)

            self.assertEqual(command[0], sys.executable)
            self.assertTrue(
                command[1].endswith("scripts/predict_crackmamba_direct.py")
            )
            self.assertIn("--input-dir", command)
            self.assertIn(
                "nnUNetTrainerCrackMambaFinal__nnUNetPlans__2d",
                " ".join(command),
            )
            self.assertEqual(command[-1], "cuda")

    def test_quantifies_cleaned_prediction_for_projection(self) -> None:
        from scripts.run_inspection_closed_loop import (
            quantify_cleaned_predictions,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            context = self._build_context(root)
            final_dir = context.config.output_dir / "final_predictions"
            final_dir.mkdir()
            mask = Image.new("L", (4, 3), color=0)
            mask.putpixel((1, 1), 255)
            mask.putpixel((2, 1), 255)
            mask.save(
                final_dir / f"{context.captures[0].case_id}_mask.png"
            )

            summary = quantify_cleaned_predictions(context)

            self.assertEqual(summary["cases"], 1)
            self.assertEqual(summary["calibration_required_cases"], 1)
            analysis_dir = context.config.output_dir / "analysis"
            self.assertTrue(
                (analysis_dir / "inspection_analysis_metrics.csv").is_file()
            )
            self.assertTrue((analysis_dir / "measurements.json").is_file())
            self.assertTrue(
                (
                    analysis_dir
                    / "skeletons"
                    / f"{context.captures[0].case_id}_skeleton.png"
                ).is_file()
            )
            with (analysis_dir / "measurements.csv").open(
                newline="",
                encoding="utf-8",
            ) as file:
                row = next(csv.DictReader(file))
            self.assertEqual(row["length_mm"], "")
            self.assertEqual(row["grade_status"], "calibration_required")
            self.assertTrue(
                (
                    analysis_dir
                    / "inspection_demo_contact_sheet.png"
                ).is_file()
            )

    def test_runs_inference_adapter_and_normalizes_native_masks(self) -> None:
        from scripts.run_inspection_closed_loop import run_final_inference

        with tempfile.TemporaryDirectory() as temporary_directory:
            context = self._build_context(Path(temporary_directory))

            def fake_runner(command, check, cwd, env):
                self.assertTrue(check)
                self.assertEqual(str(Path(cwd).resolve()), str(Path.cwd().resolve()))
                self.assertEqual(
                    env["PYTHONPATH"].split(os.pathsep)[0],
                    str(Path.cwd().resolve()),
                )
                output_dir = Path(command[command.index("--output-dir") + 1])
                input_dir = Path(command[command.index("--input-dir") + 1])
                output_dir.mkdir(parents=True)
                for input_path in input_dir.glob("*_0000.png"):
                    case_id = input_path.name.removesuffix("_0000.png")
                    Image.new("L", (256, 256), color=255).save(
                        output_dir / f"{case_id}.png"
                    )
                (output_dir / "direct_prediction_summary.json").write_text(
                    json.dumps({"cases": 1, "device": "cuda"}),
                    encoding="utf-8",
                )

            summary = run_final_inference(
                context,
                command_runner=fake_runner,
            )

            self.assertEqual(summary["cases"], 1)
            self.assertEqual(summary["device"], "cuda")
            self.assertTrue(
                (
                    context.config.output_dir
                    / "raw_predictions"
                    / f"{context.captures[0].case_id}_mask.png"
                ).is_file()
            )
            with Image.open(
                context.config.output_dir
                / "raw_predictions"
                / f"{context.captures[0].case_id}_mask.png"
            ) as image:
                self.assertEqual(image.size, (4, 3))
                self.assertEqual(image.getpixel((0, 1)), 0)
                self.assertEqual(image.getpixel((1, 1)), 255)
                self.assertEqual(image.getpixel((2, 1)), 255)
                self.assertEqual(image.getpixel((3, 1)), 0)

    def test_inference_command_uses_explicit_python_and_model(self) -> None:
        from scripts.run_inspection_closed_loop import build_inference_command

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            context = self._build_context(root)
            executable = root / "another environment" / "python"
            model_dir = root / "trained model"
            context = replace(
                context,
                config=replace(
                    context.config, inference_python=executable, model_dir=model_dir
                ),
            )
            command = build_inference_command(context)
            self.assertEqual(command[0], str(executable))
            self.assertEqual(command[command.index("--model-dir") + 1], str(model_dir.resolve()))
            self.assertEqual(
                context.config.checkpoint_path,
                model_dir.resolve() / "fold_0" / "checkpoint_best.pth",
            )

    def test_applies_frozen_geometry_config(self) -> None:
        from scripts.run_inspection_closed_loop import (
            run_geometry_postprocessing,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            context = self._build_context(Path(temporary_directory))
            raw_dir = context.config.output_dir / "raw_predictions"
            raw_dir.mkdir()
            Image.new("L", (4, 3), color=255).save(
                raw_dir / f"{context.captures[0].case_id}_mask.png"
            )

            summary = run_geometry_postprocessing(context)

            self.assertEqual(summary["cases"], 1)
            self.assertTrue(
                (
                    context.config.output_dir
                    / "final_predictions"
                    / f"{context.captures[0].case_id}_mask.png"
                ).is_file()
            )
            self.assertTrue(
                str(summary["config_path"]).endswith(
                    "configs/crackmamba_final_geometry.json"
                )
            )
            self.assertEqual(
                summary["sim_assist"]["postprocessor"],
                "gazebo_sim_crack_assist_v2",
            )
            self.assertTrue(
                Path(
                    summary["sim_assist"]["component_audit_csv"]
                ).is_file()
            )

    def test_sim_assist_removes_long_bridge_edges_and_keeps_dark_crack(
        self,
    ) -> None:
        from scripts.run_inspection_closed_loop import (
            refine_simulated_bridge_mask,
        )

        image = np.full((60, 100, 3), (62, 145, 155), dtype=np.uint8)
        candidate = np.zeros((60, 100), dtype=bool)

        candidate[34:37, 5:95] = True
        image[34:37, 5:95] = (54, 70, 72)

        crack_points = [
            (20, 28),
            (25, 27),
            (30, 30),
            (35, 29),
            (40, 33),
            (46, 31),
        ]
        for x, y in crack_points:
            candidate[y - 1 : y + 2, x - 1 : x + 2] = True
            image[y - 1 : y + 2, x - 1 : x + 2] = (16, 34, 38)

        result = refine_simulated_bridge_mask(image, candidate)
        refined = result.mask
        audit = result.summary

        self.assertFalse(refined[35, 50])
        self.assertTrue(refined[30, 30])
        self.assertIn("long_axis_aligned_structure", audit["reasons"])
        self.assertGreater(
            audit["reasons"]["long_axis_aligned_structure"],
            0,
        )

    def test_projects_and_reports_quantified_capture(self) -> None:
        from scripts.run_inspection_closed_loop import (
            quantify_cleaned_predictions,
            run_projection,
            run_report,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            context = self._build_context(Path(temporary_directory))
            final_dir = context.config.output_dir / "final_predictions"
            final_dir.mkdir()
            mask = Image.new("L", (4, 3), color=0)
            mask.putpixel((2, 1), 255)
            mask.save(
                final_dir / f"{context.captures[0].case_id}_mask.png"
            )
            quantify_cleaned_predictions(context)

            projection = run_projection(context)
            report = run_report(context)

            self.assertEqual(projection["capture_count"], 1)
            self.assertTrue(Path(projection["defect_map_3d"]).is_file())
            self.assertTrue(Path(report["overview_png"]).is_file())
            self.assertTrue(Path(report["report_md"]).is_file())
            report_text = Path(report["report_md"]).read_text(
                encoding="utf-8"
            )
            self.assertIn("Mask Quality Gate", report_text)
            self.assertIn("accepted_mask_cases", report_text)

    def test_production_stages_use_final_pipeline_adapters(self) -> None:
        from scripts.run_inspection_closed_loop import production_stages

        stages = production_stages()

        self.assertEqual(stages.infer.__name__, "run_final_inference")
        self.assertEqual(
            stages.postprocess.__name__,
            "run_geometry_postprocessing",
        )
        self.assertEqual(
            stages.quantify.__name__,
            "quantify_cleaned_predictions",
        )
        self.assertEqual(stages.project.__name__, "run_projection")
        self.assertEqual(stages.report.__name__, "run_report")

    def test_excludes_excessive_foreground_mask_from_projection(self) -> None:
        from scripts.run_inspection_closed_loop import (
            quantify_cleaned_predictions,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            context = self._build_context(
                Path(temporary_directory),
                max_foreground_ratio=0.05,
            )
            final_dir = context.config.output_dir / "final_predictions"
            final_dir.mkdir()
            Image.new("L", (4, 3), color=255).save(
                final_dir / f"{context.captures[0].case_id}_mask.png"
            )

            summary = quantify_cleaned_predictions(context)

            self.assertEqual(summary["accepted_mask_cases"], 0)
            self.assertEqual(summary["review_required_cases"], 1)
            with (
                context.config.output_dir
                / "analysis"
                / "measurements.csv"
            ).open(newline="", encoding="utf-8") as file:
                row = next(csv.DictReader(file))
            self.assertEqual(row["mask_quality_status"], "review_required")
            self.assertEqual(
                row["mask_quality_reason"],
                "excessive_foreground_ratio",
            )
            with (
                context.config.output_dir
                / "analysis"
                / "inspection_analysis_metrics.csv"
            ).open(newline="", encoding="utf-8") as file:
                self.assertEqual(list(csv.DictReader(file)), [])

    def test_excludes_abnormally_long_skeleton_from_projection(self) -> None:
        from scripts.run_inspection_closed_loop import (
            quantify_cleaned_predictions,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            context = self._build_context(
                Path(temporary_directory),
                max_foreground_ratio=1.0,
                max_normalized_skeleton_length=0.20,
            )
            final_dir = context.config.output_dir / "final_predictions"
            final_dir.mkdir()
            mask = Image.new("L", (4, 3), color=0)
            for x in range(3):
                mask.putpixel((x, 1), 255)
            mask.save(
                final_dir / f"{context.captures[0].case_id}_mask.png"
            )

            summary = quantify_cleaned_predictions(context)

            self.assertEqual(summary["accepted_mask_cases"], 0)
            self.assertEqual(summary["review_required_cases"], 1)
            with (
                context.config.output_dir
                / "analysis"
                / "measurements.csv"
            ).open(newline="", encoding="utf-8") as file:
                row = next(csv.DictReader(file))
            self.assertEqual(
                row["mask_quality_reason"],
                "excessive_normalized_skeleton_length",
            )
            self.assertGreater(
                float(row["normalized_skeleton_length"]),
                0.20,
            )

    def test_does_not_project_empty_no_crack_mask(self) -> None:
        from scripts.run_inspection_closed_loop import (
            quantify_cleaned_predictions,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            context = self._build_context(Path(temporary_directory))
            final_dir = context.config.output_dir / "final_predictions"
            final_dir.mkdir()
            Image.new("L", (4, 3), color=0).save(
                final_dir / f"{context.captures[0].case_id}_mask.png"
            )

            summary = quantify_cleaned_predictions(context)

            self.assertEqual(summary["accepted_mask_cases"], 0)
            self.assertEqual(summary["no_crack_cases"], 1)
            with (
                context.config.output_dir
                / "analysis"
                / "inspection_analysis_metrics.csv"
            ).open(newline="", encoding="utf-8") as file:
                self.assertEqual(list(csv.DictReader(file)), [])

    @staticmethod
    def _write_raw(path: Path) -> Path:
        path.write_bytes(bytes(range(36)))
        return path

    @staticmethod
    def _capture(
        waypoint_id: str,
        stamp_ns: str,
        image_path: Path,
    ) -> dict[str, str]:
        return {
            "waypoint_id": waypoint_id,
            "stamp_ns": stamp_ns,
            "image_path": str(image_path),
            "x_ned": "10.0",
            "y_ned": "20.0",
            "z_ned": "-15.0",
            "qw": "1.0",
            "qx": "0.0",
            "qy": "0.0",
            "qz": "0.0",
        }

    def _write_capture_directory(self, root: Path) -> Path:
        capture_dir = root / "captures"
        capture_dir.mkdir()
        raw_path = self._write_raw(capture_dir / "capture.raw")
        with (capture_dir / "capture_index.csv").open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(
                    self._capture("wp_005_01", "100", raw_path)
                ),
            )
            writer.writeheader()
            writer.writerow(self._capture("wp_005_01", "100", raw_path))
        return capture_dir

    def _build_context(
        self,
        root: Path,
        max_foreground_ratio: float = 1.0,
        max_normalized_skeleton_length: float = 0.80,
    ):
        from scripts.run_inspection_closed_loop import (
            ClosedLoopConfig,
            PipelineContext,
            read_capture_index,
            select_stable_captures,
            stage_selected_captures,
        )

        capture_dir = self._write_capture_directory(root)
        output_dir = root / "closed_loop"
        rows = read_capture_index(capture_dir / "capture_index.csv")
        selected = select_stable_captures(
            rows,
            image_width=4,
            image_height=3,
            expected_waypoints=1,
        )
        input_dir, pack_dir = stage_selected_captures(
            selected,
            output_dir=output_dir,
            image_width=4,
            image_height=3,
            model_input_size=256,
        )
        return PipelineContext(
            config=ClosedLoopConfig(
                capture_dir=capture_dir,
                output_dir=output_dir,
                image_width=4,
                image_height=3,
                expected_waypoints=1,
                max_foreground_ratio=max_foreground_ratio,
                max_normalized_skeleton_length=(
                    max_normalized_skeleton_length
                ),
            ),
            captures=tuple(selected),
            input_dir=input_dir,
            pack_dir=pack_dir,
        )


if __name__ == "__main__":
    unittest.main()
