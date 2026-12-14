# UAV Crack Inspection

面向高边坡支护结构、大跨桥梁等工程结构表面的无人机裂缝巡检原型项目。当前已经形成结构感知路径规划、裂缝分割与量化、三维航点、Gazebo/ROS2/PX4 联合仿真和三维病害定位的原型链路。

## v0.6.0 当前状态（2026-06-25）

`v0.5.5` 的 PX4 SITL 47 航点起飞、巡检复拍、返航、`NAV_LAND` 和 disarm 闭环已于 2026-06-24 实跑验证。该事实继续保留。

`v0.6.0` 在上述基线上增加：

- 动态 Carrot 前视引导，前视距离随速度和前方曲率变化。
- `transit`、`retreat`、`goal_approach` 连续角色范围内的路线投影与连续推进。
- 共享桥梁 AABB 安全约束；前方不安全时缩短 Carrot，完全受阻时发布当前位置 hold。
- 非有限 odometry 拒收、odometry 超时判定与过期数据降级。
- 当前桥梁任务固定为 16 个航点，依次巡检桥面特征点和 3 个桥侧特征点；每个特征点只访问一次，随后直接撤离并前往终点。
- Gazebo 场景净化：取消橙色 Carrot 球和固定整条路线，只显示从无人机当前位置指向当前 Carrot 的动态青色引导线。
- 修正 PX4 本地 NED 与 Gazebo 世界 ENU 的原点偏差，动态引导线两端使用同一世界坐标基准。
- 独立 `carrot_visualizer` 节点，以及 PX4 SITL、`set_entity_state` fallback 两个 launch。

状态边界：

```text
v0.6.0 代码实现：已完成
v0.6.0 自动测试与 ROS2 构建：2026-06-26 验证，117 个测试运行（116 通过、1 跳过），ROS2 包构建成功
v0.6.0 PX4 SITL 完整起飞-巡检-返航-落地实跑：尚待用户人工验收
```

不能将 `v0.5.5` 的实跑结果直接写成 `v0.6.0` 已实跑。

## 项目目标

本项目希望形成一个研究生毕设级别的无人机结构损伤检测系统原型，核心目标包括：

1. 无人机巡检路径规划：在高边坡支护、挡墙、桥梁等结构场景中，根据起飞点、降落点、结构安全边界、裂缝检测点规划安全飞行路径。
2. 裂缝区域识别：基于图像分割模型识别高边坡支护结构或大跨桥梁表面的裂缝区域。
3. 损伤量化分析：计算裂缝长度、面积、宽度估计、覆盖率等指标，为后续安全评级提供数据。
4. 三维空间定位：把二维裂缝检测结果映射到点云或三维模型中，实现损伤在整体结构中的定位。
5. 可视化输出：生成路径规划、裂缝检测、损伤定位等可直接展示的结果图或交互页面。

## 当前完成状态

当前主线为 `v0.6.0` 动态 Carrot 引导与演示净化的人工实跑验收。CrackMamba/Mamba 后端、Tiny U-Net、三维航点、Gazebo 场景和 `v0.5.5` PX4 SITL 闭环均已有基础验证记录。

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
- 导入 SDNET2018 中的桥面/墙体结构方向数据，构建每类 300 张的平衡小样本。
- 为 600 张裂缝样本生成传统算法伪 mask，并整理为 `Dataset502_SDNETStructureCrackSample`。
- 增加结构裂缝数据集体检与预览脚本，输出缺失文件检查、样本分布报告和 overlay 预览图。
- 下载并整理 4 张真实墙体/混凝土裂缝图片，统一存放在 `data/images/raw/wall_cracks/`。
- 记录真实图片来源、许可和下载链接，统一存放在 `data/manifests/image_sources.csv`。
- 实现传统图像处理版裂缝检测 baseline。
- 输出裂缝二值掩膜、裂缝骨架、检测叠加图和量化指标。
- 支持批量生成 4 张真实图片的检测返回样例。

