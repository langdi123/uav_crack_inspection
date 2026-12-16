"""Create honest, platform-scoped GitHub Release source bundles."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import tarfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CORE_TESTS = frozenset({
    "tests/test_bridge_obstacles.py",
    "tests/test_crack_engineering_quantification.py",
    "tests/test_crack_geometry_postprocessing.py",
    "tests/test_segmentation_model_comparison.py",
    "tests/test_simulated_bridge_crack_refinement.py",
    "tests/test_waypoint_3d_export.py",
})


@dataclass(frozen=True)
class PackageSpec:
    slug: str
    archive_format: str
    title: str
    platform: str
    capabilities: tuple[str, ...]
    limitations: tuple[str, ...]
    selector: Callable[[str], bool]


def tracked_regular_files() -> tuple[str, ...]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
    )
    paths = result.stdout.decode("utf-8").split("\0")
    return tuple(
        path
        for path in paths
        if path and (PROJECT_ROOT / path).is_file()
    )


def current_commit() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=PROJECT_ROOT,
        text=True,
    ).strip()


def full_source(path: str) -> bool:
    return not (
        path.startswith(".github/")
        or path == "AGENTS.md"
        or path == ".gitmodules"
        or path == "tests/test_platform_release_packages.py"  # Needs Git metadata.
    )


def python_core(path: str) -> bool:
    if not full_source(path):
        return False
    if path.startswith("ros2_ws/"):
        return False
    if path.startswith("tests/"):
        return path in CORE_TESTS
    if path.startswith("scripts/") and path.endswith(".sh"):
        return False
    return True


def start_guide(spec: PackageSpec, version: str, px4_msgs_revision: str) -> str:
    capability_lines = "\n".join(
        f"- {item}" for item in spec.capabilities
    )
    limitation_lines = "\n".join(
        f"- {item}" for item in spec.limitations
    )
    demo_script = "scripts/run_crack_measurement_demo.py"
    if spec.slug == "python-core-windows":
        measurement_command = rf".\.venv\Scripts\python.exe {demo_script}"
        quick_start = """```powershell
py -3.10 -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
.\\.venv\\Scripts\\python.exe src/main.py
```"""
        tests = """```powershell
.\\.venv\\Scripts\\python.exe -m pip install pytest
.\\.venv\\Scripts\\python.exe -m pytest tests -q
```"""
    else:
        measurement_command = f".venv/bin/python {demo_script}"
        quick_start = """```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python src/main.py
```"""
        test_dependencies = "pytest" if spec.slug.startswith("python-core-") else "pytest python-docx"
        tests = f"""```bash
.venv/bin/python -m pip install {test_dependencies}
.venv/bin/python -m pytest tests -q
```"""
    platform_note = (
        "请在 WSL2 的 Ubuntu 22.04 终端中执行，不要在 Windows PowerShell 中执行。\n\n"
        if spec.slug == "windows11-wsl2" else ""
    )
    simulation = ""
    if not spec.slug.startswith("python-core-"):
        simulation = f"""
## ROS2 / PX4 仿真

已安装 ROS 2 Humble、colcon 及相关依赖后，从解压目录获取项目锁定的 PX4 消息定义并构建：

```bash
git clone https://github.com/PX4/px4_msgs.git ros2_ws/src/px4_msgs
git -C ros2_ws/src/px4_msgs checkout --detach {px4_msgs_revision}
source /opt/ros/humble/setup.bash
cd ros2_ws
colcon build --packages-up-to uav_vision_node --symlink-install
```

飞行前还需安装 PX4、Gazebo 和 DDS 桥接；见 [PX4 SITL 指南](ros2_ws/src/uav_vision_node/docs/px4_sitl_integration.md)。
"""
    return f"""# {spec.title}

版本：`v{version}`

目标平台：{spec.platform}

## 支持内容

{capability_lines}

## 限制

{limitation_lines}

## 第一次运行

{platform_note}先进入解压后的项目根目录（含 `requirements.txt`），运行基础演示。不需要 ROS2 或模型权重：

{quick_start}

成功后在 `output/` 中可看到 `path_planning_baseline.png`、`path_planning_visualization.html` 和 `crack_detection_baseline.png`。这里的裂缝检测是传统图像处理基线，不是 CrackMamba。

## Reproduce a crack measurement on CPU

From the package root, after installing the requirements above:

```
{measurement_command}
```

Open `output/crack_measurement_demo/` for the CSV, JSON and overlay. This example measures an existing simulation mask in pixels; it does not run model inference or require a GPU. See the [sample and expected results](examples/crack_measurement/README.md).

## 验证包内测试

