# Structure Crack Dataset

本目录用于存放项目主方向数据：高边坡支护结构裂缝与大跨桥梁结构裂缝。

## 数据范围

当前优先级最高的数据类型：

- 高边坡喷混凝土坡面裂缝
- 高边坡锚杆框架梁裂缝
- 挡土墙、支护墙、边坡坡脚裂缝
- 大跨桥梁梁体、桥墩、桥面、支座附近裂缝

暂不作为主训练方向：

- 普通低层砖墙裂缝
- 沥青路面裂缝
- 普通地面裂缝

## 当前目录

```text
data/datasets/structure_crack/
├── README.md
├── raw/
│   ├── bridge_crack/
│   └── slope_retaining_crack/
└── manifests/
    ├── structural_seed_sources.csv
    └── structural_seed_splits.csv
```

## 当前完成

`v0.3.2` 开始将数据集方向切换为结构裂缝，先接入一组可追溯的公开种子图片：

- `bridge_crack`: 桥墩、桥面等桥梁混凝土裂缝
- `slope_retaining_crack`: 挡墙、支护墙、边坡相关混凝土裂缝

这些图片用于验证数据目录、检测输出和量化流程。它不是最终大规模训练集。

## 运行方式

下载种子图片：

```bash
python scripts/download_structure_crack_seed_images.py
```

运行检测测试：

```bash
python scripts/test_structure_crack_seed.py
```

输出位置：

```text
output/structure_crack_seed_test/
```

## 后续扩展

后续建议继续接入：

- 桥梁缺陷公开数据集，例如 CODEBRIM 或同类桥梁缺陷数据集
- 边坡支护结构现场采集图片
- 高边坡/桥梁裂缝人工标注 mask，用于 U-Net/DeepLab/SegFormer 等分割模型训练

完整大规模训练数据不建议提交到 GitHub。仓库保留脚本、manifest、少量可追溯样例和说明，大规模数据保留在本地 `data/` 目录。
