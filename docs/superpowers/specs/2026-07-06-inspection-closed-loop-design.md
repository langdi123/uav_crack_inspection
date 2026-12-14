# 无人机巡检自动分析闭环设计

日期：2026-07-06

## 目标

使用现有 PX4 SITL 桥梁任务的 `12` 张采图，在不重新飞行、不长时间训练的前提下，形成可重复执行的一键式毕设闭环：

```text
capture_index.csv
-> 每个巡检点选择最后一张稳定帧
-> RAW 转 PNG
-> Final CrackMamba 推理
-> 验证集冻结的几何一致性后处理
-> 裂缝像素量化
-> 三维反投影
-> 缺陷报告和闭环摘要
```

首轮固定输入：

```text
output/uav_inspection_captures_px4_sitl/capture_index.csv
12 张采图
4 个巡检点
每点选择 stamp_ns 最大且图像有效的一张
```

## 方案选择

采用离线一键编排器，不把 CrackMamba CUDA 推理直接塞入 ROS2 节点。

原因：

- ROS2 Humble 与 `uav_vision` CUDA 环境彼此独立，直接耦合会增加启动失败风险。
- 离线运行可以冻结输入、模型、后处理参数和输出，便于论文复现实验。
- 四张稳定帧推理成本低，不需要重新启动 PX4/Gazebo。
- 现有在线 `inspection_analyzer` 继续保留为传统算法预览，不冒充 Final CrackMamba。

不采用：

- 全部 12 张直接汇总：同一巡检点的重复帧会重复计算缺陷。
- ROS2 节点内同步推理：可能阻塞采图循环并引入 Python/CUDA 环境耦合。
- 自动重新飞行：超出本轮低成本闭环范围。

## 架构

新增一个离线编排入口：

```text
scripts/run_inspection_closed_loop.py
```

编排器负责阶段组织、输入输出验证和状态记录；具体算法继续复用现有模块：

```text
稳定帧选择与 PNG 暂存
  -> scripts/run_inspection_closed_loop.py

Final CrackMamba 推理
  -> scripts/predict_crackmamba_direct.py

几何一致性后处理
  -> scripts/postprocess_crack_predictions.py

工程量化
  -> src/core/crack_engineering_quantification.py

三维反投影
  -> scripts/project_crack_masks_to_3d.py

缺陷报告
  -> scripts/generate_bridge_defect_report.py
```

主输出目录：

```text
output/inspection_closed_loop/
├── selected_captures.csv
├── input/
├── raw_predictions/
├── final_predictions/
├── analysis/
│   ├── inspection_analysis_metrics.csv
│   ├── measurements.json
│   └── overlays/
├── projection/
│   ├── crack_points_3d.csv
│   ├── defect_map_3d.json
│   └── projection_summary.json
├── report/
│   ├── bridge_defect_3d_overview.png
│   └── bridge_defect_report.md
└── pipeline_summary.json
```

每次运行覆盖该目录中由闭环生成的文件，不修改采图源目录、Final 模型实验目录或统一评价目录。

## 稳定帧选择

读取 `capture_index.csv` 后执行：

1. 校验 `waypoint_id`、`stamp_ns`、`image_path` 和位姿字段。
2. 仅接受文件存在、RAW 字节数满足 `848 × 480 × 3` 的记录。
3. 按 `waypoint_id` 分组。
4. 每组选择数值最大的 `stamp_ns`，代表到点停留阶段的最后一张有效帧。
5. 按航点编号排序，首轮应得到 `4` 张。
6. 保留原始 `848×480` RGB PNG 供量化和可视化；另按宽高比缩放并使用中性灰填充为 `256×256` 模型输入，命名为 `<waypoint_id>_<stamp_ns>_0000.png`。
7. 把原始位姿和选择理由写入 `selected_captures.csv`。

如果有效巡检点不是 `4` 个，默认停止并报告实际数量；可通过显式参数改变期望数量，但不能静默跳过。

## Final CrackMamba 与几何后处理

使用当前 Final checkpoint：

```text
crackmamba_workspace/nnUNet_results/
Dataset502_SDNETStructureCrackSample/
nnUNetTrainerCrackMambaFinal__nnUNetPlans__2d/
fold_0/checkpoint_best.pth
```

推理在 `uav_vision` 环境中以 CUDA 单进程运行。编排器自身不导入 PyTorch，而是调用受控子进程，从而保持 `.venv` 测试可运行。

