# AGENTS.md

本文件用于给后续进入本仓库的 Codex/协作者提供项目上下文。它不是用户说明书，而是项目记忆、协作约定、创新主线和后续路线图。

## 项目一句话

本项目是一个面向高边坡支护结构与大跨桥梁的无人机裂缝巡检原型系统，目标是形成研究生毕设级别的工程检测方案：从结构感知路径规划，到 CrackMamba 裂缝语义分割，再到损伤量化、三维反投影定位和 Gazebo/ROS2/PX4 仿真验证。

## 最终闭环目标

项目最终希望实现以下闭环：

1. 在二维规划层面构建高边坡/桥梁结构场景，生成从起飞点到裂缝点再到降落点的安全巡检路径。
2. 在 Gazebo 三维仿真中构建与二维场景一致的工程对象，例如高边坡、锚杆框架梁、喷混凝土坡面、挡墙、桥梁箱梁或桥墩。
3. 将二维规划航点升维为包含高度、朝向、拍摄距离和相机 FOV 约束的三维巡检航点。
4. 使用无人机相机采集结构表面图像，识别裂缝区域。
5. 使用 CrackMamba 作为主视觉模型，输出裂缝像素级 mask。
6. 基于 mask 做裂缝骨架提取、长度估计、宽度估计、面积统计和损伤等级判断。
7. 将二维裂缝检测结果结合无人机位姿、相机参数和深度/模型信息，反投影到三维模型或点云，实现损伤在整体结构中的定位。
8. 输出可用于论文展示、工程汇报和后续安全评级的图像、路径、指标、仿真过程和三维可视化结果。

## 三大核心创新点

后续论文、汇报和代码推进都应围绕以下三条主线组织，不要把项目写成几个互不相关的 demo。

### 创新点一：结构感知与多约束融合的改进 A* 路径规划算法

不要只表述为“使用 A* 规划最短路径”。本项目的路径规划应强调面向工程结构巡检的多约束代价函数。

核心表达：

```text
针对高边坡支护结构与大跨桥梁特殊几何构件，改进传统 A* 算法，在代价函数中融合结构安全距离约束、高风险区域复拍约束、影像重叠率约束、电量约束和结构覆盖均衡约束，实现面向复杂构件的结构感知巡检路径规划。
```

当前已具备的基础：

- 已从普通城市楼体场景切换到高边坡支护结构 + 大跨桥梁构件。
- 已实现结构安全边界、结构安全距离代价、风险优先、复拍需求、路径平滑。
- 已输出静态图 `output/path_planning_baseline.png` 和动态页面 `output/path_planning_visualization.html`。
- 已计算路径长度、转向次数、覆盖率、风险加权覆盖率、结构均衡度、复拍次数、影像重叠率、预计耗电和剩余电量等指标。

后续应补强：

- 将二维航点转换为三维巡检航点，加入高度、朝向、拍摄距离和相机视场。
- 明确二维场景坐标、Gazebo 世界坐标、PX4 NED 坐标之间的转换关系。
- 在规划指标中加入相机 FOV 覆盖面积、目标结构可见性、拍摄角度偏差等指标。

### 创新点二：基于拓扑感知 CrackMamba 的工程结构裂缝精细化损伤量化

不要把视觉部分写成“用模型分割裂缝”即可。本项目要强调从像素级 mask 到工程损伤指标的量化闭环。

核心表达：

```text
引入拓扑感知状态空间模型 CrackMamba 提取工程结构裂缝像素级病害掩膜，并将语义分割结果串联到骨架化提取、多尺度长度/宽度估计、面积统计和损伤安全等级评定流程，形成面向高边坡与桥梁结构的裂缝精细化量化方法。
```

当前已具备的基础：

- CrackMamba 已确定为视觉主模型。
- `uav_vision` 环境中已验证 `torch 2.11.0+cu128` 能在 RTX 5060 Laptop GPU 上运行 CUDA。
- `from nnunetv2.nets.CrackMamba import CrackMamba` 已通过。
- `src/core/crack_detector.py` 已实现传统裂缝检测 baseline，包括阈值、连通域、骨架化、长度/宽度/面积/等级指标。
- 当前已有 6 张结构裂缝种子样例，只能用于流程验证、展示和伪标签实验。

后续应补强：

- 将 `structure_crack` 数据整理为 CrackMamba/nnU-Net 可训练格式。
- 用传统算法先生成伪 mask，后续可用 SAM2 辅助标注，但不能把伪 mask 称为人工真值或金标准。
- 跑通 CrackMamba 最小训练/推理闭环。
- 将 CrackMamba 输出 mask 接入现有裂缝量化模块，形成“分割 -> 骨架 -> 长宽面积 -> 损伤等级”的完整链路。

### 创新点三：全流程“感知-规划-仿真”的跨维度点云/模型反投影闭环系统

不要让路径规划、视觉识别和三维仿真各做各的。项目最终亮点是把它们绑成一个系统闭环。

核心表达：

```text
构建基于 ROS2-PX4 联合仿真的无人机感知-规划-量化闭环巡检框架，在 Gazebo 中一比一还原二维规划的工程对象坐标，使无人机沿改进航点执行巡检并动态采集图像；随后将 CrackMamba 输出的二维裂缝 mask 结合无人机位姿与相机模型反投影到三维桥梁/边坡模型中，实现病害在整体结构中的空间定位。
```

当前已具备的基础：

- `ros2_ws/src/uav_vision_node/` 已有 ROS2 节点骨架。
- `px4_msgs` 已作为依赖接入。
- 已经有从路径规划结果到可视化动画的路线基础。

后续应补强：

- 先构建简化 Gazebo 场景：斜坡、三层支护带、挡墙、桥梁箱梁、桥墩。
- 场景几何必须和二维路径规划场景一致，不要回到普通高楼外墙场景。
- 将二维规划航点导出为 `inspection_waypoints_3d.csv/json`，供 ROS2/PX4 节点读取。
- 通过 `/camera/image_raw` 获取仿真图像，通过 `/fmu/out/vehicle_odometry` 获取无人机位姿。
- 结合针孔相机模型或深度相机，将裂缝像素 mask 反投影到 Gazebo 模型/点云中。

## 高情商论文表述模板

写开题、中期、论文或汇报时，不要说：

```text
我就是用 A* 算了航点，然后用别人的 CrackMamba 跑了裂缝。
```

建议表述为：

