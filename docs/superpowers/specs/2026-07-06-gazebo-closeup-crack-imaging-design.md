# Gazebo 近景裂缝采图修正设计

日期：2026-07-06

## 目标

修复现有 PX4 SITL 采图以天空和整块桥体为主、看不到真实裂缝目标的问题，使四个桥梁巡检点能够采集可用于 Final CrackMamba 闭环验证的近景桥面或箱梁腹板图像。

本轮形成：

```text
真实桥体表面的程序化分叉裂缝
-> 与裂缝目标匹配的近景巡检航点
-> 固定下倾巡检相机
-> PX4/Gazebo 重新采图
-> 自动分析闭环
-> 可查看的原图、mask、overlay 和质量门报告
```

## 根因

当前实现存在三个确定问题：

1. `build_crack_decal()` 直接使用无人机巡检航点坐标，裂缝视觉并未贴在桥面或箱梁腹板表面。
2. 航点 JSON 虽包含 `pitch=-18°`，PX4 `TrajectorySetpoint` 只执行位置和 yaw；`iris_depth_camera` 的相机相对机体固定为水平。
3. 裂缝视觉是单个 `4.8 m × 0.09 m` 矩形，缺少细长、曲折和分叉几何特征。

## 方案

采用项目内自定义 PX4 巡检模型、修正后的四个航点和程序化裂缝视觉。禁止直接修改 `/home/gty/PX4-Autopilot` 中的模型文件，也不在旧采图上后期伪造裂缝。

### 自定义相机模型

新增：

```text
ros2_ws/src/uav_vision_node/models/iris_inspection_camera/
├── model.config
└── model.sdf
```

模型继续 include PX4 的 `iris` 和 `depth_camera`，仅把深度相机相对机体安装姿态改为：

```text
位置：0.10 0.00 -0.05 m
俯角：20°
分辨率：沿用 depth_camera 的 848×480
```

Gazebo 相机光轴沿局部 `+x`，绕 `+y` 的正俯仰使光轴向下，因此 SDF pitch 使用 `+0.3491 rad`。

`bridge_px4_sitl.launch.py` 将项目模型目录加入 `GAZEBO_MODEL_PATH`，PX4 airframe 参数继续使用现有 `gazebo-classic_iris_depth_camera`，world 中的实体改为 include `model://iris_inspection_camera`。fallback `inspection_uav` 保持原有独立相机，不删除。

### 巡检航点

四个特征点仍保持唯一且各访问一次，但坐标改为与相机视场匹配：

```text
桥面特征点：  (35.0, 10.0, 14.0) ENU
桥侧特征点1：(35.0, 10.0, 10.2) ENU
桥侧特征点2：(50.0, 10.0, 10.2) ENU
桥侧特征点3：(65.0, 10.0, 10.2) ENU
```

四点 yaw 保持 `0° NED`，即朝向 Gazebo ENU `+y`：

- 桥面相机到目标约为水平 `7.0 m`、垂直下降 `2.45 m`；`y=10.0` 位于膨胀栏杆 AABB 之外。
- 桥侧相机到腹板约为水平 `5.3 m`，目标位于相机前下方。

现有二维路径、分阶段三维升维、AABB 安全校验、动态 Carrot、落地与 disarm 行为不变。由于航点和飞行高度变化，必须重新运行相关测试、ROS2 构建和 PX4 SITL 人工验收。

### 裂缝几何

四个目标使用确定性程序化折线，不使用随机数。每条裂缝由主干和一至两个支路组成，每段是独立窄 box：

```text
单段长度：0.35–0.90 m
可见宽度：0.025–0.045 m
厚度/离面偏移：0.008–0.015 m
颜色：深灰黑，避免纯黑矩形块
```

桥面裂缝位于：

```text
中心：(35.0, 17.0, 11.56)
平面：水平桥面
```

三个桥侧裂缝位于：

```text
中心 x：35.0 / 50.0 / 65.0
y：15.27
z：9.5–10.2
平面：箱梁南侧腹板
```

桥面段在 `x-y` 平面通过 yaw 排布；腹板段在 `x-z` 平面通过 pitch 排布。裂缝视觉不参与碰撞检测。

