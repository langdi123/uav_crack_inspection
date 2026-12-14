# AGENTS.md

本文件是进入本仓库的 Codex 与协作者使用的唯一项目记忆，只记录当前有效事实、能力边界、协作约定和后续路线。历史聊天流水、已废弃设计和重复说明不再保留。

当前状态日期：`2026-07-23`

## 项目定位

### 一句话说明

本项目是面向大跨桥梁、兼顾高边坡支护结构扩展的无人机裂缝智能巡检原型系统，目标是形成研究生毕设级工程检测闭环：

```text
结构感知路径规划
-> 三维安全任务生成
-> ROS2/PX4/Gazebo 仿真飞行
-> 到点稳定与图像采集
-> 裂缝像素级分割
-> 长度、宽度、面积和损伤等级量化
-> 三维反投影定位
-> 缺陷报告
```

项目价值来自同一套任务语义和坐标体系贯穿规划、飞行、采图、识别、量化与定位，而不是若干互不相连的 demo。

### 范围与技术路线

```text
主场景：大跨桥梁
扩展场景：高边坡支护结构
规划：结构感知多约束改进 A*
任务：二维路线升维 + 三维航段安全校验
飞控：ROS2 Humble + PX4 SITL + Micro XRCE-DDS
仿真：Gazebo Classic 11 + 项目自有 iris_inspection_camera
主视觉模型：CrackMamba
轻量基线：Tiny U-Net
量化：mask -> 骨架 -> 长宽面积 -> 损伤等级
定位：相机模型 + 无人机位姿 -> Gazebo ENU 缺陷点
```

普通室内墙面、砖墙、沥青路面和一般地面裂缝不作为主方向。

## 当前唯一状态

### 总体判断

项目已完成规划、三维任务、桥梁实体场景、PX4 SITL 飞行、采图、Final CrackMamba 离线自动分析、基础裂缝量化和三维反投影原型。

飞行闭环已达到可演示状态；视觉部分仍以弱标签和小数据验证为主，尚未形成正式科研结论所需的人工真值评价闭环。

当前主线：

```text
人工抽查弱标签测试集
-> 八种模型/方法统一分割评价
-> CrackMamba 拓扑—容差边界双约束消融
-> 验证集选择的裂缝几何一致性后处理
-> 标定驱动的工程尺度量化与损伤分级
-> 有图形显示环境下重跑近景 PX4 采图与闭环
-> 三维定位误差实验
```

### v0.6.0 人工验收

用户已于 `2026-07-04` 确认当前版本人工验收完成：

- 默认桥梁任务共 `16` 个三维航点。
- 包含桥面特征点 `1` 个、桥侧特征点 `3` 个。
- 四个特征点坐标唯一，每点只巡检一次。
- 完成起飞、巡检、采图、撤离、返回、`NAV_LAND`、接地和 disarm。
- 无橙色 Carrot 球，无固定整条路线预览。
- 只显示无人机到当前动态 Carrot 的青色引导线。
- 动态线仅用于显示，不参与控飞。
- 无人机、Carrot 和引导线使用一致坐标基准。
- 桥梁实体碰撞与 AABB 安全回退有效。

以后新增 S 曲线、相机自动对准等飞行行为后必须单独验收，不能自动继承本次结论。

### 最近自动验证记录

`2026-07-07` 近景采图域与 ROI 优化后的记录：

```text
轻量 .venv：191 个运行，178 个通过，13 个 PyTorch 环境跳过
uav_vision 环境：本轮拓扑—边界损失与受控运行器 8 个测试全部通过
标注审计：60 valid / 0 invalid / 60 human_spot_checked
Tiny/Standard U-Net、三种受控 CrackMamba 消融、旧几何版、Final 原始版和 Final 几何版：均完成 60/60 推理、评价和八方法统一对比
```

`2026-07-07` WSLg 恢复后已完成一次 PX4 近景任务并形成 `12` 张采图；world、自定义相机、PX4 连接、相机传感器、四点采图和闭环运行均已实际通过。随后完成第二轮场景域与 ROI 优化，ROS2 `uav_vision_node` 重新构建成功，两个 world 和自定义相机模型在完整 `GAZEBO_MODEL_PATH` 下通过 SDF 校验。第二轮优化后的动态画面仍需重新飞行确认，不能继承优化前 `12` 张图的结论。

### 已批准但尚未实现

S 曲线设计文件：

```text
docs/superpowers/specs/2026-07-01-s-curve-speed-planning-design.md
```

已确认参数：

`巡航 4.0 m/s`、`巡检接近 1.5 m/s`、`最大加速度 1.5 m/s²`、`最大减速度 2.0 m/s²`、`最大 jerk 2.0 m/s³`。

该功能尚未编码或验收，当前排在正式视觉评价和工程量化之后。

## 系统闭环与代码架构

### 七层结构

```text
1. 规划层
   src/core/path_planner.py

2. 任务与坐标层
   src/mapping/waypoint_exporter.py
   src/mapping/bridge_obstacles.py
   scripts/export_inspection_waypoints_3d.py

3. 仿真场景层
   scripts/generate_bridge_gazebo_scene.py
   ros2_ws/src/uav_vision_node/worlds/

4. 飞控与任务执行层
   ros2_ws/src/uav_vision_node/uav_vision_node/planner.py
   ros2_ws/src/uav_vision_node/uav_vision_node/inspection_mission.py
   ros2_ws/src/uav_vision_node/uav_vision_node/route_guidance.py

5. 显示与保底层
   ros2_ws/src/uav_vision_node/uav_vision_node/carrot_visualizer.py
   ros2_ws/src/uav_vision_node/uav_vision_node/gazebo_flight_driver.py

6. 视觉与量化层
   third_party/CrackMamba/
   scripts/train_tiny_structure_unet.py
   scripts/evaluate_model_predictions.py
   src/core/crack_detector.py

7. 三维定位与成果层
   src/mapping/back_projector.py
   scripts/project_crack_masks_to_3d.py
   scripts/generate_bridge_defect_report.py
   output/
```

### 主数据流

```text
二维改进 A* 路线
-> inspection_waypoints_3d.json
-> planner 发布 PX4 trajectory setpoint
-> PX4/Gazebo 返回 odometry 与相机图像
-> inspection_analyzer 生成 mask、骨架、overlay 和量化 CSV
-> back_projector 生成 Gazebo ENU 三维缺陷点
-> defect report 汇总任务、损伤和定位结果
```

### 坐标与话题

```text
Gazebo：ENU
PX4：NED
x_ned = y_enu
y_ned = x_enu
z_ned = -z_enu
origin_ned = [7.0, 7.0, -0.35]
```

