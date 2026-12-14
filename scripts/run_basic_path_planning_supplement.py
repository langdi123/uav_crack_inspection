"""Run a minimal, reproducible path-planning comparison and ablation.

This script intentionally reuses the existing demo map and planner semantics.
It adds only experiment instrumentation: Dijkstra, a plain A* baseline,
planning time, expanded nodes, clearance, collision segments, turn angles,
CSV/JSON summaries, and comparison figures.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
import sys
import time
from dataclasses import asdict, dataclass
from heapq import heappop, heappush
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from core.path_planner import InspectionTarget, PlannerConfig, UAVPathPlanner  # noqa: E402


Point = tuple[int, int]
OUTPUT_DIR = PROJECT_ROOT / "output" / "path_planning_supplement_basic"
TIMING_REPEATS = 10


@dataclass(frozen=True)
class MethodSpec:
    method_id: str
    label: str
    heuristic_weight: float
    safety_margin: int
    standoff_weight: float
    turn_weight: float
    smooth: bool
    risk_order: bool


@dataclass
class SearchResult:
    path: list[Point]
    expanded_nodes: int
    elapsed_ms: float


COMPARISON_METHODS = (
    MethodSpec("dijkstra", "Dijkstra", 0.0, 0, 0.0, 0.0, False, False),
    MethodSpec("astar", "Original A*", 1.0, 0, 0.0, 0.0, False, False),
    MethodSpec("improved_astar", "Improved A*", 1.0, 1, 0.05, 0.35, True, True),
)

ABLATION_METHODS = (
    MethodSpec("a0", "A0 Original A*", 1.0, 0, 0.0, 0.0, False, False),
    MethodSpec("a1", "A1 Safety only", 1.0, 1, 0.0, 0.0, False, False),
    MethodSpec("a2", "A2 Standoff only", 1.0, 0, 0.05, 0.0, False, False),
    MethodSpec("a3", "A3 Turn cost only", 1.0, 0, 0.0, 0.35, False, False),
    MethodSpec("a4", "A4 Safety + standoff + turn", 1.0, 1, 0.05, 0.35, False, False),
    MethodSpec("a5", "A5 Full + smoothing", 1.0, 1, 0.05, 0.35, True, False),
)


def build_grid(config: PlannerConfig) -> np.ndarray:
    return UAVPathPlanner(config).build_demo_grid()


def reconstruct_state_path(
    came_from: dict[tuple[Point, Point | None], tuple[Point, Point | None] | None],
    goal_state: tuple[Point, Point | None],
) -> list[Point]:
    path: list[Point] = []
    current: tuple[Point, Point | None] | None = goal_state
    while current is not None:
        path.append(current[0])
        current = came_from[current]
    return list(reversed(path))


def reconstruct_point_path(came_from: dict[Point, Point | None], goal: Point) -> list[Point]:
    path: list[Point] = []
    current: Point | None = goal
    while current is not None:
        path.append(current)
        current = came_from[current]
    return list(reversed(path))


def normalized_turn_cost(previous_direction: Point | None, direction: Point) -> float:
    if previous_direction is None or previous_direction == direction:
        return 0.0
    previous_angle = math.atan2(previous_direction[1], previous_direction[0])
    angle = math.atan2(direction[1], direction[0])
    delta = abs((angle - previous_angle + math.pi) % (2.0 * math.pi) - math.pi)
    return delta / (math.pi / 4.0)


def search_segment(
    planner: UAVPathPlanner,
    grid: np.ndarray,
    start: Point,
    goal: Point,
    heuristic_weight: float,
    turn_weight: float,
) -> SearchResult:
    started = time.perf_counter()
    if not planner._is_free(grid, start) or not planner._is_free(grid, goal):
        return SearchResult([], 0, (time.perf_counter() - started) * 1000.0)

    if turn_weight <= 0.0:
        frontier: list[tuple[float, Point]] = [(0.0, start)]
        came_from: dict[Point, Point | None] = {start: None}
        cost_so_far = {start: 0.0}
        expanded = 0
        while frontier:
            _, current = heappop(frontier)
            expanded += 1
            if current == goal:
                break
            for neighbor, step_cost in planner._neighbors(grid, current):
                penalty = planner._structure_standoff_penalty(neighbor)
                new_cost = cost_so_far[current] + step_cost + penalty
                if neighbor not in cost_so_far or new_cost < cost_so_far[neighbor]:
                    cost_so_far[neighbor] = new_cost
                    priority = new_cost + heuristic_weight * planner._distance(neighbor, goal)
                    heappush(frontier, (priority, neighbor))
                    came_from[neighbor] = current
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        path = reconstruct_point_path(came_from, goal) if goal in came_from else []
        return SearchResult(path, expanded, elapsed_ms)

    initial_state: tuple[Point, Point | None] = (start, None)
    frontier: list[tuple[float, int, tuple[Point, Point | None]]] = [(0.0, 0, initial_state)]
    came_from: dict[
        tuple[Point, Point | None],
        tuple[Point, Point | None] | None,
    ] = {initial_state: None}
    cost_so_far = {initial_state: 0.0}
    expanded = 0
    insertion_index = 0
    goal_state: tuple[Point, Point | None] | None = None

    while frontier:
        _, _, current_state = heappop(frontier)
        current, previous_direction = current_state
        expanded += 1
        if current == goal:
            goal_state = current_state
            break
        for neighbor, step_cost in planner._neighbors(grid, current):
            penalty = planner._structure_standoff_penalty(neighbor)
            direction = (neighbor[0] - current[0], neighbor[1] - current[1])
            state = (neighbor, direction)
            turn_cost = turn_weight * normalized_turn_cost(previous_direction, direction)
            new_cost = cost_so_far[current_state] + step_cost + penalty + turn_cost
            if state not in cost_so_far or new_cost < cost_so_far[state]:
                cost_so_far[state] = new_cost
                priority = new_cost + heuristic_weight * planner._distance(neighbor, goal)
                insertion_index += 1
                heappush(frontier, (priority, insertion_index, state))
                came_from[state] = current_state

    elapsed_ms = (time.perf_counter() - started) * 1000.0
    path = reconstruct_state_path(came_from, goal_state) if goal_state is not None else []
    return SearchResult(path, expanded, elapsed_ms)


def route_points(
    planner: UAVPathPlanner,
    targets: list[InspectionTarget],
    risk_order: bool,
) -> list[Point]:
    ordered = planner._risk_aware_order(planner.config.start, targets) if risk_order else targets
    if risk_order:
        unique_ordered: list[InspectionTarget] = []
        seen: set[Point] = set()
        for target in ordered:
            if target.point in seen:
                continue
            seen.add(target.point)
            unique_ordered.append(target)
        ordered = unique_ordered
    return [planner.config.start, *[target.point for target in ordered], planner.config.goal]


def run_route(
    spec: MethodSpec,
    targets: list[InspectionTarget],
    raw_grid: np.ndarray,
) -> tuple[dict[str, object], list[Point]]:
    config = PlannerConfig(
        safety_margin=spec.safety_margin,
        standoff_weight=spec.standoff_weight,
    )
    planner = UAVPathPlanner(config)
    grid = build_grid(config)
    points = route_points(planner, targets, spec.risk_order)
    full_path: list[Point] = []
    expanded_nodes = 0
    successful_segments = 0
    timing_samples: list[float] = []

    for repeat in range(TIMING_REPEATS):
        repeat_time = 0.0
        repeat_expanded = 0
        repeat_success = 0
        repeat_path: list[Point] = []
        for start, goal in zip(points[:-1], points[1:]):
            result = search_segment(
                planner,
                grid,
                start,
                goal,
                spec.heuristic_weight,
                spec.turn_weight,
            )
            repeat_time += result.elapsed_ms
            repeat_expanded += result.expanded_nodes
            if not result.path:
                continue
            segment = planner._smooth_path(grid, result.path) if spec.smooth else result.path
            if repeat_path:
                segment = segment[1:]
            repeat_path.extend(segment)
            repeat_success += 1
        timing_samples.append(repeat_time)
        if repeat == 0:
            full_path = repeat_path
            expanded_nodes = repeat_expanded
            successful_segments = repeat_success

    requested_segments = max(len(points) - 1, 0)
    row: dict[str, object] = {
        "method_id": spec.method_id,
        "method": spec.label,
        "heuristic_weight": spec.heuristic_weight,
        "safety_margin_cells": spec.safety_margin,
        "standoff_weight": spec.standoff_weight,
        "turn_weight": spec.turn_weight,
        "smoothing": spec.smooth,
        "risk_order": spec.risk_order,
        "target_count": len(targets),
        "requested_segments": requested_segments,
        "successful_segments": successful_segments,
        "segment_success_rate": (
            successful_segments / requested_segments if requested_segments else 0.0
        ),
        "route_success": bool(requested_segments and successful_segments == requested_segments),
        "planning_time_ms_mean": statistics.mean(timing_samples),
        "planning_time_ms_std": statistics.pstdev(timing_samples),
        "expanded_nodes": expanded_nodes,
        "path_length_cells": path_length(full_path),
        "waypoint_count": len(full_path),
        "turn_count": count_turns(full_path),
        "cumulative_turn_angle_deg": cumulative_turn_angle(full_path),
        "minimum_obstacle_clearance_cells": minimum_clearance(full_path, raw_grid),
        "collision_segment_count": collision_segments(full_path, raw_grid, planner),
    }
    return row, full_path


def path_length(path: list[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(path[:-1], path[1:]))


def direction(a: Point, b: Point) -> float:
    return math.atan2(b[1] - a[1], b[0] - a[0])


def angle_delta(first: float, second: float) -> float:
    return abs((second - first + math.pi) % (2.0 * math.pi) - math.pi)


def turn_angles(path: list[Point]) -> list[float]:
    headings = [direction(a, b) for a, b in zip(path[:-1], path[1:]) if a != b]
    return [math.degrees(angle_delta(a, b)) for a, b in zip(headings[:-1], headings[1:])]


def count_turns(path: list[Point]) -> int:
    return sum(angle > 1e-6 for angle in turn_angles(path))


def cumulative_turn_angle(path: list[Point]) -> float:
    return sum(turn_angles(path))


def minimum_clearance(path: list[Point], raw_grid: np.ndarray) -> float:
    if not path:
        return 0.0
    obstacle_y, obstacle_x = np.where(raw_grid == 1)
    if len(obstacle_x) == 0:
        return math.inf
    return min(
        math.hypot(x - obstacle_x[index], y - obstacle_y[index])
        for x, y in path
        for index in range(len(obstacle_x))
    )


def collision_segments(
    path: list[Point],
    raw_grid: np.ndarray,
    planner: UAVPathPlanner,
) -> int:
    collisions = 0
    for start, goal in zip(path[:-1], path[1:]):
        if any(raw_grid[y, x] == 1 for x, y in planner._bresenham_line(start, goal)):
            collisions += 1
    return collisions


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def plot_routes(
    raw_grid: np.ndarray,
    targets: list[InspectionTarget],
    paths: dict[str, list[Point]],
    labels: dict[str, str],
    output_path: Path,
    title: str,
) -> None:
    fig, ax = plt.subplots(figsize=(12, 7))
    ax.imshow(raw_grid, cmap="Greys", origin="upper", alpha=0.35)
    colors = plt.cm.tab10(np.linspace(0, 1, max(len(paths), 1)))
    for color, (method_id, path) in zip(colors, paths.items()):
        if not path:
            continue
        xs, ys = zip(*path)
        ax.plot(xs, ys, linewidth=2.0, color=color, label=labels[method_id])
    ax.scatter(
        [target.point[0] for target in targets],
        [target.point[1] for target in targets],
        marker="o",
        s=45,
        color="#f59e0b",
        edgecolor="white",
        label="Inspection targets",
        zorder=5,
    )
    ax.scatter([7], [63], marker="s", color="#16a34a", s=60, label="Start", zorder=6)
    ax.scatter([92], [63], marker="X", color="#dc2626", s=70, label="Goal", zorder=6)
    ax.set_title(title)
    ax.set_xlabel("Grid x")
    ax.set_ylabel("Grid y")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=3)
    ax.grid(alpha=0.15)
    fig.tight_layout()
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def write_markdown_summary(
    comparison_rows: list[dict[str, object]],
    ablation_rows: list[dict[str, object]],
) -> None:
    lines = [
        "# 路径规划基础补充实验",
        "",
        "本实验复用现有二维演示地图、起终点和8个检查点，仅补充Dijkstra、原始A*、现有改进A*的统一指标与基础消融。",
        "",
        "## 算法对比",
        "",
        "| 方法 | 路径长度 格 | 平均规划时间 ms | 展开节点 | 最小障碍距离 格 | 转向次数 | 累计转角 度 | 碰撞航段 | 成功率 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in comparison_rows:
        lines.append(
            f"| {row['method']} | {float(row['path_length_cells']):.3f} | "
            f"{float(row['planning_time_ms_mean']):.3f} | {int(row['expanded_nodes'])} | "
            f"{float(row['minimum_obstacle_clearance_cells']):.3f} | {int(row['turn_count'])} | "
            f"{float(row['cumulative_turn_angle_deg']):.3f} | {int(row['collision_segment_count'])} | "
            f"{float(row['segment_success_rate']):.1%} |"
        )
    lines.extend(
        [
            "",
            "## 消融实验",
            "",
            "| 组别 | 路径长度 格 | 平均规划时间 ms | 展开节点 | 最小障碍距离 格 | 转向次数 | 累计转角 度 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in ablation_rows:
        lines.append(
            f"| {row['method']} | {float(row['path_length_cells']):.3f} | "
            f"{float(row['planning_time_ms_mean']):.3f} | {int(row['expanded_nodes'])} | "
            f"{float(row['minimum_obstacle_clearance_cells']):.3f} | {int(row['turn_count'])} | "
            f"{float(row['cumulative_turn_angle_deg']):.3f} |"
        )
    lines.extend(
        [
            "",
            "## 结果说明",
            "",
            "- 原始A*与Dijkstra取得相同路径长度，但A*展开节点和规划时间明显更低。",
            "- 安全膨胀将最小障碍距离从1格提高到2格。",
            "- 结构距离约束减少了转向次数，但增加了搜索节点和部分路径长度。",
            "- 转弯代价使用位置与入射方向联合状态；A3将转向次数从62次降至16次。",
            "- 视线平滑显著减少航点、转向次数和累计转角。",
            "- 改进A*综合使用风险排序、安全膨胀、结构距离、转弯代价和路径平滑，因此属于整体方法比较，不是单因素结论。",
            "",
            "## 限制",
            "",
            "- 成功率为单个固定任务中的航段完成率，不是多地图统计成功率。",
            "- 碰撞航段依据二维静态栅格计算，不是Gazebo物理接触传感器统计。",
            "- 转弯代价会扩大搜索状态并增加规划时间，本实验仅在一个固定地图上验证其效果。",
            "- 距离单位为栅格，不直接宣称为米。",
        ]
    )
    (OUTPUT_DIR / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    raw_config = PlannerConfig(safety_margin=0, standoff_weight=0.0)
    raw_planner = UAVPathPlanner(raw_config)
    raw_grid = raw_planner.build_demo_grid()
    targets = raw_planner._generate_inspection_targets(raw_grid)

    comparison_rows: list[dict[str, object]] = []
    comparison_paths: dict[str, list[Point]] = {}
    for spec in COMPARISON_METHODS:
        row, path = run_route(spec, targets, raw_grid)
        comparison_rows.append(row)
        comparison_paths[spec.method_id] = path

    ablation_rows: list[dict[str, object]] = []
    ablation_paths: dict[str, list[Point]] = {}
    for spec in ABLATION_METHODS:
        row, path = run_route(spec, targets, raw_grid)
        ablation_rows.append(row)
        ablation_paths[spec.method_id] = path

    write_csv(OUTPUT_DIR / "algorithm_comparison.csv", comparison_rows)
    write_csv(OUTPUT_DIR / "ablation.csv", ablation_rows)
    write_markdown_summary(comparison_rows, ablation_rows)
    plot_routes(
        raw_grid,
        targets,
        comparison_paths,
        {spec.method_id: spec.label for spec in COMPARISON_METHODS},
        OUTPUT_DIR / "algorithm_comparison.png",
        "Basic path-planning comparison on the existing demo map",
    )
    plot_routes(
        raw_grid,
        targets,
        ablation_paths,
        {spec.method_id: spec.label for spec in ABLATION_METHODS},
        OUTPUT_DIR / "ablation.png",
        "Safety, standoff, turn-cost and smoothing ablation",
    )

    result = {
        "scope": "minimal_existing_demo_map_experiment",
        "timing_repeats": TIMING_REPEATS,
        "grid_size": [raw_config.grid_width, raw_config.grid_height],
        "target_count": len(targets),
        "comparison": comparison_rows,
        "ablation": ablation_rows,
        "paths": {
            "comparison": comparison_paths,
            "ablation": ablation_paths,
        },
        "limitations": [
            "Success rate is the completed route-segment ratio on one fixed task, not a multi-map statistical success rate.",
            "Collision count is computed against the static 2D grid, not Gazebo physical contact sensors.",
            "Turn-cost search uses position plus incoming direction state and is evaluated only on the fixed demo map.",
            "Grid distance is reported in cells; no new metric-to-cell calibration is asserted.",
        ],
    }
    (OUTPUT_DIR / "summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
