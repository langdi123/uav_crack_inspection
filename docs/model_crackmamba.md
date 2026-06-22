# CrackMamba 视觉模型接入说明

`v0.4.0` 开始，项目视觉主模型确定为 CrackMamba，用于结构裂缝语义分割。

## 模型定位

```text
输入：无人机拍摄的高边坡支护结构 / 大跨桥梁图像
输出：裂缝像素级 mask
后处理：骨架提取、长度估计、宽度估计、面积统计、损伤等级
```

CrackMamba 负责“裂缝在哪里”的像素级识别；本仓库已有的传统图像处理代码保留为 baseline 和伪标签生成工具。

## 为什么选择 CrackMamba

- 它是 2024 年结构裂缝分割模型，论文方向和本项目一致。
- 它输出像素级 mask，适合做裂缝长度、宽度、面积等量化指标。
- Mamba/拓扑感知设计比普通 U-Net、传统阈值分割更容易形成毕设创新点。
- 后续可以与 U-Net、YOLO-seg、传统图像处理 baseline 做对比实验。

## 环境约定

当前训练环境使用：

```text
conda 环境：uav_vision
Python：3.10
PyTorch：2.11.0+cu128
GPU：NVIDIA GeForce RTX 5060 Laptop GPU
```

不要照抄 CrackMamba README 里的安装命令：

```bash
pip install torch==2.0.1 torchvision==0.15.2
```

原因：RTX 5060 需要较新的 CUDA/PyTorch 支持。旧版 PyTorch 会出现：

```text
CUDA error: no kernel image is available for execution on the device
```

## 安装与验证

在项目根目录执行：

```bash
cd /home/gty/Projects/uav_crack_inspection
conda activate uav_vision
bash scripts/setup_crackmamba.sh
```

脚本会自动完成：

```text
1. 检查 PyTorch CUDA 是否可用
2. 下载或更新 third_party/CrackMamba
3. 安装 CrackMamba 的 nnU-Net 包
4. 补充 timm、monai、einops 等依赖
5. 验证 CrackMamba 能否导入
```

`third_party/CrackMamba/` 是第三方源码目录，已加入 `.gitignore`，不直接提交到本仓库。

## v0.4.1 数据准备入口

CrackMamba 真正训练前，先把结构裂缝种子图转成可读取的数据格式。当前只有 6 张结构裂缝种子样例，因此这一阶段的目标是打通流程，不是宣称训练精度。

如本地缺少种子图，先下载：

```bash
python scripts/download_structure_crack_seed_images.py
```

生成传统算法伪 mask：

```bash
python scripts/generate_structure_pseudo_masks.py
```

整理为 CrackMamba/nnU-Net 数据目录：

```bash
python scripts/prepare_structure_crack_nnunet_dataset.py
```

默认输出：

```text
data/datasets/structure_crack/nnunet/Dataset501_StructureCrack/
├── imagesTr/
├── labelsTr/
├── imagesVal/
├── labelsVal/
├── imagesTs/
├── labelsTs/
├── dataset.json
└── case_manifest.csv
```

注意：`labelsTr/labelsVal/labelsTs` 当前来自传统图像处理伪标签，只能用于流程验证、弱监督实验或后续人工修正起点，不能写成像素级人工真值。

## SDNET2018 弱标签训练入口

完整 SDNET2018 下载到 `data/downloads/SDNET2018/` 后，项目通过脚本只导入结构方向相关的桥面板与墙体数据：

```bash
python scripts/import_sdnet2018_structure_dataset.py
```

当前索引结果：

```text
D/W 结构方向全量索引：31758 张
每类 300 张平衡小样本：1200 张
P 路面排除索引：24334 张
```

对小样本中的 cracked 图生成伪 mask：

```bash
python scripts/generate_structure_pseudo_masks.py \
  --split-manifest data/datasets/structure_crack/manifests/sdnet2018_structure_sample_manifest.csv \
  --output-root data/datasets/structure_crack/segmentation_sdnet2018_sample \
  --max-image-side 256 \
  --include-label crack
```

已整理出的 CrackMamba/nnU-Net 弱标签数据集：

```text
data/datasets/structure_crack/nnunet/Dataset502_SDNETStructureCrackSample/
├── imagesTr/   # 480
├── labelsTr/   # 480
├── imagesVal/  # 60
├── labelsVal/  # 60
├── imagesTs/   # 60
├── labelsTs/   # 60
├── dataset.json
└── case_manifest.csv
```

下一步 CrackMamba 最小训练/推理闭环优先使用 `Dataset502_SDNETStructureCrackSample`，因为它比 6 张结构种子图更适合验证训练流程。

## 后续版本计划

```text
v0.4.0 记录 CrackMamba 接入方式和环境验证脚本
v0.4.1 生成结构裂缝伪 mask，并整理为 CrackMamba/nnU-Net 分割数据格式
v0.4.2 导入 SDNET2018 D/W 结构方向数据，并构建 600 张弱标签分割小样本
v0.4.3 跑通第一版 CrackMamba 最小训练或推理闭环
v0.4.4 输出预测 mask 并接入裂缝量化模块
v0.5.0 将二维规划航点升维为三维航点并加入相机 FOV 约束
```

## 论文表述建议

```text
本文采用拓扑感知 CrackMamba 作为结构裂缝语义分割主模型，
利用其长程依赖建模能力增强细长裂缝的连续性识别；
随后结合裂缝骨架化与宽度估计方法，输出裂缝长度、面积、宽度和损伤等级，
为桥梁与高边坡结构安全评价提供量化依据。
```