```text
本研究针对高边坡支护结构与大跨桥梁传统人工巡检危险系数高、精细化量化不足的痛点，提出了一种基于 ROS2-PX4 联合仿真的无人机感知-规划-量化闭环高精度巡检框架。

在路径规划层面，改进传统 A* 算法，构建融合结构安全边界、高风险复拍与影像重叠率等多约束复合代价函数，实现面向复杂构件的结构感知轨迹规划。

在视觉量化层面，引入前沿拓扑感知状态空间模型 CrackMamba 提取像素级病害掩膜，并提出基于骨架细化与多指标协同的损伤精细化评估方法。

在系统集成层面，打通跨维度空间映射，实现二维视觉病害在三维 Gazebo 空间模型中的反投影定位，形成面向工程结构无人机巡检的感知、规划、仿真与量化闭环。
```

## 重要方向决策

早期讨论过高楼外墙和普通墙体裂缝，但后续明确调整为：

```text
主场景：高边坡支护结构 + 大跨桥梁
辅助场景：挡墙、混凝土墙体、桥墩、桥梁箱梁
不作为主方向：普通低层砖墙、室内墙面、沥青路面、普通地面裂缝
```

原因：

- 高楼外墙和普通低层墙体不够贴近当前需求。
- 大跨桥梁和高边坡更适合体现无人机巡检、工程结构病害检测和研究生毕设的综合性。
- 二维规划和 Gazebo 三维仿真应建模同一个工程对象，避免论文中出现“两套系统”。

## 当前版本进展

已发布或已完成阶段：

```text
v0.1.0 城市高楼阵列裂缝巡检路径规划可视化基线
v0.2.0 真实裂缝图片接入与裂缝检测量化基线
v0.3.0 墙体裂缝数据集目录规范与样例集
v0.3.1 墙体/建筑裂缝训练集扩充脚本
v0.3.2 高边坡与桥梁结构裂缝方向切换
v0.4.0 CrackMamba 视觉主模型接入骨架
v0.4.1 结构裂缝伪标签与 CrackMamba/nnU-Net 数据格式闭环
v0.4.2 SDNET2018 结构方向导入与 600 张弱标签分割样本闭环
v0.4.3 Mamba 后端安装、数据体检与 Tiny U-Net 小数据训练闭环
v0.4.4 CrackMamba 轻量 smoke train 与最小训练步闭环
v0.4.5 预测 mask 接入裂缝量化模块
v0.5.0 二维航点升维与相机 FOV 约束
v0.5.1 Gazebo 大跨桥梁三维仿真场景
v0.5.2 ROS2/PX4 航点执行与图像采集
v0.5.3 巡检无人机真实化建模基础版
```

当前已经完成：

- 路径规划 demo：高边坡支护结构 + 大跨桥梁构件二维巡检场景。
- 改进 A* 规划：结构安全边界、结构安全距离代价、风险优先、复拍需求、路径平滑。
- 中文静态图输出：`output/path_planning_baseline.png`。
- 动态 HTML 输出：`output/path_planning_visualization.html`。
- 传统裂缝检测 baseline：阈值、连通域、骨架化、长度/宽度/面积/等级指标。
- 结构裂缝种子数据：桥梁裂缝 3 张，高边坡/挡墙相关裂缝 3 张。
- CrackMamba 主视觉模型选型：已确定作为后续裂缝语义分割主模型。
- CrackMamba 环境验证：`uav_vision` 环境中 `torch 2.11.0+cu128` 已能在 RTX 5060 Laptop GPU 上正常运行 CUDA。
- CrackMamba 导入验证：`from nnunetv2.nets.CrackMamba import CrackMamba` 已通过。
- ROS2/PX4 节点骨架已具备基础发布接口。
- 结构裂缝伪标签闭环：`scripts/generate_structure_pseudo_masks.py` 已能为 6 张结构裂缝种子图生成伪 mask、骨架、叠加图和指标。
- CrackMamba/nnU-Net 数据格式闭环：`scripts/prepare_structure_crack_nnunet_dataset.py` 已能生成 `Dataset501_StructureCrack`，当前 split 为 train=4、val=1、test=1。
- SDNET2018 已下载完整，本地共有 56092 张 256x256 RGB 图像。
- SDNET2018 结构方向导入：`scripts/import_sdnet2018_structure_dataset.py` 已生成 D/W 全量结构索引 31758 张、每类 300 张平衡小样本 1200 张，并单独排除 P 路面 24334 张。
- SDNET2018 小样本弱标签闭环：已对 sample 中 `label=crack` 的 600 张图生成传统算法伪 mask，并整理为 `Dataset502_SDNETStructureCrackSample`，split 为 train=480、val=60、test=60。
- 数据集体检闭环：`scripts/audit_structure_crack_dataset.py` 已生成 `output/structure_crack_dataset_audit/`，当前结果为 sample=1200、pseudo_mask=600、missing_files=0，并输出 `preview_overlays.png`。
- CrackMamba/Mamba 后端安装：`causal-conv1d==1.6.2.post1`、`mamba-ssm==2.3.2.post1` 已在 `uav_vision` 中本地编译安装成功，`selective_scan_cuda` 和 `causal_conv1d_cuda` 可导入。
- CrackMamba smoke train 已能进入 `Epoch 0`，说明 selective-scan 后端不再是首要阻塞；但默认配置 batch size=24，RTX 5060 8GB 显存接近满载，单步训练耗时过长，暂时不继续在重模型训练上消耗时间。
- Tiny U-Net 小数据 baseline 已跑通：`scripts/train_tiny_structure_unet.py` 在 `Dataset502` 上抽取 64 张训练、8 张验证，20 epochs，输出 `output/tiny_structure_unet/`，用于证明“数据 -> 训练 -> 预测 mask -> 叠加图”闭环已经打通。
- CrackMamba TinySmoke 已完成极小训练闭环，能够跑完 1 个 epoch 的 forward/backward、train loss 和 val loss 计算。
- 模型预测 mask 已能接入裂缝量化模块，输出骨架、长度、宽度、面积和等级指标。
- 三维航点导出已完成，输出 `output/inspection_waypoints_3d.csv/json`，包含 Gazebo ENU、PX4 NED、yaw、pitch、standoff distance 和 FOV 字段。
- Gazebo 大跨桥梁场景已完成基础版，包含桥面板、箱梁、桥墩、桥梁检测区域、航点标记、目标视线和裂缝 decal。
- ROS2/PX4 航点执行与图像采集基础版已完成，`bridge_realtime_flight.launch.py` 能启动桥梁 world、Gazebo flight driver 和 planner，并保存相机 raw 图像、PNG 预览和位姿索引。
- 巡检无人机真实化建模已完成基础版，`inspection_uav` 已升级为四旋翼巡检机占位模型，包含机身、斜臂、电机、旋翼盘、起落架、前置云台相机、镜头和相机 FOV 射线。
- 当前相关测试：`python3 -m unittest tests.test_structure_crack_dataset_pipeline tests.test_tiny_structure_unet_training tests.test_model_prediction_quantification tests.test_waypoint_3d_export tests.test_gazebo_bridge_scene tests.test_uav_inspection_mission tests.test_uav_capture_preview -v` 已通过 28 个测试，另有 1 个 PyTorch 环境相关测试跳过。

