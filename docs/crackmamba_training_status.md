# CrackMamba 训练状态记录

更新时间：2026-06-22

## 当前结论

`Dataset502_SDNETStructureCrackSample` 的数据整理、数据体检、CrackMamba workspace、nnU-Net plan/preprocess、模型初始化已经打通。

当前阻塞点不是数据集，而是 CrackMamba 的 selective-scan CUDA 后端缺失：

```text
ImportError: No selective scan CUDA backend is available.
```

尝试 `-device cpu` 后也无法训练，因为 CrackMamba 代码路径仍会调用 Triton/CUDA scan kernel：

```text
ValueError: Pointer argument (at 0) cannot be accessed from Triton (cpu tensor?)
```

因此，这个 CrackMamba 实现不能简单切到 CPU 训练。要继续训练 CrackMamba，需要先解决 `causal-conv1d` 和 `mamba-ssm`/selective-scan CUDA 扩展。

2026-06-22 补充：`causal-conv1d==1.6.2.post1` 和 `mamba-ssm==2.3.2.post1` 已经在 `uav_vision` 环境中本地编译安装成功，`selective_scan_cuda` 可导入。CrackMamba smoke train 已能进入 `Epoch 0`，但默认 batch size 过大，RTX 5060 8GB 显存接近满载，单步训练耗时过长，暂时先转向轻量 baseline 验证训练闭环。

## 已完成

1. SDNET2018 每类 300 张样本已整理为结构裂缝弱标注数据集。
2. `Dataset502_SDNETStructureCrackSample` 已转换为 nnU-Net/CrackMamba 格式：

```text
train: 480
val: 60
test: 60
```

3. 已添加数据集体检脚本：

```bash
python scripts/audit_structure_crack_dataset.py --preview-limit 36
```

当前输出：

```text
Sample rows: 1200
Pseudo-mask rows: 600
Missing files: 0
```

体检结果位于：

```text
output/structure_crack_dataset_audit/
├── structure_crack_dataset_audit.md
├── structure_crack_dataset_audit.csv
└── preview_overlays.png
```

4. `crackmamba_workspace/` 已准备完成。
5. `nnUNetv2_plan_and_preprocess -d 502 -np 1` 已能生成 480 个训练 `.npz`。
6. 已添加本地兼容补丁脚本：

```bash
python scripts/patch_crackmamba_local.py
python scripts/install_crackmamba_smoke_trainer.py
```

兼容补丁处理了：

- 去掉 CrackMamba 训练入口中硬编码 `CUDA_VISIBLE_DEVICES=1` 的问题。
- 将 `nnUNetPredictor` 改为惰性导入，避免训练初始化时触发 CUDA native crash。
- 给三通道 RGB 数据的预处理强度统计添加 fallback。
- 增加 1 epoch / 1 iteration 的 `nnUNetTrainerCrackMambaSmoke`。

7. 已新增 Tiny U-Net 小数据 baseline：

```bash
python scripts/train_tiny_structure_unet.py \
  --epochs 20 \
  --max-train 64 \
  --max-val 8 \
  --batch-size 2 \
  --image-size 128 \
  --base-channels 8 \
  --output-dir output/tiny_structure_unet
```

当前验证：

```text
train_cases: 64
val_cases: 8
epochs: 20
final_train_loss: 0.8959
final_val_loss: 1.0225
```

输出：

```text
output/tiny_structure_unet/
├── tiny_unet.pt
├── training_metrics.csv
├── summary.json
└── predictions/
```

## 当前验证命令

```bash
python3 -m unittest tests.test_structure_crack_dataset_pipeline -v
```

已通过 12 个测试。
当前新增数据体检和 tiny baseline 后，应通过 15 个测试。

```bash
cd crackmamba_workspace
/home/gty/miniconda3/envs/uav_vision/bin/nnUNetv2_plan_and_preprocess -d 502 -np 1
find nnUNet_preprocessed/Dataset502_SDNETStructureCrackSample/nnUNetPlans_2d -type f -name "*.npz" | wc -l
```

输出为：

```text
480
```

## 训练命令

