"""Compare original-A* and improved-A* PX4 flight records."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output" / "flight_algorithm_comparison"
ORIGINAL_DIR = OUTPUT_DIR / "original_astar_run"
IMPROVED_DIR = PROJECT_ROOT / "output" / "flight_execution_minimal" / "run_03"
ORIGINAL_WAYPOINTS = OUTPUT_DIR / "original_astar_waypoints.json"
IMPROVED_WAYPOINTS = PROJECT_ROOT / "output" / "inspection_waypoints_3d.json"


def read_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def quaternion_to_euler_degrees(
    qw: float,
    qx: float,
    qy: float,
    qz: float,
) -> tuple[float, float, float]:
    roll = math.atan2(
        2.0 * (qw * qx + qy * qz),
        1.0 - 2.0 * (qx * qx + qy * qy),
    )
    pitch_argument = 2.0 * (qw * qy - qz * qx)
    pitch = math.asin(max(-1.0, min(1.0, pitch_argument)))
    yaw = math.atan2(
        2.0 * (qw * qz + qx * qy),
        1.0 - 2.0 * (qy * qy + qz * qz),
    )
    return tuple(math.degrees(value) for value in (roll, pitch, yaw))


def trajectory_arrays(rows: list[dict[str, str]]) -> dict[str, np.ndarray]:
    timestamp = np.array([int(row["timestamp_ns"]) for row in rows], dtype=np.int64)
    elapsed = (timestamp - timestamp[0]) / 1e9
    position = np.array(
        [
            [float(row["x_ned"]), float(row["y_ned"]), float(row["z_ned"])]
            for row in rows
        ]
    )
    attitude = np.array(
        [
            quaternion_to_euler_degrees(
                float(row["qw"]),
                float(row["qx"]),
                float(row["qy"]),
                float(row["qz"]),
            )
            for row in rows
        ]
    )
    attitude = np.degrees(np.unwrap(np.radians(attitude), axis=0))
    return {"time": elapsed, "position": position, "attitude": attitude}


def attitude_variation(arrays: dict[str, np.ndarray]) -> tuple[float, float, float]:
    position = arrays["position"]
    attitude = arrays["attitude"]
    airborne = position[:, 2] < -1.0
    airborne_attitude = attitude[airborne]
    if len(airborne_attitude) < 2:
        return (0.0, 0.0, 0.0)
    difference = np.diff(airborne_attitude, axis=0)
    variation = np.abs(difference).sum(axis=0)
    return tuple(float(value) for value in variation)


def planned_positions(path: Path) -> np.ndarray:
    payload = read_json(path)
    return np.array(
        [
            [
                float(waypoint["x_ned"]),
                float(waypoint["y_ned"]),
                float(waypoint["z_ned"]),
            ]
            for waypoint in payload["waypoints"]
        ]
    )


def percent_reduction(original: float, improved: float) -> float:
    return (original - improved) / original if original else 0.0


def write_comparison(
    original_summary: dict[str, object],
    improved_summary: dict[str, object],
    original_variation: tuple[float, float, float],
    improved_variation: tuple[float, float, float],
) -> dict[str, object]:
    rows = []
    for method, summary, variation in (
        ("Original A* flight", original_summary, original_variation),
        ("Improved A* flight", improved_summary, improved_variation),
    ):
        rows.append(
            {
                "method": method,
                "mission_success": summary["mission_success"],
                "waypoint_count": summary["waypoint_count"],
                "planned_route_length_m": summary["planned_route_length_m"],
                "duration_s": summary["duration_s"],
                "trajectory_length_m": summary["trajectory_length_m"],
                "mean_cross_track_error_m": summary["mean_cross_track_error_m"],
                "rmse_cross_track_error_m": summary["rmse_cross_track_error_m"],
                "maximum_cross_track_error_m": summary["maximum_cross_track_error_m"],
                "inspection_arrival_rate": summary["inspection_arrival_rate"],
                "missed_inspection_count": summary["missed_inspection_count"],
                "repeated_inspection_visit_count": summary[
                    "repeated_inspection_visit_count"
                ],
                "safety_boundary_trigger_count": summary[
                    "safety_boundary_trigger_count"
                ],
                "geometry_collision_event_count": summary[
                    "geometry_collision_event_count"
                ],
                "cumulative_roll_variation_deg": variation[0],
                "cumulative_pitch_variation_deg": variation[1],
                "cumulative_yaw_variation_deg": variation[2],
            }
        )
    with (OUTPUT_DIR / "flight_algorithm_comparison.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    result = {
        "scope": "same_four_inspection_points_single_successful_run_per_method",
        "original": rows[0],
        "improved": rows[1],
        "improved_reductions": {
            "waypoint_count": percent_reduction(
                float(rows[0]["waypoint_count"]),
                float(rows[1]["waypoint_count"]),
            ),
            "planned_route_length": percent_reduction(
                float(rows[0]["planned_route_length_m"]),
                float(rows[1]["planned_route_length_m"]),
            ),
            "cumulative_roll_variation": percent_reduction(
                float(rows[0]["cumulative_roll_variation_deg"]),
                float(rows[1]["cumulative_roll_variation_deg"]),
            ),
            "cumulative_pitch_variation": percent_reduction(
                float(rows[0]["cumulative_pitch_variation_deg"]),
                float(rows[1]["cumulative_pitch_variation_deg"]),
            ),
            "cumulative_yaw_variation": percent_reduction(
                float(rows[0]["cumulative_yaw_variation_deg"]),
                float(rows[1]["cumulative_yaw_variation_deg"]),
            ),
        },
        "tracking_tradeoff": {
            "duration_change_s": float(rows[1]["duration_s"])
            - float(rows[0]["duration_s"]),
            "rmse_change_m": float(rows[1]["rmse_cross_track_error_m"])
            - float(rows[0]["rmse_cross_track_error_m"]),
            "note": (
                "The improved route reduces route complexity and attitude variation, "
                "while this single run has slightly higher duration and cross-track RMSE."
            ),
        },
        "collision_metric": "odometry entry into bridge collision AABB",
    }
    (OUTPUT_DIR / "flight_algorithm_comparison.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return result


def plot_planned_vs_actual(
    original_arrays: dict[str, np.ndarray],
    improved_arrays: dict[str, np.ndarray],
) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(12, 5.3), sharex=True, sharey=True)
    for axis, title, arrays, waypoint_path in (
        (
            axes[0],
            "Original A* PX4 flight",
            original_arrays,
            ORIGINAL_WAYPOINTS,
        ),
        (
            axes[1],
            "Improved A* PX4 flight",
            improved_arrays,
            IMPROVED_WAYPOINTS,
        ),
    ):
        planned = planned_positions(waypoint_path)
        actual = arrays["position"]
        axis.plot(
            planned[:, 1], planned[:, 0],
            linestyle="--", linewidth=1.8, color="#dc2626", label="planned",
        )
        axis.plot(
            actual[::8, 1], actual[::8, 0],
            linewidth=1.4, color="#2563eb", label="actual",
        )
        axis.set_title(title)
        axis.set_xlabel("NED y (m)")
        axis.set_ylabel("NED x (m)")
        axis.grid(alpha=0.3)
        axis.legend()
    figure.tight_layout()
    figure.savefig(OUTPUT_DIR / "planned_vs_actual_trajectory.png", dpi=180)
    plt.close(figure)


def plot_position_attitude(
    original_arrays: dict[str, np.ndarray],
    improved_arrays: dict[str, np.ndarray],
) -> None:
    figure, axes = plt.subplots(2, 2, figsize=(12, 8.2))
    colors = ("#2563eb", "#16a34a", "#dc2626")
    for row_index, (name, arrays) in enumerate(
        (("Original A*", original_arrays), ("Improved A*", improved_arrays))
    ):
        sample = slice(None, None, 10)
        time = arrays["time"][sample]
        for index, label in enumerate(("x", "y", "z")):
            axes[row_index, 0].plot(
                time,
                arrays["position"][sample, index],
                label=label,
                color=colors[index],
                linewidth=1.1,
            )
        for index, label in enumerate(("roll", "pitch", "yaw")):
            axes[row_index, 1].plot(
                time,
                arrays["attitude"][sample, index],
                label=label,
                color=colors[index],
                linewidth=1.0,
            )
        axes[row_index, 0].set_title(f"{name} position time series")
        axes[row_index, 0].set_ylabel("NED position (m)")
        axes[row_index, 1].set_title(f"{name} attitude time series")
        axes[row_index, 1].set_ylabel("Euler angle (deg)")
        for axis in axes[row_index]:
            axis.set_xlabel("Time (s)")
            axis.grid(alpha=0.3)
            axis.legend(ncol=3, fontsize=8)
    figure.tight_layout()
    figure.savefig(OUTPUT_DIR / "position_attitude_timeseries.png", dpi=180)
    plt.close(figure)


def write_supporting_documents(result: dict[str, object]) -> None:
    reductions = result["improved_reductions"]
    readme = f"""# 原始 A* 与改进 A* PX4 飞行对比

