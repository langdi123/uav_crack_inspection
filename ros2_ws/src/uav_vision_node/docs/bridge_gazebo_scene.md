# Gazebo 大跨桥梁巡检场景

本场景面向 `v0.6.0` 演示净化方向。几何对象与 `inspection_waypoints_3d.json` 的 Gazebo ENU 坐标约定对齐，同时保留 fallback `inspection_uav` 与 PX4 `iris_inspection_camera` 两种 world 的差异。

## 输入

```text
output/inspection_waypoints_3d.json
```

## 输出

```text
ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world
ros2_ws/src/uav_vision_node/worlds/bridge_inspection_px4.world
ros2_ws/src/uav_vision_node/launch/bridge_inspection_world.launch.py
```

两种 world 的无人机来源不同：

- fallback world `bridge_inspection.world` 含 inspection_uav 自建模型，以及其自带的相机与 FOV rays。
- PX4 world `bridge_inspection_px4.world` 不包含 `inspection_uav`，而是 include `iris_inspection_camera`，由 PX4 SITL 提供飞行动力学与固定下倾机载相机模型。

## 场景内容

- `long_span_bridge`：简化桥面板、箱梁、护栏、护栏立柱、伸缩缝、中心标线、箱梁底板和腹板加劲肋。
- `bridge_piers`：两个简化桥墩，包含墩顶盖梁、支座垫块和墩身裂缝参考线。
- `bridge_crack_decals`：由桥梁 inspection 航点生成的裂缝 decal，占位数量 `4`。
- `uav_camera_waypoints`：仅保留 `2` 个地面端点标记，即绿色起点和红色终点；takeoff、普通巡检航点、goal approach 与 landing 不再显示 marker 或 label。
- `guidance_line_segment_01` 至 `guidance_line_segment_08`：无碰撞体的动态青色引导线段，由显示节点实时排列在无人机当前位置与当前追踪位置之间。
- `bridge_inspection_targets`：桥梁被检部位标记，包括桥面板、箱梁腹板、墩顶支座区和桥墩柱身。
- `inspection_uav`：四旋翼巡检机占位模型，包含机身、四个斜臂、电机、旋翼盘、起落架、前置云台相机和相机 FOV 射线。
- `inspection_overview_camera`：Gazebo 初始 GUI 视角，默认从桥梁前侧斜上方观察，便于启动后直接看到桥梁、航点、无人机和飞行方向。

旧版粗大蓝色静态路线柱 `transit_route_segments`、固定路线预览 `inspection_route_preview`、橙色导航球 `nav_carrot` 和静态视线 `inspection_sight_lines` 均已关闭，以减少画面杂乱和相机遮挡。当前只显示从无人机指向控制器当前 Carrot 的动态青色引导线。fallback `inspection_uav` 自身的 FOV rays 属于机体表达，继续保留。

PX4 SITL 中 Carrot topic 与无人机 odometry 都使用以出生点为原点的本地 NED。`bridge_px4_sitl.launch.py` 为 visualizer 配置 `origin_ned=[7.0, 7.0, -0.06]`，先恢复世界 NED 再转换为 Gazebo ENU；fallback launch 使用零原点。PX4 `iris` 机体碰撞盒最低点约为机体中心下方 `0.055m`，因此 PX4 world 的出生高度使用 `0.06m`，避免从 `0.35m` 自由落体撞地导致预检速度估计和加速度偏置不稳定。任一输入无效或超时后，所有线段会移到地面以下隐藏。

## 检测对象表达

```text
桥面板：桥面铺装/桥面板裂缝、纵横向裂缝
箱梁腹板：梁体侧面裂缝、腹板竖向/斜向裂缝
墩顶支座区：支座附近裂缝、局部剥落或异常区域
桥墩柱身：墩身竖向裂缝、环向裂缝和表面损伤
```

## 坐标约定

```text
Gazebo world: ENU
PX4: NED
world_x/world_y/world_z 来自 output/inspection_waypoints_3d.json
```

## 启动方式

在 ROS2 工作区构建安装后：

```bash
cd /home/gty/Projects/uav_crack_inspection/ros2_ws
colcon build --packages-select uav_vision_node
source install/setup.bash
ros2 launch uav_vision_node bridge_inspection_world.launch.py
```

说明：当前 world 仍是轻量几何体，目标是先对齐路径、航点、桥梁构件、无人机外形、相机视场和演示初始视角。下一步可继续细化桥梁构件、裂缝贴图、相机云台姿态和更真实的飞行动力学。
