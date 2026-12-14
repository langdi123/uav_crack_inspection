"""Create the complete delivery package for the path-planning supplement."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = (
    PROJECT_ROOT / "output" / "path_planning_supplement_complete_minimal"
)


def read_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def copy_file(source: Path, destination: Path) -> None:
    if not source.is_file():
        raise FileNotFoundError(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def copy_tree_files(
    source_root: Path,
    destination_root: Path,
    patterns: tuple[str, ...],
) -> list[Path]:
    copied: list[Path] = []
    for pattern in patterns:
        for source in sorted(source_root.glob(pattern)):
            if not source.is_file():
                continue
            relative = source.relative_to(source_root)
            destination = destination_root / relative
            copy_file(source, destination)
            copied.append(destination)
    return copied


def write_manifest(output_dir: Path) -> None:
    rows: list[dict[str, object]] = []
    for path in sorted(output_dir.rglob("*")):
        if not path.is_file() or path.name == "manifest.csv":
            continue
        rows.append(
            {
                "relative_path": path.relative_to(output_dir).as_posix(),
                "size_bytes": path.stat().st_size,
            }
        )
    with (output_dir / "manifest.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.DictWriter(
            file, fieldnames=["relative_path", "size_bytes"]
        )
        writer.writeheader()
        writer.writerows(rows)


def build_package(output_dir: Path) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)

    path_source = PROJECT_ROOT / "output" / "path_planning_supplement_basic"
    flight_source = PROJECT_ROOT / "output" / "flight_execution_minimal"
    geometry_source = (
        PROJECT_ROOT / "output" / "geometry_accuracy_calibrated_minimal"
    )
    closed_loop_source = (
        PROJECT_ROOT / "output" / "inspection_closed_loop_supplement_run03"
    )
    comparison_source = (
        PROJECT_ROOT / "output" / "flight_algorithm_comparison"
    )

    copy_tree_files(
        path_source,
        output_dir / "01_path_planning",
        ("*.csv", "*.json", "*.md", "*.png"),
    )
    copy_tree_files(
        flight_source,
        output_dir / "02_flight_execution",
        (
            "*.csv",
            "*.json",
            "*.md",
            "*.png",
            "run_*/flight_summary.json",
            "run_*/flight_trajectory.csv",
            "run_*/launch.log",
        ),
    )
    copy_tree_files(
        geometry_source,
        output_dir / "03_geometry_calibration",
        ("*.csv", "*.json", "*.md", "*.png"),
    )
    copy_tree_files(
        closed_loop_source,
        output_dir / "04_crackmamba_closed_loop",
        (
            "pipeline_summary.json",
            "selected_captures.csv",
            "input/*.png",
            "raw_predictions/*.png",
            "final_predictions/*.png",
            "final_predictions/*.csv",
            "final_predictions/*.json",
            "analysis/*.csv",
            "analysis/*.json",
            "analysis/*.png",
            "analysis/overlays/*.png",
            "analysis/skeletons/*.png",
            "projection/*.csv",
            "projection/*.json",
            "projection/*.png",
            "report/*.md",
            "report/*.png",
        ),
    )
    copy_tree_files(
        comparison_source,
        output_dir / "06_algorithm_flight_comparison",
        (
            "original_astar_waypoints.csv",
            "original_astar_waypoints.json",
            "original_astar_run/flight_summary.json",
            "original_astar_run/flight_trajectory.csv",
            "original_astar_run/launch.log",
            "flight_algorithm_comparison.csv",
            "flight_algorithm_comparison.json",
            "planned_vs_actual_trajectory.png",
            "position_attitude_timeseries.png",
            "model_information.json",
            "metric_definitions.csv",
            "manual_review_workflow.md",
            "reproduction_commands.md",
            "README.md",
        ),
    )

    code_files = (
        "src/config.py",
        "requirements.txt",
        "scripts/run_basic_path_planning_supplement.py",
        "scripts/run_minimal_calibrated_geometry.py",
        "scripts/aggregate_minimal_flight_experiments.py",
        "scripts/run_inspection_closed_loop.py",
        "scripts/export_original_astar_bridge_waypoints.py",
        "scripts/analyze_flight_algorithm_comparison.py",
        "scripts/export_inspection_waypoints_3d.py",
        "scripts/export_uav_inspection_mission_preview.py",
        "scripts/generate_bridge_gazebo_scene.py",
        "scripts/convert_uav_captures_to_png.py",
        "scripts/predict_crackmamba_direct.py",
        "scripts/prepare_crackmamba_evaluation_pack.py",
        "scripts/quantify_final_crack_masks.py",
        "scripts/project_crack_masks_to_3d.py",
        "scripts/generate_bridge_defect_report.py",
        "scripts/check_px4_sitl_env.sh",
        "scripts/check_gazebo_gui_env.sh",
        "scripts/cleanup_gazebo_ros.sh",
        "scripts/package_px4_sitl_demo.py",
        "scripts/setup_crackmamba.sh",
        "scripts/patch_crackmamba_local.py",
        "scripts/prepare_crackmamba_workspace.py",
        "docs/model_crackmamba.md",
    )
    for relative in code_files:
        copy_file(
            PROJECT_ROOT / relative,
            output_dir / "05_code" / relative,
        )

    copy_tree_files(
        PROJECT_ROOT / "src" / "core",
        output_dir / "05_code" / "src" / "core",
        ("*.py",),
    )
    copy_tree_files(
        PROJECT_ROOT / "src" / "mapping",
        output_dir / "05_code" / "src" / "mapping",
        ("*.py",),
    )
    copy_tree_files(
        PROJECT_ROOT / "src" / "evaluation",
        output_dir / "05_code" / "src" / "evaluation",
        ("*.py",),
    )
    copy_tree_files(
        PROJECT_ROOT / "ros2_ws" / "src" / "uav_vision_node",
        output_dir
        / "05_code"
        / "ros2_ws"
        / "src"
        / "uav_vision_node",
        (
            "package.xml",
            "setup.py",
            "setup.cfg",
            "resource/*",
            "launch/*.py",
            "uav_vision_node/*.py",
            "worlds/*.world",
            "models/iris_inspection_camera/*",
            "docs/*.md",
        ),
    )

    relevant_tests = (
        "test_bridge_defect_report.py",
        "test_bridge_obstacles.py",
        "test_crack_3d_projection.py",
        "test_crack_engineering_quantification.py",
        "test_gazebo_bridge_scene.py",
        "test_inspection_analyzer.py",
        "test_inspection_closed_loop.py",
        "test_px4_sitl_package.py",
        "test_ros_project_paths.py",
        "test_route_guidance.py",
        "test_scripts_package_resolution.py",
        "test_simulated_bridge_crack_refinement.py",
        "test_uav_inspection_mission.py",
        "test_waypoint_3d_export.py",
    )
    for filename in relevant_tests:
        copy_file(
            PROJECT_ROOT / "tests" / filename,
            output_dir / "05_code" / "tests" / filename,
        )

    source_scope = """# 源码交付范围