## 代码结构

```text
uav_crack_inspection/
├── AGENTS.md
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
├── scripts/
│   ├── download_sample_crack_images.py
│   ├── download_structure_crack_seed_images.py
│   ├── generate_crack_sample_outputs.py
│   ├── generate_structure_pseudo_masks.py
│   ├── import_sdnet2018_structure_dataset.py
│   ├── import_metu_building_crack_dataset.py
│   ├── prepare_crackmamba_workspace.py
│   ├── prepare_structure_crack_nnunet_dataset.py
│   ├── prepare_wall_crack_dataset.py
│   ├── audit_structure_crack_dataset.py
│   ├── train_tiny_structure_unet.py
│   ├── setup_crackmamba.sh
│   └── test_structure_crack_seed.py
├── data/
│   ├── datasets/
│   │   ├── structure_crack/
│   │   └── wall_crack/
│   ├── images/
│   └── manifests/
├── ros2_ws/
│   └── src/
│       ├── px4_msgs/
│       └── uav_vision_node/
├── third_party/
│   └── CrackMamba/        # 本地下载目录，已忽略，不提交
└── output/                # 运行输出，已忽略，不提交
```

重点文件：

- `src/core/path_planner.py`：二维结构感知路径规划与静态/动态可视化。
- `src/core/crack_detector.py`：传统裂缝检测 baseline 和损伤量化。
- `src/mapping/localizer.py`：后续二维裂缝结果到三维模型/点云定位的预留模块。
- `src/main.py`：当前 demo 入口。
- `docs/model_crackmamba.md`：CrackMamba 选型和安装说明。
- `docs/crackmamba_training_status.md`：CrackMamba 训练状态、依赖后端、当前阻塞点与 tiny baseline 记录。
- `scripts/setup_crackmamba.sh`：下载、安装、验证 CrackMamba。
- `scripts/download_structure_crack_seed_images.py`：下载结构裂缝种子图片。
- `scripts/import_sdnet2018_structure_dataset.py`：导入 SDNET2018 D/W 结构方向数据，并排除 P 路面数据。
- `scripts/generate_structure_pseudo_masks.py`：用传统算法生成结构裂缝伪 mask、骨架、叠加图和指标。
- `scripts/prepare_structure_crack_nnunet_dataset.py`：将伪标签整理为 nnU-Net/CrackMamba 格式。
- `scripts/audit_structure_crack_dataset.py`：体检结构裂缝数据集，输出 Markdown 报告、CSV 审计和预览拼图。
- `scripts/train_tiny_structure_unet.py`：轻量 U-Net baseline，用小数据快速验证训练和预测闭环。
- `scripts/test_structure_crack_seed.py`：批量跑结构裂缝 baseline 测试。
- `ros2_ws/src/uav_vision_node/uav_vision_node/planner.py`：ROS2/PX4 航点控制节点骨架。

## 数据位置

主方向数据：

```text
data/datasets/structure_crack/
├── raw/
│   ├── bridge_crack/
│   └── slope_retaining_crack/
└── manifests/
    ├── structural_seed_sources.csv
    └── structural_seed_splits.csv
```

当前结构裂缝种子图只有 6 张。它们只能用于流程验证、展示和伪标签实验，不能被描述为正式训练集、大规模训练集或人工真值数据集。

SDNET2018 结构方向数据：

```text
data/downloads/SDNET2018/
├── D/CD  # bridge deck cracked
├── D/UD  # bridge deck uncracked
├── W/CW  # wall cracked
├── W/UW  # wall uncracked
├── P/CP  # pavement cracked，当前排除
└── P/UP  # pavement uncracked，当前排除
```

已整理出的结构方向索引：

```text
data/datasets/structure_crack/manifests/
├── sdnet2018_structure_manifest.csv          # D/W 全量 31758 张
├── sdnet2018_structure_sample_manifest.csv   # 每类 300 张，共 1200 张
└── sdnet2018_excluded_pavement_manifest.csv  # P 路面排除索引 24334 张
```

SDNET2018 小样本弱标签分割数据：

```text
data/datasets/structure_crack/segmentation_sdnet2018_sample/
├── images/
├── masks_pseudo/
├── overlays/
├── skeletons/
└── manifests/
    ├── structure_segmentation_manifest.csv   # 600 张 cracked 图
    └── pseudo_mask_metrics.csv
```

nnU-Net/CrackMamba 训练格式：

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

数据体检输出：

```text
output/structure_crack_dataset_audit/
├── structure_crack_dataset_audit.md
├── structure_crack_dataset_audit.csv
└── preview_overlays.png
```

Tiny U-Net baseline 输出：

```text
output/tiny_structure_unet/
├── tiny_unet.pt
├── training_metrics.csv
├── summary.json
└── predictions/
```

旧墙体样例数据：

```text
data/images/raw/wall_cracks/
data/datasets/wall_crack/
```

这些保留为 baseline 和早期样例，不是后续主方向。

后续真正训练需要补充数据。已讨论过的数据来源：

- SDNET2018：成熟、可下载，含 bridge decks、walls、pavements，其中 bridge/wall 可用，pavement 不作为主方向；注意它不能自动解决像素级分割标注问题。
- METU Concrete Crack Images：建筑混凝土裂缝分类数据，适合预训练/基础分类，不是桥梁/边坡专属。
- CODEBRIM：桥梁混凝土缺陷方向更贴近项目，但下载入口可能需要额外寻找或申请。
- 自建 Gazebo 裂缝贴图和仿真图像：作为桥梁/边坡场景补充。
- 实拍高边坡/桥梁图：若用户后续提供，应优先整理为项目测试集。

## 环境约定

普通 demo 环境：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python src/main.py
```

模型训练环境：

```text
conda 环境：uav_vision
Python：3.10
PyTorch：2.11.0+cu128
CUDA：12.8
GPU：NVIDIA GeForce RTX 5060 Laptop GPU
CUDA capability：sm_120
```

RTX 5060 的 CUDA capability 是 `sm_120`。旧版 `torch 2.6.0+cu124` 可以看到 GPU，但会报：

```text
CUDA error: no kernel image is available for execution on the device
```

已经通过安装 CUDA 12.8 版 PyTorch 解决：

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
```

不要照抄 CrackMamba README 中的旧安装命令：

```bash
pip install torch==2.0.1 torchvision==0.15.2
```

这会破坏 RTX 5060 的训练环境。

若要安装 CrackMamba 依赖，优先运行：

```bash
conda activate uav_vision
bash scripts/setup_crackmamba.sh
```

若后续依赖污染 `uav_vision`，再单独创建 `crack_mamba` 环境；当前为了节省空间和重复下载，先沿用 `uav_vision`。

