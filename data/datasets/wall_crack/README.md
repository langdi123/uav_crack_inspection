# Wall Crack Dataset

墙体裂缝数据集目录。该数据集服务于本项目的裂缝检测、裂缝分割和损伤量化模块。

## 数据范围

优先收集以下类型：

- 高层建筑外墙裂缝
- 混凝土墙体裂缝
- 混凝土挡墙裂缝
- 砖墙/砌体墙裂缝
- 桥梁侧墙、桥墩、梁体表面裂缝

暂不作为主数据集：

- 沥青路面裂缝
- 普通地面裂缝
- 车载道路巡检裂缝

## 推荐目录结构

```text
data/datasets/wall_crack/
├── README.md
├── raw/
│   ├── public_wall_cracks/
│   │   └── crack/
│   └── sdnet2018/
│       ├── CW/                  # SDNET2018: cracked wall images
│       └── UW/                  # SDNET2018: uncracked wall images
├── classification/
│   ├── train/
│   │   ├── crack/
│   │   └── no_crack/
│   ├── val/
│   │   ├── crack/
│   │   └── no_crack/
│   └── test/
│       ├── crack/
│       └── no_crack/
├── segmentation/
│   ├── images/
│   │   ├── train/
│   │   ├── val/
│   │   └── test/
│   └── masks_pseudo/
│       ├── train/
│       ├── val/
│       └── test/
└── manifests/
    ├── dataset_sources.csv
    └── wall_crack_samples.csv
```

## 当前状态

当前已接入 4 张真实墙体/混凝土裂缝图片，来源记录见：

```text
data/manifests/image_sources.csv
```

这些图片会被整理到：

```text
data/datasets/wall_crack/raw/public_wall_cracks/crack/
```

并生成样例 manifest：

```text
data/datasets/wall_crack/manifests/wall_crack_samples.csv
```

## SDNET2018 接入计划

后续建议接入 SDNET2018 的 wall subset：

- `CW`: cracked wall，墙体裂缝图
- `UW`: uncracked wall，墙体无裂缝图

下载完整数据集后，将 `CW` 和 `UW` 放入：

```text
data/datasets/wall_crack/raw/sdnet2018/
```

然后运行：

```bash
python scripts/prepare_wall_crack_dataset.py
```

脚本会自动生成 classification 目录和 manifest。对于分割模型，如果没有人工 mask，先生成 `masks_pseudo/` 作为伪标签，后续再替换为人工标注或公开像素级标注。