{tests}
{simulation}
完整说明见 `README.md` 和 `docs/platform_support.md`。PX4、px4_msgs、CrackMamba 权重及大型数据集不随发行包分发。
"""


def manifest(spec: PackageSpec, version: str, commit: str) -> str:
    document = {
        "project": "uav_crack_inspection",
        "version": version,
        "commit": commit,
        "package": spec.slug,
        "platform": spec.platform,
        "capabilities": list(spec.capabilities),
        "limitations": list(spec.limitations),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "license": "Apache-2.0",
    }
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def write_zip(
    archive_path: Path,
    root_name: str,
    paths: tuple[str, ...],
    extras: dict[str, str],
) -> None:
    with zipfile.ZipFile(
        archive_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as archive:
        for relative_path in paths:
            archive.write(
                PROJECT_ROOT / relative_path,
                f"{root_name}/{relative_path}",
            )
        for relative_path, content in extras.items():
            archive.writestr(
                f"{root_name}/{relative_path}",
                content.encode("utf-8"),
            )


def write_tar_gz(
    archive_path: Path,
    root_name: str,
    paths: tuple[str, ...],
    extras: dict[str, str],
) -> None:
    with tarfile.open(archive_path, "w:gz", compresslevel=9) as archive:
        for relative_path in paths:
            archive.add(
                PROJECT_ROOT / relative_path,
                arcname=f"{root_name}/{relative_path}",
                recursive=False,
            )
        for relative_path, content in extras.items():
            payload = content.encode("utf-8")
            info = tarfile.TarInfo(f"{root_name}/{relative_path}")
            info.size = len(payload)
            info.mtime = int(datetime.now(timezone.utc).timestamp())
            archive.addfile(info, io.BytesIO(payload))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def package_specs() -> tuple[PackageSpec, ...]:
    python_capabilities = (
        "Python 路径规划与对比实验",
        "基础裂缝图像处理、量化和报告脚本",
        "项目自动测试与研究文档",
    )
    python_limitations = (
        "不包含 ROS2/PX4/Gazebo 完整仿真环境",
        "不包含模型权重、大型数据集和第三方源码",
    )
    return (
        PackageSpec(
            slug="ubuntu22.04-ros2-humble",
            archive_format="tar.gz",
            title="Ubuntu 22.04 + ROS2 Humble 研究包",
            platform="Ubuntu 22.04 x86_64",
            capabilities=(
                "Python 核心功能",
                "ROS2 Humble 节点和 launch 源码",
                "PX4 SITL、Gazebo Classic 与闭环分析接口",
            ),
            limitations=(
                "需要单独安装 ROS2、PX4、Gazebo 和外部模型依赖",
                "不包含模型权重、大型数据集和第三方源码",
            ),
            selector=full_source,
        ),
        PackageSpec(
            slug="windows11-wsl2",
            archive_format="zip",
            title="Windows 10/11 + WSL2 仿真包",
            platform="Windows 10/11 with WSL2 Ubuntu 22.04 and WSLg",
            capabilities=(
                "在 WSL2 内运行 Python、ROS2、PX4 和 Gazebo 源码",
                "保留与 Ubuntu 环境一致的项目目录和研究流程",
            ),
            limitations=(
                "完整仿真必须在 WSL2 Ubuntu 中运行",
                "不支持从 Windows PowerShell 原生运行 ROS2/PX4/Gazebo",
            ),
            selector=full_source,
        ),
        PackageSpec(
            slug="python-core-windows",
            archive_format="zip",
            title="Windows Python 核心包",
            platform="Windows 10/11 with Python 3.10",
            capabilities=python_capabilities,
            limitations=python_limitations,
            selector=python_core,
        ),
        PackageSpec(
            slug="python-core-linux-macos",
            archive_format="tar.gz",
            title="Linux/macOS Python 核心包",
            platform="Linux or macOS with Python 3.10",
            capabilities=python_capabilities,
            limitations=python_limitations,
            selector=python_core,
        ),
    )


def create_packages(version: str, output_dir: Path) -> tuple[Path, ...]:
    output_dir.mkdir(parents=True, exist_ok=True)
    tracked = tracked_regular_files()
    commit = current_commit()
    px4_msgs_revision = subprocess.check_output(
        ["git", "rev-parse", f"{commit}:ros2_ws/src/px4_msgs"],
        cwd=PROJECT_ROOT,
        text=True,
    ).strip()
    created: list[Path] = []
    for spec in package_specs():
        selected = tuple(path for path in tracked if spec.selector(path))
        root_name = f"uav-crack-inspection-v{version}-{spec.slug}"
        suffix = ".zip" if spec.archive_format == "zip" else ".tar.gz"
        archive_path = output_dir / f"{root_name}{suffix}"
        extras = {
            "START_HERE.md": start_guide(spec, version, px4_msgs_revision),
            "PACKAGE_MANIFEST.json": manifest(spec, version, commit),
        }
        if spec.archive_format == "zip":
            write_zip(archive_path, root_name, selected, extras)
        else:
            write_tar_gz(archive_path, root_name, selected, extras)
        created.append(archive_path)
    checksums_path = output_dir / f"uav-crack-inspection-v{version}-SHA256SUMS.txt"
    checksums_path.write_text(
        "".join(f"{sha256(path)}  {path.name}\n" for path in created),
        encoding="utf-8",
    )
    created.append(checksums_path)
    return tuple(created)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "dist",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    created = create_packages(args.version, args.output_dir.resolve())
    for path in created:
        print(f"{path.name}\t{path.stat().st_size}")


if __name__ == "__main__":
    main()
