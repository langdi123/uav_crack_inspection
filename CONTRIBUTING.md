# 贡献指南

感谢关注 UAV Bridge Crack Inspection。本项目接受可复现的错误报告、文档改进、测试和功能贡献。

## 开始之前

- 搜索已有 Issue，避免重复提交。
- 错误报告应包含运行环境、复现步骤、预期行为和实际日志。
- 算法结果必须说明数据集、划分、指标和限制，不能把弱标签结果描述为人工真值精度。
- 不要提交数据集、模型权重、运行输出、密钥或第三方源码副本。

## 本地验证

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pytest python-docx
python -m pytest tests -q
```

ROS2 包改动还需要验证：

```bash
source /opt/ros/humble/setup.bash
cd ros2_ws
colcon build --packages-select uav_vision_node --symlink-install
```

## 提交 Pull Request

1. 每个 PR 只解决一个明确问题。
2. 说明改动原因、验证方法和影响范围。
3. 新功能应补充测试；仿真行为改动应附日志或截图。
4. 确保自动测试通过，不覆盖与本次贡献无关的文件。

提交贡献即表示你有权提供相关内容，并同意项目在其已公布的许可证下分发该贡献。
