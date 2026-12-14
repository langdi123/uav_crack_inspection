# UAV Bridge Crack Inspection

中文 · [English](README.en.md) · [项目主页](https://langdi123.github.io/uav_crack_inspection/zh.html)

[![Release](https://img.shields.io/github/v/release/langdi123/uav_crack_inspection)](https://github.com/langdi123/uav_crack_inspection/releases/latest)
[![Tests](https://github.com/langdi123/uav_crack_inspection/actions/workflows/tests.yml/badge.svg)](https://github.com/langdi123/uav_crack_inspection/actions/workflows/tests.yml)
[![License](https://img.shields.io/github/license/langdi123/uav_crack_inspection)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10-blue.svg)](https://www.python.org/)
[![ROS 2](https://img.shields.io/badge/ROS%202-Humble-22314E.svg)](https://docs.ros.org/en/humble/)

面向大跨桥梁、兼顾高边坡支护结构的无人机裂缝智能巡检研究型开源项目。项目研究如何将路径规划、无人机仿真飞行、裂缝分割、损伤量化和三维定位连接为可验证的工程闭环。

> Research prototype for structure-aware UAV inspection, topology-aware crack segmentation, engineering quantification, and 3D defect localization.

## 研究内容

| 研究方向 | 核心问题 | 当前实现与验证 |
| --- | --- | --- |
| 结构感知路径规划 | 如何兼顾结构安全距离、拍摄距离、风险覆盖和飞行效率 | 多约束改进 A*、二维路线升维、三维 AABB 航段校验，并与原始 A*、Dijkstra 及六组消融实验对比 |
| 拓扑感知裂缝分割 | 如何提高细长裂缝的连续性、边界质量和几何可信度 | CrackMamba、soft-clDice、容差边界约束、验证集选择的几何后处理，以及统一分割指标评价 |
| 裂缝工程量化 | 如何从分割结果得到可审计的长度、宽度、面积和损伤信息 | mask、骨架、连通分量、像素量化、标定接口、不确定度传播和分辨率门控 |
| 感知—规划—仿真闭环 | 如何把规划、飞行、采图、识别和空间定位放在同一任务与坐标体系中 | ROS2、PX4 SITL、Gazebo、相机采图、自动分析、ENU/NED 转换、三维反投影和缺陷报告 |

研究主线不是单独展示若干算法，而是验证下面的完整链路：

```text
结构感知路径规划
-> 三维安全任务生成
-> ROS2/PX4/Gazebo 仿真飞行
-> 到点采图
-> CrackMamba 裂缝分割
-> 长宽面积量化
-> 三维反投影定位
-> 缺陷报告
```

适用于无人机结构巡检、桥梁数字孪生、裂缝视觉检测和研究生工程实验。当前结论边界与数据条件见下文“结果边界”。

## 当前版本

`v0.6.2`，仓库状态更新于 `2026-12-14`。

已完成：

- 改进 A*、Dijkstra、原始 A* 对比和六组消融实验。
- 16 个三维航点、4 个唯一巡检点的 PX4 SITL 完整任务。
- 动态 Carrot 引导、桥梁 AABB 安全回退和 ENU/NED 坐标转换。
- 起飞、巡检、采图、返航、`NAV_LAND`、落地和 disarm。
- Final CrackMamba 推理、验证集选择的几何后处理和质量门。
- 裂缝骨架、长度、宽度、面积、连通性和标定接口。
- 二维裂缝结果到 Gazebo ENU 的三维反投影和缺陷报告。

当前验证：

```text
项目测试：205 passed，26 skipped，49 subtests passed
ROS2 构建：uav_vision_node build passed
PX4 巡检：4/4 检查点完成，漏访 0，重复访问 0
```

## 运行展示

以下图片来自项目实际 Gazebo/PX4 仿真运行和自动分析输出。

| 桥面巡检与动态 Carrot 引导 | 桥侧近景巡检 |
| --- | --- |
| ![桥面巡检仿真](docs/assets/demo/bridge_flight_overview.jpg) | ![桥侧巡检仿真](docs/assets/demo/bridge_closeup_inspection.jpg) |

裂缝识别效果由“原始采图、裂缝位置和二值 mask”组成：

![裂缝识别效果](docs/assets/demo/crack_detection_effect.png)

[观看 60 秒 Gazebo 巡检演示视频](https://github.com/langdi123/uav_crack_inspection/releases/download/v0.6.1/uav-crack-inspection-v0.6.1-gazebo-flight-demo.mp4)

## 主要实验结果

原始 A* 与改进 A* 使用相同起降点和 4 个巡检点完成 PX4/Gazebo 飞行。

| 指标 | 原始 A* | 改进 A* |
| --- | ---: | ---: |
| 航点数 | 97 | 16 |
| 规划长度 m | 130.765 | 128.606 |
| 累计滚转波动 deg | 410.9 | 336.8 |
| 累计俯仰波动 deg | 546.9 | 409.9 |
| 累计偏航波动 deg | 1057.4 | 867.3 |

改进任务将航点减少 `83.5%`，规划路线缩短 `1.65%`，三轴姿态累计波动分别降低约 `18.0%`、`25.0%` 和 `18.0%`。

Final CrackMamba 几何后处理版在固定 60 张弱标签测试图上的 macro Dice 为 `0.5502`，Boundary F1 为 `0.6311`。该结果用于项目内受控比较，不是现场精度或工程验收结论。

## 项目结构

```text
src/core/                         路径规划和裂缝量化
src/mapping/                      障碍物、航点和三维反投影
src/evaluation/                   分割评价和几何后处理
src/training/                     拓扑与边界损失
ros2_ws/src/uav_vision_node/      ROS2/PX4/Gazebo 任务包
scripts/                          实验、推理、量化和报告脚本
configs/                          可复现运行所需的冻结配置
tests/                            项目测试
docs/                             模型说明和设计记录
```

## 快速开始

### 基础 Python 环境

```bash
git clone https://github.com/langdi123/uav_crack_inspection.git
cd uav_crack_inspection
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python src/main.py
```

成功后打开 `output/path_planning_visualization.html` 查看路径动画；另有 `path_planning_baseline.png` 和 `crack_detection_baseline.png`。这是不需要模型权重的基础演示，不是 CrackMamba 推理。

### 不用 GPU 复算一张裂缝的尺寸

```bash
python scripts/run_crack_measurement_demo.py
```

从仓库附带的仿真采图与现成掩码生成 CSV、JSON 和叠加图。[查看样例来源、预期数值和输出](examples/crack_measurement/README.md)。本例只复算像素尺寸，不重跑模型。

### 生成三维任务和场景

```bash
python scripts/export_inspection_waypoints_3d.py
python scripts/generate_bridge_gazebo_scene.py
```

### 构建 ROS2 包

以下针对 Git 克隆的目录；使用 Release 压缩包时请按包内 `START_HERE.md` 获取 PX4 消息依赖。

```bash
git submodule update --init -- ros2_ws/src/px4_msgs
source /opt/ros/humble/setup.bash
cd ros2_ws
colcon build --packages-up-to uav_vision_node --symlink-install
source install/setup.bash
```

### 启动 PX4 SITL 巡检

```bash
# 从仓库根目录运行
bash scripts/cleanup_gazebo_ros.sh
export PX4_AUTOPILOT_DIR="$HOME/PX4-Autopilot"
bash scripts/check_px4_sitl_env.sh
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
ros2 launch uav_vision_node bridge_px4_sitl.launch.py
```

无 PX4 环境时可运行 fallback：

```bash
ros2 launch uav_vision_node bridge_realtime_flight.launch.py
```

### 运行离线闭环

准备好支持 CrackMamba 的 Python 环境、CUDA、采集目录和模型文件（`dataset.json`、`plans.json`、`fold_0/checkpoint_best.pth`）。在仓库根目录运行：

```bash
python scripts/run_inspection_closed_loop.py \
  --capture-dir output/uav_inspection_captures_px4_sitl \
  --model-dir /path/to/trained-model \
  --output-dir output/inspection_closed_loop
```

默认用当前 Python 做推理；若推理依赖在独立环境，可加 `--inference-python /path/to/env/bin/python`。模型文件仅从可信来源获取。

## 结果边界

- 当前分割指标满足项目研究验证和仿真演示目标，尚不作为高精度工程验收指标。
- 未标定图像只输出像素级量化，不直接描述为毫米结论。
- 三维定位为 Gazebo 原型，尚未替代真实深度和外参标定。
- `bridge_realtime_flight.launch.py` 是无 PX4 时的演示保底，不等同真实动力学验证。
- 第三方 CrackMamba、模型权重、数据集和运行输出不提交到 Git。

## 文档

- [PX4 SITL 集成说明](ros2_ws/src/uav_vision_node/docs/px4_sitl_integration.md)
- [巡检任务说明](ros2_ws/src/uav_vision_node/docs/uav_inspection_mission.md)
- [桥梁 Gazebo 场景](ros2_ws/src/uav_vision_node/docs/bridge_gazebo_scene.md)
- [CrackMamba 接入说明](docs/model_crackmamba.md)

## 参与维护

- 提交问题或功能建议前请阅读 [贡献指南](CONTRIBUTING.md)。
- 安全问题请按 [安全策略](SECURITY.md) 私下报告。
- 版本变化记录见 [CHANGELOG](CHANGELOG.md)。
- 当前路线以真实研究和工程任务为准，不创建虚假使用数据或维护活动。

## 下载

- [按系统选择最新版下载包](https://github.com/langdi123/uav_crack_inspection/releases/latest)
- [下载 main 分支最新源码](https://github.com/langdi123/uav_crack_inspection/archive/refs/heads/main.zip)

平台能力说明见 [系统支持与下载说明](docs/platform_support.md)。完整 ROS2/PX4/Gazebo 仿真推荐 Ubuntu 22.04 或 Windows 10/11 的 WSL2；Windows 原生和 macOS 包面向 Python 核心功能。

## 许可证

本项目采用 [Apache License 2.0](LICENSE)。仓库中的第三方代码、数据和媒体仍遵循各自的许可证与来源说明。
