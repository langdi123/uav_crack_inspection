"""Visualization helpers for UAV crack inspection demos."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager

from core.crack_detector import CrackDetectionResult


def save_crack_detection_visualization(
    result: CrackDetectionResult,
    output_path: str | Path,
) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _configure_chinese_font()

    overlay = result.original_rgb.copy()
    overlay[result.mask] = _blend(overlay[result.mask], np.array([239, 68, 68]), alpha=0.68)
    overlay[result.skeleton] = np.array([37, 99, 235])

    fig = plt.figure(figsize=(14, 7.2), facecolor="#f8fafc")
    grid = fig.add_gridspec(2, 3, width_ratios=[1, 1, 0.82], height_ratios=[1, 1], wspace=0.06, hspace=0.12)

    ax_original = fig.add_subplot(grid[0, 0])
    ax_mask = fig.add_subplot(grid[0, 1])
    ax_overlay = fig.add_subplot(grid[1, 0:2])
    ax_info = fig.add_subplot(grid[:, 2])

    ax_original.imshow(result.original_rgb)
    ax_original.set_title("原始墙体图像", fontsize=13)
    ax_mask.imshow(result.mask, cmap="gray")
    ax_mask.set_title("裂缝二值掩膜", fontsize=13)
    ax_overlay.imshow(overlay)
    ax_overlay.set_title("裂缝检测叠加结果", fontsize=13)

    for ax in (ax_original, ax_mask, ax_overlay):
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_edgecolor("#cbd5e1")

    ax_info.axis("off")
    ax_info.text(0.04, 0.96, "裂缝量化指标", fontsize=18, fontweight="bold", color="#0f172a", va="top")
    rows = [
        ("裂缝面积", f"{result.metrics.area_px} px"),
        ("骨架长度", f"{result.metrics.length_px} px"),
        ("平均宽度", f"{result.metrics.average_width_px:.2f} px"),
        ("最大宽度", f"{result.metrics.max_width_px} px"),
        ("连通裂缝数", f"{result.metrics.component_count}"),
        ("损伤等级", result.metrics.severity_level),
    ]

    y = 0.84
    for label, value in rows:
        ax_info.text(0.06, y, label, fontsize=11, color="#64748b", va="center")
        ax_info.text(0.94, y, value, fontsize=12, color="#0f172a", ha="right", va="center")
        ax_info.hlines(y - 0.055, 0.06, 0.94, color="#e2e8f0", linewidth=0.9)
        y -= 0.11

    ax_info.text(0.04, 0.18, "说明", fontsize=15, fontweight="bold", color="#0f172a")
    ax_info.text(
        0.06,
        0.11,
        "红色区域表示候选裂缝掩膜，蓝色线表示裂缝骨架。\n"
        "当前为传统图像处理基线，后续可替换为 U-Net 分割模型。",
        fontsize=10,
        color="#475569",
        linespacing=1.55,
        va="top",
    )

    fig.suptitle("墙体裂缝检测与量化基线", fontsize=20, fontweight="bold", color="#0f172a")
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return output_path


def _blend(base: np.ndarray, color: np.ndarray, alpha: float) -> np.ndarray:
    return (base * (1 - alpha) + color * alpha).astype(np.uint8)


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