关键话题：

```text
/fmu/in/offboard_control_mode
/fmu/in/trajectory_setpoint
/fmu/in/vehicle_command
/fmu/out/vehicle_odometry
/camera/image_raw
/camera/inspection_uav_camera/image_raw
/uav/guidance/carrot_ned
/uav/guidance/status
```

guidance 话题用于显示和观察；飞控指令仍由 planner 发布到 PX4 输入话题。

## 已实现能力

### 规划与三维安全

当前准确表述：

```text
二维结构感知多约束改进 A*
+ 分阶段三维航点升维
+ 三维桥梁 AABB 航段校验
+ PX4 SITL 动力学执行
```

不得称为完整三维体素 A*。

规划层具备：

- 二维结构障碍和安全边界膨胀。
- 八邻域 A* 与欧氏距离启发。
- 结构期望拍摄距离惩罚。
- 风险优先目标排序接口。
- 路径视线压缩和平滑。
- 路径、覆盖、风险和能耗指标。

通用接口保留 `revisit_required`，当前桥梁任务不重复访问同一巡检点。

三维任务角色：

```text
ground_start
takeoff
transit
inspection
retreat
goal_approach
landing
ground_end
```

安全机制：

```text
二维障碍膨胀
+ 三维航段/AABB 相交校验
+ Gazebo 实体 collision
```

### 动态 Carrot 与显示

```text
有效 odometry
-> 投影到连续三维折线
-> 根据速度和转角计算 lookahead
-> 沿路线采样 Carrot
-> AABB 安全检查
-> 发布连续位置 setpoint
```

动态 Carrot 解决空间 setpoint 跳变，不等于已实现速度、加速度和 jerk 时间参数化。

odometry 防护：

- 拒收 NaN/Inf。
- 过期数据不参与航点推进和 Carrot 计算。
- 输入失效时动态线隐藏。
- 完全受阻时保持当前位置。

动态青色线：

- 由 `8` 个无碰撞短线段构成。
- 从无人机指向当前 Carrot。
- 不发布 trajectory setpoint 或 `VehicleCommand`。

### PX4 与 fallback

planner 负责 Offboard setpoint、arming、角色停留、inspection 采图、`NAV_LAND` 和接地后 disarm。

“接近地面”不等于 PX4 已确认着陆，必须尊重 land detector 和 commander 状态。

`bridge_realtime_flight.launch.py` 使用 `set_entity_state`，是没有 PX4 时的稳定保底演示，必须保留，但不能描述为真实动力学验证。

### 裂缝量化

当前具备：

- inspection 航点稳定后采图。
- PNG 预览和采集索引。
- 传统检测 baseline 与模型 mask 读取。
- 骨架提取。
- mask 面积、像素长度、平均/最大像素宽度。
- 加权骨架长度、最大宽度和连通分量数。
- 显式像素—毫米标定、标定不确定度传播和分辨率门控。
- 有来源阈值驱动的轻度/中度/重度分级接口。
- mask、骨架和 overlay 输出。

`2026-07-06` 已对 Final 几何版固定 `60` 张测试 mask 生成像素级工程量化 CSV、JSON、逐图可视化和汇总报告，结果位于 `output/engineering_quantification/`。由于 Dataset502 原图没有拍摄距离、相机标定或标定板，当前 `60/60` 均明确标记为 `calibration_required`，毫米字段留空且不输出损伤等级。填写同目录标定与分级模板后可复算物理尺度；不得将未标定像素值描述为毫米结论。

### 三维反投影

当前可将二维骨架结合相机位姿映射到 Gazebo ENU，并输出三维总览、平面视图、俯视图和缺陷报告。

这属于原型定位，尚未完成真实深度、外参标定、表面匹配和误差统计。

## 数据、模型与结果口径

### 数据

```text
SDNET2018 全量：56,092 张

D/W 结构索引：31,758 张
crack：5,876 张
no_crack：25,882 张

平衡抽样：1,200 张
D/CD、D/UD、W/CW、W/UW 各 300 张
crack：600 张
no_crack：600 张
```

P 路面图像不作为主数据。

```text
Dataset501_StructureCrack
图像：6 张
split：train=4，val=1，test=1
标签：传统算法伪标签
用途：流程验证

Dataset502_SDNETStructureCrackSample
裂缝图：600 张
split：train=480，val=60，test=60
标签：传统算法伪标签
```

Dataset502 的原始 test mask 不是人工真值；固定 `60` 张已形成人工抽查的 AI 修订弱标签集，但仍不是像素级人工真值。

### Tiny U-Net

```text
train_cases=64
val_cases=8
epochs=20
batch_size=2
image_size=128
device=cuda
final_train_loss=0.895944
final_val_loss=1.022530
```

Tiny U-Net 是轻量基线，不是论文主模型。

`2026-07-05` 已用现有权重完成固定 60 张弱标签测试集评价：macro Dice=`0.3081`、IoU=`0.2050`、Precision=`0.4597`、Recall=`0.3590`、clDice=`0.3501`、Boundary F1=`0.4060`；micro Dice=`0.3313`，CUDA 前向平均 `32.16 ms/张`。结果位于 `output/segmentation_evaluation/tiny_unet/`，只能作为弱标签条件下的低容量基线，不能作为正式精度结论。

Tiny U-Net 的旧预测可视化已在 `2026-07-06` 输出清理中删除；评价指标仍保留在 `output/segmentation_evaluation/tiny_unet/`。不得将这些历史指标或图描述为 CrackMamba 结果。

### Standard U-Net

四级 U-Net 使用 base channels=`16`（`1,965,569` 参数），其余协议与 Tiny U-Net 一致；最佳 checkpoint 为 epoch=`19`、val loss=`0.7109`。固定 60 张弱标签评价：macro Dice=`0.2792`、IoU=`0.1748`、Precision=`0.2167`、Recall=`0.7049`、clDice=`0.3386`、Boundary F1=`0.3630`，CUDA 前向平均 `32.09 ms/张`。它比 Tiny U-Net 召回更高但过分割明显，统一对比位于 `output/segmentation_evaluation/model_comparison/`。

### CrackMamba

已完成 CUDA/Mamba 后端、数据预处理、TinySmoke forward/backward 和原始模型资源受控基线。`2026-07-05` 使用固定 `64 train / 8 val`、batch=`1`、`20` epochs、每轮 `8` 次训练和 `2` 次验证、共 `160` 次更新、无预训练权重，耗时 `232.0 s`；最佳 checkpoint 位于 `crackmamba_workspace/nnUNet_results/.../nnUNetTrainerCrackMambaThesisShort__nnUNetPlans__2d/fold_0/checkpoint_best.pth`。