2026-06-22 已确认以下包可用：

```text
torch==2.11.0+cu128
torchvision==0.26.0+cu128
torchaudio==2.11.0+cu128
causal-conv1d==1.6.2.post1
mamba-ssm==2.3.2.post1
transformers==5.12.1
tokenizers==0.22.2
regex==2026.5.9
```

安装 `mamba-ssm` 时踩过的坑：

- 不能让 pip 自动解析依赖去安装 `torch 2.12/cuda13`，必须保护当前 `torch 2.11.0+cu128`。
- `g++ 14.3` 超过 CUDA 12.8 支持范围，需要使用 `gcc/g++ 13`。
- `mamba-ssm` 从 GitHub 下载预编译 wheel 容易因为网络中断失败，最终采用本地编译。
- 编译 `selective_scan_cuda` 很慢是正常现象，尤其会为多个架构编译；后续可考虑只保留 `TORCH_CUDA_ARCH_LIST="12.0"` 来减少编译时间。
- 顶层导入 `mamba_ssm` 还需要 `transformers`、`tokenizers`、`regex`，但安装这些包时要避免重新动 PyTorch。

## CrackMamba 选型结论

视觉主模型明确选用 CrackMamba。

定位：

```text
CrackMamba：主模型，负责裂缝语义分割
传统图像处理：baseline 和伪 mask 生成工具
YOLO-seg：后续可作为对比模型或工程备用模型
SAM2：后续可用于辅助标注/伪标签，不作为主模型
```

选择 CrackMamba 的原因：

- 它是 2024 年结构裂缝分割模型，方向贴近工程结构健康监测。
- 输出像素级 mask，适合裂缝长度、宽度、面积等量化。
- Mamba/拓扑感知机制比普通 U-Net、YOLO 检测框更容易形成论文创新点。
- 项目需求强调“损伤区域高清可视化与损伤量化精度”，像素级分割比检测框更合适。

当前 CrackMamba 真实状态：

- 模型源码位于 `third_party/CrackMamba/`，该目录本地使用，不提交。
- `from nnunetv2.nets.CrackMamba import CrackMamba` 已通过。
- `selective_scan_cuda`、`causal_conv1d_cuda` 已可在先导入 `torch` 后正常导入。
- `nnUNetv2_plan_and_preprocess -d 502 -np 1` 已能生成 480 个训练 `.npz`。
- `nnUNetTrainerCrackMambaSmoke` 已能进入 `Epoch 0`，说明数据读取、模型初始化、Mamba CUDA 后端基本打通。
- 当前暂缓继续 CrackMamba smoke train 的原因不是后端缺失，而是默认 2D 配置 `batch_size=24` 对 RTX 5060 8GB 显存过重，训练单步非常慢。
- 后续若继续 CrackMamba，应先做轻量化训练器：`batch_size=1/2`、降低 worker、只跑 1 个 batch，并尽量关闭不必要验证。

## 接下来任务路线

推荐路线按“先数据闭环，再模型闭环，再三维闭环”推进。

### v0.4.1 结构裂缝数据与伪标签闭环（已完成基础版）

目标：

```text
把 6 张结构裂缝种子图整理成 CrackMamba/nnU-Net 可读取的分割数据格式，并生成第一版传统算法伪 mask。
```

建议任务：

1. 已新增 `scripts/generate_structure_pseudo_masks.py`，复用 `CrackDetector` 批量生成伪 mask、骨架图、叠加图和指标 CSV。
2. 已新增 `scripts/prepare_structure_crack_nnunet_dataset.py`，生成 nnU-Net/CrackMamba 可训练目录。
3. 输出建议目录：

```text
data/datasets/structure_crack/segmentation/
├── images/
├── masks_pseudo/
├── overlays/
├── skeletons/
└── manifests/
    ├── structure_segmentation_manifest.csv
    └── pseudo_mask_metrics.csv
```

4. 生成训练格式目录：

```text
data/datasets/structure_crack/nnunet/Dataset501_StructureCrack/
├── imagesTr/
├── labelsTr/
├── imagesVal/
├── labelsVal/
├── imagesTs/
└── dataset.json
```

5. 更新 README 和 `docs/model_crackmamba.md`，明确当前是“结构裂缝种子样例 + 伪标签流程验证”。

验收标准：

- 每张结构裂缝种子图都有对应伪 mask。
- `dataset.json` 可生成。
- 文件名符合 nnU-Net/CrackMamba 读取习惯。
- 文档没有把 6 张图称为大规模训练集。

### v0.4.2 SDNET2018 结构方向导入与弱标签样本闭环（已完成基础版）

目标：

```text
将 SDNET2018 中与桥梁/高边坡支护替代域相关的 D/W 数据导入项目索引，并构建一个每类 300 张的小样本弱标签分割数据集。
```

已完成：

1. 已新增 `scripts/import_sdnet2018_structure_dataset.py`。
2. 已生成 `sdnet2018_structure_manifest.csv`，包含 D/CD、D/UD、W/CW、W/UW 共 31758 张。
3. 已生成 `sdnet2018_structure_sample_manifest.csv`，每类 300 张，共 1200 张。
4. 已生成 `sdnet2018_excluded_pavement_manifest.csv`，记录被排除的 P/CP、P/UP 共 24334 张。
5. 已对 sample 中 600 张 cracked 图生成伪 mask。
6. 已生成 `Dataset502_SDNETStructureCrackSample`，当前 split 为 train=480、val=60、test=60。

注意：

- SDNET2018 原始标签是分类标签，不是像素级人工分割真值。
- `Dataset502_SDNETStructureCrackSample` 的 labels 来自传统算法伪标签，只能称为弱标签或伪标签。
- P 路面数据暂不进入主线训练，只保留排除索引。

### v0.4.3 Mamba 后端安装、数据体检与 Tiny U-Net 小数据训练闭环（已完成基础版）

目标：

```text
解决 CrackMamba/Mamba 后端依赖问题，同时用轻量模型先跑通小数据训练和预测闭环，避免项目卡死在重模型训练上。
```

已完成：

1. 已在 `uav_vision` 中编译安装 `causal-conv1d==1.6.2.post1` 与 `mamba-ssm==2.3.2.post1`。
2. 已验证 `selective_scan_cuda` 和 `causal_conv1d_cuda` 可用。
3. 已新增 `scripts/audit_structure_crack_dataset.py`，完成 `Dataset502` 文件体检与 overlay 预览。
4. 已新增 `scripts/train_tiny_structure_unet.py`，完成 Tiny U-Net 小数据 baseline。
5. Tiny U-Net 当前实验：64 train、8 val、20 epochs、batch=2、image_size=128、base_channels=8。
6. 当前输出位于 `output/tiny_structure_unet/`，包含 `tiny_unet.pt`、`training_metrics.csv`、`summary.json` 和预测叠加图。

