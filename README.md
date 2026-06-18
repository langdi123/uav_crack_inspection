# UAV Crack Inspection

面向高边坡支护结构、大跨桥梁等工程结构表面的无人机裂缝巡检原型项目。当前阶段已经完成结构感知路径规划可视化、公开结构裂缝种子数据接入、裂缝检测与量化基线。后续继续补充深度学习分割、三维定位与多源数据融合模块。

## 项目目标

本项目希望形成一个研究生毕设级别的无人机结构损伤检测系统原型，核心目标包括：

1. 无人机巡检路径规划：在高边坡支护、挡墙、桥梁等结构场景中，根据起飞点、降落点、结构安全边界、裂缝检测点规划安全飞行路径。
2. 裂缝区域识别：基于图像分割模型识别高边坡支护结构或大跨桥梁表面的裂缝区域。
3. 损伤量化分析：计算裂缝长度、面积、宽度估计、覆盖率等指标，为后续安全评级提供数据。
4. 三维空间定位：把二维裂缝检测结果映射到点云或三维模型中，实现损伤在整体结构中的定位。
5. 可视化输出：生成路径规划、裂缝检测、损伤定位等可直接展示的结果图或交互页面。

## 当前完成状态

当前版本正在进入 `v0.4.0` 小目标：确定 CrackMamba 为视觉主模型，并补充第三方模型下载、安装和验证脚本。

已完成内容：

- 构建高边坡支护结构和大跨桥梁构件二维巡检场景。
- 将坡顶截水沟、锚杆框架梁、喷混凝土坡面、桥梁箱梁建模为结构安全边界。
- 将裂缝点放置在边坡支护结构和桥梁构件边缘附近。
- 使用改进 A* 算法规划从起飞点到多个结构裂缝点再到降落点的巡检路径。
- 对路径进行平滑压缩，使路径更接近真实无人机航线。
- 计算路径长度、转向次数、重点覆盖率、风险加权覆盖率、结构均衡度、复拍次数、影像重叠率、预计耗电、剩余电量等指标。
- 生成静态结果图。
- 生成动态 HTML 可视化页面，可播放无人机沿路径移动的过程。
- 接入一组高边坡/挡墙与桥梁裂缝公开种子图片，生成来源清单和划分清单。
- 支持批量测试结构裂缝种子图片，输出检测可视化和量化 CSV。
- 确定 CrackMamba 作为裂缝语义分割主模型，保留传统图像处理作为 baseline。
- 增加 CrackMamba 接入说明和环境验证脚本，避免误装旧版 PyTorch。
- 下载并整理 4 张真实墙体/混凝土裂缝图片，统一存放在 `data/images/raw/wall_cracks/`。
- 记录真实图片来源、许可和下载链接，统一存放在 `data/manifests/image_sources.csv`。
- 实现传统图像处理版裂缝检测 baseline。
- 输出裂缝二值掩膜、裂缝骨架、检测叠加图和量化指标。
- 支持批量生成 4 张真实图片的检测返回样例。

当前阶段可作为版本：

```text
v0.4.0 CrackMamba 视觉主模型接入骨架
```

历史阶段：

```text
v0.3.0 墙体裂缝数据集目录规范与样例集
v0.3.1 墙体/建筑裂缝训练集扩充脚本
v0.3.2 高边坡与桥梁结构裂缝方向切换
v0.2.0 真实裂缝图片接入与裂缝检测量化基线
v0.1.0 城市高楼阵列裂缝巡检路径规划可视化基线
```

## 文件结构说明

```text
uav_crack_inspection/
├── README.md
├── requirements.txt
├── docs/
│   └── model_crackmamba.md
├── src/
│   ├── main.py
│   ├── config.py
│   ├── core/
│   │   ├── crack_detector.py
│   │   └── path_planner.py
│   ├── mapping/
│   │   └── localizer.py
│   └── utils/
│       ├── file_io.py
│       └── visualizer.py
├── ros2_ws/
│   └── src/
│       ├── px4_msgs/
│       └── uav_vision_node/
├── data/
│   ├── README.md
│   ├── images/
│   │   └── raw/
│   │       └── wall_cracks/
│   ├── datasets/
│   │   ├── structure_crack/
│   │   └── wall_crack/
│   └── manifests/
│       └── image_sources.csv
├── output/
├── scripts/
│   ├── download_sample_crack_images.py
│   ├── generate_crack_sample_outputs.py
│   ├── setup_crackmamba.sh
│   ├── prepare_wall_crack_dataset.py
│   └── import_metu_building_crack_dataset.py
├── third_party/
│   └── CrackMamba/               # 本地下载目录，不提交 Git
└── .gitignore
```

