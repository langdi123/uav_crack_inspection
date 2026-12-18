# Changelog

本文件记录公开版本的主要变化。

## Unreleased

- **2026-12-18 — Maintenance:** Removed developer-specific default paths from the three bridge mission launch files. The launchers locate their source or colcon checkout automatically, and PX4 respects the `PX4_AUTOPILOT_DIR` environment variable. Verified the three ROS 2 launch argument lists from a relocated directory containing spaces, rebuilt the ROS 2 package, and passed 207 local tests (26 skipped). No new flight run or model training was performed.

## [v0.6.3] - 2026-12-16

- Bundle a Gazebo capture, its existing crack mask, and a CPU measurement example with reference values in all platform packages.
- Make English the default project introduction and keep a separate Chinese guide.
- **2026-12-16 — Maintenance:** Updated the PX4 SITL guide and environment checker to use checkout-relative paths and explicit launch arguments. Verified the public project pages and release links, the local environment check, both launch argument lists, and the 16-waypoint export. Local tests: 206 passed, 26 skipped. No flight simulation was run for this check.

## [v0.6.2] - 2026-12-14

- Python 核心下载包仅附带可独立运行的测试；四个平台包均补充首跑命令和预期输出。
- Ubuntu 与 WSL2 包补充锁定的 PX4 消息依赖及构建步骤。
- 修复 Windows 西文终端或重定向输出时，基础演示因中文编码中断的问题。
- CrackMamba 离线推理默认使用当前 Python，并支持显式指定推理环境和模型目录。

## [v0.6.1] - 2026-12-14

- 采用 Apache License 2.0，并补齐公开协作、自动测试与安全报告流程。
- 将冻结几何配置纳入版本控制，使 fresh clone 可直接运行测试。
- 增加 Ubuntu、Windows WSL2、Windows Python 核心和 Linux/macOS Python 核心发行包。
- 强化项目研究定位、研究内容和平台能力说明。

## [v0.6.0] - 2026-12-14

- 完成 16 航点、4 个唯一巡检点的 PX4 SITL 飞行闭环。
- 增加动态 Carrot 引导、桥梁 AABB 安全回退和 ENU/NED 坐标转换。
- 打通相机采图、Final CrackMamba 推理、几何后处理、裂缝量化和三维反投影。
- 补充原始 A*、Dijkstra、改进 A* 对比及六组路径规划消融实验。
- 完成固定弱标签测试集上的八方法分割对比和工程量化接口。
- 项目测试达到 202 passed、26 skipped、49 subtests passed，ROS2 包构建通过。

[v0.6.0]: https://github.com/langdi123/uav_crack_inspection/releases/tag/v0.6.0
[v0.6.1]: https://github.com/langdi123/uav_crack_inspection/releases/tag/v0.6.1
[v0.6.2]: https://github.com/langdi123/uav_crack_inspection/releases/tag/v0.6.2
[v0.6.3]: https://github.com/langdi123/uav_crack_inspection/releases/tag/v0.6.3