固定 60 张弱标签评价：macro Dice=`0.4155`、IoU=`0.2801`、Precision=`0.3559`、Recall=`0.5526`、clDice=`0.4654`、Boundary F1=`0.4687`，CUDA 直接前向平均 `213.90 ms/张`。结果位于 `output/segmentation_evaluation/crackmamba/`；统一对比位于 `output/segmentation_evaluation/model_comparison/`。该结果高于现有 Tiny/Standard U-Net 弱标签基线，但仍受低对比度原图、纹理误检和弱标签质量限制。

拓扑改进使用 soft-clDice，权重=`0.2`、软骨架迭代=`5`，只作用于全分辨率输出，其余训练协议与原始受控基线完全一致。`2026-07-05` 完成同样 `160` 次更新，耗时 `219.3 s`；固定 60 张评价为 macro Dice=`0.4033`、IoU=`0.2690`、Precision=`0.3240`、Recall=`0.5946`、clDice=`0.4672`、Boundary F1=`0.4495`，CUDA 直接前向平均 `205.99 ms/张`。历史预测可视化已清理，评价仍位于 `output/segmentation_evaluation/crackmamba_topology/`。

该拓扑消融仅使 clDice 微升 `0.0018`、Recall 提升 `0.0420`，同时 Dice 下降 `0.0122`、Precision 下降 `0.0320`、Boundary F1 下降 `0.0191`，表现为召回增加但误检加重，不能表述为全面优于原始 CrackMamba。

拓扑—容差边界双约束使用：

```text
原始 Dice+CE
+ 0.2 * soft-clDice
+ 0.1 * 两像素容差 soft Boundary F1
```

两个附加项仅作用于全分辨率输出。该方法面向细长裂缝同时约束中心线连续性和宽度边界，并通过容差匹配降低轻微标注偏移的惩罚；创新口径是本项目的裂缝特定组合、全分辨率监督和受控消融，不能声称 soft-clDice 或边界损失本身为首创。

`2026-07-05` 双约束版使用相同协议完成 `160` 次更新，耗时 `238.5 s`；固定 60 张评价为 macro Dice=`0.4228`、IoU=`0.2871`、Precision=`0.3688`、Recall=`0.5477`、clDice=`0.4718`、Boundary F1=`0.4802`、Connectivity=`0.1034`，CUDA 直接前向平均 `212.03 ms/张`。相对原始 CrackMamba，Dice=`+0.0072`、IoU=`+0.0071`、Precision=`+0.0128`、clDice=`+0.0064`、Boundary F1=`+0.0115`、Connectivity=`+0.0139`，Recall=`-0.0049`；在不含后处理的五模型弱标签对比中综合排名第一。

历史预测可视化已清理，评价仍位于 `output/segmentation_evaluation/crackmamba_topology_boundary/`。圆孔、阴影和低对比裂缝仍是主要失败模式。

几何一致性后处理使用独立 Dataset502 `imagesVal/labelsVal` 60 张验证集选择参数，固定候选为 `36` 组，测试集不参与选参。验证集选中 `min_area=16`、`max_mean_width=12`、不额外限制 elongation/fill ratio；验证 Dice 从 `0.3845` 提升到 `0.4126`、Precision 从 `0.3376` 提升到 `0.4010`、Recall 从 `0.5366` 降至 `0.5109`。冻结配置应用固定 60 张测试集后：

```text
macro Dice：0.4228 -> 0.4361
IoU：0.2871 -> 0.2978
Precision：0.3688 -> 0.4290
Recall：0.5477 -> 0.5128
clDice：0.4718 -> 0.4894
Boundary F1：0.4802 -> 0.4975
Connectivity：0.1034 -> 0.2375
```

后处理共删除 `2037` 个组件，原始 60 张模型 mask 哈希保持不变。历史预测可视化已清理，评价仍位于 `output/segmentation_evaluation/crackmamba_topology_boundary_geometry/`。必须将该结果表述为验证集选择的几何后处理，不得冒充神经网络原始输出；指定差样例 `bridge_deck_0273_7049_52` 仅由 Dice=`0.2013` 提升到 `0.2092`。

### CrackMamba Final 增强训练

`2026-07-06` 在不改变模型结构、损失、原生 `256×256` 分辨率和无预训练口径的前提下，将训练扩大为固定 `128 train / 16 val`、batch=`1`、`30` epochs、每轮 `16` 次训练和 `4` 次验证，共 `480` 次优化更新。训练耗时 `355.8 s`，只保留 `nnUNetTrainerCrackMambaFinal__nnUNetPlans__2d/fold_0/checkpoint_best.pth`。

Final 原始模型固定 60 张评价：

```text
macro Dice=0.4978
IoU=0.3507
Precision=0.4373
Recall=0.6437
clDice=0.5647
Boundary F1=0.5736
Connectivity=0.1786
CUDA 前向=205.01 ms/张
```

相对 160 次更新的双约束原始模型，Final 原始版各主要指标均提升，说明此前主要瓶颈之一确实是样本覆盖和优化不足，而不是输出分辨率。

`2026-07-23` 对 Final checkpoint 完成验证集阈值优化。选择过程只使用 Final 训练协议固定的 `16` 张验证切片（排序后 `imagesTr` offset=`128`，即 case 129–144），测试集不参与选参；固定候选为 `0.30–0.90`、步长 `0.05`，按验证 macro Dice 选中阈值 `0.75`，验证 Dice=`0.6857`、Precision=`0.6929`、Recall=`0.6975`。冻结阈值后应用固定 60 张测试集：

```text
macro Dice=0.5030
IoU=0.3565
Precision=0.4870
Recall=0.5738
clDice=0.5557
Boundary F1=0.5760
Connectivity=0.2066
Completeness=0.6182
CUDA 前向=182.27 ms/张
```

相对 Final 原始版，阈值优化使 Dice 约 `+0.0052`、IoU `+0.0058`、Precision `+0.0497`、Boundary F1 `+0.0024`、Connectivity `+0.0280`，同时 Recall `-0.0699`、clDice `-0.0090`。这是验证集选择的精确率—召回率平衡消融，不是全面提升；结果位于 `output/crackmamba_final_threshold_optimized/` 和 `output/segmentation_evaluation/crackmamba_final_threshold_optimized/`，不纳入 160 次更新的计算量匹配 benchmark，也不替代综合指标更高的 Final 几何版。

