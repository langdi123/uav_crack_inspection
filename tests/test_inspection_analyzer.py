from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node"))


class InspectionAnalyzerTest(unittest.TestCase):
    def test_selects_lanczos_from_legacy_pillow_without_resampling_enum(self) -> None:
        from uav_vision_node.inspection_analyzer import get_lanczos_resample

        class LegacyImage:
            LANCZOS = 1

        self.assertEqual(1, get_lanczos_resample(LegacyImage))

    def test_analyzes_new_raw_capture_and_writes_damage_outputs(self) -> None:
        from uav_vision_node.inspection_analyzer import analyze_capture_index

        with tempfile.TemporaryDirectory() as temp_dir:
            capture_dir = Path(temp_dir) / "captures"
            raw_path = capture_dir / "images" / "wp_008_01_100.raw"
            raw_path.parent.mkdir(parents=True)
            self._write_raw_crack_image(raw_path)
            self._write_capture_index(capture_dir, raw_path)

            summary = analyze_capture_index(
                capture_dir=capture_dir,
                image_width=12,
                image_height=10,
                min_component_area=2,
                max_image_side=None,
            )

            self.assertEqual(summary["processed_count"], 1)
            metrics_csv = capture_dir / "analysis" / "inspection_analysis_metrics.csv"
            self.assertTrue(metrics_csv.exists())
            with metrics_csv.open("r", encoding="utf-8-sig", newline="") as csv_file:
                rows = list(csv.DictReader(csv_file))

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["waypoint_id"], "wp_008_01")
            self.assertEqual(rows[0]["stamp_ns"], "100")
            self.assertEqual(rows[0]["source_model"], "CrackDetectorBaseline")
            self.assertGreater(int(rows[0]["mask_area_px"]), 0)
            self.assertGreater(int(rows[0]["length_px"]), 0)
            self.assertTrue(Path(rows[0]["preview_path"]).exists())
            self.assertTrue(Path(rows[0]["mask_path"]).exists())
            self.assertTrue(Path(rows[0]["skeleton_path"]).exists())
            self.assertTrue(Path(rows[0]["overlay_path"]).exists())
            self.assertTrue(Path(rows[0]["annotated_path"]).exists())
            self.assertTrue(Path(rows[0]["effect_path"]).exists())
            self.assertTrue(Path(rows[0]["accepted_mask_path"]).exists())
            self.assertTrue(Path(rows[0]["chain_path"]).exists())
            self.assertTrue(Path(rows[0]["component_report_path"]).exists())
            self.assertGreaterEqual(int(rows[0]["accepted_component_count"]), 1)

            with Path(rows[0]["component_report_path"]).open("r", encoding="utf-8-sig", newline="") as csv_file:
                component_rows = list(csv.DictReader(csv_file))
            self.assertGreaterEqual(len(component_rows), 1)
            self.assertIn(component_rows[0]["severity_level"], {"轻度", "中度", "重度", "待复核"})

    def test_skips_capture_rows_already_written_to_metrics_csv(self) -> None:
        from uav_vision_node.inspection_analyzer import analyze_capture_index

        with tempfile.TemporaryDirectory() as temp_dir:
            capture_dir = Path(temp_dir) / "captures"
            raw_path = capture_dir / "images" / "wp_008_01_100.raw"
            raw_path.parent.mkdir(parents=True)
            self._write_raw_crack_image(raw_path)
            self._write_capture_index(capture_dir, raw_path)

            first_summary = analyze_capture_index(
                capture_dir=capture_dir,
                image_width=12,
                image_height=10,
                min_component_area=2,
                max_image_side=None,
            )
            second_summary = analyze_capture_index(
                capture_dir=capture_dir,
                image_width=12,
                image_height=10,
                min_component_area=2,
                max_image_side=None,
            )

            self.assertEqual(first_summary["processed_count"], 1)
            self.assertEqual(second_summary["processed_count"], 0)
            metrics_csv = capture_dir / "analysis" / "inspection_analysis_metrics.csv"
            with metrics_csv.open("r", encoding="utf-8-sig", newline="") as csv_file:
                self.assertEqual(1, len(list(csv.DictReader(csv_file))))

    def test_csv_outputs_are_excel_friendly_utf8_sig(self) -> None:
        from uav_vision_node.inspection_analyzer import save_component_report, write_metrics

        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            metrics_path = output_dir / "inspection_analysis_metrics.csv"
            component_path = output_dir / "component_report.csv"

            write_metrics(
                metrics_path,
                [
                    {
                        "analysis_schema_version": "test",
                        "capture_key": "case",
                        "severity_level": "轻度",
                    }
                ],
            )
            save_component_report(
                [
                    {
                        "component_id": "C01",
                        "severity_level": "重度",
                        "review_reason": "",
                    }
                ],
                component_path,
            )

            self.assertTrue(metrics_path.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertTrue(component_path.read_bytes().startswith(b"\xef\xbb\xbf"))
            with metrics_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
                self.assertEqual("轻度", next(csv.DictReader(csv_file))["severity_level"])
            with component_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
                self.assertEqual("重度", next(csv.DictReader(csv_file))["severity_level"])

    def test_regenerates_missing_result_images_even_when_metrics_row_exists(self) -> None:
        from uav_vision_node.inspection_analyzer import analyze_capture_index

        with tempfile.TemporaryDirectory() as temp_dir:
            capture_dir = Path(temp_dir) / "captures"
            raw_path = capture_dir / "images" / "wp_008_01_100.raw"
            raw_path.parent.mkdir(parents=True)
            self._write_raw_crack_image(raw_path)
            self._write_capture_index(capture_dir, raw_path)

            first_summary = analyze_capture_index(
                capture_dir=capture_dir,
                image_width=12,
                image_height=10,
                min_component_area=2,
                max_image_side=None,
            )
            metrics_csv = capture_dir / "analysis" / "inspection_analysis_metrics.csv"
            with metrics_csv.open("r", encoding="utf-8-sig", newline="") as csv_file:
                row = next(csv.DictReader(csv_file))
            missing_overlay = Path(row["overlay_path"])
            missing_overlay.unlink()

            second_summary = analyze_capture_index(
                capture_dir=capture_dir,
                image_width=12,
                image_height=10,
                min_component_area=2,
                max_image_side=None,
            )

            self.assertEqual(first_summary["processed_count"], 1)
            self.assertEqual(second_summary["processed_count"], 1)
            self.assertTrue(missing_overlay.exists())
            with metrics_csv.open("r", encoding="utf-8-sig", newline="") as csv_file:
                self.assertEqual(1, len(list(csv.DictReader(csv_file))))

    def test_component_report_marks_long_border_like_structure_as_review(self) -> None:
        import numpy as np

        from uav_vision_node.inspection_analyzer import (
            component_mask_from_reports,
            component_reports_from_mask,
            connected_components,
        )

        mask = np.zeros((40, 100), dtype=bool)
        skeleton = np.zeros_like(mask)
        mask[5:8, 0:95] = True
        skeleton[6, 0:95] = True
        mask[24:27, 20:36] = True
        skeleton[25, 20:36] = True

        reports = component_reports_from_mask(mask, skeleton)

        self.assertEqual(2, len(reports))
        self.assertEqual("待复核", reports[0]["severity_level"])
        self.assertIn("structural_edge_like", reports[0]["review_reason"])
        self.assertEqual("轻度", reports[1]["severity_level"])
        accepted_mask = component_mask_from_reports(mask, reports)
        self.assertFalse(accepted_mask[6, 10])
        self.assertTrue(accepted_mask[25, 25])

    def test_component_report_rejects_partial_bridge_edge_clutter(self) -> None:
        import numpy as np

        from uav_vision_node.inspection_analyzer import (
            component_mask_from_reports,
            component_reports_from_mask,
            connected_components,
        )

        mask = np.zeros((480, 848), dtype=bool)
        skeleton = np.zeros_like(mask)
        # A partial bridge/beam edge can be very visible without spanning most of the image.
        mask[20:112, 0:388] = True
        skeleton[66, 0:388] = True
        # Shorter thick render ledges near the border should also stay out of user-facing masks.
        mask[426:437, 0:146] = True
        skeleton[431, 0:146] = True
        # The actual crack is a thinner, jagged, low-fill component in the middle of the capture.
        crack_points = [
            (240, 360),
            (225, 410),
            (232, 455),
            (220, 500),
            (250, 540),
        ]
        for (y0, x0), (y1, x1) in zip(crack_points, crack_points[1:]):
            steps = max(abs(y1 - y0), abs(x1 - x0))
            for step in range(steps + 1):
                ratio = step / max(1, steps)
                y = round(y0 + (y1 - y0) * ratio)
                x = round(x0 + (x1 - x0) * ratio)
                mask[y : y + 2, x : x + 2] = True
                skeleton[y, x] = True

        reports = component_reports_from_mask(mask, skeleton)
        accepted_mask = component_mask_from_reports(mask, reports)

        self.assertEqual("待复核", reports[0]["severity_level"])
        self.assertIn("structural_edge_like", reports[0]["review_reason"])
        self.assertFalse(accepted_mask[66, 100])
        self.assertFalse(accepted_mask[431, 100])
        self.assertTrue(accepted_mask[225, 410])

    def test_component_report_rejects_bridge_supports_and_border_blocks(self) -> None:
        import numpy as np

        from uav_vision_node.inspection_analyzer import (
            component_mask_from_reports,
            component_reports_from_mask,
            connected_components,
        )

        mask = np.zeros((480, 848), dtype=bool)
        skeleton = np.zeros_like(mask)
        # Central narrow bridge support, similar to the dark vertical strip in close-up captures.
        mask[64:180, 338:362] = True
        skeleton[64:180, 350] = True
        # Border block / diagonal support near the image edge.
        mask[0:77, 679:848] = True
        skeleton[38, 679:848] = True
        # Top/bottom long deck edges should not be accepted as cracks.
        mask[405:410, 562:769] = True
        skeleton[407, 562:769] = True
        # Small straight border fragments are usually clipped structural edges, not cracks.
        mask[455:462, 812:848] = True
        skeleton[458, 812:848] = True
        # Slightly inset bottom speckles are still presentation noise, not useful defects.
        mask[434:442, 120:139] = True
        skeleton[438, 120:139] = True
        # Top clipped blocks from the deck/beam should be excluded.
        mask[0:16, 301:356] = True
        skeleton[8, 301:356] = True
        # Large near-border diagonal/vertical supports and interior supports should be excluded.
        mask[154:339, 4:74] = False
        for offset in range(0, 170):
            y = 158 + offset
            x = 8 + offset // 3
            mask[y : y + 10, x : x + 18] = True
            skeleton[y + 5, x + 9] = True
        mask[107:378, 590:848] = False
        for offset in range(0, 250):
            y = 110 + offset
            x = 600 + offset // 2
            mask[y : y + 10, x : x + 16] = True
            skeleton[y + 5, x + 8] = True
        mask[142:399, 566:671] = False
        for offset in range(0, 240):
            y = 145 + offset
            x = 630 - offset // 3
            mask[y : y + 8, x : x + 12] = True
            skeleton[y + 4, x + 6] = True
        # Long lower render line in the panel should be excluded.
        mask[344:358, 448:705] = True
        skeleton[351, 448:705] = True
        # A real crack-like jagged component should stay accepted.
        crack_points = [
            (190, 260),
            (220, 315),
            (210, 370),
            (240, 425),
            (230, 480),
            (270, 530),
        ]
        for (y0, x0), (y1, x1) in zip(crack_points, crack_points[1:]):
            steps = max(abs(y1 - y0), abs(x1 - x0))
            for step in range(steps + 1):
                ratio = step / max(1, steps)
                y = round(y0 + (y1 - y0) * ratio)
                x = round(x0 + (x1 - x0) * ratio)
                mask[y : y + 2, x : x + 2] = True
                skeleton[y, x] = True

        reports = component_reports_from_mask(mask, skeleton)
        accepted_mask = component_mask_from_reports(mask, reports)

        self.assertFalse(accepted_mask[120, 350])
        self.assertFalse(accepted_mask[38, 760])
        self.assertFalse(accepted_mask[407, 650])
        self.assertFalse(accepted_mask[458, 830])
        self.assertFalse(accepted_mask[438, 130])
        self.assertFalse(accepted_mask[8, 330])
        self.assertFalse(accepted_mask[220, 35])
        self.assertFalse(accepted_mask[180, 635])
        self.assertFalse(accepted_mask[260, 600])
        self.assertFalse(accepted_mask[351, 600])
        self.assertTrue(accepted_mask[220, 315])

    def test_effect_display_groups_nearby_crack_components_and_uses_one_color(self) -> None:
        from uav_vision_node.inspection_analyzer import (
            DISPLAY_CRACK_OUTLINE_COLOR,
            crack_display_groups_from_reports,
        )

        reports = [
            {
                "component_id": "C01",
                "severity_level": "轻度",
                "bbox_x_min": "10",
                "bbox_y_min": "20",
                "bbox_x_max": "42",
                "bbox_y_max": "35",
            },
            {
                "component_id": "C02",
                "severity_level": "中度",
                "bbox_x_min": "55",
                "bbox_y_min": "22",
                "bbox_x_max": "96",
                "bbox_y_max": "38",
            },
            {
                "component_id": "C03",
                "severity_level": "待复核",
                "bbox_x_min": "0",
                "bbox_y_min": "0",
                "bbox_x_max": "199",
                "bbox_y_max": "10",
            },
            {
                "component_id": "C04",
                "severity_level": "重度",
                "bbox_x_min": "180",
                "bbox_y_min": "120",
                "bbox_x_max": "230",
                "bbox_y_max": "160",
            },
        ]

        groups = crack_display_groups_from_reports(reports, image_width=300, image_height=220)

        self.assertEqual((255, 140, 0), DISPLAY_CRACK_OUTLINE_COLOR)
        self.assertEqual(2, len(groups))
        self.assertEqual((0, 8, 108, 50), groups[0]["bbox"])
        self.assertEqual(2, groups[0]["component_count"])
        self.assertEqual((168, 108, 242, 172), groups[1]["bbox"])
        self.assertEqual(1, groups[1]["component_count"])

    def test_effect_display_groups_use_final_accepted_mask(self) -> None:
        import numpy as np

        from uav_vision_node.inspection_analyzer import crack_display_groups_from_mask

        accepted_mask = np.zeros((220, 300), dtype=bool)
        accepted_mask[80:84, 60:125] = True
        accepted_mask[86:91, 148:220] = True
        accepted_mask[170:178, 260:285] = True
        accepted_mask[200:202, 20:42] = True

        groups = crack_display_groups_from_mask(accepted_mask)

        self.assertEqual(2, len(groups))
        self.assertEqual((48, 68, 231, 102), groups[0]["bbox"])
        self.assertEqual(2, groups[0]["component_count"])
        self.assertEqual((248, 158, 296, 189), groups[1]["bbox"])
        self.assertEqual(1, groups[1]["component_count"])

    def test_component_mask_recovers_crack_skeleton_cut_by_structural_support(self) -> None:
        import numpy as np

        from uav_vision_node.inspection_analyzer import (
            component_mask_from_reports,
            component_reports_from_mask,
            connected_components,
        )

        mask = np.zeros((220, 220), dtype=bool)
        skeleton = np.zeros_like(mask)
        # Thick vertical support connected to a thin crack branch should be reviewed as structure.
        mask[20:145, 95:112] = True
        skeleton[20:145, 103] = True
        # Left crack branch touches the support and would otherwise be lost with the reviewed component.
        for step in range(70):
            y = 78 + step // 10
            x = 35 + step
            mask[y : y + 2, x : x + 2] = True
            skeleton[y, x] = True
        # Right crack branch is a normal accepted component.
        for step in range(55):
            y = 88 + step // 9
            x = 116 + step
            mask[y : y + 2, x : x + 2] = True
            skeleton[y, x] = True

        reports = component_reports_from_mask(mask, skeleton)
        for component, report in zip(connected_components(mask), reports):
            if any(x == 103 for _y, x in component):
                report["severity_level"] = "待复核"
                report["review_reason"] = "structural_edge_like"
        accepted_mask = component_mask_from_reports(mask, reports, skeleton=skeleton)

        self.assertTrue(any(report["severity_level"] == "待复核" for report in reports))
        self.assertFalse(accepted_mask[80, 103])
        self.assertTrue(accepted_mask[80, 55])
        self.assertTrue(accepted_mask[90, 135])

    def test_component_mask_does_not_recover_reviewed_support_edges(self) -> None:
        import numpy as np

        from uav_vision_node.inspection_analyzer import component_mask_from_reports, component_reports_from_mask

        mask = np.zeros((240, 260), dtype=bool)
        skeleton = np.zeros_like(mask)
        # A tilted structural support has two long edge skeletons after thresholding.
        for step in range(140):
            y = 35 + step
            x = 150 + step // 3
            mask[y : y + 8, x : x + 20] = True
            skeleton[y, x] = True
            skeleton[y, x + 18] = True
        # A short deck/beam edge fragment is reviewed and must not be restored as a crack.
        mask[160:164, 40:105] = True
        skeleton[162, 40:105] = True

        reports = component_reports_from_mask(mask, skeleton)
        for report in reports:
            report["severity_level"] = "待复核"
            report["review_reason"] = "structural_edge_like"
        accepted_mask = component_mask_from_reports(mask, reports, skeleton=skeleton)

        self.assertFalse(accepted_mask[90, 168])
        self.assertFalse(accepted_mask[162, 70])

    def test_component_review_keeps_large_branching_crack_but_rejects_render_edges(self) -> None:
        from uav_vision_node.inspection_analyzer import component_review_reason

        self.assertEqual(
            "",
            component_review_reason(
                image_width=848,
                image_height=480,
                bbox_x_min=224,
                bbox_y_min=193,
                bbox_x_max=560,
                bbox_y_max=309,
                bbox_width=337,
                bbox_height=117,
                aspect_ratio=2.8803,
                fill_ratio=0.0906,
                area_px=3572,
                length_px=631,
            ),
        )
        self.assertEqual(
            "structural_edge_like",
            component_review_reason(
                image_width=848,
                image_height=480,
                bbox_x_min=730,
                bbox_y_min=321,
                bbox_x_max=809,
                bbox_y_max=332,
                bbox_width=80,
                bbox_height=12,
                aspect_ratio=6.6667,
                fill_ratio=0.6771,
                area_px=650,
                length_px=76,
            ),
        )
        self.assertEqual(
            "structural_edge_like",
            component_review_reason(
                image_width=848,
                image_height=480,
                bbox_x_min=155,
                bbox_y_min=8,
                bbox_x_max=194,
                bbox_y_max=131,
                bbox_width=40,
                bbox_height=124,
                aspect_ratio=3.1000,
                fill_ratio=0.1373,
                area_px=681,
                length_px=151,
            ),
        )
        self.assertEqual(
            "structural_edge_like",
            component_review_reason(
                image_width=848,
                image_height=480,
                bbox_x_min=587,
                bbox_y_min=400,
                bbox_x_max=736,
                bbox_y_max=428,
                bbox_width=150,
                bbox_height=29,
                aspect_ratio=5.1724,
                fill_ratio=0.0490,
                area_px=213,
                length_px=149,
            ),
        )
        self.assertEqual(
            "",
            component_review_reason(
                image_width=848,
                image_height=480,
                bbox_x_min=81,
                bbox_y_min=136,
                bbox_x_max=361,
                bbox_y_max=249,
                bbox_width=281,
                bbox_height=114,
                aspect_ratio=2.4649,
                fill_ratio=0.0652,
                area_px=2090,
                length_px=409,
            ),
        )
        self.assertEqual(
            "structural_edge_like",
            component_review_reason(
                image_width=848,
                image_height=480,
                bbox_x_min=538,
                bbox_y_min=143,
                bbox_x_max=636,
                bbox_y_max=394,
                bbox_width=99,
                bbox_height=252,
                aspect_ratio=2.5455,
                fill_ratio=0.0975,
                area_px=2433,
                length_px=340,
            ),
        )
        self.assertEqual(
            "structural_edge_like",
            component_review_reason(
                image_width=848,
                image_height=480,
                bbox_x_min=604,
                bbox_y_min=386,
                bbox_x_max=747,
                bbox_y_max=414,
                bbox_width=144,
                bbox_height=29,
                aspect_ratio=4.9655,
                fill_ratio=0.2962,
                area_px=1237,
                length_px=155,
            ),
        )

    @staticmethod
    def _write_capture_index(capture_dir: Path, raw_path: Path) -> None:
        capture_dir.mkdir(parents=True, exist_ok=True)
        index_path = capture_dir / "capture_index.csv"
        with index_path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=[
                    "waypoint_id",
                    "stamp_ns",
                    "image_path",
                    "x_ned",
                    "y_ned",
                    "z_ned",
                    "qw",
                    "qx",
                    "qy",
                    "qz",
                ],
            )
            writer.writeheader()
            writer.writerow(
                {
                    "waypoint_id": "wp_008_01",
                    "stamp_ns": "100",
                    "image_path": str(raw_path),
                    "x_ned": "17.000",
                    "y_ned": "50.000",
                    "z_ned": "-12.000",
                    "qw": "1.000",
                    "qx": "0.000",
                    "qy": "0.000",
                    "qz": "0.000",
                }
            )

    @staticmethod
    def _write_raw_crack_image(path: Path) -> None:
        pixels: list[int] = []
        for y in range(10):
            for x in range(12):
                value = 190
                if abs(x - y) <= 1:
                    value = 20
                pixels.extend([value, value, value])
        path.write_bytes(bytes(pixels))


if __name__ == "__main__":
    unittest.main()