验收标准：

- 数据审计缺失文件为 0。
- Mamba CUDA 后端可导入。
- 小模型能完成训练并生成至少一张预测 mask/overlay。
- 不提交模型权重、checkpoint、ONNX、TensorRT 文件。

当前实验结果：

```text
train_cases: 64
val_cases: 8
epochs: 20
final_train_loss: 0.8959
final_val_loss: 1.0225
```

注意：Tiny U-Net 只是工程 baseline 和训练闭环验证，不是最终主模型；当前预测质量仍然较粗，不能作为论文最终精度结果。

### v0.4.4 CrackMamba 轻量 smoke train 与预测输出（下一步）

目标：

```text
在已经解决 Mamba CUDA 后端的基础上，把 CrackMamba 训练入口改轻，至少完成 1 个小 batch 的 forward/backward，并尽量输出一张预测 mask。
```

建议任务：

1. 修改或新增 `nnUNetTrainerCrackMambaTinySmoke`，强制 `batch_size=1/2`。
2. 降低数据加载 worker，避免同时占用过多 CPU/内存。
3. 只跑 1 epoch / 1 train iteration / 1 val iteration。
4. 记录 GPU 显存占用、耗时、是否越过第一步 forward/backward。
5. 若仍然过慢，保留日志并转向普通 nnU-Net/U-Net baseline，不继续硬耗。

验收标准：

- 能明确证明 CrackMamba 是否能完成最小训练步。
- 若失败，要记录具体错误或卡点，而不是只说“卡住”。
- 不因为 CrackMamba 重训练影响后续路径规划、量化和仿真推进。

### v0.4.5 预测 mask 接入裂缝量化模块

目标：

```text
把 Tiny U-Net 或 CrackMamba 输出的 mask 接入现有裂缝量化流程，形成深度模型版本的损伤指标输出。
```

建议任务：

1. 让 `src/core/crack_detector.py` 支持外部 mask 输入。
2. 新增脚本 `scripts/evaluate_model_predictions.py`，先支持 Tiny U-Net 预测结果，后续兼容 CrackMamba。
3. 输出原图、预测 mask、骨架图、叠加图、长度/宽度/面积/等级 CSV。
4. 文档中对比传统 baseline、Tiny U-Net baseline 与 CrackMamba 输出。

验收标准：

- 同一张图可输出传统 baseline 和深度模型两套量化结果。
- 量化指标字段稳定，便于论文画表。

### v0.5.0 二维航点升维与相机 FOV 约束

目标：

```text
把当前二维路径规划结果转换为带高度、朝向、拍摄距离和相机视场约束的三维巡检航点。
```

建议任务：

1. 新增坐标转换模块，明确 `map_x/map_y -> world_x/world_y/world_z -> PX4 NED`。
2. 为裂缝目标生成拍摄位姿，包含 yaw、pitch、standoff distance。
3. 加入相机参数：焦距、传感器尺寸、水平/垂直 FOV、图像分辨率。
4. 输出：

```text
output/inspection_waypoints_3d.csv
output/inspection_waypoints_3d.json
```

建议字段：

```text
waypoint_id
x_2d
y_2d
x_world
y_world
z_world
x_ned
y_ned
z_ned
yaw
pitch
target_structure
target_crack_id
standoff_distance
fov_horizontal_deg
fov_vertical_deg
expected_imaging_area
```

验收标准：

- 每个二维裂缝巡检点都有对应三维拍摄航点。
- 航点能解释“为什么这个位置能拍到这个裂缝”。

### v0.5.1 Gazebo 高边坡/桥梁三维仿真场景

目标：

```text
构建与二维规划一致的 Gazebo 工程结构场景。
```

建议任务：

1. 建模对象包括斜坡、三层支护带、锚杆/框架梁、挡墙、桥梁箱梁、桥墩。
2. 将裂缝用贴图或 decal 放到边坡/桥梁表面。
3. 场景坐标必须和 v0.5.0 的三维航点一致。
4. 输出仿真说明文档和可运行 launch 文件。

验收标准：

- Gazebo 场景能启动。
- 无人机航点与模型结构位置能对齐。
- 不再回到普通高楼外墙或普通墙体主场景。

### v0.5.2 ROS2/PX4 航点执行与图像采集

目标：

```text
让无人机沿三维航点飞行，并采集结构表面图像。
```

建议任务：

1. 让 ROS2 节点读取 `inspection_waypoints_3d.json`。
2. 发布 `/fmu/in/trajectory_setpoint`。
3. 订阅 `/camera/image_raw` 保存图像。
4. 订阅 `/fmu/out/vehicle_odometry` 保存位姿。
5. 将图像、位姿、航点 ID 建立索引关系。

验收标准：

- 每个巡检航点能对应一张或多张仿真相机图像。
- 每张图像都有时间戳、航点 ID 和无人机位姿。

### v0.6.0 二维裂缝 mask 到三维模型/点云反投影定位

目标：

```text
将 CrackMamba 识别出的二维裂缝 mask 反投影到 Gazebo 三维模型或点云中。
```

建议任务：

1. 建立相机内参、外参、无人机位姿的数据结构。
2. 使用针孔相机模型将 mask 像素投影为相机坐标系射线。
3. 结合深度图、结构平面方程或模型碰撞面求交点。
4. 输出裂缝三维点集、包围区域和结构构件 ID。
5. 在可视化中标出裂缝在边坡/桥梁整体结构中的位置。

验收标准：

- 输入一张图像和一个 mask，能输出三维裂缝位置。
- 结果能和 Gazebo 中的裂缝贴图位置大致对齐。

## 数据优先级

1. 已整理 `structure_crack` 种子样例，生成伪 mask 和 nnU-Net/CrackMamba 格式。
2. 已导入 SDNET2018，筛选 D/W，排除 P，并生成每类 300 张小样本。
3. 已对 `Dataset502` 做数据体检，当前缺失文件为 0，并生成预览拼图。
4. 已用 Tiny U-Net 跑通小数据训练和预测闭环。
5. 下一步优先把预测 mask 接入裂缝量化模块，而不是继续盲目扩大训练。
6. 继续寻找 CODEBRIM 或其他桥梁缺陷数据集。
7. 自建 Gazebo 裂缝贴图和仿真图像，作为桥梁/边坡场景补充。
8. 若有实拍高边坡/桥梁图，优先整理为项目测试集。

对外索要高边坡数据时，简单说法即可：

```text
准备无人机拍摄的高边坡、挡墙、锚杆框架梁、喷混凝土坡面和桥梁混凝土表面图片，最好同时有裂缝和无裂缝的清晰原图；能标注就给裂缝 mask，不能标注先给原图。
```

## Gazebo 优先级

