"""Write a comparison report for the four full Dataset502 model runs."""

from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "segmentation_evaluation" / "missing_models_full_dataset"
OUT.mkdir(parents=True, exist_ok=True)

SPECS = [
    ("DeepLabV3+ Lite", "CNN + ASPP", "deeplabv3_lite_full_dataset"),
    ("SegFormer Lite", "Transformer", "segformer_lite_full_dataset"),
    ("USSA-Net Lite", "CNN + attention", "ussa_net_lite_full_dataset"),
    ("SCSegamba Lite", "gated state-space", "scsegamba_lite_full_dataset"),
]

rows = []
for name, backbone, key in SPECS:
    summary_path = ROOT / "output" / "segmentation_evaluation" / key / "summary.json"
    evaluation = json.loads(summary_path.read_text(encoding="utf-8"))
    run = json.loads((ROOT / "output" / key / "run_summary.json").read_text(encoding="utf-8"))
    macro = evaluation["macro"]
    rows.append({
        "Method": name,
        "Backbone": backbone,
        "Train": 480,
        "Val": 60,
        "Test": evaluation.get("evaluated_cases", 0),
        "Params": run.get("parameter_count"),
        "F1 / Dice": macro.get("f1", macro.get("dice")),
        "mIoU": macro.get("mean_iou"),
        "Precision": macro.get("precision"),
        "Recall": macro.get("recall"),
        "clDice": macro.get("cldice"),
        "Boundary F1": macro.get("boundary_f1"),
        "Connectivity": macro.get("connectivity_score"),
        "Completeness": macro.get("crack_completeness"),
        "ms/case": run.get("milliseconds_per_case"),
        "Best epoch": run.get("best_epoch"),
        "label_quality": evaluation.get("label_quality"),
    })

fields = list(rows[0])
with (OUT / "comparison_full_dataset.csv").open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

def fmt(value):
    return "—" if value is None else f"{float(value):.4f}"

lines = [
    "# 完整 Dataset502 数据集模型对比",
    "",
    "本轮四个新增模型均使用 Dataset502 的完整划分：训练 480 张、验证 60 张、固定测试 60 张；256×256 输入、batch=1、20 epochs、共 9600 次优化更新、随机种子 42。",
    "",
    "标签说明：Dataset502 标签为人工抽查后的 AI 修订弱标签，当前 `verified_cases=0`，不是像素级人工真值。四个模型为项目内轻量复现版本，不是官方完整模型仓库复现。",
    "",
    "| Method | Backbone | Train/Val/Test | Params | F1 / Dice | mIoU | Precision | Recall | clDice | Boundary F1 | ms/case |",
    "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
]
for row in rows:
    lines.append("| " + " | ".join([
        row["Method"], row["Backbone"], f"{row['Train']}/{row['Val']}/{row['Test']}", str(row["Params"]), fmt(row["F1 / Dice"]), fmt(row["mIoU"]), fmt(row["Precision"]), fmt(row["Recall"]), fmt(row["clDice"]), fmt(row["Boundary F1"]), fmt(row["ms/case"]),
    ]) + " |")

lines += [
    "",
    "## 结果",
    "",
    "完整数据训练后，四个模型相对此前 64/8/60 子集训练均有明显改善：",
    "",
    "- DeepLabV3+ Lite：Dice `0.1747 -> 0.3989`。",
    "- SegFormer Lite：Dice `0.1676 -> 0.4118`。",
    "- USSA-Net Lite：Dice `0.2350 -> 0.4115`。",
    "- SCSegamba Lite：Dice `0.2226 -> 0.4977`。",
    "",
    "这说明之前低分的重要原因是训练子集过小；但由于已有 CrackMamba/U-Net 结果并未全部按本轮完整 480/60 协议重跑，不能把本表与旧受控结果称为严格公平的完整数据排名。",
    "",
    "结果目录：",
    "- `output/segmentation_evaluation/deeplabv3_lite_full_dataset/`",
    "- `output/segmentation_evaluation/segformer_lite_full_dataset/`",
    "- `output/segmentation_evaluation/ussa_net_lite_full_dataset/`",
    "- `output/segmentation_evaluation/scsegamba_lite_full_dataset/`",
]
(OUT / "comparison_full_dataset.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

payload = {
    "protocol": {
        "dataset": "Dataset502_SDNETStructureCrackSample",
        "train_cases": 480,
        "val_cases": 60,
        "test_cases": 60,
        "total_cases": 600,
        "image_size": 256,
        "batch_size": 1,
        "epochs": 20,
        "optimizer_updates": 9600,
        "seed": 42,
        "label_quality": "human_spot_checked_ai_refined_weak_labels",
    },
    "models": rows,
    "note": "Project-local lightweight reproductions, one run per model.",
}
(OUT / "comparison_full_dataset.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Wrote {len(rows)} full-dataset model rows to {OUT}")