主要文件说明：

| 文件/目录 | 作用 |
| --- | --- |
| `README.md` | 项目说明、运行方法、版本归档说明 |
| `docs/model_crackmamba.md` | CrackMamba 视觉主模型接入说明 |
| `requirements.txt` | 普通 Python 演示环境依赖 |
| `src/main.py` | 当前 demo 运行入口 |
| `src/config.py` | 项目配置，例如地图尺寸、起飞点、降落点、电量参数 |
| `src/core/path_planner.py` | 当前已完成的路径规划核心代码，包括 A*、路径平滑、指标计算、静态图和动态 HTML 输出 |
| `src/core/crack_detector.py` | 裂缝检测与量化核心代码，包括自动样例图、掩膜提取、骨架化和指标计算 |
| `src/mapping/localizer.py` | 预留：后续二维裂缝结果到三维模型/点云的定位代码 |
| `src/utils/file_io.py` | 预留：后续文件读取、结果保存工具 |
| `src/utils/visualizer.py` | 裂缝检测结果中文可视化输出 |
| `ros2_ws/src/uav_vision_node/` | ROS2 节点代码，后续用于接入无人机控制或仿真 |
| `ros2_ws/src/px4_msgs/` | PX4 ROS2 消息依赖，当前作为 Git submodule 管理 |
| `data/images/raw/wall_cracks/` | 真实墙体/混凝土裂缝图片 |
| `data/datasets/structure_crack/` | 高边坡/桥梁结构裂缝主数据集目录 |
| `data/datasets/structure_crack/raw/bridge_crack/` | 桥梁裂缝公开种子图片 |
| `data/datasets/structure_crack/raw/slope_retaining_crack/` | 高边坡支护/挡墙裂缝公开种子图片 |
| `data/datasets/structure_crack/manifests/structural_seed_sources.csv` | 结构裂缝种子图片来源、许可和下载链接 |
| `data/datasets/structure_crack/manifests/structural_seed_splits.csv` | 结构裂缝种子图片训练/验证/测试划分 |
| `data/datasets/wall_crack/` | 墙体/建筑裂缝数据集规范目录，面向后续训练 |
| `data/datasets/wall_crack/manifests/wall_crack_samples.csv` | 当前墙体裂缝样例数据集索引 |
| `data/datasets/wall_crack/raw/sdnet2018/CW` | 预留：SDNET2018 墙体裂缝图目录 |
| `data/datasets/wall_crack/raw/sdnet2018/UW` | 预留：SDNET2018 墙体无裂缝图目录 |
| `data/datasets/wall_crack/raw/metu_building_cracks/` | 预留：METU 建筑混凝土裂缝分类数据集导入目录 |
| `data/manifests/image_sources.csv` | 图片来源、许可和下载链接说明 |
| `output/` | 运行后生成的图片和 HTML 结果，默认不提交到 Git |
| `scripts/download_sample_crack_images.py` | 下载真实裂缝样例图片并生成来源清单 |
| `scripts/generate_crack_sample_outputs.py` | 批量生成真实裂缝图片的检测返回样例 |
| `scripts/download_structure_crack_seed_images.py` | 下载高边坡/桥梁结构裂缝公开种子图片 |
| `scripts/test_structure_crack_seed.py` | 批量测试结构裂缝种子图片并输出量化结果 |
| `scripts/setup_crackmamba.sh` | 下载、安装并验证 CrackMamba 依赖 |
| `scripts/prepare_wall_crack_dataset.py` | 整理墙体裂缝数据集目录并生成 manifest |
| `scripts/import_metu_building_crack_dataset.py` | 导入 METU 建筑混凝土裂缝大数据集 |
| `third_party/CrackMamba/` | 第三方 CrackMamba 源码本地目录，通过脚本自动下载，不提交 Git |