两种任务使用相同起降点、相同四个桥梁巡检点和相同 PX4/Gazebo 环境。原始 A* 使用无平滑、无安全膨胀、无结构距离惩罚的原始栅格航点；改进任务使用当前 16 点平滑三维任务。

## 主要结果

- 两种方法均完成 4/4 巡检点，漏访、重复访问、安全边界触发和 AABB 几何碰撞事件均为 0。
- 改进任务航点数减少 {reductions['waypoint_count']:.1%}。
- 改进任务规划路线长度减少 {reductions['planned_route_length']:.2%}。
- 飞行阶段累计滚转、俯仰和偏航波动分别减少 {reductions['cumulative_roll_variation']:.1%}、{reductions['cumulative_pitch_variation']:.1%} 和 {reductions['cumulative_yaw_variation']:.1%}。
- 本次单轮运行中，改进任务时间和横向 RMSE 略高，作为动态跟踪参数仍可继续优化，不隐去该结果。

碰撞指标为里程计进入桥梁碰撞 AABB 的事件数，不是物理接触传感器。
"""
    (OUTPUT_DIR / "README.md").write_text(readme, encoding="utf-8")

    model_info = {
        "model": "CrackMamba",
        "trainer": "nnUNetTrainerCrackMambaFinal__nnUNetPlans__2d",
        "checkpoint": str(
            PROJECT_ROOT
            / "crackmamba_workspace/nnUNet_results/"
            "Dataset502_SDNETStructureCrackSample/"
            "nnUNetTrainerCrackMambaFinal__nnUNetPlans__2d/"
            "fold_0/checkpoint_best.pth"
        ),
        "input": "848x480 capture center ROI -> aspect-preserving 256x256 letterbox",
        "output": "binary crack mask restored to original capture coordinates",
        "postprocessing": (
            "validation-selected geometry filter plus gazebo_sim_crack_assist_v2"
        ),
        "quality_gate": {
            "max_foreground_ratio": 0.05,
            "min_normalized_skeleton_length": 0.08,
            "max_normalized_skeleton_length": 0.80,
        },
        "latest_closed_loop": {
            "selected_captures": 4,
            "accepted": 2,
            "review_required": 2,
            "projected_defect_groups": 2,
            "projection_points": 816,
        },
    }
    (OUTPUT_DIR / "model_information.json").write_text(
        json.dumps(model_info, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    definitions = [
        ("路径长度", "相邻规划点欧氏距离之和", "栅格或米"),
        ("转向次数", "相邻航段方向发生变化的次数", "次"),
        ("累计转角", "各次航向变化绝对角度之和", "度"),
        ("横向误差", "里程计位置到规划折线的最短距离", "米"),
        ("轨迹 RMSE", "全部横向误差平方均值的平方根", "米"),
        ("巡检点到达率", "已到达巡检点数除以巡检点总数", "%"),
        ("姿态累计波动", "离地阶段相邻欧拉角变化绝对值之和", "度"),
        ("几何碰撞事件", "里程计由外部进入桥梁碰撞 AABB 的次数", "次"),
    ]
    with (OUTPUT_DIR / "metric_definitions.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.writer(file)
        writer.writerow(["metric", "definition", "unit"])
        writer.writerows(definitions)

    workflow = """# 人工复核流程