本目录按原需求中的“完整源代码及运行说明”整理项目自有的可运行链路代码，覆盖：

```text
路径规划
-> 桥梁障碍物和检查点任务生成
-> 三维航点导出
-> Gazebo 场景
-> ROS2/PX4 任务执行
-> 动态 Carrot 引导和安全边界
-> 到点采图和分析
-> CrackMamba 推理接口
-> 裂缝量化
-> 三维反投影和缺陷报告
```

## 已包含

- `src/core`：A* 路径规划、传统裂缝检测和工程量化。
- `src/mapping`：桥梁障碍物、三维航点和三维反投影。
- `src/evaluation`：分割指标、几何后处理和仿真裂缝筛选。
- `ros2_ws/src/uav_vision_node`：完整项目自有 ROS2 包、launch、world 和相机模型。
- `scripts`：任务生成、场景生成、飞行检查、CrackMamba 推理接口、闭环处理和报告脚本。
- `tests`：与本次交付链路直接相关的验证代码。

## 未包含

- `third_party/CrackMamba` 第三方仓库。
- CrackMamba checkpoint、训练数据和数据集缓存。
- PX4-Autopilot、ROS2、Gazebo、Micro XRCE-DDS 等外部软件本体。
- Conda/venv、编译目录、缓存、Git 历史和内部工作记录。

CrackMamba 的项目调用接口、模型名称、输入输出、后处理和质量门已经包含；如需实际执行模型推理，还需要由模型所有者提供 checkpoint，并按 `RUNNING_GUIDE.md` 配置路径。
"""
    (output_dir / "05_code" / "SOURCE_CODE_SCOPE.md").write_text(
        source_scope,
        encoding="utf-8",
    )

    running_guide = """# 运行说明

## 1 环境

建议环境：

```text
Windows 11 + WSL2 Ubuntu 22.04
ROS2 Humble
Gazebo Classic 11
PX4 SITL
Micro XRCE-DDS Agent
Python 3.10
```