1. 建模对象应和二维规划一致。
2. 不要再回到普通高楼外墙场景。
3. 先做简化几何体，不要一开始追求精细模型。
4. 裂缝可以先用贴图或 decal 表示。
5. 后续无人机沿二维升维后的规划点飞行，并输出相机图像。

## 当前注意事项

- `third_party/CrackMamba/` 是本地下载目录，已加入 `.gitignore`，不要直接提交第三方源码。
- `output/` 是生成结果目录，不提交。
- 模型权重、训练 checkpoint、ONNX/TensorRT 文件不要提交。
- 当前 `git status` 中可能有旧文件显示修改，尤其是数据 manifest、ROS2 节点或换行/索引噪声；不要未经确认就把它们混进新提交。
- 当前结构裂缝种子图只有 6 张，任何文档中都应称为“种子样例”“流程测试数据”或“伪标签实验数据”，不要称为“大规模训练集”。
- SDNET2018 的 1200 张小样本是“结构方向弱标签样本”，不是高边坡实拍数据，也不是人工像素级真值。
- 伪 mask 不能称为人工真值、标准标注或金标准。
- 2026-06-22 已确认 `Dataset502_SDNETStructureCrackSample`、`crackmamba_workspace`、nnU-Net 预处理、CrackMamba 模型初始化和 Mamba CUDA 后端可用；CrackMamba 训练当前主要问题是默认配置过重，不再是 selective-scan CUDA 后端缺失。详见 `docs/crackmamba_training_status.md`。
- Tiny U-Net baseline 已能训练和输出预测图，但它只是快速工程 baseline，不能替代 CrackMamba 主模型。
- 所有提交说明用中文。
- 每个小版本都要更新 README 或相关文档，确保项目能被接手。
- 如果需要联网查最新模型/数据集，必须核对日期和来源，不要凭记忆说“最新”。

## 给后续 Codex 的工作方式建议

1. 先读 `AGENTS.md`、`README.md`、`docs/model_crackmamba.md`，再动手。
2. 当前 `v0.4.1`、`v0.4.2` 和 `v0.4.3` 基础版已完成，优先推进 `v0.4.4`：CrackMamba 轻量 smoke train，或 `v0.4.5`：预测 mask 接入裂缝量化。
3. 不要把用户本地生成的大数据、模型权重、第三方源码直接提交。
4. 不要把旧墙体数据当成主方向；它只保留为 baseline 和样例。
5. 做任何训练前，先确认 `uav_vision` 中 PyTorch 仍是 CUDA 12.8 兼容版本。
6. 做任何 Gazebo 工作前，先确认二维规划场景、三维模型坐标和 PX4 NED 坐标之间的对应关系。
7. 每完成一个小版本，至少运行对应脚本做验证，并更新 README 或 docs。

## 本轮聊天总结与思考

本轮工作的主线是“不要让项目卡死在 CrackMamba 重模型训练上”，同时尽量把数据和训练闭环往前推进。

主要过程：

1. 用户先确认高边坡数据到底需要什么。最终统一成一句话：要无人机拍摄的高边坡/挡墙/锚杆框架梁/喷混凝土坡面/桥梁混凝土表面图片，最好有裂缝和无裂缝；能标 mask 更好，不能标先给原图。
2. 检查 SDNET2018 后，确认当前可用的是 D/W 结构替代域数据，不是高边坡实拍数据；P 路面数据不进主线。
3. 按每类 300 张构建了 1200 张小样本，其中 cracked 图 600 张生成传统算法伪 mask。
4. 新增数据体检脚本，确认当前样本和伪标签没有缺失文件，并生成预览图供人工快速判断。
5. 用户安装 CUDA 编译工具链后，`mamba-ssm` 一度出现网络失败、编译器版本过新、长时间编译等问题；最终通过本地编译解决，Mamba CUDA 后端已可用。
6. CrackMamba smoke train 已能进入 `Epoch 0`，但默认 batch size 太大导致 RTX 5060 显存接近满载，训练单步太慢。这个现象说明“依赖问题基本过了，但训练配置需要轻量化”。
7. 为避免继续耗在重模型上，新增 Tiny U-Net baseline，在小样本上快速跑通训练和预测输出。

当前判断：

- 数据闭环已经从“只有 6 张种子图”推进到“SDNET2018 结构方向 1200 张小样本 + 600 张弱标签分割样本”。
- 模型闭环已经至少有 Tiny U-Net baseline 可跑，说明数据格式、训练脚本、GPU 环境和预测输出链路是通的。
- CrackMamba 仍然是论文主模型，但后续需要轻量化训练配置，不要直接用默认 nnU-Net 大 batch 硬跑。
- 接下来最值得做的是“预测 mask -> 裂缝量化”，因为它直接服务论文创新点二，也能把 Tiny U-Net、传统 baseline、CrackMamba 三条线接到同一个工程评估口径。
- 三维仿真方向暂时不要展开太细，等视觉量化输出稳定后，再推进二维航点升维、Gazebo 场景和反投影。

对后续协作者的提醒：

- 不要把“安装成功”误认为“模型训练完成”；目前 Mamba 后端成功、Tiny U-Net 训练成功，但 CrackMamba 完整训练尚未完成。
- 不要把伪标签写成真值；论文中应明确称为弱标签、伪标签或流程验证标签。
- 不要把 Tiny U-Net 写成最终创新模型；它只是保底 baseline 和工程闭环证明。
- 不要为了追求一次性训练效果而牺牲项目节奏；本项目的完成标准是闭环，不是单点模型指标。

## 项目完成判定

本项目不是以“代码越多越好”为完成标准，而是以闭环是否打通为标准。最低完成形态如下：

```text
改进 A* 路径规划
-> 生成高边坡/桥梁结构巡检航点
-> 升维为带相机 FOV 的三维航点
-> Gazebo/ROS2/PX4 中按航点巡检并采集图像
-> CrackMamba 输出裂缝 mask
-> 裂缝骨架化和长宽面积量化
-> 二维 mask 反投影到三维结构位置
-> 输出路径、图像、指标、三维定位结果和论文可用可视化
```

达到这个闭环后，项目可以作为毕业设计主体；后续再提升数据规模、模型精度、Gazebo 模型质量和三维定位误差评估。

## 2026-06-22 最新进展与方向调整

本轮继续推进后，项目状态已经从“数据与 Tiny U-Net baseline 跑通”进一步推进到“CrackMamba 最小训练步跑通 + 二维航点升维基础版完成”。由于客户/老师侧暂时没有高边坡实拍数据，当前策略调整为：

```text
近期主线：先做大跨桥梁裂缝巡检闭环
保留方向：高边坡支护结构作为辅助场景和后续可扩展对象
不要停滞：不要因为没有高边坡数据而卡住视觉模型、三维仿真和系统闭环
```