## 如何运行

建议使用项目独立的 `.venv`，不要混用模型训练环境。

```bash
cd /home/gty/Projects/uav_crack_inspection

# 如果还在 conda 环境中，先退出。必要时执行两次
conda deactivate
conda deactivate

# 创建并激活普通 Python 环境
python3 -m venv .venv
source .venv/bin/activate

# 安装依赖
python -m pip install --upgrade pip
pip install -r requirements.txt

# 运行 demo
python src/main.py
```

运行后会生成：

```text
output/path_planning_baseline.png
output/path_planning_visualization.html
output/crack_detection_baseline.png
```

其中：

- `path_planning_baseline.png` 是静态路径规划结果图。
- `path_planning_visualization.html` 是动态可视化页面，可以播放无人机移动过程。
- `crack_detection_baseline.png` 是默认真实裂缝图片的检测与量化结果图。

批量生成 4 张真实图片的检测返回样例：

```bash
python scripts/generate_crack_sample_outputs.py
```

输出目录：

```text
output/crack_detection_samples/
```

下载高边坡/桥梁结构裂缝种子数据：

```bash
python scripts/download_structure_crack_seed_images.py
```

运行结构裂缝种子数据测试：

```bash
python scripts/test_structure_crack_seed.py
```

输出目录：

```text
output/structure_crack_seed_test/
```

接入 CrackMamba 视觉主模型：

```bash
conda activate uav_vision
bash scripts/setup_crackmamba.sh
```

详细说明见：

```text
docs/model_crackmamba.md
```

整理墙体裂缝数据集目录：

```bash
python scripts/prepare_wall_crack_dataset.py
```

当前会把 `data/images/raw/wall_cracks/` 中的真实墙体/混凝土裂缝图片整理到：

```text
data/datasets/wall_crack/raw/public_wall_cracks/crack/
```

并生成：

```text
data/datasets/wall_crack/manifests/wall_crack_samples.csv
data/datasets/wall_crack/manifests/dataset_sources.csv
```

导入 METU 建筑混凝土裂缝数据集：

```bash
python scripts/import_metu_building_crack_dataset.py \
  --archive data/downloads/metu_building_cracks/Positive.zip \
  --archive data/downloads/metu_building_cracks/Negative.zip
```

如果已经解压：

```bash
python scripts/import_metu_building_crack_dataset.py \
  --source-dir data/downloads/metu_building_cracks/
```

该脚本会生成：

```text
data/datasets/wall_crack/raw/metu_building_cracks/crack/
data/datasets/wall_crack/raw/metu_building_cracks/no_crack/
data/datasets/wall_crack/manifests/metu_building_cracks.csv
```

## 当前算法说明

当前路径规划模块的基本流程：

```text
构建高边坡/桥梁结构巡检地图
-> 标记坡面支护结构、挡墙、桥梁构件安全边界
-> 设置带风险权重的结构裂缝巡检点
-> 使用结构安全距离约束改进 A* 搜索分段路径
-> 对路径进行平滑压缩
-> 计算覆盖率、风险覆盖、结构均衡、复拍、电量等指标
-> 输出静态图和动态页面
```

当前优化点：

- 结构安全边界建模：高边坡支护结构和桥梁构件不只是普通障碍物，而是带安全距离的不可贴近区域。
- 结构感知代价：A* 每一步加入结构安全距离偏差惩罚，使无人机更倾向于沿坡面/桥梁构件保持稳定拍摄距离。
- 风险优先排序：裂缝点带风险权重，高风险裂缝会更早进入巡检序列。
- 高风险复拍约束：对关键裂缝点加入复拍需求，为后续多角度成像和量化校核预留接口。
- 多点巡检：路径不是简单 A 到 B，而是从起飞点出发，覆盖多个结构裂缝点后再降落。
- 路径平滑：A* 搜索得到的格点路径会被压缩成更接近无人机实际飞行的折线路径。
- 多指标输出：同时给出路径长度、转向次数、重点覆盖率、风险加权覆盖率、结构均衡度、重叠率、复拍次数和电量估计。
- 动态可视化：通过 HTML 页面展示无人机沿路径移动的过程。