Python 基础依赖：

```bash
cd /home/<user>/uav_crack_inspection
python3 -m pip install -r requirements.txt
```

ROS2 依赖见 `ros2_ws/src/uav_vision_node/package.xml`。

## 2 生成规划任务和场景

```bash
cd /home/<user>/uav_crack_inspection
python3 scripts/export_inspection_waypoints_3d.py
python3 scripts/generate_bridge_gazebo_scene.py
```

## 3 构建 ROS2 包

```bash
source /opt/ros/humble/setup.bash
cd /home/<user>/uav_crack_inspection/ros2_ws
colcon build --packages-select uav_vision_node --symlink-install
source install/setup.bash
```

## 4 PX4 SITL 运行

```bash
cd /home/<user>/uav_crack_inspection
bash scripts/cleanup_gazebo_ros.sh
export PX4_AUTOPILOT_DIR=/home/<user>/PX4-Autopilot
bash scripts/check_px4_sitl_env.sh
source /opt/ros/humble/setup.bash
source ros2_ws/install/setup.bash
ros2 launch uav_vision_node bridge_px4_sitl.launch.py px4_root:=$PX4_AUTOPILOT_DIR waypoint_json:=/home/<user>/uav_crack_inspection/output/inspection_waypoints_3d.json capture_dir:=/home/<user>/uav_crack_inspection/output/uav_inspection_captures_px4
```

如果 PX4 暂时不可用，可运行：

```bash
ros2 launch uav_vision_node bridge_realtime_flight.launch.py
```

## 5 CrackMamba 闭环

CrackMamba 第三方环境和 checkpoint 不在本源码包内。安装接口脚本已经提供：

```bash
bash scripts/setup_crackmamba.sh
python3 scripts/patch_crackmamba_local.py
python3 scripts/prepare_crackmamba_workspace.py
```

提供 checkpoint 后执行：

```bash
python3 scripts/run_inspection_closed_loop.py --capture-dir output/uav_inspection_captures_px4 --output-dir output/inspection_closed_loop
```

## 6 补充实验复现

```bash
python3 scripts/run_basic_path_planning_supplement.py
python3 scripts/export_original_astar_bridge_waypoints.py
python3 scripts/analyze_flight_algorithm_comparison.py
python3 scripts/run_minimal_calibrated_geometry.py
```

对应原始数据、结果图、运行日志和指标定义位于交付包的 `01` 至 `06` 目录。

## 7 验证

```bash
python3 -m py_compile scripts/*.py src/core/*.py src/mapping/*.py src/evaluation/*.py
source /opt/ros/humble/setup.bash
cd ros2_ws
colcon build --packages-select uav_vision_node --symlink-install
```

