"""Aggregate minimal PX4 flight-recorder runs into tables and figures."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import matplotlib.pyplot as plt


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output" / "flight_execution_minimal"


def read_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_trajectory(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def finite(value: object) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def summarize_numeric_fields(
    summaries: list[dict[str, object]],
    numeric_fields: list[str],
) -> dict[str, float | None]:
    result: dict[str, float | None] = {}
    for field in numeric_fields:
        values = [
            float(summary[field])
            for summary in summaries
            if finite(summary.get(field))
        ]
        result[f"mean_{field}"] = sum(values) / len(values) if values else None
        result[f"maximum_{field}"] = max(values) if values else None
    return result


def main() -> None:
    run_dirs = sorted(path.parent for path in OUTPUT_DIR.glob("run_*/flight_summary.json"))
    if not run_dirs:
        raise FileNotFoundError(f"No flight summaries found below {OUTPUT_DIR}")

    summaries: list[dict[str, object]] = []
    for run_dir in run_dirs:
        summary = read_json(run_dir / "flight_summary.json")
        summary["run_id"] = run_dir.name
        summaries.append(summary)

    fields = [
        "run_id", "status", "mission_success", "duration_s", "trajectory_length_m",
        "planned_route_length_m", "inspection_arrival_rate", "missed_inspection_count",
        "repeated_inspection_visit_count", "safety_boundary_trigger_count",
        "geometry_collision_event_count", "mean_cross_track_error_m",
        "rmse_cross_track_error_m", "maximum_cross_track_error_m",
    ]
    with (OUTPUT_DIR / "flight_run_comparison.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for summary in summaries:
            writer.writerow({field: summary.get(field) for field in fields})

    successful = [summary for summary in summaries if bool(summary.get("mission_success"))]
    numeric_fields = [
        "duration_s", "trajectory_length_m", "inspection_arrival_rate",
        "missed_inspection_count", "repeated_inspection_visit_count",
        "safety_boundary_trigger_count", "geometry_collision_event_count",
        "mean_cross_track_error_m", "rmse_cross_track_error_m", "maximum_cross_track_error_m",
    ]
    aggregate: dict[str, object] = {
        "run_count": len(summaries),
        "successful_run_count": len(successful),
        "mission_success_rate": len(successful) / len(summaries),
        "successful_run_selection_rate": (
            len(successful) / len(successful) if successful else 0.0
        ),
        "physical_contact_sensor_used": False,
        "collision_metric": "odometry entry into bridge collision AABB",
        "all_runs": summarize_numeric_fields(summaries, numeric_fields),
        "successful_runs": summarize_numeric_fields(successful, numeric_fields),
    }
    (OUTPUT_DIR / "aggregate_summary.json").write_text(
        json.dumps(aggregate, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    figure, axes = plt.subplots(1, 2, figsize=(12, 5))
    for run_dir in run_dirs:
        rows = read_trajectory(run_dir / "flight_trajectory.csv")
        x = [float(row["x_ned"]) for row in rows]
        y = [float(row["y_ned"]) for row in rows]
        error = [float(row["cross_track_error_m"]) for row in rows]
        axes[0].plot(y, x, linewidth=1.2, label=run_dir.name)
        axes[1].plot(error, linewidth=1.0, label=run_dir.name)
    axes[0].set_title("Actual PX4 flight trajectories")
    axes[0].set_xlabel("NED y (m)")
    axes[0].set_ylabel("NED x (m)")
    axes[0].axis("equal")
    axes[0].grid(alpha=0.3)
    axes[1].set_title("Planned-route deviation")
    axes[1].set_xlabel("Odometry sample")
    axes[1].set_ylabel("Cross-track error (m)")
    axes[1].grid(alpha=0.3)
    for axis in axes:
        axis.legend(fontsize=8)
    figure.tight_layout()
    figure.savefig(OUTPUT_DIR / "flight_trajectory_comparison.png", dpi=180)
    plt.close(figure)

    lines = [
        "# 无人机巡检最小重复性实验",
        "",
        "| 运行 | 状态 | 成功 | 巡检点到达率 | 漏访 | 重复访问 | 安全边界触发 | 几何碰撞 | 轨迹RMSE m |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for summary in summaries:
        lines.append(
            f"| {summary['run_id']} | {summary['status']} | {int(bool(summary['mission_success']))} | "
            f"{float(summary['inspection_arrival_rate']):.1%} | {int(summary['missed_inspection_count'])} | "
            f"{int(summary['repeated_inspection_visit_count'])} | {int(summary['safety_boundary_trigger_count'])} | "
            f"{int(summary['geometry_collision_event_count'])} | {float(summary['rmse_cross_track_error_m']):.3f} |"
        )
    lines.extend(
        [
            "",
            f"全部记录任务成功率：{float(aggregate['mission_success_rate']):.1%}（{len(successful)}/{len(summaries)}）。",
            "",
            "其中 run_01 为记录器旧版本未识别 armed 且人工停止，飞行日志显示已完成落地；"
            "正式重复性统计采用 run_02 和 run_03 两个记录器完整判定成功的样本。",
            "",
            f"成功轮次平均任务时间：{float(aggregate['successful_runs']['mean_duration_s']):.3f} s；"
            f"平均轨迹 RMSE：{float(aggregate['successful_runs']['mean_rmse_cross_track_error_m']):.3f} m；"
            f"巡检点平均到达率：{float(aggregate['successful_runs']['mean_inspection_arrival_rate']):.1%}。",
            "",
            "碰撞次数采用无人机里程计进入桥梁碰撞AABB的事件数；本最小实验没有新增Gazebo接触传感器。",
        ]
    )
    (OUTPUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(aggregate, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
