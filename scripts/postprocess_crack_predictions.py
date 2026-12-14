"""Apply a frozen validation-selected geometry filter to crack masks."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.prepare_crackmamba_evaluation_pack import (  # noqa: E402
    accepted_rows,
    load_optional_target,
    resolve_pack_path,
    save_mask,
    save_overlay,
)
from src.evaluation.crack_geometry_postprocessing import (  # noqa: E402
    GeometryFilterConfig,
    filter_crack_components,
)


MODEL_NAME = "CrackMambaTopologyBoundaryGeometry"
AUDIT_FIELDS = [
    "case_id",
    "component_id",
    "area",
    "min_y",
    "min_x",
    "max_y",
    "max_x",
    "fill_ratio",
    "elongation",
    "major_axis_length",
    "skeleton_length",
    "mean_width",
    "retained",
    "reason",
]


def postprocess_predictions(
    source_prediction_dir: Path,
    pack_dir: Path,
    config_path: Path,
    output_dir: Path,
    source_model: str = "CrackMambaTopologyBoundary",
) -> dict[str, object]:
    config_document = json.loads(config_path.read_text(encoding="utf-8"))
    if config_document.get("selection_split") != "validation":
        raise ValueError(
            "Geometry configuration must be selected on validation data"
        )
    config = GeometryFilterConfig(
        min_area=int(config_document["min_area"]),
        min_elongation=float(config_document["min_elongation"]),
        max_fill_ratio=float(config_document["max_fill_ratio"]),
        max_mean_width=(
            None
            if config_document.get("max_mean_width") is None
            else float(config_document["max_mean_width"])
        ),
    )
    rows = accepted_rows(pack_dir)
    missing = [
        row["case_id"]
        for row in rows
        if not (
            source_prediction_dir / f"{row['case_id']}_mask.png"
        ).is_file()
    ]
    if missing:
        raise FileNotFoundError(
            "Missing raw prediction masks: " + ", ".join(sorted(missing))
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    for pattern in ("*_mask.png", "*_overlay.png"):
        for stale_path in output_dir.glob(pattern):
            stale_path.unlink()
    started = time.perf_counter()
    audit_rows: list[dict[str, object]] = []
    raw_foreground_pixels = 0
    cleaned_foreground_pixels = 0
    retained_components = 0
    total_components = 0
    for row in rows:
        case_id = row["case_id"]
        image_path = resolve_pack_path(pack_dir, row["image_path"])
        with Image.open(image_path) as image:
            original = np.asarray(image.convert("RGB"), dtype=np.uint8)
            original_size = image.size
        raw_path = source_prediction_dir / f"{case_id}_mask.png"
        with Image.open(raw_path) as image:
            raw_image = image.convert("L")
            if raw_image.size != original_size:
                raw_image = raw_image.resize(
                    original_size,
                    resample=Image.Resampling.NEAREST,
                )
            raw_mask = np.asarray(raw_image, dtype=np.uint8) > 0
        cleaned, decisions = filter_crack_components(raw_mask, config)
        raw_foreground_pixels += int(np.count_nonzero(raw_mask))
        cleaned_foreground_pixels += int(np.count_nonzero(cleaned))
        total_components += len(decisions)
        retained_components += sum(decision.retained for decision in decisions)
        for decision in decisions:
            audit_rows.append(
                {"case_id": case_id, **decision.to_dict()}
            )
        save_mask(output_dir / f"{case_id}_mask.png", cleaned)
        save_overlay(
            output_dir / f"{case_id}_overlay.png",
            original,
            cleaned,
            load_optional_target(pack_dir, row, original_size),
        )
    elapsed_seconds = time.perf_counter() - started
    with (output_dir / "component_audit.csv").open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:
        writer = csv.DictWriter(file, fieldnames=AUDIT_FIELDS)
        writer.writeheader()
        writer.writerows(audit_rows)
    summary: dict[str, object] = {
        "model": MODEL_NAME,
        "source_model": source_model,
        "postprocessor": "validation_selected_crack_geometry_v1",
        "cases": len(rows),
        "device": "cpu",
        "elapsed_seconds": elapsed_seconds,
        "milliseconds_per_case": elapsed_seconds * 1000.0 / len(rows),
        "source_prediction_dir": str(source_prediction_dir.resolve()),
        "output_dir": str(output_dir.resolve()),
        "config_path": str(config_path.resolve()),
        "config": config.to_dict(),
        "raw_foreground_pixels": raw_foreground_pixels,
        "cleaned_foreground_pixels": cleaned_foreground_pixels,
        "removed_foreground_pixels": (
            raw_foreground_pixels - cleaned_foreground_pixels
        ),
        "total_components": total_components,
        "retained_components": retained_components,
        "removed_components": total_components - retained_components,
    }
    (output_dir / "prediction_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-prediction-dir", type=Path, required=True)
    parser.add_argument("--pack-dir", type=Path, required=True)
    parser.add_argument("--config-path", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--source-model",
        default="CrackMambaTopologyBoundary",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = postprocess_predictions(
        source_prediction_dir=args.source_prediction_dir,
        pack_dir=args.pack_dir,
        config_path=args.config_path,
        output_dir=args.output_dir,
        source_model=args.source_model,
    )
    print(
        f"Postprocessed {summary['cases']} cases and removed "
        f"{summary['removed_components']} components."
    )
    print(f"Output: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