```bash
cd crackmamba_workspace
CUDA_VISIBLE_DEVICES=0 /home/gty/miniconda3/envs/uav_vision/bin/nnUNetv2_train \
  502 2d 0 \
  -tr nnUNetTrainerCrackMambaSmoke \
  --disable_checkpointing
```

当前会进入第一个 forward，然后因为 selective-scan CUDA 后端缺失而停止。

## 下一步选择

优先方案：

1. 安装可用的 CUDA 编译工具链，确认 `nvcc` 可用。
2. 在不降级 `torch 2.11.0+cu128` 的前提下安装或编译 `causal-conv1d`、`mamba-ssm`。
3. 再运行 CrackMamba smoke train。

保底方案：

1. 先用普通 nnU-Net / U-Net 跑通结构裂缝弱标注训练闭环。
2. 把它作为 baseline。
3. CrackMamba 作为主模型继续等待 selective-scan 后端解决。

## 2026-06-22 追加状态：后端可用与 v0.4.5 量化入口

后续验证中，`causal-conv1d==1.6.2.post1` 与 `mamba-ssm==2.3.2.post1` 已在 `uav_vision` 环境中本地编译安装成功，`selective_scan_cuda` 和 `causal_conv1d_cuda` 均可导入。CrackMamba smoke train 已能进入 `Epoch 0`，因此当前主要阻塞不再是 selective-scan CUDA 后端缺失，而是默认 2D 配置 batch size 过大，RTX 5060 8GB 显存和单步耗时压力较高。

为了不让项目卡在重模型训练上，当前已经用 Tiny U-Net 完成小数据训练和预测输出，并新增 v0.4.5 量化入口：

```text
Tiny U-Net / CrackMamba 预测 mask
-> CrackDetector.quantify_mask(...)
-> 骨架、面积、长度、宽度、连通域和损伤等级
-> model_prediction_metrics.csv 与叠加图
```

运行 Tiny U-Net 预测 mask 量化：

```bash
python scripts/evaluate_model_predictions.py \
  --dataset-dir data/datasets/structure_crack/nnunet/Dataset502_SDNETStructureCrackSample \
  --prediction-dir output/tiny_structure_unet/predictions \
  --output-dir output/model_prediction_quantification \
  --split val \
  --source-model TinyStructureUNet
```

这一步的意义是打通“模型预测 -> 工程损伤量化”的接口。Tiny U-Net 仍是 baseline，不替代 CrackMamba 主模型；后续 CrackMamba 只需要输出同样命名规则的 mask，即可复用同一量化脚本。

## 2026-06-22 追加状态：TinySmoke 训练步已完成

当前已新增 `nnUNetTrainerCrackMambaTinySmoke`，在原 smoke trainer 基础上进一步强制：

```text
batch_size = 1
num_epochs = 1
num_iterations_per_epoch = 1
num_val_iterations_per_epoch = 1
disable_checkpointing
```

训练命令：

```bash
cd /home/gty/Projects/uav_crack_inspection
source ~/miniconda3/etc/profile.d/conda.sh
conda activate uav_vision
export nnUNet_raw=/home/gty/Projects/uav_crack_inspection/crackmamba_workspace/nnUNet_raw
export nnUNet_preprocessed=/home/gty/Projects/uav_crack_inspection/crackmamba_workspace/nnUNet_preprocessed
export nnUNet_results=/home/gty/Projects/uav_crack_inspection/crackmamba_workspace/nnUNet_results
cd crackmamba_workspace
CUDA_VISIBLE_DEVICES=0 nnUNetv2_train 502 2d 0 \
  -tr nnUNetTrainerCrackMambaTinySmoke \
  --disable_checkpointing
```

本轮实际结果：

```text
Epoch 0 完成
train_loss 0.876
val_loss 0.7926
Pseudo dice 0.03
Epoch time 60.78 s
Training done.
Skipping full sliding-window validation in CrackMamba smoke trainer.
```

日志位置：

```text
output/crackmamba_tiny_smoke_train.log
```

结论：CrackMamba 当前已经不只是“能初始化/进入 Epoch 0”，而是完成了 1 个极小训练 epoch 的 forward、backward、train loss 和 val loss 计算。它仍不是正式训练结果，但足以证明主模型训练链路已经打通。
