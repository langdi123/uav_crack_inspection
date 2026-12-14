# 从仿真裂缝掩码复算像素尺寸

用一张 Gazebo 仿真采图和一张已生成的二值掩码，复算裂缝的像素长度、宽度和面积。不需要 GPU、ROS 2、PX4 或模型权重。

| Gazebo 原始采图 | 已生成的二值掩码 |
| --- | --- |
| ![仿真桥侧采图](capture.png) | ![二值掩码，白色表示算法保留的像素](mask.png) |

## 运行

在仓库根目录（包含 `requirements.txt`）执行。若已安装项目依赖，可跳过第一条。

```bash
python -m pip install -r requirements.txt
python scripts/run_crack_measurement_demo.py
```

结果在 `output/crack_measurement_demo/`：`measurement.csv`、`measurement.json` 和 `overlay.png`。也可用 `--output-dir` 指定输出位置。

| 指标 | 预期输出 |
| --- | ---: |
| 前景面积 | 2,023 px² |
| 加权骨架长度 | 556.97 px |
| 平均宽度 | 3.63 px |
| 最大估计宽度 | 9.00 px |
| 连通分量 | 8 |

精确参考值见 [expected.json](expected.json)。连通分量是掩码里的连通区域数量，不等于独立裂缝条数。

## 样例来源和边界

- `capture.png` 是项目 Gazebo/PX4 桥侧巡检记录中的一帧（`wp_009_01_47630000000`，848×480）。
- `mask.png` 是该帧的 Final CrackMamba 离线输出经几何筛选和 Gazebo 专用后处理后的掩码。未为此样例重新修图，掩码保留了少量结构边缘响应。
- 本例从已有掩码开始，不重跑模型，也不测分割精度。未提供物理标定，因此毫米字段为空，损伤等级不输出。
