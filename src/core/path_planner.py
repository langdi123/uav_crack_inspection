"""Baseline UAV inspection path planner.

The module builds a 2D urban high-rise inspection scene, plans an
obstacle-aware route with A*, and reports engineering-style metrics that can
later be used in comparison figures: path length, target coverage, image
overlap, and energy cost.
"""

from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from math import hypot
from pathlib import Path
from typing import Iterable

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.patches import Rectangle


Point = tuple[int, int]


@dataclass(frozen=True)
class PlannerConfig:
    grid_width: int = 100
    grid_height: int = 70
    start: Point = (7, 63)
    goal: Point = (92, 63)
    battery_capacity: float = 230.0
    energy_per_meter: float = 1.0
    turn_penalty: float = 0.6
    overlap_radius: int = 6
    inspection_spacing: int = 12
    safety_margin: int = 1


@dataclass(frozen=True)
class PlannerMetrics:
    path_length: float
    turns: int
    energy_cost: float
    battery_remaining: float
    target_coverage: float
    image_overlap_rate: float
    waypoint_count: int


@dataclass(frozen=True)
class PlanningResult:
    grid: np.ndarray
    inspection_targets: list[Point]
    ordered_targets: list[Point]
    path: list[Point]
    metrics: PlannerMetrics


class UAVPathPlanner:
    """Plan an inspection route in a grid map with static obstacles."""

    def __init__(self, config: PlannerConfig | None = None) -> None:
        self.config = config or PlannerConfig()

    def build_demo_grid(self) -> np.ndarray:
        """Create a city block map with high-rise no-fly building footprints."""
        cfg = self.config
        grid = np.zeros((cfg.grid_height, cfg.grid_width), dtype=np.uint8)

        # Each rectangle represents a high-rise footprint / close-flight
        # restricted zone. Crack targets are placed on the outer wall edges.
        for x0, y0, x1, y1 in self._building_blocks():
            self._paint_rect(grid, x0=x0, y0=y0, x1=x1, y1=y1)

        if cfg.safety_margin > 0:
            grid = self._inflate_obstacles(grid, cfg.safety_margin)

        grid[cfg.start[1], cfg.start[0]] = 0
        grid[cfg.goal[1], cfg.goal[0]] = 0
        return grid

    def plan(self) -> PlanningResult:
        grid = self.build_demo_grid()
        targets = self._generate_inspection_targets(grid)
        ordered_targets = self._nearest_neighbor_order(self.config.start, targets)
        route_points = [self.config.start, *ordered_targets, self.config.goal]

        full_path: list[Point] = []
        for start, goal in zip(route_points[:-1], route_points[1:]):
            segment = self._astar(grid, start, goal)
            if not segment:
                continue
            segment = self._smooth_path(grid, segment)
            if full_path:
                segment = segment[1:]
            full_path.extend(segment)

        metrics = self._calculate_metrics(full_path, targets)
        return PlanningResult(
            grid=grid,
            inspection_targets=targets,
            ordered_targets=ordered_targets,
            path=full_path,
            metrics=metrics,
        )

    def save_visualization(self, result: PlanningResult, output_path: str | Path) -> Path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self._configure_chinese_font()

        fig = plt.figure(figsize=(13.5, 7.4), facecolor="#f8fafc")
        grid_spec = fig.add_gridspec(1, 2, width_ratios=[5.2, 1.25], wspace=0.06)
        ax = fig.add_subplot(grid_spec[0, 0])
        info_ax = fig.add_subplot(grid_spec[0, 1])
        info_ax.axis("off")
        info_ax.set_facecolor("#f8fafc")
        ax.set_facecolor("#eef6ff")

        ax.add_patch(
            Rectangle(
                (3, 4),
                self.config.grid_width - 6,
                self.config.grid_height - 8,
                facecolor="#f8fbff",
                edgecolor="#334155",
                linewidth=1.5,
                zorder=0,
            )
        )

        for x in range(10, self.config.grid_width, 10):
            ax.vlines(x, 4, self.config.grid_height - 4, color="#e2e8f0", linewidth=0.9, zorder=1)
        for y in range(10, self.config.grid_height, 10):
            ax.hlines(y, 3, self.config.grid_width - 3, color="#e2e8f0", linewidth=0.9, zorder=1)

        for index, (x0, y0, x1, y1) in enumerate(self._building_blocks(), start=1):
            block = Rectangle(
                (x0, y0),
                x1 - x0,
                y1 - y0,
                facecolor="#dbeafe",
                edgecolor="#1d4ed8",
                linewidth=1.3,
                zorder=2,
            )
            ax.add_patch(block)
            ax.text((x0 + x1) / 2, (y0 + y1) / 2, f"楼体{index}", ha="center", va="center", fontsize=10, color="#1e3a8a")
            ax.add_patch(
                Rectangle(
                    (x0 - 1.0, y0 - 1.0),
                    x1 - x0 + 2.0,
                    y1 - y0 + 2.0,
                    facecolor="none",
                    edgecolor="#ef4444",
                    hatch="///",
                    linewidth=0.9,
                    alpha=0.75,
                    zorder=2,
                )
            )

        if result.inspection_targets:
            tx, ty = zip(*result.inspection_targets)
            ax.scatter(tx, ty, c="#f59e0b", s=80, marker="o", edgecolors="white", linewidths=1.1, label="墙体裂缝点", zorder=4)
            for index, (x, y) in enumerate(result.inspection_targets, start=1):
                ax.text(x + 1.0, y - 1.2, f"裂缝{index}", fontsize=9, color="#92400e", zorder=5)

        if result.path:
            px, py = zip(*result.path)
            ax.plot(px, py, color="#2563eb", linewidth=3.0, label="巡检飞行路径", zorder=5)
            ax.scatter(*self.config.start, c="#16a34a", s=130, marker="o", edgecolors="white", linewidths=1.2, label="起飞点 A", zorder=6)
            ax.scatter(*self.config.goal, c="#dc2626", s=150, marker="X", linewidths=2.0, label="降落点 B", zorder=6)
            ax.text(self.config.start[0] - 3.0, self.config.start[1] - 2.2, "A 起飞点", fontsize=10, color="#166534")
            ax.text(self.config.goal[0] - 6.0, self.config.goal[1] - 2.2, "B 降落点", fontsize=10, color="#991b1b")

        ax.set_title("城市高楼阵列墙体裂缝无人机巡检路径规划", fontsize=18, pad=14, color="#0f172a")
        ax.set_xlabel("城市平面 X 方向 / m", fontsize=12)
        ax.set_ylabel("城市平面 Y 方向 / m", fontsize=12)
        ax.grid(color="#e2e8f0", linewidth=0.7)
        ax.set_xlim(0, self.config.grid_width)
        ax.set_ylim(self.config.grid_height, 0)

        self._draw_info_panel(info_ax, result)

        fig.savefig(output_path, dpi=180)
        plt.close(fig)
        return output_path

    def _generate_inspection_targets(self, grid: np.ndarray) -> list[Point]:
        candidates = [
            (31, 45),
            (50, 27),
            (57, 18),
            (68, 45),
            (83, 20),
        ]
        return [point for point in candidates if self._is_free(grid, point)]

    def _nearest_neighbor_order(self, start: Point, targets: list[Point]) -> list[Point]:
        remaining = set(targets)
        ordered: list[Point] = []
        current = start
        while remaining:
            nxt = min(remaining, key=lambda p: self._distance(current, p))
            ordered.append(nxt)
            remaining.remove(nxt)
            current = nxt
        return ordered

    def _smooth_path(self, grid: np.ndarray, path: list[Point]) -> list[Point]:
        if len(path) <= 2:
            return path

        smoothed = [path[0]]
        anchor_index = 0
        probe_index = 2
        while probe_index < len(path):
            if not self._has_line_of_sight(grid, path[anchor_index], path[probe_index]):
                smoothed.append(path[probe_index - 1])
                anchor_index = probe_index - 1
            probe_index += 1
        smoothed.append(path[-1])
        return smoothed

    def _has_line_of_sight(self, grid: np.ndarray, start: Point, goal: Point) -> bool:
        for point in self._bresenham_line(start, goal):
            if not self._is_free(grid, point):
                return False
        return True

    def _astar(self, grid: np.ndarray, start: Point, goal: Point) -> list[Point]:
        if not self._is_free(grid, start) or not self._is_free(grid, goal):
            return []

        frontier: list[tuple[float, Point]] = []
        heappush(frontier, (0.0, start))
        came_from: dict[Point, Point | None] = {start: None}
        cost_so_far: dict[Point, float] = {start: 0.0}

        while frontier:
            _, current = heappop(frontier)
            if current == goal:
                break

            for neighbor, step_cost in self._neighbors(grid, current):
                new_cost = cost_so_far[current] + step_cost
                if neighbor not in cost_so_far or new_cost < cost_so_far[neighbor]:
                    cost_so_far[neighbor] = new_cost
                    priority = new_cost + self._distance(neighbor, goal)
                    heappush(frontier, (priority, neighbor))
                    came_from[neighbor] = current

        if goal not in came_from:
            return []
        return self._reconstruct_path(came_from, goal)

    def _neighbors(self, grid: np.ndarray, point: Point) -> Iterable[tuple[Point, float]]:
        x, y = point
        candidates = [
            ((x + 1, y), 1.0),
            ((x - 1, y), 1.0),
            ((x, y + 1), 1.0),
            ((x, y - 1), 1.0),
            ((x + 1, y + 1), 1.414),
            ((x - 1, y - 1), 1.414),
            ((x + 1, y - 1), 1.414),
            ((x - 1, y + 1), 1.414),
        ]
        for neighbor, cost in candidates:
            if self._is_free(grid, neighbor):
                yield neighbor, cost

    def _calculate_metrics(self, path: list[Point], targets: list[Point]) -> PlannerMetrics:
        cfg = self.config
        path_length = sum(self._distance(a, b) for a, b in zip(path[:-1], path[1:]))
        turns = self._count_turns(path)
        energy_cost = path_length * cfg.energy_per_meter + turns * cfg.turn_penalty
        covered = self._count_covered_targets(path, targets)
        target_coverage = covered / len(targets) if targets else 0.0
        image_overlap_rate = self._estimate_overlap_rate(path)

        return PlannerMetrics(
            path_length=path_length,
            turns=turns,
            energy_cost=energy_cost,
            battery_remaining=max(cfg.battery_capacity - energy_cost, 0.0),
            target_coverage=target_coverage,
            image_overlap_rate=image_overlap_rate,
            waypoint_count=len(path),
        )

    def _count_covered_targets(self, path: list[Point], targets: list[Point]) -> int:
        radius = self.config.overlap_radius
        return sum(
            any(
                self._point_to_segment_distance(target, segment_start, segment_end) <= radius
                for segment_start, segment_end in zip(path[:-1], path[1:])
            )
            for target in targets
        )

    def _estimate_overlap_rate(self, path: list[Point]) -> float:
        if len(path) < 2:
            return 0.0
        capture_interval = 3.2
        footprint_diameter = max(self.config.overlap_radius * 2.0, 1.0)
        return max(0.0, min(0.95, 1.0 - capture_interval / footprint_diameter))

    @staticmethod
    def _draw_info_panel(info_ax, result: PlanningResult) -> None:
        info_ax.set_xlim(0, 1)
        info_ax.set_ylim(0, 1)
        info_ax.text(0.05, 0.96, "规划指标", fontsize=15, fontweight="bold", color="#0f172a", va="top")
        metric_rows = [
            ("路径长度", f"{result.metrics.path_length:.1f} m"),
            ("转向次数", f"{result.metrics.turns} 次"),
            ("重点覆盖", f"{result.metrics.target_coverage:.1%}"),
            ("影像重叠率", f"{result.metrics.image_overlap_rate:.1%}"),
            ("预计耗电", f"{result.metrics.energy_cost:.1f}"),
            ("剩余电量", f"{result.metrics.battery_remaining:.1f}"),
        ]
        y = 0.88
        for label, value in metric_rows:
            info_ax.text(0.06, y, label, fontsize=10, color="#64748b", va="center")
            info_ax.text(0.94, y, value, fontsize=11, color="#0f172a", ha="right", va="center")
            info_ax.hlines(y - 0.045, 0.06, 0.94, color="#e2e8f0", linewidth=0.9)
            y -= 0.095

        info_ax.text(0.05, 0.30, "图例", fontsize=15, fontweight="bold", color="#0f172a", va="top")
        legend_rows = [
            ("point", "#f59e0b", "墙体裂缝点"),
            ("line", "#2563eb", "巡检飞行路径"),
            ("point", "#16a34a", "起飞点 A"),
            ("cross", "#dc2626", "降落点 B"),
            ("box", "#ef4444", "楼体限飞边界"),
        ]
        y = 0.22
        for kind, color, label in legend_rows:
            if kind == "line":
                info_ax.plot([0.07, 0.20], [y, y], color=color, linewidth=3.2)
            elif kind == "cross":
                info_ax.scatter([0.135], [y], c=color, s=85, marker="X", linewidths=1.6)
            elif kind == "box":
                info_ax.add_patch(Rectangle((0.095, y - 0.025), 0.08, 0.05, facecolor="#fee2e2", edgecolor=color, hatch="///", linewidth=1.0))
            else:
                info_ax.scatter([0.135], [y], c=color, s=75, marker="o", edgecolors="white", linewidths=1.0)
            info_ax.text(0.25, y, label, fontsize=10.5, color="#0f172a", va="center")
            y -= 0.055

    @staticmethod
    def _paint_rect(grid: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> None:
        grid[y0:y1, x0:x1] = 1

    @staticmethod
    def _inflate_obstacles(grid: np.ndarray, margin: int) -> np.ndarray:
        inflated = grid.copy()
        ys, xs = np.where(grid == 1)
        for x, y in zip(xs, ys):
            x0 = max(0, x - margin)
            x1 = min(grid.shape[1], x + margin + 1)
            y0 = max(0, y - margin)
            y1 = min(grid.shape[0], y + margin + 1)
            inflated[y0:y1, x0:x1] = 1
        return inflated

    @staticmethod
    def _is_free(grid: np.ndarray, point: Point) -> bool:
        x, y = point
        return 0 <= x < grid.shape[1] and 0 <= y < grid.shape[0] and grid[y, x] == 0

    @staticmethod
    def _distance(a: Point, b: Point) -> float:
        return hypot(a[0] - b[0], a[1] - b[1])

    @staticmethod
    def _reconstruct_path(came_from: dict[Point, Point | None], goal: Point) -> list[Point]:
        current: Point | None = goal
        path: list[Point] = []
        while current is not None:
            path.append(current)
            current = came_from[current]
        path.reverse()
        return path

    @staticmethod
    def _count_turns(path: list[Point]) -> int:
        turns = 0
        for prev_point, current, next_point in zip(path[:-2], path[1:-1], path[2:]):
            v1 = (current[0] - prev_point[0], current[1] - prev_point[1])
            v2 = (next_point[0] - current[0], next_point[1] - current[1])
            if v1 != v2:
                turns += 1
        return turns

    @staticmethod
    def _building_blocks() -> list[tuple[int, int, int, int]]:
        return [
            (18, 12, 30, 26),
            (44, 12, 56, 26),
            (70, 12, 82, 26),
            (18, 38, 30, 52),
            (44, 38, 56, 52),
            (70, 38, 82, 52),
        ]

    @staticmethod
    def _bresenham_line(start: Point, goal: Point) -> Iterable[Point]:
        x0, y0 = start
        x1, y1 = goal
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        error = dx + dy

        while True:
            yield x0, y0
            if x0 == x1 and y0 == y1:
                break
            error2 = 2 * error
            if error2 >= dy:
                error += dy
                x0 += sx
            if error2 <= dx:
                error += dx
                y0 += sy

    @staticmethod
    def _point_to_segment_distance(point: Point, segment_start: Point, segment_end: Point) -> float:
        px, py = point
        ax, ay = segment_start
        bx, by = segment_end
        vx = bx - ax
        vy = by - ay
        wx = px - ax
        wy = py - ay
        length_sq = vx * vx + vy * vy
        if length_sq == 0:
            return hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, (wx * vx + wy * vy) / length_sq))
        projection_x = ax + t * vx
        projection_y = ay + t * vy
        return hypot(px - projection_x, py - projection_y)

    @staticmethod
    def _configure_chinese_font() -> None:
        available = {font.name for font in font_manager.fontManager.ttflist}
        preferred_fonts = [
            "Microsoft YaHei",
            "SimHei",
            "Noto Sans CJK SC",
            "WenQuanYi Micro Hei",
            "Arial Unicode MS",
        ]
        for font_name in preferred_fonts:
            if font_name in available:
                plt.rcParams["font.sans-serif"] = [font_name]
                break
        plt.rcParams["axes.unicode_minus"] = False
