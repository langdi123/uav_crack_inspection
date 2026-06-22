# Gazebo 大跨桥梁巡检场景

本场景用于 `v0.5.1` 大跨桥梁三维仿真基础版，并在 `v0.5.3` 中加入巡检无人机真实化表达。几何对象与 `inspection_waypoints_3d.json` 的 Gazebo ENU 坐标约定对齐。

## 输入

```text
/home/gty/Projects/uav_crack_inspection/output/inspection_waypoints_3d.json
```

## 输出

```text
/home/gty/Projects/uav_crack_inspection/ros2_ws/src/uav_vision_node/worlds/bridge_inspection.world
/home/gty/Projects/uav_crack_inspection/ros2_ws/src/uav_vision_node/launch/bridge_inspection_world.launch.py
```

## 场景内容

- `long_span_bridge`：简化桥面板、箱梁和护栏。
- `bridge_piers`：两个简化桥墩。
- `bridge_crack_decals`：由桥梁 inspection 航点生成的裂缝 decal，占位数量 `2`。
- `uav_camera_waypoints`：三维航点位置标记，数量 `14`。蓝色球表示无人机需要到达的拍摄航点，绿色球表示起飞点，红色球表示降落点。
- `bridge_inspection_targets`：桥梁被检部位标记，包括桥面板、箱梁腹板、墩顶支座区和桥墩柱身。
- `inspection_sight_lines`：从无人机拍摄航点指向检测目标的黄色视线，用于表达“航点在看哪里”。
- `inspection_uav`：四旋翼巡检机占位模型，包含机身、四个斜臂、电机、旋翼盘、起落架、前置云台相机和相机 FOV 射线。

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

说明：当前 world 仍是轻量几何体，目标是先对齐路径、航点、桥梁构件、无人机外形和相机视场。下一步可继续细化桥梁构件、裂缝贴图、相机云台姿态和更真实的飞行动力学。