当前本地阶段：

```text
v0.6.0 动态 Carrot、连续角色引导、AABB 安全回退与场景净化（待 PX4 SITL 人工实跑验收）
```

历史阶段：

```text
v0.4.1 结构裂缝伪标签与 CrackMamba 数据准备
v0.4.0 CrackMamba 视觉主模型接入骨架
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
| `scripts/import_sdnet2018_structure_dataset.py` | 导入 SDNET2018 桥面/墙体结构方向数据，并生成平衡小样本 |
| `scripts/generate_structure_pseudo_masks.py` | 为结构裂缝图生成传统算法伪 mask、骨架图、叠加图和指标 |
| `scripts/prepare_structure_crack_nnunet_dataset.py` | 将结构裂缝伪标签整理为 CrackMamba/nnU-Net 数据格式 |
| `scripts/audit_structure_crack_dataset.py` | 体检结构裂缝数据集并生成 Markdown 报告、CSV 审计表和预览拼图 |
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

## v0.4.1 结构裂缝伪标签与 CrackMamba 数据准备

当前主方向已经切换为高边坡支护结构与大跨桥梁，视觉主模型确定为 CrackMamba。下一步先不要急着训练大模型，应先把结构裂缝种子样例整理成可复现的数据闭环：

```text
结构裂缝种子图
-> 传统算法生成伪 mask
-> 统一保存图像、mask、骨架、叠加图和指标
-> 转换为 CrackMamba/nnU-Net 可读取目录
```

如果本地还没有 6 张结构裂缝种子图，先运行：

```bash
python scripts/download_structure_crack_seed_images.py
```

生成结构裂缝伪 mask：

```bash
python scripts/generate_structure_pseudo_masks.py
```

输出位置：

```text
data/datasets/structure_crack/segmentation/
├── images/
├── masks_pseudo/
├── skeletons/
├── overlays/
└── manifests/
    ├── structure_segmentation_manifest.csv
    └── pseudo_mask_metrics.csv
```

将伪标签整理为 CrackMamba/nnU-Net 数据格式：

```bash
python scripts/prepare_structure_crack_nnunet_dataset.py
```

输出位置：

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

注意：这里生成的是“传统算法伪标签”，只能用于流程验证、弱监督实验和后续人工修正的起点，不能在论文里称为人工真值、金标准或正式大规模训练集。

## SDNET2018 结构方向导入

SDNET2018 已下载到本地时，原始数据位于：

```text
data/downloads/SDNET2018/
├── D/CD  # bridge deck cracked
├── D/UD  # bridge deck uncracked
├── W/CW  # wall cracked
├── W/UW  # wall uncracked
├── P/CP  # pavement cracked
└── P/UP  # pavement uncracked
```

本项目主方向是高边坡支护结构与大跨桥梁，因此只导入 `D` 和 `W`，暂时排除路面 `P`。

生成 SDNET2018 结构方向索引：

```bash
python scripts/import_sdnet2018_structure_dataset.py
```

当前导入结果：

```text
D/W 结构方向全量索引：31758 张
每类 300 张平衡小样本：1200 张
P 路面排除索引：24334 张
```

输出：

```text
data/datasets/structure_crack/manifests/
├── sdnet2018_structure_manifest.csv
├── sdnet2018_structure_sample_manifest.csv
└── sdnet2018_excluded_pavement_manifest.csv
```

对小样本中的裂缝图生成伪 mask：

```bash
python scripts/generate_structure_pseudo_masks.py \
  --split-manifest data/datasets/structure_crack/manifests/sdnet2018_structure_sample_manifest.csv \
  --output-root data/datasets/structure_crack/segmentation_sdnet2018_sample \
  --max-image-side 256 \
  --include-label crack