后处理使用验证集已经冻结的配置：

```json
{
  "min_area": 8,
  "min_elongation": 2.0,
  "max_fill_ratio": 0.45,
  "max_mean_width": null
}
```

配置来源必须记录为：

```text
output/crackmamba_final_geometry/selection/selected_config.json
```

推理后移除 letterbox 填充，并以最近邻插值将 mask 恢复为原始 `848×480`，避免直接拉伸原图。最终报告必须区分网络原始 mask 和几何后处理 mask。

## 量化与分级

对几何后处理后的四张 mask 计算：

- 面积像素数。
- 加权骨架长度。
- 平均像素宽度。
- 最大像素宽度。
- 连通分量数。

量化前执行操作性质量门：若 mask 前景比例超过图像面积的 `5%`，则标记为 `review_required / excessive_foreground_ratio`。该门槛用于阻止大块桥体、天空边界等明显域外误检进入三维缺陷统计，不作为模型精度指标或工程损伤阈值；原始 mask、量化数据和 overlay 仍全部保留供复核。

本轮不为 PX4 SITL 图片凭空生成毫米结果。只有同时满足以下条件时才输出物理尺度：

- 相机内参或视场参数可追溯。
- 相机到目标平面的距离可由已知 Gazebo 几何确定。
- 成像面与目标平面的姿态适用于平面尺度近似。
- 标定来源和不确定度写入结果。

首轮默认仍输出像素量化，并将物理字段标为 `calibration_required`。损伤等级同样要求有来源的宽度阈值，否则为 `unclassified`。

## 三维反投影

使用选择帧的位姿和最终骨架，将像素射线投影到现有简化桥梁检查平面。

输出必须明确：

- 坐标系为 Gazebo ENU。
- 输入位姿来自 `capture_index.csv`。
- 方法为针孔相机射线与简化平面求交。
- 这是仿真定位原型，不是完成外参标定的真实毫米级定位。

投影失败的像素不写入三维点；若某张图没有有效投影点，该图仍保留量化结果，并在摘要中记录。

## 报告与状态

`pipeline_summary.json` 记录：

- 输入采图数和有效采图数。
- 巡检点数和最终选择帧数。
- 模型 checkpoint、设备和推理耗时。
- 后处理配置路径。
- 有裂缝 mask 数、前景像素数和量化记录数。
- 质量门通过数、待人工复核数和拦截原因。
- 三维点数和缺陷组数。
- 各阶段 `pending/running/completed/failed` 状态。
- 失败阶段和错误信息。

流水线只有所有必需阶段成功后才标记 `completed`。任何阶段失败时保留已有产物、写入失败摘要，并返回非零退出状态。

报告文字统一使用：

```text
PX4/Gazebo 仿真采图
Final CrackMamba 分割
验证集选择的几何后处理
像素级量化
简化平面三维反投影原型
```

不得写成真实外场采图、人工真值精度、毫米级检测或真实工程安全等级。

## 测试与验收

纯算法测试使用临时目录和小型 RGB/RAW 图像，不调用 CUDA：

1. 每个航点只选择最后一张有效帧。
2. 缺失文件、短 RAW、无效时间戳和无效位姿被拒绝。
3. 期望巡检点数量不匹配时停止。
4. 编排器按固定顺序调用注入的阶段函数。
5. 阶段失败时摘要为 `failed` 且后续阶段不执行。
6. 成功时生成完整目录和 `pipeline_summary.json`。
7. 量化结果保持 `calibration_required`，不虚构毫米字段。

实际运行验收使用现有 12 张 PX4 SITL 采图：

- 选择 `4/4` 个巡检点的稳定帧。
- Final CrackMamba 完成 `4/4` 推理。
- 几何后处理完成 `4/4`。
- 生成 `4` 条量化记录。
- 三维投影和缺陷报告成功生成。
- 全量轻量测试通过。
- 不修改 ROS2 飞行行为，因此不要求重新运行 PX4/Gazebo。

## 范围外事项

- 不重新训练模型。
- 不重新启动飞行仿真。
- 不把 CUDA 推理嵌入 ROS2 定时器。
- 不实现真实相机外参标定。
- 不承诺真实毫米精度或正式安全等级。
- 不修改 S 曲线规划。
- 不提交、推送、发布或打包。