老师截图中的关键信息可以理解为：裂缝本身研究价值较高，可以先做大跨桥梁方向。因此，后续表述中可以把当前阶段说成：

```text
本阶段以大跨桥梁桥面/箱梁混凝土裂缝为主要验证对象，利用 SDNET2018 桥面裂缝数据和项目自建弱标签流程完成视觉识别、量化与三维巡检航点闭环；高边坡支护结构在三维场景和路径规划中保留为可扩展对象。
```

### 当前已有桥梁相关数据

本地已经有 SDNET2018，桥梁/桥面相关数据可用：

```text
data/downloads/SDNET2018/D/CD  # bridge deck cracked，共 2025 张
data/downloads/SDNET2018/D/UD  # bridge deck uncracked，共 11595 张
```

同时项目已经整理出结构方向弱标签数据：

```text
data/datasets/structure_crack/nnunet/Dataset502_SDNETStructureCrackSample/
├── imagesTr   480
├── labelsTr   480
├── imagesVal   60
├── labelsVal   60
├── imagesTs    60
└── labelsTs    60
```

注意：

- 这些数据可以支撑“大跨桥梁/桥面裂缝”先行验证。
- 它不是高边坡实拍数据。
- SDNET2018 的桥梁部分主要是 bridge deck 桥面板裂缝，不是完整桥梁全构件数据集。
- `Dataset502` 的 labels 来自传统算法伪标签/弱标签，不是人工像素级真值，不能写成金标准。
- 当前没有发现本地已有 CODEBRIM 等桥梁缺陷专用数据集；若后续需要更强桥梁缺陷语义，可继续寻找或申请 CODEBRIM。

### v0.4.4 CrackMamba TinySmoke 训练已跑通

已新增 batch size=1 的极小训练器：

```text
nnUNetTrainerCrackMambaTinySmoke
```

相关脚本：

```text
scripts/install_crackmamba_smoke_trainer.py
```

运行命令：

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

本轮实际训练结果：

```text
Epoch 0 完成
train_loss 0.876
val_loss 0.7926
Pseudo dice 0.03
Epoch time 60.78 s
Training done.
```

日志位置：

```text
output/crackmamba_tiny_smoke_train.log
```

结论：CrackMamba 当前已经完成 1 个极小训练 epoch 的 forward、backward、train loss 和 val loss 计算。它仍不是正式训练结果，也不能作为论文最终精度，但足以证明主模型训练链路已经打通。

### v0.4.5 预测 mask 接入裂缝量化已完成

已新增外部 mask 量化入口：

```text
src/core/crack_detector.py
CrackDetector.quantify_mask(...)
```

已新增模型预测结果评估脚本：

```text
scripts/evaluate_model_predictions.py
```

当前 Tiny U-Net 预测 mask 已经可以输出：

```text
output/model_prediction_quantification/
├── masks/
├── skeletons/
├── overlays/
├── model_prediction_metrics.csv
└── model_prediction_overlay_preview.png
```

这一步打通了：

```text
模型预测 mask -> 骨架 -> 长度/宽度/面积/连通域 -> 损伤等级 -> CSV/叠加图
```

后续 CrackMamba 只要输出同样命名规则的 `*_mask.png`，即可复用这套量化脚本。

### v0.5.0 二维航点升维基础版已完成

已新增二维规划结果到三维巡检航点的导出模块：

```text
src/mapping/waypoint_exporter.py
scripts/export_inspection_waypoints_3d.py
```

运行命令：

```bash
.venv/bin/python scripts/export_inspection_waypoints_3d.py
```

当前输出：

```text
output/inspection_waypoints_3d.csv
output/inspection_waypoints_3d.json
```

本轮导出结果：

```text
waypoint_count: 14
inspection_waypoint_count: 12
target_count: 8
```

导出字段包括：

```text
waypoint_id
role
x_2d
y_2d
x_world
y_world
z_world
x_ned
y_ned
z_ned
yaw
pitch
target_structure
target_crack_id
standoff_distance
fov_horizontal_deg
fov_vertical_deg
expected_imaging_area
structure_kind
risk
revisit_required
```

当前坐标约定：

```text
2D map: 规划网格，左上为原点
Gazebo world: ENU
PX4: NED

world_x = map_x * resolution
world_y = (grid_height - map_y) * resolution
world_z = 按桥梁/边坡结构估算拍摄高度

x_ned = world_y
y_ned = world_x
z_ned = -world_z
```

这一步为后续 ROS2/PX4 航点执行和 Gazebo 图像采集提供了输入接口。

### 当前验证结果

本轮已运行：

```bash
python3 -m unittest \
  tests.test_structure_crack_dataset_pipeline \
  tests.test_tiny_structure_unet_training \
  tests.test_model_prediction_quantification \
  tests.test_waypoint_3d_export \
  -v
```

结果：

```text
19 个测试，18 个通过，1 个因系统 Python 环境没有 PyTorch 正常跳过
```

同时已运行：

```bash
.venv/bin/python scripts/export_inspection_waypoints_3d.py
```

并成功生成 14 个三维巡检航点。

### 下一步优先级

接下来优先进入：

```text
v0.5.1 Gazebo 大跨桥梁三维仿真场景
```

建议先做简化桥梁场景，不要一开始追求精细模型：

1. 建桥面板、箱梁、桥墩、简化护栏。
2. 使用现有桥面裂缝图或伪 mask 生成裂缝贴图/decal。
3. 坐标系对齐 `output/inspection_waypoints_3d.json`。
4. 输出可运行 world / launch / 说明文档。
5. 后续 ROS2 节点读取 `inspection_waypoints_3d.json` 执行航点，并保存 `/camera/image_raw` 与 `/fmu/out/vehicle_odometry`。

高边坡场景暂时不取消，但不作为近期数据主线。当前论文和汇报中建议写成：

```text
以大跨桥梁桥面/箱梁裂缝为主要验证对象，兼顾高边坡支护结构场景的可扩展性。
```

### v0.5.1 Gazebo 大跨桥梁三维仿真场景（已完成基础版）

本轮继续按“桥梁优先、高边坡可扩展”的方向推进，完成了与 `output/inspection_waypoints_3d.json` 对齐的简化 Gazebo 桥梁场景。

新增或更新：

```text
scripts/generate_bridge_gazebo_scene.py
ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world
ros2_ws/src/uav_vision_node/launch/bridge_inspection_world.launch.py
ros2_ws/src/uav_vision_node/docs/bridge_gazebo_scene.md
ros2_ws/src/uav_vision_node/setup.py
tests/test_gazebo_bridge_scene.py
```

当前场景内容：