```

将 600 张 SDNET2018 裂缝弱标签样本整理为 CrackMamba/nnU-Net 格式：

```bash
python -c "from pathlib import Path; from scripts.prepare_structure_crack_nnunet_dataset import prepare_nnunet_dataset; print(prepare_nnunet_dataset(manifest_path=Path('data/datasets/structure_crack/segmentation_sdnet2018_sample/manifests/structure_segmentation_manifest.csv'), output_root=Path('data/datasets/structure_crack/nnunet/Dataset502_SDNETStructureCrackSample'), dataset_id=502, dataset_name='SDNETStructureCrackSample'))"
```

当前输出：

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

体检当前结构裂缝数据集：

```bash
python scripts/audit_structure_crack_dataset.py --preview-limit 36
```

当前体检结果：

```text
样本清单：1200 张
伪标签清单：600 张
缺失文件：0 个
```

输出位置：

```text
output/structure_crack_dataset_audit/
├── structure_crack_dataset_audit.md
├── structure_crack_dataset_audit.csv
└── preview_overlays.png
```

其中 `preview_overlays.png` 用于快速查看伪标签质量；红色为伪 mask，蓝色为骨架线。再次强调：这些 mask 是弱标签/伪标签，不是人工真值。

## Tiny U-Net 小数据 baseline

为了避免项目卡在 CrackMamba CUDA 后端和重模型训练上，当前新增了一个轻量 U-Net baseline，用于快速验证：

```text
Dataset502 小样本
-> 轻量 U-Net 训练
-> 输出预测 mask
-> 输出叠加图
```

运行命令：

```bash
conda activate uav_vision
python scripts/train_tiny_structure_unet.py \
  --epochs 20 \
  --max-train 64 \
  --max-val 8 \
  --batch-size 2 \
  --image-size 128 \
  --base-channels 8 \
  --output-dir output/tiny_structure_unet
```

当前验证结果：

```text
train_cases: 64
val_cases: 8
epochs: 20
final_train_loss: 0.8959
final_val_loss: 1.0225
```

输出位置：

```text
output/tiny_structure_unet/
├── tiny_unet.pt
├── training_metrics.csv
├── summary.json
└── predictions/
```

说明：该模型只作为“数据 -> 训练 -> 预测”的快速 baseline，当前预测质量还比较粗，不能替代 CrackMamba 主模型或最终实验结果。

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

1. `v0.4.1`：整理结构裂缝种子图，生成伪 mask，并转换为 CrackMamba/nnU-Net 数据格式。
2. `v0.4.2`：在 `uav_vision` 环境中跑通 CrackMamba 最小训练或推理闭环。
3. `v0.4.3`：将 CrackMamba 输出 mask 接入骨架化、长度、宽度、面积和损伤等级量化模块。
4. `v0.5.0`：将二维路径规划航点升维为包含高度、朝向、拍摄距离和相机 FOV 的三维航点。
5. `v0.5.1`：构建与二维规划一致的 Gazebo 高边坡/桥梁仿真场景。
6. `v0.6.0`：将二维裂缝 mask 结合相机参数和无人机位姿反投影到三维模型或点云中。

## v0.4.5 预测 mask 接入裂缝量化

当前已新增模型预测 mask 的量化入口，用于把 Tiny U-Net 或后续 CrackMamba 输出的二值掩膜接入现有裂缝损伤指标流程：

```text
模型预测 mask
-> 外部 mask 读取与尺寸对齐
-> 裂缝骨架化
-> 面积、长度、平均宽度、最大宽度、连通域数量、损伤等级
-> 预测 mask、骨架图、叠加图和 CSV 指标表
```

核心接口：

```text
src/core/crack_detector.py
CrackDetector.quantify_mask(...)
```

评估 Tiny U-Net 当前预测结果：

```bash
python scripts/evaluate_model_predictions.py \
  --dataset-dir data/datasets/structure_crack/nnunet/Dataset502_SDNETStructureCrackSample \
  --prediction-dir output/tiny_structure_unet/predictions \
  --output-dir output/model_prediction_quantification \
  --split val \
  --source-model TinyStructureUNet
