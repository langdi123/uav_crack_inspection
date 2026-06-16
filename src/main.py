"""Command-line entry point for UAV crack inspection demos."""

from __future__ import annotations

from dataclasses import asdict

from config import DEFAULT_PLANNER_CONFIG, OUTPUT_DIR
from core.path_planner import PlannerConfig, UAVPathPlanner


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
        "image_overlap_rate": "影像重叠率",
        "waypoint_count": "航点数量",
    }
    for key, value in asdict(result.metrics).items():
        label = labels.get(key, key)
        if isinstance(value, float):
            print(f"  {label}: {value:.4f}")
        else:
            print(f"  {label}: {value}")


if __name__ == "__main__":
    run_path_planning_demo()
