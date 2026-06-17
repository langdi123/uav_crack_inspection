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

## METU 建筑混凝土裂缝数据集接入计划

为了扩充训练集，优先接入：

```text
Concrete Crack Images for Classification
```

来源：

```text
https://data.mendeley.com/datasets/5y9wdsg2zt/2
```

该数据集包含 METU 校园建筑混凝土表面图像，分为：

```text
Positive  # 有裂缝
Negative  # 无裂缝
```

该数据源更贴近本项目的墙体/建筑结构裂缝目标，比普通路面裂缝更适合作为当前训练数据扩充方向。

导入方式：

1. 先从 Mendeley Data 页面下载数据集压缩包。
2. 将压缩包放到本地，例如：

```text
data/downloads/metu_building_cracks/
```

3. 运行：

```bash
python scripts/import_metu_building_crack_dataset.py --archive data/downloads/metu_building_cracks/Positive.zip --archive data/downloads/metu_building_cracks/Negative.zip
```

如果已经手动解压，也可以运行：

```bash
python scripts/import_metu_building_crack_dataset.py --source-dir data/downloads/metu_building_cracks/
```

导入后数据会放入：

```text
data/datasets/wall_crack/raw/metu_building_cracks/crack/
data/datasets/wall_crack/raw/metu_building_cracks/no_crack/
```

并生成：

```text
data/datasets/wall_crack/manifests/metu_building_cracks.csv
```

注意：

完整数据集图片数量较大，不建议直接提交到 GitHub。仓库只提交导入脚本、目录规范和 manifest 样例；完整数据保留在本地 `data/` 中。