```

输出目录：

```text
output/model_prediction_quantification/
├── masks/
├── skeletons/
├── overlays/
└── model_prediction_metrics.csv
```

说明：这里的 Tiny U-Net 仍然只是工程 baseline，用于证明“训练预测 -> mask 量化 -> 指标输出”闭环；其预测质量不能替代 CrackMamba 主模型，也不能作为论文最终精度结论。

## v0.4.4 CrackMamba TinySmoke 训练验证

当前已新增 batch size=1 的 CrackMamba 极小训练器：

```text
nnUNetTrainerCrackMambaTinySmoke
```

它用于验证 CrackMamba 在 RTX 5060 8GB 环境下能否完成最小训练步，而不是用于正式模型精度实验。运行命令：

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

本轮验证结果：

```text
Epoch 0 完成
train_loss: 0.876
val_loss: 0.7926
Pseudo dice: 0.03
Epoch time: 60.78 s
Training done.
```

日志保存于：

```text
output/crackmamba_tiny_smoke_train.log
```

说明：这证明当前数据、nnU-Net 预处理、CrackMamba 模型初始化、Mamba CUDA 后端和 forward/backward 训练路径已经能跑通。后续若做正式 CrackMamba 训练，需要继续控制 batch size、训练轮数、验证频率和 checkpoint 体积。

## v0.5.0 二维航点升维与相机 FOV 约束

当前已新增二维规划结果到三维巡检航点的导出模块：

```text
src/mapping/waypoint_exporter.py
scripts/export_inspection_waypoints_3d.py
```

运行导出：

```bash
.venv/bin/python scripts/export_inspection_waypoints_3d.py
```

输出：

```text
output/inspection_waypoints_3d.csv
output/inspection_waypoints_3d.json
```

当前导出结果：

```text
waypoint_count: 14
inspection_waypoint_count: 12
target_count: 8
```

导出字段包括二维坐标、Gazebo ENU 世界坐标、PX4 NED 坐标、yaw、pitch、目标结构、裂缝 ID、拍摄距离、相机水平/垂直 FOV 和预计成像面积。坐标约定：

```text
world_x = map_x * resolution
world_y = (grid_height - map_y) * resolution
world_z = 按高边坡/桥梁构件估算的拍摄高度