```text
long_span_bridge：桥面板、箱梁、护栏
bridge_piers：两个简化桥墩
bridge_crack_decals：由桥梁 inspection 航点生成的 2 个裂缝 decal 占位
uav_camera_waypoints：14 个三维航点位置标记
bridge_inspection_targets：4 类桥梁被检部位标记
inspection_sight_lines：2 条航点到目标的相机视线
```

语义约定：

```text
绿色球：无人机起飞点
蓝色球：无人机需要到达的拍摄航点/监测点
红色球：无人机降落点
黄色线：无人机拍摄航点指向桥梁目标区域的视线
彩色半透明区域：桥梁被检测部位
```

当前检测对象表达：

```text
桥面板：桥面铺装/桥面板裂缝、纵横向裂缝
箱梁腹板：梁体侧面裂缝、腹板竖向/斜向裂缝
墩顶支座区：支座附近裂缝、局部剥落或异常区域
桥墩柱身：墩身竖向裂缝、环向裂缝和表面损伤
```

运行生成：

```bash
python3 scripts/generate_bridge_gazebo_scene.py
```

输出：

```text
ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world
ros2_ws/src/uav_vision_node/launch/bridge_inspection_world.launch.py
ros2_ws/src/uav_vision_node/docs/bridge_gazebo_scene.md
```

验收结果：

```text
crack_decal_count: 2
waypoint_marker_count: 14
inspection_target_count: 4
sight_line_count: 2
world XML root: sdf version 1.7
```

注意：

- 当前 Gazebo 场景是基础几何版，目标是先对齐桥梁结构、三维航点和 Gazebo ENU 坐标。
- 裂缝 decal 当前是占位几何，不是最终真实裂缝贴图。
- `setup.py` 已安装 `worlds/*.world`、`launch/*.launch.py` 和 `docs/*.md`。
- 后续不要回到普通高楼外墙场景，继续沿大跨桥梁主线推进。

下一步进入：

```text
v0.5.2 ROS2/PX4 航点执行与图像采集
```

优先任务：

1. 让 ROS2 节点读取 `output/inspection_waypoints_3d.json`。
2. 将 `world_x/world_y/world_z` 转换为 PX4 NED setpoint。
3. 发布 `/fmu/in/trajectory_setpoint`。
4. 订阅 `/camera/image_raw` 保存仿真图像。
5. 订阅 `/fmu/out/vehicle_odometry` 保存无人机位姿。
6. 建立图像、位姿、航点 ID 的索引表，为后续二维 mask 到三维模型反投影做准备。

### v0.5.2 ROS2/PX4 航点执行与图像采集（已完成基础版）

本轮完成了无人机任务执行基础层，把 `output/inspection_waypoints_3d.json` 接入 ROS2/PX4 节点。

新增或更新：

```text
ros2_ws/src/uav_vision_node/uav_vision_node/inspection_mission.py
ros2_ws/src/uav_vision_node/uav_vision_node/planner.py
ros2_ws/src/uav_vision_node/launch/bridge_inspection_mission.launch.py
ros2_ws/src/uav_vision_node/docs/uav_inspection_mission.md
scripts/export_uav_inspection_mission_preview.py
tests/test_uav_inspection_mission.py
```

当前行为：

```text
读取 output/inspection_waypoints_3d.json
默认 structure_kind_filter=bridge
保留 takeoff / landing，并只执行 bridge inspection 航点
发布 /fmu/in/offboard_control_mode
发布 /fmu/in/trajectory_setpoint
发布 /fmu/in/vehicle_command
订阅 /camera/image_raw
订阅 /fmu/out/vehicle_odometry
保存 output/uav_inspection_captures/capture_index.csv
```

当前桥梁任务预览：

```bash
python3 scripts/export_uav_inspection_mission_preview.py
```

输出：

```text
output/uav_inspection_mission_preview/uav_inspection_mission_preview.csv
output/uav_inspection_mission_preview/uav_inspection_mission_preview.json
```

本轮实际预览结果：

```text
waypoint_count: 4
inspection_waypoint_count: 2
structure_kind_filter: bridge
```

启动无人机任务节点：

```bash
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select uav_vision_node
source install/setup.bash
ros2 launch uav_vision_node bridge_inspection_mission.launch.py
```

注意：

- 当前图像先保存为 `sensor_msgs/Image.data` 的 `.raw` payload，不直接承诺 PNG/JPEG。
- `capture_index.csv` 会记录航点 ID、时间戳、图像路径、NED 位姿和四元数。
- 当前 bridge mission 与 Gazebo 桥梁场景对齐；若后续要执行边坡航点，可把 `structure_kind_filter` 改为 `slope` 或空字符串。
- 当前已经增加 `gazebo_flight_driver`，可通过 Gazebo `/set_entity_state` 驱动 `inspection_uav` 沿 planner 发布的 setpoint 移动，并发布 `/fmu/out/vehicle_odometry`。

### v0.5.3 巡检无人机真实化建模基础版

本轮开始正式进入“模型建模与无人机真实化”阶段。当前目标不是一步到位做完整 PX4 动力学，而是先让 Gazebo 画面从基础几何验证升级为可展示的巡检无人机场景。

新增或更新：

```text
scripts/generate_bridge_gazebo_scene.py
ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world
ros2_ws/src/uav_vision_node/docs/bridge_gazebo_scene.md
tests/test_gazebo_bridge_scene.py
README.md
AGENTS.md
```

当前 `inspection_uav` 已包含：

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

验证结果：

```text
python3 -m unittest tests.test_gazebo_bridge_scene -v 通过
python3 -m unittest tests.test_structure_crack_dataset_pipeline tests.test_tiny_structure_unet_training tests.test_model_prediction_quantification tests.test_waypoint_3d_export tests.test_gazebo_bridge_scene tests.test_uav_inspection_mission tests.test_uav_capture_preview -v 通过 28 个测试，1 个 PyTorch 环境测试跳过
colcon build --packages-select uav_vision_node 通过
bridge_realtime_flight.launch.py 短启动时 planner 与 gazebo_flight_driver 能运行并保存相机帧；若出现 Gazebo master address already in use，通常是已有 gzserver/gzclient 占用端口，不是 world 几何错误。
```

从当前基础效果到“论文/答辩展示级仿真无人机巡检效果”，后续还需要 5 个阶段：

```text
1. 无人机外形真实化：已完成基础版，后续可换 mesh 或更精细 SDF。
2. 桥梁构件真实化：细化箱梁、桥墩、支座、护栏、裂缝贴图和检测区域。
3. 飞行动作真实化：加入平滑轨迹、速度限制、悬停、朝向目标和拍摄姿态。
4. 相机/云台真实化：让 FOV、云台 pitch/yaw、拍摄距离和保存图像严格对应。
5. 感知闭环真实化：将采集图像接入 CrackMamba/Tiny U-Net mask、裂缝量化和三维反投影定位。
```