裂缝检测模块的基本流程：

```text
读取真实墙体/混凝土裂缝图片
-> 灰度化与背景估计
-> 提取暗色细长裂缝候选区域
-> 过滤小噪点和非裂缝形态区域
-> 骨架化提取裂缝中心线
-> 计算面积、长度、宽度、连通裂缝数和损伤等级
-> 输出中文可视化结果图
```

当前裂缝检测说明：

- 当前是传统图像处理 baseline，不依赖训练模型。
- 真实复杂墙面会存在误检，属于预期现象。
- 后续计划用 U-Net/Attention U-Net 替换该 baseline，提高复杂背景下的裂缝分割精度。
- 当前版本的价值是先打通“图片数据 -> 检测 -> 量化 -> 可视化输出”的完整流程。

## 数据集规范

当前主数据集目录：

```text
data/datasets/wall_crack/
```

该目录只面向墙体、混凝土墙、高楼外立面、挡墙、砖墙、桥梁侧墙/桥墩等结构表面裂缝，不把路面裂缝作为主数据。

当前已整理：

- `public_wall_cracks`: 4 张真实墙体/混凝土裂缝样例图。
- `sdnet2018/CW`: 预留，后续放入 SDNET2018 cracked wall 图片。
- `sdnet2018/UW`: 预留，后续放入 SDNET2018 uncracked wall 图片。
- `metu_building_cracks`: 预留，后续导入 METU 建筑混凝土裂缝分类数据集。

推荐扩充数据源：

- Concrete Crack Images for Classification: METU 校园建筑混凝土表面图片，包含 Positive/Negative 两类，适合做建筑/墙体裂缝分类训练数据。

分类任务目录：

```text
data/datasets/wall_crack/classification/train/crack
data/datasets/wall_crack/classification/train/no_crack
data/datasets/wall_crack/classification/val/crack
data/datasets/wall_crack/classification/val/no_crack
data/datasets/wall_crack/classification/test/crack
data/datasets/wall_crack/classification/test/no_crack
```

分割任务目录：

```text
data/datasets/wall_crack/segmentation/images/
data/datasets/wall_crack/segmentation/masks_pseudo/
```

如果没有人工像素级 mask，先使用 `masks_pseudo/` 存放传统算法生成的伪标签。后续训练 U-Net 时，应优先替换为人工标注或公开像素级标注。

## Git 版本归档方法

为了避免后续写错代码不好恢复，建议每完成一个小目标就做一次提交，并给关键阶段打版本标签。

日常保存：

```bash
git status
git add .
git commit -m "说明这次完成了什么"
git push
```

例如当前阶段可以提交为：

```bash
git add .
git commit -m "发布v0.3.1墙体建筑裂缝训练集扩充脚本"
git push
```

发布阶段版本：

```bash
git tag -a v0.3.1 -m "墙体建筑裂缝训练集扩充脚本"
git push origin v0.3.1
```

以后如果代码写错了，可以查看历史：

```bash
git log --oneline
```

临时回到某个旧版本查看：

```bash
git checkout <commit_id>
```

查看完回到主分支：

```bash
git checkout main
```

如果只是想撤销还没有提交的本地修改，先看有哪些改动：

```bash
git status
```

撤销某个文件的本地修改：

```bash
git restore 文件路径
```

注意：`git restore` 会丢弃未提交修改，执行前要确认这些内容确实不要了。

## 后续开发计划

下一阶段建议按以下顺序推进：

1. 将传统裂缝检测 baseline 替换为 U-Net 或 Attention U-Net 分割模型。
2. 整理公开裂缝数据集，建立训练集、验证集和测试集目录规范。
3. 完善裂缝量化规则，把像素指标转换为实际尺寸估计。
4. 接入三维定位：将二维裂缝检测结果映射到点云或三维模型中。
5. 完善路径规划模块：加入飞行高度、安全距离、拍摄角度、电量阈值等约束。
6. 接入 ROS2/Gazebo：把路径规划结果转换为无人机可执行航点或仿真轨迹。