x_ned = world_y
y_ned = world_x
z_ned = -world_z
```

这一步为后续 Gazebo 场景、ROS2/PX4 航点执行和图像采集提供输入接口。

## v0.5.1 Gazebo 大跨桥梁三维仿真场景

当前已生成与三维巡检航点对齐的简化 Gazebo 桥梁场景：

```text
scripts/generate_bridge_gazebo_scene.py
ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world
ros2_ws/src/uav_vision_node/launch/bridge_inspection_world.launch.py
ros2_ws/src/uav_vision_node/docs/bridge_gazebo_scene.md
```

运行生成：

```bash
python3 scripts/generate_bridge_gazebo_scene.py
```

当前场景内容：

```text
long_span_bridge: 桥面板、箱梁、护栏、护栏立柱、伸缩缝、中心标线、箱梁底板和腹板加劲肋
bridge_piers: 两个简化桥墩，包含墩顶盖梁、支座垫块和墩身裂缝参考线
bridge_crack_decals: 2 个桥梁裂缝 decal 占位
uav_camera_waypoints: 14 个三维航点标记
bridge_inspection_targets: 4 类桥梁被检部位标记
inspection_sight_lines: 2 条航点到目标的相机视线
inspection_overview_camera: 默认 Gazebo 总览视角
```

图中语义约定：

```text
绿色球：无人机起飞点
蓝色球：无人机需要到达的拍摄航点/监测点
红色球：无人机降落点
黄色线：无人机拍摄航点指向桥梁目标区域的视线
彩色半透明区域：桥梁被检测部位
```

当前桥梁检测对象：

```text
桥面板：桥面铺装/桥面板裂缝、纵横向裂缝
箱梁腹板：梁体侧面裂缝、腹板竖向/斜向裂缝
墩顶支座区：支座附近裂缝、局部剥落或异常区域
桥墩柱身：墩身竖向裂缝、环向裂缝和表面损伤
```

启动方式：

```bash
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
colcon build --packages-select uav_vision_node
source install/setup.bash
ros2 launch uav_vision_node bridge_inspection_world.launch.py
```

说明：这一步先完成“大跨桥梁主场景 + 三维航点 + Gazebo ENU 坐标”的基础对齐，不追求精细三维模型。后续 `v0.5.2` 将让 ROS2/PX4 节点读取 `output/inspection_waypoints_3d.json` 执行航点，并保存相机图像与无人机位姿。

## v0.5.2 ROS2/PX4 航点执行与图像采集

当前已将无人机执行部分接入三维航点：

```text
ros2_ws/src/uav_vision_node/uav_vision_node/inspection_mission.py
ros2_ws/src/uav_vision_node/uav_vision_node/planner.py
ros2_ws/src/uav_vision_node/launch/bridge_inspection_mission.launch.py
scripts/export_uav_inspection_mission_preview.py
```

任务预览：

```bash
python3 scripts/export_uav_inspection_mission_preview.py
```

当前默认 `structure_kind_filter=bridge`，因此桥梁场景只执行：

```text
起飞点 -> 2 个桥梁 inspection 拍摄航点 -> 降落点
```

输出：

```text
output/uav_inspection_mission_preview/uav_inspection_mission_preview.csv
output/uav_inspection_mission_preview/uav_inspection_mission_preview.json
```

启动无人机巡检节点：

```bash
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select uav_vision_node
source install/setup.bash
ros2 launch uav_vision_node bridge_inspection_mission.launch.py
```

默认模式会等待 `/fmu/out/vehicle_odometry`，只有收到 PX4/Gazebo 里程计并到达当前航点附近，才切换到下一个航点。如果只是想先演示航点顺序，不接 PX4 odometry，可以运行：

```bash
ros2 launch uav_vision_node bridge_inspection_mission.launch.py \
  advance_without_odometry:=true \
  waypoint_hold_ticks:=15
