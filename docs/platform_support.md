# 系统支持与下载说明

不同下载包对应不同运行范围。项目不会把未验证的平台描述为完整支持。

| 下载包 | 推荐系统 | 支持内容 | 不包含或受限内容 |
| --- | --- | --- | --- |
| Ubuntu 22.04 + ROS2 Humble | Ubuntu 22.04 x86_64 | Python 核心、ROS2 节点、PX4 SITL、Gazebo Classic、采图和闭环分析源码 | PX4、CrackMamba 权重和大型数据集需另行安装 |
| Windows 10/11 + WSL2 | Windows 10/11、WSL2 Ubuntu 22.04、WSLg | 与 Ubuntu 包相同，在 WSL2 内运行 | 不支持从 Windows PowerShell 原生启动 ROS2/PX4/Gazebo |
| Windows Python Core | Windows 10/11、Python 3.10 | 路径规划、基础图像处理、量化、报告脚本和自动测试 | 不包含 ROS2/PX4/Gazebo 完整仿真能力 |
| Linux/macOS Python Core | 常见 Linux 或 macOS、Python 3.10 | 路径规划、基础图像处理、量化、报告脚本和自动测试 | macOS 未验证 ROS2/PX4/Gazebo 完整闭环 |

每个发行包内均包含 `START_HERE.md` 和 `PACKAGE_MANIFEST.json`。下载后先核对 Release 中的 SHA256 校验文件。

## 外部依赖

以下内容因体积或第三方许可证不直接打包：

- PX4-Autopilot；
- `px4_msgs` 子模块源码；
- CrackMamba 第三方仓库和模型权重；
- SDNET2018 等大型数据集；
- 本地训练输出和仿真运行结果。

需要完整开发环境时，优先使用 Git 克隆并初始化子模块：

```bash
git clone --recurse-submodules https://github.com/langdi123/uav_crack_inspection.git
```
