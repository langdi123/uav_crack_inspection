"""Generate defense-ready charts for the current CrackMamba experiment round."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.font_manager import FontProperties
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output" / "thesis_round_summary"
BENCHMARK_PATH = (
    PROJECT_ROOT
    / "output"
    / "segmentation_evaluation"
    / "thesis_benchmark"
    / "comparison"
    / "comparison.json"
)
THRESHOLD_PATH = (
    PROJECT_ROOT
    / "output"
    / "crackmamba_final_threshold_optimized"
    / "threshold_selection.json"
)
BEST_CASE = "wall_concrete_0894_7138_118"
CHINESE_FONT = FontProperties(fname="/mnt/c/Windows/Fonts/msyh.ttc")


def read_json(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def save_figure(figure: plt.Figure, name: str) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    figure.savefig(OUTPUT_DIR / name, dpi=180, bbox_inches="tight")
    plt.close(figure)


def add_bar_labels(axis: plt.Axes, bars: object, digits: int = 3) -> None:
    axis.bar_label(bars, fmt=f"%.{digits}f", padding=3, fontsize=8)


def plot_controlled_ablation(benchmark: dict[str, object]) -> None:
    by_name = {row["model"]: row for row in benchmark["ranking"]}
    names = [
        "Mamba",
        "Mamba + Boundary",
        "Mamba + Topology",
        "CrackMamba\n(Topology + Boundary)",
    ]
    metrics = [
        ("F1", "macro_f1", "#247BA0"),
        ("mIoU", "macro_mean_iou", "#70C1B3"),
        ("Crack completeness", "macro_crack_completeness", "#F25F5C"),
    ]
    x = np.arange(len(names))
    width = 0.24
    figure, axis = plt.subplots(figsize=(11, 6))
    for index, (label, key, color) in enumerate(metrics):
        values = [
            float(by_name["Mamba"][key]),
            float(by_name["Mamba + Boundary"][key]),
            float(by_name["Mamba + Topology"][key]),
            float(by_name["CrackMamba (Topology + Boundary, val-threshold)"][key]),
        ]
        bars = axis.bar(x + (index - 1) * width, values, width, label=label, color=color)
        add_bar_labels(axis, bars)
    axis.set_title(
        "CrackMamba受控消融实验（60张测试图像）",
        fontproperties=CHINESE_FONT,
        fontsize=15,
    )
    axis.set_ylabel("Score")
    axis.set_xticks(x, names)
    axis.set_ylim(0, 0.72)
    axis.grid(axis="y", alpha=0.2)
    axis.legend(ncols=3, loc="upper center")
    figure.tight_layout()
    save_figure(figure, "01_controlled_ablation.png")


def summary_macro(relative_path: str) -> dict[str, float]:
    summary = read_json(PROJECT_ROOT / relative_path)
    return {key: float(value) for key, value in summary["macro"].items()}


def plot_final_evolution() -> None:
    stages = [
        ("Base Mamba", summary_macro("output/segmentation_evaluation/crackmamba/summary.json")),
        (
            "Controlled\nCrackMamba",
            summary_macro(
                "output/segmentation_evaluation/"
                "crackmamba_topology_boundary_threshold_optimized/summary.json"
            ),
        ),
        ("Final raw", summary_macro("output/segmentation_evaluation/crackmamba_final/summary.json")),
        (
            "Final threshold",
            summary_macro(
                "output/segmentation_evaluation/"
                "crackmamba_final_threshold_optimized/summary.json"
            ),
        ),
        (
            "Final geometry",
            summary_macro(
                "output/segmentation_evaluation/crackmamba_final_geometry/summary.json"
            ),
        ),
    ]
    metrics = [
        ("Dice", "dice", "#247BA0"),
        ("Precision", "precision", "#F25F5C"),
        ("clDice", "cldice", "#70C1B3"),
        ("Boundary F1", "boundary_f1", "#FFB400"),
    ]
    x = np.arange(len(stages))
    width = 0.19
    figure, axis = plt.subplots(figsize=(12, 6.4))
    for index, (label, key, color) in enumerate(metrics):
        values = [macro[key] for _, macro in stages]
        bars = axis.bar(
            x + (index - 1.5) * width,
            values,
            width,
            label=label,
            color=color,
        )
        add_bar_labels(axis, bars)
    axis.set_title(
        "CrackMamba性能演进对比",
        fontproperties=CHINESE_FONT,
        fontsize=15,
    )
    axis.set_ylabel("Score")
    axis.set_xticks(x, [name for name, _ in stages])
    axis.set_ylim(0, 0.72)
    axis.grid(axis="y", alpha=0.2)
    axis.legend(ncols=4, loc="upper left")
    figure.tight_layout()
    save_figure(figure, "02_crackmamba_evolution.png")


def plot_threshold_selection() -> None:
    selection = read_json(THRESHOLD_PATH)
    rows = selection["candidates"]
    thresholds = [float(row["threshold"]) for row in rows]
    figure, axis = plt.subplots(figsize=(10, 6))
    for label, key, color in [
        ("Dice", "macro_dice", "#247BA0"),
        ("Precision", "macro_precision", "#F25F5C"),
        ("Recall", "macro_recall", "#70C1B3"),
    ]:
        axis.plot(
            thresholds,
            [float(row[key]) for row in rows],
            marker="o",
            linewidth=2,
            label=label,
            color=color,
        )
    selected = float(selection["selected_threshold"])
    axis.axvline(selected, color="#333333", linestyle="--", linewidth=1.5)
    axis.annotate(
        f"Selected threshold = {selected:.2f}",
        xy=(selected, float(selection["selected_macro_dice"])),
        xytext=(selected - 0.22, 0.625),
        arrowprops={"arrowstyle": "->", "color": "#333333"},
        fontsize=10,
    )
    axis.set_title(
        "Final CrackMamba验证集阈值选择",
        fontproperties=CHINESE_FONT,
        fontsize=15,
    )
    axis.set_xlabel("Foreground threshold")
    axis.set_ylabel("Validation score")
    axis.set_ylim(0.54, 0.84)
    axis.grid(alpha=0.2)
    axis.legend()
    figure.tight_layout()
    save_figure(figure, "03_final_threshold_selection.png")


def case_dice(csv_path: Path, case_id: str) -> float:
    with csv_path.open(newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            if row["case_id"] == case_id:
                return float(row["dice"])
    raise ValueError(f"Missing case {case_id} in {csv_path}")


def plot_qualitative_comparison() -> None:
    pack = (
        PROJECT_ROOT
        / "data"
        / "datasets"
        / "structure_crack"
        / "human_ground_truth"
        / "Dataset502_test"
    )
    panels = [
        ("Original image", pack / "images" / f"{BEST_CASE}.png", None),
        ("Reference mask", pack / "masks_draft" / f"{BEST_CASE}.png", None),
        (
            "Base Mamba",
            PROJECT_ROOT
            / "output"
            / "crackmamba_short_baseline"
            / "test_predictions"
            / f"{BEST_CASE}_overlay.png",
            PROJECT_ROOT
            / "output"
            / "segmentation_evaluation"
            / "crackmamba"
            / "per_case_metrics.csv",
        ),
        (
            "Controlled CrackMamba",
            PROJECT_ROOT
            / "output"
            / "crackmamba_topology_boundary_threshold_optimized"
            / "test_predictions"
            / f"{BEST_CASE}_overlay.png",
            PROJECT_ROOT
            / "output"
            / "segmentation_evaluation"
            / "crackmamba_topology_boundary_threshold_optimized"
            / "per_case_metrics.csv",
        ),
        (
            "Final geometry",
            PROJECT_ROOT
            / "output"
            / "crackmamba_final_geometry"
            / "test_predictions"
            / f"{BEST_CASE}_overlay.png",
            PROJECT_ROOT
            / "output"
            / "segmentation_evaluation"
            / "crackmamba_final_geometry"
            / "per_case_metrics.csv",
        ),
    ]
    figure, axes = plt.subplots(1, len(panels), figsize=(17, 4.2))
    for axis, (title, path, metrics_path) in zip(axes, panels):
        with Image.open(path) as image:
            axis.imshow(image.convert("RGB") if image.mode != "L" else image, cmap="gray")
        if metrics_path is not None:
            title += f"\nDice={case_dice(metrics_path, BEST_CASE):.3f}"
        axis.set_title(title, fontsize=10)
        axis.axis("off")
    figure.suptitle(
        f"典型样例定性对比：{BEST_CASE}",
        fontproperties=CHINESE_FONT,
        fontsize=14,
    )
    figure.tight_layout()
    save_figure(figure, "04_qualitative_best_case.png")


def main() -> None:
    benchmark = read_json(BENCHMARK_PATH)
    plot_controlled_ablation(benchmark)
    plot_final_evolution()
    plot_threshold_selection()
    plot_qualitative_comparison()
    print(f"Generated summary figures in {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