Final 几何规则仍只用独立 `imagesVal/labelsVal` 60 张选择。固定 36 组中选中 `min_area=8`、`min_elongation=2.0`、`max_fill_ratio=0.45`、不限制 mean width；验证 Dice=`0.4786 -> 0.5411`、Precision=`0.4164 -> 0.5163`、Recall=`0.6703 -> 0.6410`。冻结后应用测试集，删除 `1202` 个组件，Final 原始 60 张 mask 哈希未改变：

```text
macro Dice：0.4978 -> 0.5502
IoU：0.3507 -> 0.4050
Precision：0.4373 -> 0.5355
Recall：0.6437 -> 0.6123
clDice：0.5647 -> 0.5970
Boundary F1：0.5736 -> 0.6311
Connectivity：0.1786 -> 0.4433
```

Final 几何版在当前八方法弱标签对比中综合排名第一；原始 Final 排名第二。最佳样例 `wall_concrete_0894_7138_118` Dice=`0.8718`、Boundary F1=`0.9476`，主裂缝连续且边界贴合。指定差样例 `bridge_deck_0273_7049_52` 从最初 `57` 个预测组件、Dice=`0.2013` 改善到 `16` 个组件、Dice=`0.2747`，但仍有漏检，不能选作最佳展示图。

Final 原始结果位于 `output/crackmamba_final/` 和 `output/segmentation_evaluation/crackmamba_final/`；Final 几何结果位于 `output/crackmamba_final_geometry/` 和 `output/segmentation_evaluation/crackmamba_final_geometry/`；八方法对比位于 `output/segmentation_evaluation/model_comparison/`。尚未完成像素级人工真值和正式大规模训练，不能将当前分数表述为正式科研精度。

### 结果表达规则

- 伪标签不是人工真值。
- Tiny U-Net 结果不是 CrackMamba 结果。
- smoke train 不是正式训练。
- 像素量化不是毫米级工程结论。
- 没有人工真值时不宣称正式精度。
- SCI 一区是质量对标目标，不是保证发表。

## 当前能力边界

```text
演示完成：
场景可启动、无人机可飞、可采图、可输出分析和定位原型。

算法验证：
有测试、构建和部分接口验证，但实验仍不完整。

科研结论：
需要人工真值、统一指标、基线、消融和误差统计。
当前视觉部分尚未达到这一层。
```

当前不能声称：

- 全三维体素 A*。
- 在线未知环境实时避障或实时重规划。
- 物理真机外场验证。
- CrackMamba 正式高精度结果。
- 大规模人工像素真值训练。
- 已标定毫米级裂缝宽度和工程安全等级。
- 已完成误差闭环的三维定位。
- 已实现 S 曲线和 jerk 限制。
- 已达到或保证发表 SCI 一区。

## 研究创新主线

### 创新一：结构感知多约束改进 A*

将结构安全边界、期望拍摄距离、风险优先、覆盖、影像重叠和能耗约束融入二维 A*，再通过分阶段升维和三维实体碰撞校验生成安全任务。

论文至少比较传统 A*、障碍膨胀 A*、结构距离 A* 和完整多约束算法，统计路径长度、转向、最小结构距离、风险覆盖、能耗、碰撞航段和任务时间。

### 创新二：拓扑感知分割与损伤量化

```text
CrackMamba
+ Dice/BCE
+ 拓扑连续性约束
+ 边界约束
-> 连续 mask
-> 骨架、长宽面积
-> 损伤分级
```

Transformer 或 Mamba 不天然优于 U-Net，必须用人工真值、统一基线和消融证明。

正式指标建议：

```text
Dice、IoU、Precision、Recall
clDice、Boundary F1、连通性
宽度误差、推理时间、显存占用
```

### 创新三：感知—规划—仿真跨维度闭环

ROS2/PX4/Gazebo 执行任务并采图，分割和量化二维病害，再结合相机与无人机位姿反投影到桥梁三维空间。

使用 Gazebo 已知缺陷坐标统计平均、最大、标准差，以及距离、yaw/pitch 和深度噪声对定位误差的影响。

## 后续路线图

### P0：人工真值与统一评价

代码已生成固定 `60` 张 test 图的 PNG 标注包、审计器和统一评价器：

```text
data/datasets/structure_crack/human_ground_truth/Dataset502_test/
```

当前审计为 `60 valid / 0 invalid / 60 human_spot_checked / 0 verified`。60 张已完成种子引导补全、孔洞/接缝排除、逐页粗审和用户抽查；其中 3 张原图裂缝低置信，已在 manifest 标注。该集合可用于毕设阶段统一弱标签比较，不能称为像素级人工真值。评价器支持统一指标和 Dice 最低 10 例汇总；Tiny U-Net、Standard U-Net、三种受控 CrackMamba 消融、旧几何版、Final 原始版和 Final 几何版的八方法对比表已跑通。

### P1：CrackMamba 正式实验

soft-clDice 拓扑连续性损失、两像素容差 soft Boundary F1、同协议消融、Final 增强训练、验证集选择的几何一致性后处理、60 张测试评价和八方法对比表已完成。完整方法链将神经网络的外观与连续性建模和裂缝细长几何先验分开验证，Final 几何版在 Dice、Precision、clDice、Boundary F1 和 Connectivity 上取得当前最高值，Recall=`0.6123`。所有结果仍是弱标签条件下的毕设级验证，不是正式科研精度结论。

### P2：工程量化与分级

标定驱动的量化代码、标定不确定度传播、分辨率门控、分级配置接口、60 张批处理、CSV/JSON/图片报告和配置模板已完成：

```text
scripts/quantify_final_crack_masks.py
src/core/crack_engineering_quantification.py
output/engineering_quantification/
```

当前 Dataset502 没有物理标定，因此只形成像素级量化，`60/60` 为 `calibration_required`。下一步由用户提供标定板结果或拍摄距离/相机参数，以及规范或论文中的裂缝宽度分级阈值和准确来源；填写模板后即可输出毫米值、不确定度区间和损伤等级，并进一步统计长度/宽度误差。

`2026-07-06` 已按固定白名单清理 `12` 个过时视觉输出目录/文件，共 `56,874,778` 字节；保留 Final 原始/几何预测、统一评价、工程量化、飞行采图、规划/PX4/Gazebo 和三维定位资产。清理记录位于 `output/cleanup_manifest.json`。

### P3：自动分析闭环

```text
PX4 采图
-> 有效帧
-> 分割
-> mask 检查
-> 工程量化
-> 损伤分级
-> 三维定位
-> CSV/JSON/图片报告
```

`2026-07-06` 已实现 `scripts/run_inspection_closed_loop.py`，并使用现有 PX4 SITL `12` 张采图完成一次实际闭环运行：