1. 每个巡检点选择最后一张有效稳定帧。
2. Final CrackMamba 生成原始掩码。
3. 应用验证集冻结的几何规则和仿真辅助筛选。
4. 检查前景比例和归一化骨架长度质量门。
5. 通过结果进入几何量化和三维定位。
6. 待复核结果对照原图、叠加图和掩码，由人工确认保留或删除。
7. 复核完成后重新生成缺陷 CSV、三维图和报告。

未通过质量门的结果不直接作为正式缺陷结论。
"""
    (OUTPUT_DIR / "manual_review_workflow.md").write_text(
        workflow, encoding="utf-8"
    )

    reproduction = """# 最小复现命令

```bash
python scripts/run_basic_path_planning_supplement.py
python scripts/run_minimal_calibrated_geometry.py
python scripts/export_original_astar_bridge_waypoints.py
python scripts/analyze_flight_algorithm_comparison.py
python scripts/run_inspection_closed_loop.py \\
  --capture-dir output/uav_inspection_captures_supplement_run03 \\
  --output-dir output/inspection_closed_loop_supplement_run03
```

PX4 原始 A* 飞行使用 `original_astar_waypoints.json` 作为 `waypoint_json` 参数。
"""
    (OUTPUT_DIR / "reproduction_commands.md").write_text(
        reproduction, encoding="utf-8"
    )


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    original_summary = read_json(ORIGINAL_DIR / "flight_summary.json")
    improved_summary = read_json(IMPROVED_DIR / "flight_summary.json")
    original_arrays = trajectory_arrays(
        read_csv(ORIGINAL_DIR / "flight_trajectory.csv")
    )
    improved_arrays = trajectory_arrays(
        read_csv(IMPROVED_DIR / "flight_trajectory.csv")
    )
    original_variation = attitude_variation(original_arrays)
    improved_variation = attitude_variation(improved_arrays)
    result = write_comparison(
        original_summary,
        improved_summary,
        original_variation,
        improved_variation,
    )
    plot_planned_vs_actual(original_arrays, improved_arrays)
    plot_position_attitude(original_arrays, improved_arrays)
    write_supporting_documents(result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