### 场景生成与安装

只修改生成器，不手工编辑最终 world：

```text
scripts/generate_bridge_gazebo_scene.py
scripts/export_inspection_waypoints_3d.py
src/mapping/waypoint_exporter.py
ros2_ws/src/uav_vision_node/setup.py
ros2_ws/src/uav_vision_node/launch/bridge_px4_sitl.launch.py
```

重新生成：

```text
output/inspection_waypoints_3d.csv
output/inspection_waypoints_3d.json
ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world
ros2_ws/src/uav_vision_node/worlds/bridge_inspection_px4.world
ros2_ws/src/uav_vision_node/docs/bridge_gazebo_scene.md
```

`setup.py` 安装 `models/iris_inspection_camera/*`，保证 source tree 和 colcon install space 均可运行。

## 输出

场景静态预览与参数审计输出：

```text
output/gazebo_closeup_imaging/
├── target_geometry.json
├── camera_frustum_preview.png
├── crack_layout_preview.png
└── verification_summary.json
```

PX4 重新采图输出使用独立目录，避免覆盖历史数据：

```text
output/uav_inspection_captures_px4_closeup/
```

自动分析闭环输出：

```text
output/inspection_closed_loop_closeup/
```

必须保留旧的：

```text
output/uav_inspection_captures_px4_sitl/
output/inspection_closed_loop/
```

用于前后对比。

## 运行与失败处理

### 静态生成

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python scripts/export_inspection_waypoints_3d.py
.venv/bin/python scripts/generate_bridge_gazebo_scene.py
```

### PX4 SITL

```bash
cd /home/gty/Projects/uav_crack_inspection
bash scripts/cleanup_gazebo_ros.sh
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
export PX4_AUTOPILOT_DIR=/home/gty/PX4-Autopilot
ros2 launch uav_vision_node bridge_px4_sitl.launch.py \
  capture_dir:=/home/gty/Projects/uav_crack_inspection/output/uav_inspection_captures_px4_closeup
```

仿真结束后再次运行清理脚本。

### 自动闭环

```bash
cd /home/gty/Projects/uav_crack_inspection
.venv/bin/python scripts/run_inspection_closed_loop.py \
  --capture-dir output/uav_inspection_captures_px4_closeup \
  --output-dir output/inspection_closed_loop_closeup \
  --expected-waypoints 4
```

若相机模型无法加载、四个巡检点未全部采图或质量门仍全部拒绝，必须明确记录失败原因；不得回退为旧图叠加裂缝。

## 测试

### 单元测试

1. 自定义模型 SDF 包含 `iris`、`depth_camera` 和 `+0.3491 rad` 固定俯角。
2. launch 将项目 models 路径加入 `GAZEBO_MODEL_PATH`。
3. 四个 feature 坐标唯一且等于本设计值。
4. 裂缝 segment 均位于桥面或腹板表面，而不是无人机航点。
5. 每条裂缝至少含主干和支路。
6. world 包含四组裂缝与自定义 PX4 模型。
7. ROS2 package 安装模型文件。
8. 原有 16 航点、动态 Carrot、无橙色球、自动落地等测试继续通过。

### 静态验收

- 生成四个目标的视场关系图和裂缝布局图。
- 所有目标位于相机水平/垂直视场范围。
- 相机到目标距离满足近景拍摄口径。
- `git diff --check` 和全量轻量测试通过。
- ROS2 package 构建成功，安装空间包含自定义模型。

### 动态验收

- PX4 完成起飞、四点巡检、返回、`NAV_LAND` 和 disarm。
- 新采图目录含四个巡检点的有效帧。
- 原图能看到桥体近景和程序化细裂缝，不以天空为主体。
- Final CrackMamba 闭环完成；质量门结果如实记录。

动态验收成功之前，只能称“近景采图设计与静态生成已完成”，不能声称新的 PX4 视觉闭环已经通过。

## 范围外事项

- 不重新训练 CrackMamba。
- 不修改 PX4 源码或外部模型目录。
- 不用后期图像叠加伪造 Gazebo 采图。
- 不实现可动云台控制器。
- 不改变 S 曲线速度规划。
- 不提交、推送、发布或打包。