```text
每个巡检点选择最后一张有效帧：4/4
848×480 原图 -> 保持宽高比的 256×256 letterbox
Final CrackMamba CUDA 推理：4/4
验证集冻结几何后处理：4/4
像素量化：4/4
```

输出位于 `output/inspection_closed_loop/`。四张宽视场仿真图均以天空和大块桥体为主，模型将桥体边界误检为裂缝，mask 前景比例为 `11.34%–13.20%`。操作性质量门使用 `max_foreground_ratio=0.05`，因此 `0` 张通过、`4` 张标记为 `review_required / excessive_foreground_ratio`，三维正式缺陷输出为 `0` 点、`0` 组；原始预测、后处理 mask、量化和 overlay 均保留供复核。

该运行证明采图选择、Final 推理、后处理、mask 检查、量化、三维定位和报告的自动编排接口已闭合，同时暴露仿真相机视角与 SDNET 近景裂缝训练域不一致。不得把四张被质量门拦截的结果表述为检出四处裂缝。

`2026-07-07` 已完成第二轮近景采图域与 ROI 修正：

- 四个航点调整为安全近景视点：桥面 `(35, 10, 15)`，三个桥侧点为 `(35/50/65, 10, 11.3)`。
- 新增项目内 `iris_inspection_camera`，相机固定下倾 `20°`，未修改 PX4 外部目录。
- 四组裂缝改为桥面/箱梁腹板表面的确定性七段分叉细裂缝。
- fallback world 保留彩色目标展示层；PX4 采图 world 隐藏这些展示层，避免青/黄/紫色渲染污染 CrackMamba 输入域。
- 闭环只将归一化中心 ROI `(0.20, 0.10, 0.80, 0.90)` 输入模型，预测再恢复到原始 `848×480` 坐标；ROI 像素边界写入 `selected_captures.csv`。
- 在 5% 前景比例门之外增加 `骨架长度 / 图像对角线 <= 0.80` 拓扑质量门，防止裁剪后超长梁柱边缘误检被错误接受。
- `2026-07-07` 追加 Gazebo 仿真辅助后处理 `gazebo_sim_crack_assist_v2`：独立模块位于 `src/evaluation/simulated_bridge_crack_refinement.py`，在 Final 几何 mask 后融合模型候选、暗线先验、结构边缘抑制和组件级裂缝置信度，输出每个组件的模型支持率、暗线支持率、亮度/饱和度、保留原因和置信度审计；该分支只用于仿真闭环展示，不替代 Dataset502 上的 Final 几何版科研评价。
- `output/gazebo_closeup_imaging/` 已生成视场、裂缝布局、目标几何和验证摘要，静态计算为 `4/4 targets_in_view`。
- 旧 `12` 张图的 ROI 回归位于 `output/inspection_closed_loop_closeup_roi/`：前景比例降至 `2.20%–4.06%`，但归一化骨架长度为 `1.09–1.32`，因此 `0/4` 通过、`4/4 review_required`、正式三维缺陷仍为 `0`；不得把面积下降表述为检出成功。
- 旧 `12` 张图追加 sim_assist v2 回归位于 `output/inspection_closed_loop_closeup_sim_assist/`：`2/4 accepted`、`2/4 review_required`、三维投影 `2` 组缺陷、`811` 个骨架投影点；组件级审计位于 `final_predictions/sim_assist_component_audit.csv`。该结果比旧 ROI 输出更适合毕设演示，但仍来自优化前含彩色展示层的采图；最终动态结论仍需重新运行去色后的 PX4 近景采图。
- `2026-07-08` 针对 PX4 `Arming denied: Resolve system health failures first` 和预检 `heading/velocity/height estimate unstable` 完成 planner 解锁门控修复：planner 现在订阅 `/fmu/out/vehicle_status`，等待 odometry 新鲜且低速稳定后限频请求 Offboard+arm；若已收到 `pre_flight_checks_pass=false` 则暂缓请求，若 `/fmu/out/vehicle_status` 未桥接或尚未收到则不再把未知状态误判为失败。未 armed 时不再推进非 `ground_start` 航点，并将预解锁阶段发布的 setpoint 锁定到 `ground_start`；arm 命令发出后只解锁 takeoff setpoint，不再直接作为航点推进的 armed 依据。航点推进使用明确 `vehicle_status armed`、Arm ACK accepted 或 odometry 已离地作为 effective armed，避免 PX4 曾拒绝 arm 时 planner 误从 `wp_002` 推进到 `wp_003`。随后定位到 PX4 `iris` 模型以 `z=0.35m` 出生会先自由落体约 `0.3m` 再接触地面，容易触发速度估计不稳定和 `High Accelerometer Bias`；已将 PX4 出生高度、`ground_start/ground_end` 和 visualizer `origin_ned` 统一调整为 `0.06m/-0.06m`。planner 还订阅 `/fmu/out/vehicle_command_ack` 并打印 Offboard/Arm/Land 命令 `ACCEPTED/DENIED` 回执，等待 armed 时会输出 `effective_armed`、`preflight_checks_pass`、`nav_state` 和 `accepts_offboard_setpoints`。PX4 `depth_camera` 的 RGB 图像话题为 `/camera/rgb/image_raw`，planner 已在原 `/camera/image_raw` 与 `/camera/inspection_uav_camera/image_raw` 之外补充订阅该话题；此前 `capture_index.csv` 只有表头、`converted_count=0` 的原因就是飞行正常但未收到相机帧。新增 `debug_capture_frames` 默认保存前 `3` 张原始相机帧到 `capture_dir/debug_frames/`，只用于判断相机链路是否通，不参与正式 `capture_index.csv` 或论文检测结果。`bridge_px4_sitl.launch.py` 的 Gazebo 子进程现在显式 `source /opt/ros/humble/setup.bash` 并设置 `GAZEBO_PLUGIN_PATH=/opt/ros/humble/lib:$GAZEBO_PLUGIN_PATH`，降低 `libgazebo_ros_camera.so` 及 ROS2 相机依赖未加载导致无图像 topic 的风险。相关任务测试 `39` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。
- `2026-07-09` v6 运行后 `capture_index.csv` 仍只有表头，且 `debug_frames/` 和 `images/` 均为空，说明飞行已不是主要断点，planner 没有收到任何相机帧。已将项目自有 `models/iris_inspection_camera/model.sdf` 从嵌套 PX4 `model://depth_camera` 改为直接固连到 `iris::base_link` 的 848×480 `R8G8B8` RGB camera sensor，并显式加载 `libgazebo_ros_camera.so`、`/camera` 命名空间和 `camera_name=inspection_uav_camera`，使默认图像 topic 对齐 planner 订阅的 `/camera/inspection_uav_camera/image_raw`。对应测试要求该模型不再包含 `model://depth_camera`，相关场景/任务/PX4 包测试 `46` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。该改动尚需用户重新运行 PX4/Gazebo，以 `debug_frames/` 是否出现文件和 `capture_index.csv` 是否写入行作为动态验收依据。
- `2026-07-09` v7 运行已产生相机 `.raw`，说明相机 topic 链路和正式巡检采图条件均已打通。为便于直接查看效果，新增 `save_image_preview_png`，支持 `rgb8/bgr8/rgba8/bgra8/mono8/8UC1/8UC3`，按 `step` 去除行 padding，并在 debug raw 与正式 `images/*.raw` 旁自动生成同名 `.png` 预览；原始 `.raw` 和 `capture_index.csv` 仍保留，PNG 仅用于人工复核。已将 `output/uav_inspection_captures_px4_closeup_v7/` 下现有 `17` 个 raw 转为 PNG，其中 `images/wp_005_01_31030000000.png` 可正常显示桥面与裂缝线。新增 RGB/BGR 预览测试，相关场景/任务/PX4 包测试 `48` 项通过。
- `2026-07-10` 继续补齐“一次运行全部完成”的处理结果链路：`inspection_analyzer` 原本会监听 `capture_index.csv` 并输出 `analysis/previews`、`masks`、`skeletons`、`overlays`、`chains` 和 `inspection_analysis_metrics.csv`，但旧逻辑只要 metrics 中已有 capture key 就跳过，可能在处理图缺失时不自动补齐。现已改为只有 metrics 行存在且 preview/mask/skeleton/overlay/chain 文件均存在时才跳过；任一结果图缺失会自动重算并替换对应 metrics 行。v7 目录已确认正式巡检图 `14` 张，`previews/masks/skeletons/overlays/chains` 各 `14` 张，metrics CSV 存在。相关测试 `52` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。
- `2026-07-10` 根据用户反馈将面向使用者的结果图从六联调试图简化为“原图 + 裂缝位置圈注 + 二值掩码”：`inspection_analyzer` 现在额外输出 `analysis/effects/*_effect.png` 和 `analysis/accepted_masks/*_accepted_mask.png`。`effects` 图只保留原图、圈出的可接受裂缝组件和二值掩码三部分；`accepted_masks` 会排除 `待复核 / structural_edge_like` 等疑似桥梁边缘组件，避免把梁板边界当作正式裂缝结果。针对 v7 中 `wp_007_01_37430000000`、`wp_007_01_38529000000`、`wp_007_01_39529000000`、`wp_009_01_45529000000`、`wp_009_01_44130000000`、`wp_009_01_46530000000`、`wp_011_01_52429000000`、`wp_011_01_53429000000`、`wp_011_01_54430000000` 的墙/梁边缘误入 accepted mask 问题，已将结构边缘筛选从“几乎贯穿整图”扩展到部分长直梁边、近边界竖向墙边、窄竖向支撑、侧边短截支撑、贴边黑色构件块、内部粗长支撑、顶部/底部梁边、短粗高填充渲染台阶和小型贴边直线碎片；这些样例现在只保留中部裂缝组件，其余结构件均标为待复核。`2026-07-11` 进一步优化展示层：`effects` 不再用绿色/红色区分轻重等级，也不显示组件编号；所有可接受裂缝统一用橙色圈注，相邻裂缝小组件会合并成一个展示圈，二值掩码仍保留像素细节。原 `analysis/annotated`、`component_reports`、`masks`、`skeletons`、`overlays`、`chains` 仍保留给调试和论文附录。v7 已刷新为 `simple_effect_v8`，正式巡检图 `14` 张均有 effect、accepted mask、annotated、component report 和 chain；示例 `wp_005_01_31030000000` 的使用者效果图位于 `output/uav_inspection_captures_px4_closeup_v7/analysis/effects/wp_005_01_31030000000_effect.png`。等级仍是未标定条件下的像素/仿真演示等级，不等同真实毫米工程等级。相关测试 `56` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。
- `2026-07-11` 针对 `wp_009_01_45529000000`、`wp_009_01_46530000000`、`wp_009_01_47630000000` 中裂缝被竖向结构件截断的问题，`accepted_masks` 增加“待复核结构组件内细骨架恢复”：先删除粗长结构列，再保留满足长度和横向跨度要求的细裂缝骨架，避免结构柱/梁边整组件被剔除时把真实裂缝一并删掉。`effects` 圈注改为优先依据最终 `accepted_mask` 重新提取和合并显示框，并过滤过小孤立碎片；因此恢复出的左右裂缝段会被同一个橙色圈覆盖，二值掩码继续保留细节。v7 已刷新为 `simple_effect_v9`，正式巡检图 `14/14` 已重新生成。相关测试 `58` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。
- `2026-07-11` 随后发现 v9 的结构组件内骨架恢复过宽，会把 `wp_011_01_52429000000` 的斜向支撑边和 `wp_011_01_53429000000` 的底部短梁边再次恢复进 accepted mask 并被效果图圈出。已收紧为 `simple_effect_v10`：只有确实含粗结构列的待复核组件才允许恢复，且恢复出的骨架必须具备横向裂缝形态；纯竖向/斜向支撑边、内部短结构横线和无粗结构列的小碎片不再恢复。v7 的 `14/14` 张 effect、accepted mask 和 metrics 已重新生成，`wp_009_01_47630000000` 的截断裂缝仍保留，`wp_011_01_52429000000`、`wp_011_01_53429000000` 的多余结构圈已去除。相关测试 `59` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。
- `2026-07-12` 针对新裂缝图案采图 `output/uav_inspection_captures_px4_pattern_v1/` 的效果图复核，发现 `wp_007_01_35501000000` 中大分叉裂缝被误判为结构边、`wp_011_01_52600000000` 右下短结构帽误入、`wp_009_01_42200000000` 近顶部竖向支撑和底部细梁边误入。已更新为 `simple_effect_v11`：放宽低填充分叉裂缝的结构边误杀条件，同时新增近顶部竖向支撑、低位内部渲染边和短粗结构帽过滤规则。`pattern_v1` 的 `13/13` 张 effect、accepted mask 和 metrics 已重新生成；上述三张中大裂缝均保留，结构件不再进入 accepted mask。相关测试 `61` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。
- `2026-07-13` 继续复核 `pattern_v1` 效果图，发现 `wp_011_01_50500000000` 右侧内部斜竖支撑和低位粗短水平渲染边仍会进入 accepted mask。已更新为 `simple_effect_v12`：新增内部斜竖支撑和低位粗短结构边过滤，同时保留左侧真实大分叉裂缝。`pattern_v1` 的 `13/13` 张 effect、accepted mask 和 metrics 已重新生成；`wp_009_01_42200000000` 保持只圈右侧裂缝段，`wp_011_01_50500000000` 仅保留左侧裂缝，右侧支撑与底部边标为 `待复核 / structural_edge_like`。相关测试 `61` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。
- `2026-07-13` 发现 Windows Excel 直接打开 `inspection_analysis_metrics.csv` 和 `component_reports/*.csv` 时中文等级显示乱码。已将 `inspection_analyzer` 的 metrics 和组件报告 CSV 写入改为 `utf-8-sig`，读取端兼容 `utf-8-sig`，并刷新 `pattern_v1` 现有总表和 `13` 个组件报告；`severity_level` 可在 Excel 中直接显示为 `轻度 / 中度 / 重度 / 待复核`。新增 Excel 友好编码测试，`tests.test_inspection_analyzer` 共 `13` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。
- `2026-07-12` 在继续优化前已将当前可交付功能代码保存为本地兜底快照 `.codex_fallbacks/current_working_v10_20260711_145548/`，包含源码、ROS2 包、CrackMamba 源码、测试、文档、项目记忆和 v7 小型效果图/accepted mask 输出，不包含 `.git`、虚拟环境、ROS2 build/install/log、大型 checkpoint 和完整 output。随后按用户要求细化 Gazebo 裂缝病害图案：`bridge_crack_layouts()` 现在区分 `minor_hairline` 小裂缝、`major_branching` 大分叉裂缝、`through_support` 支撑前后断续贯穿裂缝和 `mixed_branching` 混合裂缝；宽度范围扩展为 `0.016–0.065m`，跨支撑裂缝通过 `before_support/after_support` 标记表达“被柱子遮挡但前后蔓延”。已重新生成 `bridge_inspection.world`、`bridge_inspection_px4.world`、桥梁场景说明和 `output/gazebo_closeup_imaging/` 静态预览，`targets_in_view=4/4`。相关测试 `49` 项通过，`git diff --check` 通过，`uav_vision_node` ROS2 构建通过。
- world 和模型 SDF 校验通过；`191` 项轻量测试与 ROS2 构建通过。