```

实时 Gazebo 飞行演示：

```bash
cd /home/gty/Projects/uav_crack_inspection
bash scripts/cleanup_gazebo_ros.sh
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select uav_vision_node
source install/setup.bash
ros2 launch uav_vision_node bridge_realtime_flight.launch.py
```

说明：这个 launch 会同时启动桥梁 Gazebo 场景、`gazebo_flight_driver` 和 `uav_inspection_planner`。`gazebo_flight_driver` 会订阅 `/fmu/in/trajectory_setpoint`，通过 Gazebo `/set_entity_state` 移动 `inspection_uav` 模型，并发布 `/fmu/out/vehicle_odometry`，让 planner 按真实位置反馈切换航点。

Gazebo world 已设置默认 GUI 视角 `inspection_overview_camera`，启动后会从桥梁前侧斜上方观察，方便第一眼看到桥梁、蓝色巡检航点、无人机初始位置和飞行方向。

实时 launch 会先启动带 GUI 的 Gazebo world，约 10 秒后启动 `gazebo_flight_driver`，约 12 秒后启动 `uav_inspection_planner`。这样可以避开 world 还没加载完时节点反复等待服务和里程计导致的终端刷屏。为了保证 WSL 桌面环境中有画面，world launch 使用 Gazebo Classic 稳定入口 `gazebo --verbose ...` 并输出到 screen。

不要再把 GUI 拆成单独 `gzclient` 进程：本机上单独 `gzclient` 可能 `exit -6`，导致后台飞行正常但没有画面。也不要给 GUI 启动入口强行设置 `ALSOFT_DRIVERS=null` 或强行清空 `GAZEBO_MODEL_DATABASE_URI`，这可能让 `gazebo` 直接退出。

演示模式已做加速和诊断：

```text
speed_mps: 12.0
waypoint_hold_ticks: 8
image_capture_interval_s: 1.0
model_update_period_s: 0.1
capture_settle_ticks: 3
```

如果无人机很久不动，优先检查是否有旧 `gzserver/gzclient/planner/gazebo_flight_driver` 残留。旧进程会占用 Gazebo master 端口，导致新 launch 连接到旧 world 或收到重复 setpoint。先运行 `bash scripts/cleanup_gazebo_ros.sh` 再启动。`gazebo_flight_driver` 现在会打印收到的 setpoint 和剩余距离，用来判断它是在等待 Gazebo 服务，还是正在飞向目标。

若终端反复出现 `failed to send response to /set_entity_state (timeout)`，通常是 Gazebo 状态服务被过密请求打满。当前 driver 已改成保留未完成的 service future、10Hz 更新模型，并在前一个 `/set_entity_state` 未返回时跳过本轮可视更新。planner 也只在到达 inspection 航点后保存相机帧，避免飞行途中对同一航点持续刷屏。

采图还加入了 `capture_settle_ticks`，到达巡检航点后会等待几个 planner tick 再保存图像。这样同一位置切换 yaw 的复拍航点不会刚切换就保存旧朝向图像。

节点行为：

```text
发布 /fmu/in/offboard_control_mode
发布 /fmu/in/trajectory_setpoint
发布 /fmu/in/vehicle_command
订阅 /camera/image_raw
订阅 /fmu/out/vehicle_odometry
```

采集输出：

```text
output/uav_inspection_captures/
├── images/
├── previews/
├── capture_index.csv
└── capture_preview_index.csv
```

说明：当前相机图像先保存为 `sensor_msgs/Image.data` 的 `.raw` payload，并在 `capture_index.csv` 中记录航点 ID、时间戳、图像路径和 NED 位姿。当前 Gazebo 相机为 `640x480 rgb8`，可转换为 PNG 预览：

```bash
python3 scripts/convert_uav_captures_to_png.py
```

## v0.5.3 巡检无人机真实化建模基础版

当前已开始从“基础方块模型”进入“仿真无人机效果”阶段。`inspection_uav` 已由简化机身升级为四旋翼巡检机占位模型：

```text
ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world
scripts/generate_bridge_gazebo_scene.py
```

当前无人机模型包含：

```text
机身 fuselage
四个斜向机臂
四个电机
四个旋翼盘与桨叶
双侧起落架
前置云台相机
相机镜头
相机 FOV 可视化射线
```

验证方式：

```bash
python3 scripts/generate_bridge_gazebo_scene.py
python3 -m unittest tests.test_gazebo_bridge_scene -v
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select uav_vision_node
source install/setup.bash
ros2 launch uav_vision_node bridge_realtime_flight.launch.py
```

从当前基础效果到“论文/答辩展示级仿真无人机巡检效果”，后续还需要 5 个阶段：

```text
1. 无人机外形真实化：已完成基础版，后续可换 mesh 或更精细 SDF。
2. 桥梁构件真实化：细化箱梁、桥墩、支座、护栏、裂缝贴图和检测区域。
3. 飞行动作真实化：加入平滑轨迹、速度限制、悬停、朝向目标和拍摄姿态。
4. 相机/云台真实化：让 FOV、云台 pitch/yaw、拍摄距离和保存图像严格对应。
5. 感知闭环真实化：将采集图像接入 CrackMamba/Tiny U-Net mask、裂缝量化和三维反投影定位。
```

## v0.6.0 启动、监视与人工验收

修改 ROS2 包后先清理、构建并加载安装空间：

```bash
cd /home/gty/Projects/uav_crack_inspection
bash scripts/cleanup_gazebo_ros.sh
source /opt/ros/humble/setup.bash
cd ros2_ws
colcon build --packages-select uav_vision_node --symlink-install
source install/setup.bash
cd ..
```

PX4 SITL launch：

```bash
export PX4_AUTOPILOT_DIR=/home/gty/PX4-Autopilot
bash scripts/check_px4_sitl_env.sh
ros2 launch uav_vision_node bridge_px4_sitl.launch.py \
  px4_root:=/home/gty/PX4-Autopilot \
  px4_model:=iris_depth_camera \
  waypoint_json:=/home/gty/Projects/uav_crack_inspection/output/inspection_waypoints_3d.json \
  capture_dir:=/home/gty/Projects/uav_crack_inspection/output/uav_inspection_captures_px4_sitl
