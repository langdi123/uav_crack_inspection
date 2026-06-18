"""Run the crack detector on the structural crack seed dataset."""

from __future__ import annotations

import csv
import sys
from dataclasses import asdict
from pathlib import Path

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))

from core.crack_detector import CrackDetector  # noqa: E402
from utils.visualizer import save_crack_detection_visualization  # noqa: E402


DATASET_ROOT = PROJECT_ROOT / "data" / "datasets" / "structure_crack"
SPLIT_MANIFEST = DATASET_ROOT / "manifests" / "structural_seed_splits.csv"
OUTPUT_ROOT = PROJECT_ROOT / "output" / "structure_crack_seed_test"
METRICS_CSV = OUTPUT_ROOT / "metrics.csv"
RESIZED_INPUT_ROOT = OUTPUT_ROOT / "resized_inputs"
MAX_TEST_SIDE = 800


def main() -> None:
    if not SPLIT_MANIFEST.exists():
        raise SystemExit(
            "Missing structural seed manifest. Run scripts/download_structure_crack_seed_images.py first."
        )

    detector = CrackDetector()
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    rows = []

    with SPLIT_MANIFEST.open("r", newline="", encoding="utf-8") as file:
        for item in csv.DictReader(file):
            image_path = PROJECT_ROOT / item["path"]
            runtime_image = prepare_runtime_image(image_path)
            result = detector.detect(runtime_image)
            output_image = OUTPUT_ROOT / f"{image_path.stem}_result.png"
            save_crack_detection_visualization(result, output_image)
            rows.append(
                {
                    "path": item["path"],
                    "runtime_image": str(runtime_image.relative_to(PROJECT_ROOT)),
                    "domain": item["domain"],
                    "split": item["split"],
                    "output": str(output_image.relative_to(PROJECT_ROOT)),
                    **asdict(result.metrics),
                }
            )

    with METRICS_CSV.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    print(f"Tested {len(rows)} structural crack seed images.")
    print(f"Metrics: {METRICS_CSV}")
    print(f"Visual outputs: {OUTPUT_ROOT}")


def prepare_runtime_image(image_path: Path) -> Path:
    with Image.open(image_path) as image:
        image = image.convert("RGB")
        if max(image.size) <= MAX_TEST_SIDE:
            return image_path
        RESIZED_INPUT_ROOT.mkdir(parents=True, exist_ok=True)
        resized_path = RESIZED_INPUT_ROOT / f"{image_path.stem}_max{MAX_TEST_SIDE}.jpg"
        if resized_path.exists():
            return resized_path
        image.thumbnail((MAX_TEST_SIDE, MAX_TEST_SIDE))
        image.save(resized_path, quality=92)
        return resized_path


if __name__ == "__main__":
    main()
