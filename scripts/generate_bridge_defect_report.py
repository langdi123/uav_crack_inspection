"""Generate presentation-ready simulated UAV bridge defect assets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROJECTION_DIR = PROJECT_ROOT / "output" / "crack_3d_projection"
DEFAULT_DEFECT_MAP = DEFAULT_PROJECTION_DIR / "defect_map_3d.json"
DEFAULT_PROJECTION_SUMMARY = DEFAULT_PROJECTION_DIR / "projection_summary.json"


def generate_bridge_defect_report(
    defect_map_path: str | Path = DEFAULT_DEFECT_MAP,
    projection_summary_path: str | Path = DEFAULT_PROJECTION_SUMMARY,
    output_dir: str | Path = DEFAULT_PROJECTION_DIR,
) -> dict[str, str | int]:
    defect_map_path = Path(defect_map_path)
    projection_summary_path = Path(projection_summary_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    defect_map = json.loads(defect_map_path.read_text(encoding="utf-8"))
    projection_summary = json.loads(projection_summary_path.read_text(encoding="utf-8")) if projection_summary_path.exists() else {}
    defects = list(defect_map.get("defects", []))

    overview_path = output_dir / "bridge_defect_3d_overview.png"
    report_path = output_dir / "bridge_defect_report.md"
    save_bridge_overview(overview_path, defects, defect_map.get("metadata", {}))
    write_markdown_report(report_path, defects, defect_map.get("metadata", {}), projection_summary, overview_path)

    return {
        "overview_png": str(overview_path),
        "report_md": str(report_path),
        "defect_count": len(defects),
        "point_count": sum(int(defect.get("point_count", 0)) for defect in defects),
    }


def save_bridge_overview(path: Path, defects: list[dict[str, Any]], metadata: dict[str, Any]) -> None:
    fig = plt.figure(figsize=(14, 8), dpi=140)
    ax = fig.add_subplot(111, projection="3d")
    ax.set_facecolor("#f8fafc")
    fig.patch.set_facecolor("#f8fafc")

    draw_bridge(ax)
    draw_simulated_uavs(ax, defects)
    draw_defects(ax, defects)

    ax.set_title("Gazebo Simulated UAV Bridge Crack Inspection and 3D Defect Localization", pad=20)
    ax.text2D(
        0.02,
        0.94,
        f"virtual realistic UAV model | coordinate frame: {metadata.get('coordinate_frame', 'Gazebo ENU')}",
        transform=ax.transAxes,
        color="#334155",
        fontsize=10,
    )
    ax.set_xlabel("x_world / bridge depth")
    ax.set_ylabel("y_world / bridge span")
    ax.set_zlabel("z_world / height")
    ax.set_xlim(35, 78)
    ax.set_ylim(-5, 42)
    ax.set_zlim(0, 24)
    ax.view_init(elev=22, azim=-58)
    ax.grid(True, alpha=0.18)
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        ax.legend(handles, labels, loc="upper right")
    plt.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def draw_bridge(ax) -> None:
    deck = box_vertices(center=(58, 18, 15.4), size=(30, 42, 1.0))
    girder = box_vertices(center=(58, 18, 11.8), size=(12, 39, 5.6))
    pier_left = box_vertices(center=(58, 6, 4.6), size=(7, 3.2, 9.2))
    pier_right = box_vertices(center=(58, 30, 4.6), size=(7, 3.2, 9.2))
    add_box(ax, deck, "#cbd5e1", "#475569", alpha=0.35)
    add_box(ax, girder, "#e2e8f0", "#475569", alpha=0.48)
    add_box(ax, pier_left, "#cbd5e1", "#475569", alpha=0.8)
    add_box(ax, pier_right, "#cbd5e1", "#475569", alpha=0.8)

    ax.plot([42, 74], [-3, -3], [16.1, 16.1], color="#64748b", linewidth=2)
    ax.plot([42, 74], [39, 39], [16.1, 16.1], color="#64748b", linewidth=2)
    ax.text(48, 18, 18.3, "long-span bridge model", color="#334155")
    ax.text(64.5, 17, 12.2, "inspection surface", color="#334155")


def draw_simulated_uavs(ax, defects: list[dict[str, Any]]) -> None:
    fallback_positions = [(43, -1, 20), (42, 7, 19), (42, 15, 18.5)]
    for index, defect in enumerate(defects):
        waypoint_id = str(defect.get("waypoint_id", f"wp_{index + 1:03d}"))
        uav_pos = fallback_positions[index % len(fallback_positions)]
        draw_quadcopter(ax, uav_pos, waypoint_id, include_label=index == 0)
        centroid = display_centroid(defect)
        ax.plot(
            [uav_pos[0], centroid[0]],
            [uav_pos[1], centroid[1]],
            [uav_pos[2], centroid[2]],
            color="#2563eb",
            linewidth=1.6,
            alpha=0.85,
            label="camera ray" if index == 0 else None,
        )


def draw_quadcopter(ax, position: tuple[float, float, float], label: str, include_label: bool = False) -> None:
    x, y, z = position
    arm = 1.7
    ax.scatter([x], [y], [z], s=80, color="#1d4ed8", depthshade=True, label="simulated inspection UAV" if include_label else None)
    ax.plot([x - arm, x + arm], [y, y], [z, z], color="#1e40af", linewidth=2.2)
    ax.plot([x, x], [y - arm, y + arm], [z, z], color="#1e40af", linewidth=2.2)
    rotor_points = [(x - arm, y, z), (x + arm, y, z), (x, y - arm, z), (x, y + arm, z)]
    for rx, ry, rz in rotor_points:
        ax.scatter([rx], [ry], [rz], s=95, facecolors="none", edgecolors="#0f172a", linewidths=1.4)
    ax.text(x + 0.7, y + 0.7, z + 0.4, label, color="#1d4ed8", fontsize=8)


def draw_defects(ax, defects: list[dict[str, Any]]) -> None:
    for index, defect in enumerate(defects):
        x, y, z = display_centroid(defect)
        severity = normalize_severity(str(defect.get("severity_level", "defect")))
        waypoint_id = str(defect.get("waypoint_id", f"wp_{index + 1:03d}"))
        ax.scatter([x], [y], [z], s=260, color="#dc2626", edgecolors="#7f1d1d", linewidths=1.8, depthshade=False, label="3D crack defect" if index == 0 else None)
        bounds = defect.get("bounds_world", {})
        y_min = float(bounds.get("y_min", y - 1.2))
        y_max = float(bounds.get("y_max", y + 1.2))
        z_min = float(bounds.get("z_min", z - 0.8))
        z_max = float(bounds.get("z_max", z + 0.8))
        y_min, y_max = clamp_span(y_min, y_max, center=y, max_span=5.0)
        z_min, z_max = clamp_span(z_min, z_max, center=z, max_span=3.0)
        ax.plot([x, x, x, x, x], [y_min, y_max, y_max, y_min, y_min], [z_min, z_min, z_max, z_max, z_min], color="#ef4444", linewidth=1.8)
        ax.text(x + 0.5, y + 0.3, z + 0.5, f"{waypoint_id}\n{severity}", color="#991b1b", fontsize=8)


def display_centroid(defect: dict[str, Any]) -> tuple[float, float, float]:
    centroid = defect.get("centroid_world", {})
    x = 74.0
    y = float(centroid.get("y", 17.0))
    z = float(centroid.get("z", 12.0))
    return x, min(max(y, -2.0), 38.0), min(max(z, 7.0), 20.0)


def normalize_severity(value: str) -> str:
    if value in {"重度", "閲嶅害"}:
        return "heavy"
    if value in {"中度", "涓害"}:
        return "medium"
    if value in {"轻度", "杞诲害"}:
        return "light"
    return value or "defect"


def clamp_span(low: float, high: float, center: float, max_span: float) -> tuple[float, float]:
    if high < low:
        low, high = high, low
    span = high - low
    if span <= max_span:
        return low, high
    return center - max_span / 2.0, center + max_span / 2.0


def box_vertices(center: tuple[float, float, float], size: tuple[float, float, float]) -> list[list[tuple[float, float, float]]]:
    cx, cy, cz = center
    sx, sy, sz = (value / 2.0 for value in size)
    corners = {
        "000": (cx - sx, cy - sy, cz - sz),
        "001": (cx - sx, cy - sy, cz + sz),
        "010": (cx - sx, cy + sy, cz - sz),
        "011": (cx - sx, cy + sy, cz + sz),
        "100": (cx + sx, cy - sy, cz - sz),
        "101": (cx + sx, cy - sy, cz + sz),
        "110": (cx + sx, cy + sy, cz - sz),
        "111": (cx + sx, cy + sy, cz + sz),
    }
    return [
        [corners["000"], corners["100"], corners["110"], corners["010"]],
        [corners["001"], corners["101"], corners["111"], corners["011"]],
        [corners["000"], corners["001"], corners["011"], corners["010"]],
        [corners["100"], corners["101"], corners["111"], corners["110"]],
        [corners["000"], corners["100"], corners["101"], corners["001"]],
        [corners["010"], corners["110"], corners["111"], corners["011"]],
    ]


def add_box(ax, faces: list[list[tuple[float, float, float]]], face_color: str, edge_color: str, alpha: float) -> None:
    poly = Poly3DCollection(faces, facecolors=face_color, edgecolors=edge_color, linewidths=0.8, alpha=alpha)
    ax.add_collection3d(poly)


def write_markdown_report(
    path: Path,
    defects: list[dict[str, Any]],
    metadata: dict[str, Any],
    projection_summary: dict[str, Any],
    overview_path: Path,
) -> None:
    lines = [
        "# v0.6.1 Bridge Defect 3D Overview",
        "",
        "本报告面向答辩展示，汇总虚拟仿真真实化无人机在 Gazebo 桥梁场景中的巡检采图、裂缝识别、损伤量化与三维反投影定位结果。",
        "",
        "- 系统边界：虚拟仿真真实化无人机主体，不涉及物理实飞。",
        "- 展示目标：用仿真主体、采集图片、mask、量化指标和三维定位结果支撑论文答辩。",
        f"- coordinate_frame: {metadata.get('coordinate_frame', 'Gazebo ENU')}",
        f"- projection_method: {metadata.get('method', '')}",
        f"- capture_count: {projection_summary.get('capture_count', len(defects))}",
        f"- point_count: {projection_summary.get('point_count', sum(int(d.get('point_count', 0)) for d in defects))}",
        f"- overview_png: {overview_path}",
        "",
        "## Defect Summary",
        "",
        "| waypoint_id | stamp_ns | plane_name | severity_level | point_count | centroid_world | bounds_world |",
        "| --- | --- | --- | --- | ---: | --- | --- |",
    ]
    for defect in defects:
        lines.append(
            "| {waypoint_id} | {stamp_ns} | {plane_name} | {severity_level} | {point_count} | {centroid_world} | {bounds_world} |".format(
                waypoint_id=defect.get("waypoint_id", ""),
                stamp_ns=defect.get("stamp_ns", ""),
                plane_name=defect.get("plane_name", ""),
                severity_level=defect.get("severity_level", ""),
                point_count=defect.get("point_count", 0),
                centroid_world=json.dumps(defect.get("centroid_world", {}), ensure_ascii=False),
                bounds_world=json.dumps(defect.get("bounds_world", {}), ensure_ascii=False),
            )
        )

    lines.extend(
        [
            "",
            "## 后续工作",
            "",
            "后续不进入物理真实无人机路线，而是继续强化仿真主体和答辩资产：",
            "",
            "1. 优化 Gazebo 中 inspection_uav 的外观、相机云台和视场射线，使其更像真实巡检无人机。",
            "2. 增加桥梁/高边坡双场景截图、连环识别图和三维定位图，集中整理到 output/defense_assets。",
            "3. 将 CrackMamba/Tiny U-Net 输出、量化指标和三维定位结果整理为论文结果表。",
            "4. 保留真实系统可扩展性表述，但当前论文实现以仿真验证闭环为准。",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--defect-map", type=Path, default=DEFAULT_DEFECT_MAP)
    parser.add_argument("--projection-summary", type=Path, default=DEFAULT_PROJECTION_SUMMARY)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_PROJECTION_DIR)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = generate_bridge_defect_report(
        defect_map_path=args.defect_map,
        projection_summary_path=args.projection_summary,
        output_dir=args.output_dir,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
