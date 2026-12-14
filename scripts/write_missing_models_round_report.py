"""Write the requested one-round comparison table for all completed models."""

from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "segmentation_evaluation" / "missing_models_round"
OUT.mkdir(parents=True, exist_ok=True)

SPECS = [
    ("Original U-Net", "CNN", "BN", "standard_unet", "standard_structure_unet/test_predictions"),
    ("Optimized U-Net", "CNN", "GN + val threshold", "standard_unet_optimized", "standard_structure_unet_optimized/test_predictions"),
    ("DeepLabV3+ Lite", "CNN + ASPP", "BN", "deeplabv3_lite", "deeplabv3_lite_structure/test_predictions"),
    ("SegFormer Lite", "Transformer", "LayerNorm", "segformer_lite", "segformer_lite/test_predictions"),
    ("USSA-Net Lite", "CNN + attention", "BN", "ussa_net_lite", "ussa_net_lite/test_predictions"),
    ("SCSegamba Lite", "gated state-space", "BN", "scsegamba_lite", "scsegamba_lite/test_predictions"),
    ("CrackMamba baseline", "Mamba", "architecture-native", "crackmamba", "crackmamba_short_baseline/test_predictions"),
    ("Ours (Final geometry)", "CrackMamba + geometry", "architecture-native", "crackmamba_final_geometry", "crackmamba_final_geometry/test_predictions"),
]

rows = []
for name, backbone, normalization, eval_name, pred_rel in SPECS:
    evaluation = json.loads((ROOT / "output" / "segmentation_evaluation" / eval_name / "summary.json").read_text(encoding="utf-8"))
    prediction = json.loads((ROOT / "output" / pred_rel / "prediction_summary.json").read_text(encoding="utf-8"))
    macro = evaluation["macro"]
    rows.append({
        "Method": name,
        "Backbone": backbone,
        "Normalization / Config": normalization,
        "F1 / Dice": macro.get("f1", macro.get("dice")),
        "mIoU": macro.get("mean_iou"),
        "Precision": macro.get("precision"),
        "Recall": macro.get("recall"),
        "clDice": macro.get("cldice"),
        "Boundary F1": macro.get("boundary_f1"),
        "Connectivity": macro.get("connectivity_score"),
        "Completeness": macro.get("crack_completeness"),
        "ms/case": prediction.get("milliseconds_per_case"),
        "evaluated_cases": evaluation.get("evaluated_cases"),
        "label_quality": evaluation.get("label_quality"),
    })

fields = list(rows[0])
with (OUT / "comparison_all_completed.csv").open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

def fmt(value):
    return "—" if value is None else f"{float(value):.4f}"

lines = [
    "# 已完成模型对比（一组统一数据）",
    "",
    "统一协议：64 张训练图、8 张验证图、256×256 输入、batch=1、20 epochs、每轮 8 次更新，共 160 次优化更新；固定 60 张测试图评价。标签为人工抽查后的 AI 修订弱标签，不是像素级人工真值。",
    "",
    "说明：DeepLabV3+、SegFormer、USSA-Net、SCSegamba 使用本项目内轻量复现版本，分别保留其核心结构思想；不是官方完整仓库复现，也不应写成官方模型精度。",
    "",
    "| Method | Backbone | Normalization / Config | F1 / Dice | mIoU | Precision | Recall | clDice | Boundary F1 |",
    "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
]
for row in rows:
    lines.append("| " + " | ".join([
        row["Method"], row["Backbone"], row["Normalization / Config"], fmt(row["F1 / Dice"]), fmt(row["mIoU"]), fmt(row["Precision"]), fmt(row["Recall"]), fmt(row["clDice"]), fmt(row["Boundary F1"]),
    ]) + " |")
lines += [
    "",
    "补充指标见 `comparison_all_completed.csv`，包括 Connectivity、Completeness、推理耗时和评价样本数。Final 几何版当前导出结果没有单独提供 mean IoU，因此 mIoU 保留为“—”，其 IoU=0.4050 不替换 mIoU。",
    "",
    "新增结果目录：",
    "- `output/segmentation_evaluation/deeplabv3_lite/`",
    "- `output/segmentation_evaluation/segformer_lite/`",
    "- `output/segmentation_evaluation/ussa_net_lite/`",
    "- `output/segmentation_evaluation/scsegamba_lite/`",
]
(OUT / "comparison_all_completed.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

summary = {
    "protocol": {
        "train_cases": 64, "val_cases": 8, "image_size": 256,
        "batch_size": 1, "epochs": 20, "optimizer_updates": 160,
        "test_cases": 60, "label_quality": "human_spot_checked_ai_refined_weak_labels",
    },
    "models": rows,
    "reproduction_note": "Four newly added models are project-local lightweight reproductions for one comparison set.",
}
(OUT / "comparison_all_completed.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Wrote {len(rows)} completed model rows to {OUT}")
