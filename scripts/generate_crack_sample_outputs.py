"""Generate detection result images for every raw wall-crack sample."""

from __future__ import annotations

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from core.crack_detector import CrackDetector  # noqa: E402
from utils.visualizer import save_crack_detection_visualization  # noqa: E402


RAW_DIR = PROJECT_ROOT / "data" / "images" / "raw" / "wall_cracks"
OUTPUT_DIR = PROJECT_ROOT / "output" / "crack_detection_samples"


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    detector = CrackDetector()

    image_paths = sorted(
        path
        for path in RAW_DIR.glob("*")
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )

    for image_path in image_paths:
        result = detector.detect(image_path)
        output_path = OUTPUT_DIR / f"{image_path.stem}_result.png"
        save_crack_detection_visualization(result, output_path)

        print(f"{image_path.name} -> {output_path.relative_to(PROJECT_ROOT)}")
        print(f"  裂缝面积: {result.metrics.area_px} px")
        print(f"  骨架长度: {result.metrics.length_px} px")
        print(f"  平均宽度: {result.metrics.average_width_px:.2f} px")
        print(f"  最大宽度: {result.metrics.max_width_px} px")
        print(f"  连通裂缝数: {result.metrics.component_count}")
        print(f"  损伤等级: {result.metrics.severity_level}")


if __name__ == "__main__":
    main()
