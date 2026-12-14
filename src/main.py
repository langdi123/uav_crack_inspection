"""Command-line entry point for UAV crack inspection demos."""

from __future__ import annotations

import sys
from dataclasses import asdict

from config import DEFAULT_PLANNER_CONFIG, OUTPUT_DIR
from core.crack_detector import CrackDetector
from core.path_planner import PlannerConfig, UAVPathPlanner
from utils.visualizer import save_crack_detection_visualization


def run_path_planning_demo() -> None:
    config = PlannerConfig(**DEFAULT_PLANNER_CONFIG)
    planner = UAVPathPlanner(config)
    result = planner.plan()
    figure_path = planner.save_visualization(result, OUTPUT_DIR / "path_planning_baseline.png")
    html_path = planner.save_interactive_visualization(result, OUTPUT_DIR / "path_planning_visualization.html")

    print("无人机路径规划基线 demo 已完成。")
    print(f"结果图片：{figure_path}")
    print(f"动态页面：{html_path}")
    print("规划指标：")
    labels = {
        "path_length": "路径长度",
        "turns": "转向次数",
        "energy_cost": "预计耗电",
        "battery_remaining": "剩余电量",
        "target_coverage": "重点覆盖率",
        "risk_weighted_coverage": "风险加权覆盖率",
        "image_overlap_rate": "影像重叠率",
        "revisit_count": "高风险复拍次数",
        "structure_balance_score": "结构覆盖均衡度",
        "waypoint_count": "航点数量",
    }
    for key, value in asdict(result.metrics).items():
        label = labels.get(key, key)
        if isinstance(value, float):
            print(f"  {label}: {value:.4f}")
        else:
            print(f"  {label}: {value}")


def run_crack_detection_demo() -> None:
    detector = CrackDetector()
    structure_dataset_dir = OUTPUT_DIR.parent / "data" / "datasets" / "structure_crack" / "raw"
    structure_images = sorted(
        [
            path
            for path in structure_dataset_dir.rglob("*")
            if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
        ]
    )
    raw_image_dir = OUTPUT_DIR.parent / "data" / "images" / "raw" / "wall_cracks"
    real_images = sorted(
        [
            path
            for path in raw_image_dir.glob("*")
            if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
        ]
    )
    preferred_image = structure_dataset_dir / "bridge_crack" / "bridge_pier_crack_nara_294289.jpg"
    if preferred_image.exists():
        sample_path = preferred_image
    elif structure_images:
        sample_path = structure_images[0]
    else:
        sample_path = real_images[0] if real_images else detector.ensure_demo_image(OUTPUT_DIR / "sample_concrete_crack.png")
    result = detector.detect(sample_path)
    figure_path = save_crack_detection_visualization(
        result,
        OUTPUT_DIR / "crack_detection_baseline.png",
    )

    print("\n裂缝检测与量化基线 demo 已完成。")
    print(f"输入图片：{sample_path}")
    print(f"结果图片：{figure_path}")
    print("裂缝指标：")
    labels = {
        "area_px": "裂缝面积",
        "length_px": "骨架长度",
        "average_width_px": "平均宽度",
        "max_width_px": "最大宽度",
        "component_count": "连通裂缝数",
        "severity_level": "损伤等级",
    }
    for key, value in asdict(result.metrics).items():
        label = labels.get(key, key)
        if isinstance(value, float):
            print(f"  {label}: {value:.4f}")
        else:
            print(f"  {label}: {value}")


if __name__ == "__main__":
    # The demo emits Chinese labels, including when stdout is redirected on
    # Windows to a non-Unicode code page.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    run_path_planning_demo()
    run_crack_detection_demo()
