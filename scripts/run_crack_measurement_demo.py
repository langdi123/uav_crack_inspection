"""Reproduce pixel measurements from one bundled Gazebo crack mask on CPU."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.quantify_final_crack_masks import (  # noqa: E402
    save_measurement_overlay,
    write_csv,
    write_json,
)
from src.core.crack_engineering_quantification import measure_crack_mask  # noqa: E402


SAMPLE_DIR = PROJECT_ROOT / "examples" / "crack_measurement"
CASE_ID = "wp_009_01_47630000000"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output" / "crack_measurement_demo"


def run_demo(output_dir: Path) -> dict[str, object]:
    with Image.open(SAMPLE_DIR / "capture.png") as image:
        original = np.array(image.convert("RGB"))
    with Image.open(SAMPLE_DIR / "mask.png") as image:
        mask_values = np.array(image.convert("L"))
    if mask_values.shape != original.shape[:2]:
        raise ValueError("The bundled capture and mask must have the same dimensions.")
    if not np.isin(mask_values, [0, 255]).all():
        raise ValueError("The bundled mask must contain only values 0 and 255.")

    mask = mask_values == 255
    measurement = measure_crack_mask(mask).to_dict()
    row = {"case_id": CASE_ID, **measurement}
    output_dir.mkdir(parents=True, exist_ok=True)
    save_measurement_overlay(output_dir / "overlay.png", original, mask, measurement)
    write_csv(output_dir / "measurement.csv", [row])
    write_json(output_dir / "measurement.json", row)
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    run_demo(parser.parse_args().output_dir)
    # Keep the CLI usable with a redirected stream on non-UTF-8 terminals.
    print("Created measurement.csv, measurement.json and overlay.png.")


if __name__ == "__main__":
    main()
