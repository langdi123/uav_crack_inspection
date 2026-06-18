# Data Directory

本目录用于存放项目数据，运行输出统一放在 `output/`，不要混在 `data/` 中。

建议结构：

```text
data/
├── images/
│   ├── raw/
│   │   ├── wall_cracks/          # 真实墙体/混凝土裂缝原图
│   │   └── synthetic/            # 程序自动生成的样例图
│   ├── processed/                # 后续预处理图像
│   └── annotations/              # 后续标注、mask、标签文件
├── datasets/
│   ├── structure_crack/          # 高边坡/桥梁结构裂缝主数据集
│   └── wall_crack/               # 墙体裂缝基础样例集
├── manifests/
│   └── image_sources.csv         # 图片来源、许可、用途说明
└── wheels/                       # 本地安装包，不上传 Git
```

当前约定：

- 原始图片放入 `data/images/raw/`。
- 正式训练/测试数据集优先放入 `data/datasets/structure_crack/`。
- 预处理后的图片放入 `data/images/processed/`。
- 标注或分割 mask 放入 `data/images/annotations/`。
- 算法运行结果、可视化图片、HTML 页面放入 `output/`。

真实图片建议优先使用公开数据集或可追溯许可来源，并在 `data/manifests/image_sources.csv` 中记录来源。