注意：碰撞统计为里程计进入桥梁 AABB 的几何事件，不是 Gazebo 接触传感器；`0.10 mm/px` 是合成标定演示，不是实拍相机标定。
"""
    (output_dir / "05_code" / "RUNNING_GUIDE.md").write_text(
        running_guide,
        encoding="utf-8",
    )

    source_files = sorted(
        path.relative_to(output_dir / "05_code").as_posix()
        for path in (output_dir / "05_code").rglob("*")
        if path.is_file()
    )
    source_manifest = "# 源码文件清单\n\n" + "\n".join(
        f"- `{relative}`" for relative in source_files
    ) + "\n"
    (output_dir / "05_code" / "SOURCE_MANIFEST.md").write_text(
        source_manifest,
        encoding="utf-8",
    )
    source_file_count = sum(
        1
        for path in (output_dir / "05_code").rglob("*")
        if path.is_file()
    )

    planning = read_json(path_source / "summary.json")
    flight = read_json(flight_source / "aggregate_summary.json")
    geometry = read_json(geometry_source / "summary.json")
    closed_loop = read_json(closed_loop_source / "pipeline_summary.json")
    comparison = read_json(
        comparison_source / "flight_algorithm_comparison.json"
    )

    result = {
        "scope": "complete_minimal_experiments_with_runtime_source",
        "planning_comparison_methods": len(planning["comparison"]),
        "planning_ablation_groups": len(planning["ablation"]),
        "successful_px4_runs": flight["successful_run_count"],
        "successful_run_statistics": flight["successful_runs"],
        "geometry_cases": 4,
        "geometry_mm_per_pixel": geometry["mm_per_pixel"],
        "geometry_scope": geometry["scope"],
        "closed_loop_status": closed_loop["status"],
        "closed_loop_selected_cases": closed_loop["selected_capture_count"],
        "closed_loop_accepted_masks": closed_loop["stages"]["quantify"][
            "result"
        ]["accepted_mask_cases"],
        "closed_loop_review_required": closed_loop["stages"]["quantify"][
            "result"
        ]["review_required_cases"],
        "closed_loop_defect_groups": closed_loop["stages"]["report"][
            "result"
        ]["defect_count"],
        "closed_loop_projection_points": closed_loop["stages"]["report"][
            "result"
        ]["point_count"],
        "original_astar_actual_flight_completed": comparison["original"][
            "mission_success"
        ],
        "improved_astar_actual_flight_completed": comparison["improved"][
            "mission_success"
        ],
        "flight_comparison_inspection_arrival_rate": comparison["improved"][
            "inspection_arrival_rate"
        ],
        "improved_waypoint_reduction": comparison["improved_reductions"][
            "waypoint_count"
        ],
        "improved_planned_route_reduction": comparison[
            "improved_reductions"
        ]["planned_route_length"],
        "improved_roll_variation_reduction": comparison[
            "improved_reductions"
        ]["cumulative_roll_variation"],
        "improved_pitch_variation_reduction": comparison[
            "improved_reductions"
        ]["cumulative_pitch_variation"],
        "improved_yaw_variation_reduction": comparison[
            "improved_reductions"
        ]["cumulative_yaw_variation"],
        "runtime_source_delivery": "complete_project_owned_runtime_chain",
        "runtime_source_file_count": source_file_count,
        "excluded_model_assets": [
            "third_party/CrackMamba",
            "CrackMamba checkpoints",
            "training datasets",
        ],
    }
    (output_dir / "result_summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    readme = """# 路径规划补充实验最小完整交付

本交付按“每项完成一个可运行实现、保留原始数据和结果”的范围整理，不扩展为多地图、大样本或真实相机标定实验。

## 已完成内容

1. Dijkstra、原始 A*、改进 A* 统一对比。
2. 安全距离、结构距离、转弯代价和路径平滑六组消融。
3. 三轮 PX4/Gazebo 记录，其中两轮由新版记录器完整判定成功。
4. 规划路线偏差、航点到达、漏访、重复访问、安全边界和 AABB 几何碰撞统计。
5. 0.10 mm/px 合成比例标定、绝对误差、相对误差和 0/15/30 度角度修正。
6. 新飞行采图经过 Final CrackMamba、验证集冻结几何后处理、仿真辅助筛选、像素量化、三维投影和缺陷报告。
7. 原始 A* 与改进 A* 均完成同一四点 PX4 实飞任务，并补齐规划轨迹、实际轨迹、位置和姿态时间序列对比。
8. 补齐 CrackMamba 模型信息、指标定义、人工复核流程和复现命令。

## 目录

- `01_path_planning`：算法对比、消融、路径图和原始 CSV。
- `02_flight_execution`：每轮连续轨迹、日志、汇总表和轨迹图。
- `03_geometry_calibration`：合成毫米标定和角度修正。
- `04_crackmamba_closed_loop`：四点采图到 CrackMamba、量化、三维定位和报告的完整输出。
- `05_code`：项目自有完整运行链路源码、ROS2 包、场景、测试和运行说明。
- `06_algorithm_flight_comparison`：原始 A* 与改进 A* 实飞对比、模型说明、指标定义和复现材料。

## 口径

- 规划距离单位为栅格，不直接换算为米。
- 飞行碰撞指标为里程计进入桥梁碰撞 AABB 的事件数，不是 Gazebo 接触传感器。
- 0.10 mm/px 为合成标定演示，不是实拍相机标定。
- CrackMamba 闭环中只有通过质量门的结果进入三维缺陷统计。
- 改进任务的真实优势为航点减少、规划路线略短和累计姿态波动降低；本次单轮任务时间和横向 RMSE 略高，结果原样保留。
- `05_code` 不包含第三方 CrackMamba 仓库、checkpoint 和训练数据；模型调用接口和闭环代码已包含，实际推理需要另行提供模型资源。
"""
    (output_dir / "README.md").write_text(readme, encoding="utf-8")
    write_manifest(output_dir)
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--mirror-dir", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = build_package(args.output_dir.resolve())
    if args.mirror_dir is not None:
        mirror_dir = args.mirror_dir.resolve()
        mirror_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            args.output_dir.resolve(), mirror_dir, dirs_exist_ok=True
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
