"""Structure-aware UAV inspection path planner.

The module builds a high-slope protection and long-span bridge inspection
scene, plans an obstacle-aware route with an improved A* cost, and reports
engineering-style metrics. Compared with a shortest-path baseline, the planner
adds structural stand-off distance, crack risk priority, revisit constraints,
image overlap, and energy cost.
"""

from __future__ import annotations

import json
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
class InspectionStructure:
    name: str
    kind: str
    rect: tuple[int, int, int, int]


@dataclass(frozen=True)
class InspectionTarget:
    point: Point
    label: str
    structure_name: str
    structure_kind: str
    risk: float
    revisit_required: bool = False


_INTERACTIVE_HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>高边坡与桥梁裂缝无人机巡检路径规划</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      background: #f8fafc;
      color: #0f172a;
      font-family: "Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC", "Hiragino Sans GB", Arial, sans-serif;
    }
    .page {
      width: min(1380px, calc(100vw - 40px));
      margin: 24px auto;
    }
    .title {
      margin: 0 0 18px;
      text-align: center;
      font-size: 30px;
      font-weight: 700;
      letter-spacing: 0;
    }
    .layout {
      display: grid;
      grid-template-columns: minmax(680px, 1fr) 280px;
      gap: 28px;
      align-items: stretch;
    }
    .map-panel {
      background: #eaf4ff;
      border: 1px solid #cbd5e1;
      padding: 16px;
      min-height: 680px;
    }
    .info-panel {
      padding: 18px 10px;
    }
    .section-title {
      margin: 0 0 18px;
      font-size: 26px;
      font-weight: 800;
    }
    .metric-row {
      display: flex;
      justify-content: space-between;
      gap: 16px;
      padding: 14px 0;
      border-bottom: 1px solid #e2e8f0;
      font-size: 17px;
    }
    .metric-row span { color: #64748b; }
    .metric-row strong { font-weight: 500; }
    .legend {
      margin-top: 42px;
      display: grid;
      gap: 14px;
      font-size: 17px;
    }
    .legend-item {
      display: grid;
      grid-template-columns: 44px 1fr;
      align-items: center;
      gap: 12px;
    }
    .legend-line {
      width: 38px;
      height: 0;
      border-top: 5px solid #2563eb;
    }
    .legend-dot {
      width: 15px;
      height: 15px;
      border-radius: 999px;
      background: #f59e0b;
      justify-self: center;
    }
    .legend-start {
      width: 15px;
      height: 15px;
      border-radius: 999px;
      background: #16a34a;
      justify-self: center;
    }
    .legend-end {
      color: #dc2626;
      font-size: 24px;
      font-weight: 900;
      line-height: 1;
      justify-self: center;
    }
    .legend-zone {
      width: 26px;
      height: 22px;
      border: 2px solid #ef4444;
      background: repeating-linear-gradient(135deg, #fee2e2 0 5px, transparent 5px 10px);
      justify-self: center;
    }
    .controls {
      display: grid;
      grid-template-columns: 96px 1fr 72px;
      align-items: center;
      gap: 14px;
      margin-top: 14px;
    }
    button {
      height: 38px;
      border: 0;
      background: #2563eb;
      color: #fff;
      font-size: 16px;
      border-radius: 6px;
      cursor: pointer;
    }
    button:hover { background: #1d4ed8; }
    input[type="range"] { width: 100%; accent-color: #2563eb; }
    .status {
      color: #475569;
      font-size: 15px;
      text-align: right;
    }
    svg {
      width: 100%;
      height: auto;
      display: block;
      background: #f8fbff;
    }
    .frame {
      fill: #f8fbff;
      stroke: #334155;
      stroke-width: 0.28;
    }
    .grid-line {
      stroke: #e2e8f0;
      stroke-width: 0.12;
    }
    .building {
      fill: #dbeafe;
      stroke: #1d4ed8;
      stroke-width: 0.22;
    }
    .bridge {
      fill: #dcfce7;
      stroke: #15803d;
      stroke-width: 0.22;
    }
    .limit-zone {
      fill: url(#diagonalHatch);
      stroke: #ef4444;
      stroke-width: 0.22;
    }
    .building-label {
      fill: #1e3a8a;
      font-size: 2.1px;
      text-anchor: middle;
      dominant-baseline: middle;
      font-weight: 600;
    }
    .bridge-label {
      fill: #166534;
      font-size: 2.1px;
      text-anchor: middle;
      dominant-baseline: middle;
      font-weight: 600;
    }
    .crack-point {
      fill: #f59e0b;
      stroke: #fff;
      stroke-width: 0.35;
    }
    .crack-label {
      fill: #92400e;
      font-size: 1.9px;
      font-weight: 600;
    }
    .route-full {
      fill: none;
      stroke: #93c5fd;
      stroke-width: 0.8;
      stroke-linecap: round;
      stroke-linejoin: round;
      opacity: 0.65;
    }
    .route-passed {
      fill: none;
      stroke: #2563eb;
      stroke-width: 0.85;
      stroke-linecap: round;
      stroke-linejoin: round;
    }
    .route-node {
      fill: #2563eb;
      stroke: #fff;
      stroke-width: 0.25;
      opacity: 0.95;
    }
    .start {
      fill: #16a34a;
      stroke: #fff;
      stroke-width: 0.4;
    }
    .goal {
      fill: #dc2626;
      stroke: #dc2626;
      stroke-width: 0.25;
    }
    .point-label {
      font-size: 2.0px;
      font-weight: 700;
    }
    .start-label { fill: #166534; }
    .goal-label { fill: #991b1b; }
    .axis-label {
      fill: #0f172a;
      font-size: 2.4px;
      font-weight: 600;
    }
    .uav-shadow {
      fill: #0f172a;
      opacity: 0.18;
    }
    .uav-body {
      fill: #0ea5e9;
      stroke: #075985;
      stroke-width: 0.22;
    }
    .uav-rotor {
      fill: #e0f2fe;
      stroke: #0369a1;
      stroke-width: 0.2;
    }
    .uav-arm {
      stroke: #075985;
      stroke-width: 0.28;
      stroke-linecap: round;
    }
    .uav-label {
      fill: #075985;
      font-size: 1.8px;
      font-weight: 700;
    }
    @media (max-width: 960px) {
      .layout { grid-template-columns: 1fr; }
      .map-panel { min-height: auto; }
      .info-panel { padding-top: 0; }
    }
  </style>
</head>
<body>
  <main class="page">
    <h1 class="title">高边坡与大跨桥梁裂缝无人机巡检路径规划</h1>
    <section class="layout">
      <div>
        <div class="map-panel">
          <svg id="map" viewBox="0 0 __WIDTH__ __HEIGHT__" aria-label="无人机巡检路径动态可视化">
            <defs>
              <pattern id="diagonalHatch" width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <rect width="3" height="3" fill="#fee2e2"></rect>
                <line x1="0" y1="0" x2="0" y2="3" stroke="#ef4444" stroke-width="0.35"></line>
              </pattern>
            </defs>
            <rect x="3" y="4" width="__INNER_WIDTH__" height="__INNER_HEIGHT__" class="frame"></rect>
            __GRID_SVG__
            __BUILDINGS_SVG__
            __TARGETS_SVG__
            <polyline points="__PATH_POINTS__" class="route-full"></polyline>
            <polyline id="routePassed" points="" class="route-passed"></polyline>
            <g id="routeNodes"></g>
            <circle cx="__START_X__" cy="__START_Y__" r="1.45" class="start"></circle>
            <text x="4" y="61" class="point-label start-label">A 起飞点</text>
            <path d="M __GOAL_X__ __GOAL_Y__ l -1.3 -1.3 m 1.3 1.3 l 1.3 -1.3 m -1.3 1.3 l -1.3 1.3 m 1.3 -1.3 l 1.3 1.3" class="goal"></path>
            <text x="86" y="61" class="point-label goal-label">B 降落点</text>
            <text x="43" y="68" class="axis-label">城市平面 X 方向 / m</text>
            <text x="-42" y="1.5" transform="rotate(-90)" class="axis-label">城市平面 Y 方向 / m</text>
            <g id="uav" transform="translate(__START_X__ __START_Y__)">
              <ellipse cx="0.25" cy="0.65" rx="2.2" ry="0.8" class="uav-shadow"></ellipse>
              <line x1="-1.6" y1="-1.6" x2="1.6" y2="1.6" class="uav-arm"></line>
              <line x1="-1.6" y1="1.6" x2="1.6" y2="-1.6" class="uav-arm"></line>
              <circle cx="-1.9" cy="-1.9" r="0.75" class="uav-rotor"></circle>
              <circle cx="1.9" cy="-1.9" r="0.75" class="uav-rotor"></circle>
              <circle cx="-1.9" cy="1.9" r="0.75" class="uav-rotor"></circle>
              <circle cx="1.9" cy="1.9" r="0.75" class="uav-rotor"></circle>
              <circle cx="0" cy="0" r="0.95" class="uav-body"></circle>
              <text x="2.8" y="-1.6" class="uav-label">无人机</text>
            </g>
          </svg>
        </div>
        <div class="controls">
          <button id="playButton" type="button">播放</button>
          <input id="progress" type="range" min="0" max="1000" value="0" />
          <div id="status" class="status">0%</div>
        </div>
      </div>
      <aside class="info-panel">
        <h2 class="section-title">规划指标</h2>
        __METRICS_HTML__
        <div class="legend">
          <h2 class="section-title">图例</h2>
          <div class="legend-item"><span class="legend-dot"></span><span>结构裂缝点</span></div>
          <div class="legend-item"><span class="legend-line"></span><span>巡检飞行路径</span></div>
          <div class="legend-item"><span class="legend-start"></span><span>起飞点 A</span></div>
          <div class="legend-item"><span class="legend-end">✖</span><span>降落点 B</span></div>
          <div class="legend-item"><span class="legend-zone"></span><span>结构安全边界</span></div>
        </div>
      </aside>
    </section>
  </main>
  <script>
    const pathPoints = __PATH_JSON__;
    const uav = document.getElementById("uav");
    const routePassed = document.getElementById("routePassed");
    const routeNodes = document.getElementById("routeNodes");
    const playButton = document.getElementById("playButton");
    const progressInput = document.getElementById("progress");
    const statusText = document.getElementById("status");

    const segmentLengths = [];
    let totalLength = 0;
    for (let i = 1; i < pathPoints.length; i += 1) {
      const [x0, y0] = pathPoints[i - 1];
      const [x1, y1] = pathPoints[i];
      const length = Math.hypot(x1 - x0, y1 - y0);
      segmentLengths.push(length);
      totalLength += length;
    }

    pathPoints.forEach(([x, y], index) => {
      if (index === 0 || index === pathPoints.length - 1) return;
      const node = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      node.setAttribute("cx", x);
      node.setAttribute("cy", y);
      node.setAttribute("r", "0.65");
      node.setAttribute("class", "route-node");
      routeNodes.appendChild(node);
    });

    const durationMs = Math.max(9000, totalLength * 80);
    let playing = false;
    let startTime = 0;
    let progress = 0;
    let animationId = null;

    function getStateAt(progressValue) {
      const targetDistance = totalLength * progressValue;
      let travelled = 0;
      const passed = [pathPoints[0]];

      for (let i = 1; i < pathPoints.length; i += 1) {
        const segmentLength = segmentLengths[i - 1];
        const start = pathPoints[i - 1];
        const end = pathPoints[i];

        if (travelled + segmentLength >= targetDistance) {
          const ratio = segmentLength === 0 ? 0 : (targetDistance - travelled) / segmentLength;
          const x = start[0] + (end[0] - start[0]) * ratio;
          const y = start[1] + (end[1] - start[1]) * ratio;
          const angle = Math.atan2(end[1] - start[1], end[0] - start[0]) * 180 / Math.PI;
          passed.push([x, y]);
          return { x, y, angle, passed };
        }

        travelled += segmentLength;
        passed.push(end);
      }

      const last = pathPoints[pathPoints.length - 1];
      return { x: last[0], y: last[1], angle: 0, passed: pathPoints };
    }

    function render(progressValue) {
      progress = Math.max(0, Math.min(1, progressValue));
      const state = getStateAt(progress);
      uav.setAttribute("transform", `translate(${state.x} ${state.y}) rotate(${state.angle})`);
      routePassed.setAttribute("points", state.passed.map(([x, y]) => `${x},${y}`).join(" "));
      progressInput.value = Math.round(progress * 1000);
      statusText.textContent = `${Math.round(progress * 100)}%`;
      if (progress >= 1) {
        playing = false;
        playButton.textContent = "重播";
        cancelAnimationFrame(animationId);
      }
    }

    function tick(now) {
      if (!playing) return;
      const elapsed = now - startTime;
      render(elapsed / durationMs);
      animationId = requestAnimationFrame(tick);
    }

    playButton.addEventListener("click", () => {
      if (playing) {
        playing = false;
        playButton.textContent = "继续";
        cancelAnimationFrame(animationId);
        return;
      }
      if (progress >= 1) render(0);
      playing = true;
      playButton.textContent = "暂停";
      startTime = performance.now() - progress * durationMs;
      animationId = requestAnimationFrame(tick);
    });

    progressInput.addEventListener("input", () => {
      playing = false;
      playButton.textContent = progress >= 1 ? "重播" : "播放";
      cancelAnimationFrame(animationId);
      render(Number(progressInput.value) / 1000);
    });

    render(0);
  </script>
</body>
</html>
"""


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
    desired_standoff_distance: float = 4.0
    standoff_weight: float = 0.05
    risk_priority_weight: float = 10.0


@dataclass(frozen=True)
class PlannerMetrics:
    path_length: float
    turns: int
    energy_cost: float
    battery_remaining: float
    target_coverage: float
    risk_weighted_coverage: float
    image_overlap_rate: float
    revisit_count: int
    structure_balance_score: float
    waypoint_count: int


@dataclass(frozen=True)
class PlanningResult:
    grid: np.ndarray
    inspection_targets: list[InspectionTarget]
    ordered_targets: list[InspectionTarget]
    path: list[Point]
    metrics: PlannerMetrics


class UAVPathPlanner:
    """Plan an inspection route in a grid map with static obstacles."""

    def __init__(self, config: PlannerConfig | None = None) -> None:
        self.config = config or PlannerConfig()

    def build_demo_grid(self) -> np.ndarray:
        """Create a high-slope and bridge map with close-flight restricted zones."""
        cfg = self.config
        grid = np.zeros((cfg.grid_height, cfg.grid_width), dtype=np.uint8)

        # Each rectangle represents a protection structure or bridge component.
        # The UAV must keep a stand-off distance, while cracks sit near edges.
        for structure in self._inspection_structures():
            x0, y0, x1, y1 = structure.rect
            self._paint_rect(grid, x0=x0, y0=y0, x1=x1, y1=y1)

        if cfg.safety_margin > 0:
            grid = self._inflate_obstacles(grid, cfg.safety_margin)

        grid[cfg.start[1], cfg.start[0]] = 0
        grid[cfg.goal[1], cfg.goal[0]] = 0
        return grid

    def plan(self, structure_kind_filter: str | None = None) -> PlanningResult:
        grid = self.build_demo_grid()
        targets = self._generate_inspection_targets(grid)
        if structure_kind_filter:
            targets = [
                target
                for target in targets
                if target.structure_kind == structure_kind_filter
            ]
        ordered_targets = self._risk_aware_order(self.config.start, targets)
        route_points = [self.config.start, *[target.point for target in ordered_targets], self.config.goal]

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

        for structure in self._inspection_structures():
            x0, y0, x1, y1 = structure.rect
            is_bridge = structure.kind == "bridge"
            block = Rectangle(
                (x0, y0),
                x1 - x0,
                y1 - y0,
                facecolor="#dcfce7" if is_bridge else "#dbeafe",
                edgecolor="#15803d" if is_bridge else "#1d4ed8",
                linewidth=1.3,
                zorder=2,
            )
            ax.add_patch(block)
            ax.text(
                (x0 + x1) / 2,
                (y0 + y1) / 2,
                structure.name,
                ha="center",
                va="center",
                fontsize=10,
                color="#166534" if is_bridge else "#1e3a8a",
            )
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
            tx, ty = zip(*[target.point for target in result.inspection_targets])
            ax.scatter(tx, ty, c="#f59e0b", s=80, marker="o", edgecolors="white", linewidths=1.1, label="结构裂缝点", zorder=4)
            for target in result.inspection_targets:
                x, y = target.point
                ax.text(x + 1.0, y - 1.2, target.label, fontsize=9, color="#92400e", zorder=5)

        if result.path:
            px, py = zip(*result.path)
            ax.plot(px, py, color="#2563eb", linewidth=3.0, label="巡检飞行路径", zorder=5)
            ax.scatter(*self.config.start, c="#16a34a", s=130, marker="o", edgecolors="white", linewidths=1.2, label="起飞点 A", zorder=6)
            ax.scatter(*self.config.goal, c="#dc2626", s=150, marker="X", linewidths=2.0, label="降落点 B", zorder=6)
            ax.text(self.config.start[0] - 3.0, self.config.start[1] - 2.2, "A 起飞点", fontsize=10, color="#166534")
            ax.text(self.config.goal[0] - 6.0, self.config.goal[1] - 2.2, "B 降落点", fontsize=10, color="#991b1b")

        ax.set_title("高边坡与大跨桥梁裂缝无人机巡检路径规划", fontsize=18, pad=14, color="#0f172a")
        ax.set_xlabel("巡检走廊 X 方向 / m", fontsize=12)
        ax.set_ylabel("坡面高度 / 桥梁构件 Y 方向 / m", fontsize=12)
        ax.grid(color="#e2e8f0", linewidth=0.7)
        ax.set_xlim(0, self.config.grid_width)
        ax.set_ylim(self.config.grid_height, 0)

        self._draw_info_panel(info_ax, result)

        fig.savefig(output_path, dpi=180)
        plt.close(fig)
        return output_path

    def save_interactive_visualization(self, result: PlanningResult, output_path: str | Path) -> Path:
        """Save a browser-based visualization that animates the UAV route."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        metric_rows = [
            ("路径长度", f"{result.metrics.path_length:.1f} m"),
            ("转向次数", f"{result.metrics.turns} 次"),
            ("重点覆盖", f"{result.metrics.target_coverage:.1%}"),
            ("风险覆盖", f"{result.metrics.risk_weighted_coverage:.1%}"),
            ("影像重叠率", f"{result.metrics.image_overlap_rate:.1%}"),
            ("复拍次数", f"{result.metrics.revisit_count} 次"),
            ("预计耗电", f"{result.metrics.energy_cost:.1f}"),
            ("剩余电量", f"{result.metrics.battery_remaining:.1f}"),
        ]
        metrics_html = "\n".join(
            f'<div class="metric-row"><span>{label}</span><strong>{value}</strong></div>'
            for label, value in metric_rows
        )

        buildings_svg = []
        for structure in self._inspection_structures():
            x0, y0, x1, y1 = structure.rect
            width = x1 - x0
            height = y1 - y0
            structure_class = "bridge" if structure.kind == "bridge" else "building"
            label_class = "bridge-label" if structure.kind == "bridge" else "building-label"
            buildings_svg.append(
                f'<rect x="{x0 - 1}" y="{y0 - 1}" width="{width + 2}" height="{height + 2}" '
                'class="limit-zone" />'
            )
            buildings_svg.append(
                f'<rect x="{x0}" y="{y0}" width="{width}" height="{height}" class="{structure_class}" />'
            )
            buildings_svg.append(
                f'<text x="{(x0 + x1) / 2}" y="{(y0 + y1) / 2 + 1}" class="{label_class}">'
                f"{structure.name}</text>"
            )

        targets_svg = []
        for target in result.inspection_targets:
            x, y = target.point
            targets_svg.append(f'<circle cx="{x}" cy="{y}" r="1.25" class="crack-point" />')
            targets_svg.append(f'<text x="{x + 1.4}" y="{y - 1.2}" class="crack-label">{target.label}</text>')

        grid_svg = []
        for x in range(10, self.config.grid_width, 10):
            grid_svg.append(f'<line x1="{x}" y1="4" x2="{x}" y2="{self.config.grid_height - 4}" class="grid-line" />')
        for y in range(10, self.config.grid_height, 10):
            grid_svg.append(f'<line x1="3" y1="{y}" x2="{self.config.grid_width - 3}" y2="{y}" class="grid-line" />')

        path_points = " ".join(f"{x},{y}" for x, y in result.path)
        html = _INTERACTIVE_HTML_TEMPLATE
        replacements = {
            "__WIDTH__": str(self.config.grid_width),
            "__HEIGHT__": str(self.config.grid_height),
            "__INNER_WIDTH__": str(self.config.grid_width - 6),
            "__INNER_HEIGHT__": str(self.config.grid_height - 8),
            "__GRID_SVG__": "\n".join(grid_svg),
            "__BUILDINGS_SVG__": "\n".join(buildings_svg),
            "__TARGETS_SVG__": "\n".join(targets_svg),
            "__PATH_POINTS__": path_points,
            "__START_X__": str(self.config.start[0]),
            "__START_Y__": str(self.config.start[1]),
            "__GOAL_X__": str(self.config.goal[0]),
            "__GOAL_Y__": str(self.config.goal[1]),
            "__PATH_JSON__": json.dumps(result.path, ensure_ascii=False),
            "__METRICS_HTML__": metrics_html,
        }
        for key, value in replacements.items():
            html = html.replace(key, value)

        output_path.write_text(html, encoding="utf-8")
        return output_path

    def _generate_inspection_targets(self, grid: np.ndarray) -> list[InspectionTarget]:
        candidates = [
            InspectionTarget((20, 21), "坡顶裂缝1", "坡顶截水沟", "slope", 0.72),
            InspectionTarget((48, 21), "坡顶裂缝2", "坡顶截水沟", "slope", 0.88, True),
            InspectionTarget((78, 21), "锚固裂缝", "坡顶截水沟", "slope", 0.80),
            InspectionTarget((30, 35), "框架梁裂缝", "锚杆框架梁", "slope", 0.92, True),
            InspectionTarget((58, 35), "喷混裂缝", "锚杆框架梁", "slope", 0.66),
            InspectionTarget((42, 50), "挡墙裂缝", "喷混凝土坡面", "slope", 0.78),
            InspectionTarget((73, 50), "坡脚裂缝", "喷混凝土坡面", "slope", 0.84, True),
            InspectionTarget((50, 53), "桥梁梁体裂缝", "大跨桥梁箱梁", "bridge", 0.90, True),
        ]
        return [target for target in candidates if self._is_free(grid, target.point)]

    def _risk_aware_order(self, start: Point, targets: list[InspectionTarget]) -> list[InspectionTarget]:
        remaining = list(targets)
        ordered: list[InspectionTarget] = []
        current = start
        while remaining:
            nxt = min(
                remaining,
                key=lambda target: self._distance(current, target.point)
                - target.risk * self.config.risk_priority_weight,
            )
            ordered.append(nxt)
            if nxt.revisit_required:
                ordered.append(nxt)
            remaining = [target for target in remaining if target != nxt]
            current = nxt.point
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
                standoff_penalty = self._structure_standoff_penalty(neighbor)
                new_cost = cost_so_far[current] + step_cost + standoff_penalty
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

    def _calculate_metrics(self, path: list[Point], targets: list[InspectionTarget]) -> PlannerMetrics:
        cfg = self.config
        path_length = sum(self._distance(a, b) for a, b in zip(path[:-1], path[1:]))
        turns = self._count_turns(path)
        energy_cost = path_length * cfg.energy_per_meter + turns * cfg.turn_penalty
        covered = self._count_covered_targets(path, targets)
        target_coverage = covered / len(targets) if targets else 0.0
        covered_risk = sum(target.risk for target in targets if self._is_target_covered(path, target))
        total_risk = sum(target.risk for target in targets)
        risk_weighted_coverage = covered_risk / total_risk if total_risk else 0.0
        image_overlap_rate = self._estimate_overlap_rate(path)
        revisit_count = sum(1 for target in targets if target.revisit_required)
        covered_structures = {
            target.structure_name
            for target in targets
            if self._is_target_covered(path, target)
        }
        all_structures = {target.structure_name for target in targets}
        structure_balance_score = len(covered_structures) / len(all_structures) if all_structures else 0.0

        return PlannerMetrics(
            path_length=path_length,
            turns=turns,
            energy_cost=energy_cost,
            battery_remaining=max(cfg.battery_capacity - energy_cost, 0.0),
            target_coverage=target_coverage,
            risk_weighted_coverage=risk_weighted_coverage,
            image_overlap_rate=image_overlap_rate,
            revisit_count=revisit_count,
            structure_balance_score=structure_balance_score,
            waypoint_count=len(path),
        )

    def _count_covered_targets(self, path: list[Point], targets: list[InspectionTarget]) -> int:
        return sum(1 for target in targets if self._is_target_covered(path, target))

    def _is_target_covered(self, path: list[Point], target: InspectionTarget) -> bool:
        radius = self.config.overlap_radius
        return any(
            self._point_to_segment_distance(target.point, segment_start, segment_end) <= radius
            for segment_start, segment_end in zip(path[:-1], path[1:])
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
            ("风险覆盖", f"{result.metrics.risk_weighted_coverage:.1%}"),
            ("结构均衡", f"{result.metrics.structure_balance_score:.1%}"),
            ("影像重叠率", f"{result.metrics.image_overlap_rate:.1%}"),
            ("高风险复拍", f"{result.metrics.revisit_count} 次"),
            ("预计耗电", f"{result.metrics.energy_cost:.1f}"),
            ("剩余电量", f"{result.metrics.battery_remaining:.1f}"),
        ]
        y = 0.90
        for label, value in metric_rows:
            info_ax.text(0.06, y, label, fontsize=9.4, color="#64748b", va="center")
            info_ax.text(0.94, y, value, fontsize=10.2, color="#0f172a", ha="right", va="center")
            info_ax.hlines(y - 0.033, 0.06, 0.94, color="#e2e8f0", linewidth=0.9)
            y -= 0.070

        info_ax.text(0.05, 0.22, "图例", fontsize=15, fontweight="bold", color="#0f172a", va="top")
        legend_rows = [
            ("point", "#f59e0b", "结构裂缝点"),
            ("line", "#2563eb", "巡检飞行路径"),
            ("point", "#16a34a", "起飞点 A"),
            ("cross", "#dc2626", "降落点 B"),
            ("box", "#ef4444", "结构安全边界"),
        ]
        y = 0.16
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

    def _structure_standoff_penalty(self, point: Point) -> float:
        distances = [
            self._point_to_rect_distance(point, structure.rect)
            for structure in self._inspection_structures()
        ]
        if not distances:
            return 0.0
        nearest_distance = min(distances)
        distance_error = abs(nearest_distance - self.config.desired_standoff_distance)
        return distance_error * self.config.standoff_weight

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
    def _inspection_structures() -> list[InspectionStructure]:
        return [
            InspectionStructure("坡顶截水沟", "slope", (14, 13, 88, 18)),
            InspectionStructure("锚杆框架梁", "slope", (18, 27, 84, 32)),
            InspectionStructure("喷混凝土坡面", "slope", (22, 42, 80, 47)),
            InspectionStructure("大跨桥梁箱梁", "bridge", (30, 56, 70, 59)),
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
    def _point_to_rect_distance(point: Point, rect: tuple[int, int, int, int]) -> float:
        px, py = point
        x0, y0, x1, y1 = rect
        dx = max(x0 - px, 0, px - x1)
        dy = max(y0 - py, 0, py - y1)
        if dx == 0 and dy == 0:
            return 0.0
        return hypot(dx, dy)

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