```

稳定 fallback launch：

```bash
ros2 launch uav_vision_node bridge_realtime_flight.launch.py \
  waypoint_json:=/home/gty/Projects/uav_crack_inspection/output/inspection_waypoints_3d.json \
  capture_dir:=/home/gty/Projects/uav_crack_inspection/output/uav_inspection_captures
```

主要参数：

- `px4_root`：PX4-Autopilot 根目录。
- `px4_model`：PX4 Gazebo Classic 模型，默认 `iris_depth_camera`。
- `world_path`：PX4 专用桥梁 world。
- `waypoint_json`：三维任务 JSON。
- `capture_dir`：相机与分析输出目录。
- `dynamic_guidance_enabled`：是否启用动态 Carrot。
- `guidance_*`：前视距离、速度增益、曲率增益、投影窗口和安全采样步长。
- `odometry_timeout_s`：odometry 新鲜度超时，两个 launch 当前均为 `2.0` 秒。

引导监视 topics：

```bash
ros2 topic echo /uav/guidance/carrot_ned
ros2 topic echo /uav/guidance/status
```

`/uav/guidance/carrot_ned` 为 `[north, east, down, yaw]`。`/uav/guidance/status` 为 JSON 字符串，包含当前角色、路线进度、Carrot 进度、前视距离、横向误差、`safety_limited` 和 `holding_for_safety`。

`carrot_visualizer` 同时订阅 Carrot topic 和无人机 odometry，并通过 Gazebo `/set_entity_state` 顺序更新 8 个短线段，形成“无人机 -> 当前追踪位置”的动态青色引导线。它不发布 `/fmu/in/trajectory_setpoint`、不发 PX4 命令，不参与控飞；任一输入无效或超过 2 秒未更新时自动隐藏引导线。

人工验收时应确认：

1. Gazebo 中没有橙色 Carrot 球，也没有固定整条规划路线或旧版蓝色静态路线柱。
2. 仅显示一条从无人机当前位置指向当前追踪位置的动态青色引导线，且两端无固定坐标偏差。
3. 无人机按“桥面特征点 -> 桥侧特征点 1 -> 桥侧特征点 2 -> 桥侧特征点 3 -> 终点”执行，各特征点只访问一次。
4. 两个 guidance topics 持续输出有限数值，状态中的角色和进度随任务变化。
5. 无人机完整完成起飞、连续巡检、返航、`NAV_LAND`、接地和 disarm。
6. 日志中能找到 Offboard/arming、`Goal approach complete; PX4 NAV_LAND command sent.`、disarm 和 mission complete。

需要保存日志时可重定向，不要求生成 ZIP：

```bash
mkdir -p output/logs
ros2 launch uav_vision_node bridge_px4_sitl.launch.py \
  2>&1 | tee output/logs/v0.6.0_px4_sitl_acceptance.log
```

`scripts/package_px4_sitl_demo.py` 仅保留为按需交付工具，不是每次验证或每个版本的默认步骤。