动态状态位于 `output/gazebo_closeup_imaging/dynamic_validation.json`。WSLg 故障已解决，优化前近景版本实际采图 `12` 张；第二轮去色、目标高度和 ROI 优化后仍必须重新运行 PX4/Gazebo，动态验收不能由旧采图或静态结果继承。

### P4：三维定位误差

用 Gazebo 已知坐标建立真值，输出不同距离、角度和噪声条件下的误差表和热图。

### P5：S 曲线速度规划

实现已批准的速度、加速度、减速度、jerk、弯道限速和巡检点提前减速设计，并重新进行测试、构建和 PX4 人工验收。

### P6：监控与答辩资产

接口稳定后再开发桥梁俯视图、实时无人机、任务阶段、速度、高度、剩余距离、采图、分析和定位预览。界面用于展示，不替代科研实验。

## 运行与验证

所有 Linux 命令先进入：

```bash
cd /home/gty/Projects/uav_crack_inspection
```

### Python 测试

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python -m unittest discover -s tests -v
```

涉及 CUDA、PyTorch 或 CrackMamba 时使用 `uav_vision` 环境，并提前说明资源成本。

### ROS2 构建

```bash
cd /home/gty/Projects/uav_crack_inspection
source /opt/ros/humble/setup.bash
cd ros2_ws
colcon build --packages-select uav_vision_node --symlink-install
source install/setup.bash
```

### PX4 SITL

```bash
cd /home/gty/Projects/uav_crack_inspection
bash scripts/cleanup_gazebo_ros.sh
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
export PX4_AUTOPILOT_DIR=/home/gty/PX4-Autopilot
bash scripts/check_px4_sitl_env.sh
ros2 launch uav_vision_node bridge_px4_sitl.launch.py
```

### fallback

```bash
cd /home/gty/Projects/uav_crack_inspection
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
ros2 launch uav_vision_node bridge_realtime_flight.launch.py
```

### 生成文件

先修改生成脚本，再重新生成：

```text
world：scripts/generate_bridge_gazebo_scene.py
航点：scripts/export_inspection_waypoints_3d.py
报告：scripts/generate_bridge_defect_report.py
```

完成声明按范围检查相关测试、全量测试、`git diff --check`、ROS2 构建、安装空间和生成文件一致性。飞行行为变化还必须实际运行 PX4/Gazebo。

## 协作约定

### Git 与交付

- 默认不 commit、push、建 PR、打 tag 或生成 ZIP。
- 只有用户明确要求时才执行。
- 未提交改动均视为用户工作，不覆盖或回滚无关内容。
- 禁止 `git reset --hard` 等破坏性清理。

### 资源

- 优先使用本地已有代码、数据和环境。
- 不擅自下载数据、论文、权重或大型依赖。
- 外部资料列出明确问题，由用户协助查阅。
- 不擅自执行长时间训练或持续 GUI/PX4 仿真。
- 默认用小数据、短运行和纯算法测试验证接口。

### 修改与表达

- 先读实现和测试，功能与修复优先测试驱动。
- 生成文件先改生成逻辑。
- 保留 `bridge_realtime_flight.launch.py`。
- 不恢复旧占位无人机、橙色 Carrot 或固定路线。
- 动态青色线不得获得飞控发布能力。
- 区分已实现、自动验证、人工验收和尚待验证。
- 不把仿真图像称为真实外场图像。
- 不把论文目标写成已发表或保证发表。

仿真结束后使用 `scripts/cleanup_gazebo_ros.sh` 清理 `gzserver`、`gzclient`、`MicroXRCEAgent` 和 PX4 残留。

## 版本里程碑

| 版本 | 里程碑 | 状态 |
|---|---|---|
| v0.1.0–v0.3.2 | 规划、传统量化、数据规范与场景转向 | 已完成 |
| v0.4.0–v0.4.2 | CrackMamba 接入、伪标签与 SDNET2018 | 已完成基础闭环 |
| v0.4.3 | Mamba 后端与 Tiny U-Net | 已完成 |
| v0.4.4 | CrackMamba smoke train | 已完成最小验证 |
| v0.4.5 | 模型 mask 接入量化 | 已完成原型 |
| v0.5.0–v0.5.2 | 三维航点、桥梁场景、ROS2/PX4 采图 | 已完成 |
| v0.5.3 | 无人机真实化基础版 | 已发布主线基准 |
| v0.5.4–v0.5.5 | 场景稳定、碰撞、PX4 与自动落地 | 本地阶段；v0.5.5 历史实跑 |
| v0.6.0 | 16 航点、动态 Carrot、动态青色线 | 用户已人工验收 |

远端为 `git@github.com:langdi123/uav_crack_inspection.git`；已发布主线为 `main`；当前工作分支为 `codex/px4-3d-collision-mission`。公开远端可能落后于本地工作。

未经用户授权，不发布本地阶段能力。

## 完成判定

### 工程演示

任务可生成，场景可启动，无人机可完成起飞、巡检、采图、返回、`NAV_LAND` 和 disarm，并输出分析与定位原型。当前 v0.6.0 已通过这一层人工验收。

### 算法验证

核心模块有测试；规划有基线；视觉有人工真值和统一指标；量化与定位有误差统计；飞行变更有测试、构建和实跑记录。当前只完成其中一部分。

### 科研闭环

人工真值可靠；Tiny U-Net、U-Net、CrackMamba 和改进方法同协议比较；拓扑/边界改进有消融；长宽完成物理标定；分级有依据；采图自动进入分析、量化、定位和报告；论文表述与代码、实验事实一致。

这是项目下一阶段的最终目标。

## 2026-07-22 视觉消融与 SOTA 对比补充

导师新增要求已落实为统一 benchmark：

```text
U-Net、USSA-Net、SCSegamba
+ Mamba
+ Mamba + Boundary
+ Mamba + Topology
+ CrackMamba (Topology + Boundary)
```

- 新增 `BoundaryAwareLoss` 和 `nnUNetTrainerCrackMambaBoundary`，四组 Mamba 消融统一使用 `64 train / 8 val / 20 epochs / 160 updates / batch=1`。
- 新增二类 `mIoU`、显式 `F1` 和 `crack_completeness`。完整率定义为两像素容差下“预测骨架有效性”和“真值骨架覆盖率”的调和平均，会同时惩罚漏检、碎裂和过分割。
- 固定 60 张人工抽查 AI 修订弱标签上，完整双约束 CrackMamba 为当前五个已运行方法第一：F1/Dice=`0.4228`、mIoU=`0.6279`、crack completeness=`0.5365`、clDice=`0.4718`、Boundary F1=`0.4802`。
- 基础 Mamba 的 F1=`0.4155`、mIoU=`0.6240`、完整率=`0.5218`；仅拓扑组 F1=`0.4033`、完整率=`0.5174`；仅边界组 F1=`0.3757`、完整率=`0.4781`。单约束组不能表述为全面优于基础 Mamba，结论应落在拓扑—边界组合的综合改善。
- 旧 Standard U-Net 的 `128×128 / batch=2 / 20 epochs / 约 640 updates / imagesVal 验证`结果保留为历史基线：F1=`0.2727`、mIoU=`0.5153`、完整率=`0.3973`；它与 CrackMamba 的数据切分、输入尺寸和更新次数不同，不得再称为严格公平对照。
- 新增独立受控 U-Net 协议 `compute_matched_crackmamba_64_8_256_v1`：与四组 Mamba 使用完全相同的前 `64` 个训练 case、随后 `8` 个验证 case、`256×256`、batch=`1`、`20` epochs、每轮 `8` 个 batch、共 `160` 次更新。最佳 epoch=`18`、val loss=`1.1515`；固定 60 张弱标签评价为 F1/Dice=`0.2055`、mIoU=`0.4025`、完整率=`0.3002`、clDice=`0.2559`、Boundary F1=`0.2735`、CUDA 前向 `23.50 ms/张`。
- 该协议是数据 case、输入尺寸、batch、epoch 和优化步数的计算匹配；U-Net 与 nnU-Net/CrackMamba 仍保留各自原生预处理和监督机制，论文中不得表述为训练机制完全相同。
- USSA-Net 与 SCSegamba 当前仓库没有经核验的官方实现、权重或预测，benchmark 明确标记为 `predictions_required`，不得虚构或引用异协议论文分数填表。
- 原始受控 BatchNorm 训练、预测和评价入口为 `scripts/run_standard_unet_controlled.py`，结果保留于 `output/standard_structure_unet_controlled/` 与 `output/segmentation_evaluation/standard_unet_controlled/`，不得被优化结果覆盖。
- `2026-07-22` 新增 `scripts/run_standard_unet_optimization.py`，在完全相同的 `64/8、256×256、batch=1、20 epochs、160 updates` 协议下完成 BatchNorm、InstanceNorm、GroupNorm 消融；三者最佳验证损失分别为 `1.1515 / 1.1011 / 1.0232`，只依据 8 张验证集选择 GroupNorm。
- 固定阈值候选为 `0.30–0.90`、步长 `0.05`，只依据同一验证集 macro Dice 选择 `0.70`；验证 macro Dice=`0.6437`、Precision=`0.6345`、Recall=`0.6766`。测试集未参与归一化或阈值选择。
- 冻结 `GroupNorm + threshold=0.70` 后，固定 60 张弱标签测试结果为 F1/Dice=`0.4167`、mIoU=`0.6288`、Precision=`0.4089`、Recall=`0.4719`、clDice=`0.4738`、Boundary F1=`0.4808`、完整率=`0.5359`、CUDA 前向 `22.51 ms/张`。相对原受控 BatchNorm，F1=`+0.2112`、mIoU=`+0.2263`、完整率=`+0.2357`，前景像素数下降约 `92.7%`，过分割显著缓解。
- benchmark 已切换到该验证集优化 U-Net，当前 `5/7` 方法 ready：CrackMamba 双约束版 F1=`0.4228` 排名第一，强 U-Net F1=`0.4167` 排名第二，绝对差仅 `0.0061`；U-Net 的 mIoU、clDice 和 Boundary F1 还略高。当前弱标签证据只能支持“两者接近、CrackMamba Dice 略高”，不得再宣称远高于 U-Net。
- 归一化选择位于 `output/standard_structure_unet_normalization_ablation/`，冻结预测与阈值选择位于 `output/standard_structure_unet_optimized/`，统一评价位于 `output/segmentation_evaluation/standard_unet_optimized/`，排名位于 `output/segmentation_evaluation/thesis_benchmark/`。
- 本阶段自动验证：轻量环境 `223` 项通过、`21` 项因环境能力跳过；`uav_vision` 聚焦回归 `13` 项全部通过；实际 CUDA 消融、验证选择、60/60 预测、统一评价和 benchmark 刷新均完成，`git diff --check` 通过。

上述仍是弱标签条件下的毕设级实验，不是像素级人工真值科研精度。
