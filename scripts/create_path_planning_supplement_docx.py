"""Create the concise Word report for the minimal complete supplement."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


HEADER_FILL = "1F4E78"
ALT_FILL = "EAF2F8"
BORDER_COLOR = "D9D9D9"


def read_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = tc_pr.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        tc_pr.append(shading)
    shading.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=90, start=100, bottom=90, end=100) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin_name, value in (
        ("top", top),
        ("start", start),
        ("bottom", bottom),
        ("end", end),
    ):
        node = tc_mar.find(qn(f"w:{margin_name}"))
        if node is None:
            node = OxmlElement(f"w:{margin_name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_borders(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = borders.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), "5")
        node.set(qn("w:color"), BORDER_COLOR)


def set_run_font(run, east_asia: str, ascii_name: str, size: float) -> None:
    run.font.name = ascii_name
    run.font.size = Pt(size)
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), east_asia)
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), ascii_name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), ascii_name)


def suppress_paragraph_borders(paragraph) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    existing = p_pr.find(qn("w:pBdr"))
    if existing is not None:
        p_pr.remove(existing)
    borders = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right", "between", "bar"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:val"), "nil")
        borders.append(node)
    p_pr.append(borders)


def style_document(document: Document) -> None:
    section = document.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.62)
    section.bottom_margin = Inches(0.62)
    section.left_margin = Inches(0.68)
    section.right_margin = Inches(0.68)

    normal = document.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.15

    title = document.styles["Title"]
    title.font.name = "Arial"
    title.font.size = Pt(20)
    title.font.bold = True
    title.font.color.rgb = RGBColor(0, 0, 0)
    title._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    title_p_pr = title._element.get_or_add_pPr()
    title_border = title_p_pr.find(qn("w:pBdr"))
    if title_border is not None:
        title_p_pr.remove(title_border)

    for name, size in (("Heading 1", 15), ("Heading 2", 12)):
        style = document.styles[name]
        style.font.name = "Arial"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(0, 0, 0)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.paragraph_format.space_before = Pt(10)
        style.paragraph_format.space_after = Pt(5)
        style.paragraph_format.keep_with_next = True


def add_table(
    document: Document,
    headers: list[str],
    rows: list[list[str]],
    widths: list[float] | None = None,
    font_size: float = 9.0,
) -> None:
    table = document.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    header_row = table.rows[0]
    header_row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for index, text in enumerate(headers):
        cell = header_row.cells[index]
        cell.text = text
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, HEADER_FILL)
        set_cell_margins(cell)
        set_cell_borders(cell)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in paragraph.runs:
            set_run_font(run, "Microsoft YaHei", "Arial", font_size)
            run.font.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
        if widths:
            cell.width = Inches(widths[index])
    for row_index, values in enumerate(rows):
        cells = table.add_row().cells
        for column_index, text in enumerate(values):
            cell = cells[column_index]
            cell.text = str(text)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell)
            set_cell_borders(cell)
            if row_index % 2 == 1:
                set_cell_shading(cell, ALT_FILL)
            paragraph = cell.paragraphs[0]
            paragraph.alignment = (
                WD_ALIGN_PARAGRAPH.LEFT
                if column_index == 0 and len(str(text)) > 8
                else WD_ALIGN_PARAGRAPH.CENTER
            )
            for run in paragraph.runs:
                set_run_font(run, "Microsoft YaHei", "Arial", font_size)
            if widths:
                cell.width = Inches(widths[column_index])
    document.add_paragraph().paragraph_format.space_after = Pt(1)


def add_caption(document: Document, text: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(6)
    run = paragraph.add_run(text)
    set_run_font(run, "Microsoft YaHei", "Arial", 9)


def add_image(document: Document, path: Path, width: float, caption: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = True
    paragraph.add_run().add_picture(str(path), width=Inches(width))
    add_caption(document, caption)


def add_page_break(document: Document) -> None:
    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def fmt_float(value: str | float, digits: int = 3) -> str:
    return f"{float(value):.{digits}f}"


def build_report(repo_root: Path, output_path: Path) -> None:
    package = repo_root / "output" / "path_planning_supplement_complete_minimal"
    planning_rows = read_csv(
        package / "01_path_planning" / "algorithm_comparison.csv"
    )
    ablation_rows = read_csv(package / "01_path_planning" / "ablation.csv")
    flight_rows = read_csv(
        package / "02_flight_execution" / "flight_run_comparison.csv"
    )
    flight_summary = read_json(
        package / "02_flight_execution" / "aggregate_summary.json"
    )
    geometry_rows = read_csv(
        package / "03_geometry_calibration" / "calibrated_geometry.csv"
    )
    angle_rows = read_csv(
        package / "03_geometry_calibration" / "view_angle_correction.csv"
    )
    closed_loop = read_json(
        package / "04_crackmamba_closed_loop" / "pipeline_summary.json"
    )
    comparison_rows = read_csv(
        package
        / "06_algorithm_flight_comparison"
        / "flight_algorithm_comparison.csv"
    )
    comparison_summary = read_json(
        package
        / "06_algorithm_flight_comparison"
        / "flight_algorithm_comparison.json"
    )
    model_information = read_json(
        package / "06_algorithm_flight_comparison" / "model_information.json"
    )
    metric_rows = read_csv(
        package / "06_algorithm_flight_comparison" / "metric_definitions.csv"
    )

    document = Document()
    style_document(document)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.add_run("路径规划补充实验最小完整结果")
    suppress_paragraph_borders(title)
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle_run = subtitle.add_run("无人机桥梁裂缝巡检系统")
    set_run_font(subtitle_run, "Microsoft YaHei", "Arial", 11)
    subtitle_run.font.bold = True

    intro = document.add_paragraph()
    intro.add_run(
        "本轮按每项均完成一个可运行实现的范围补齐路径规划、消融、PX4 飞行重复性、"
        "裂缝几何标定和 CrackMamba 端到端闭环。现有结果已形成代码、原始数据、图表和可复现输出。"
    )

    document.add_heading("完成情况", level=1)
    add_table(
        document,
        ["任务", "最小实现", "结果"],
        [
            ["算法对比", "Dijkstra 原始 A* 改进 A*", "3 种方法已完成"],
            ["模块消融", "安全 结构距离 转弯代价 平滑", "6 组已完成"],
            ["飞行重复性", "PX4 Gazebo 连续轨迹记录", "2 轮完整成功"],
            ["算法实飞对比", "原始 A* 与改进 A* 同任务 PX4 飞行", "2 种方法均完成"],
            ["几何标定", "0.10 mm/px 合成尺度与角度修正", "4 个几何样例"],
            ["视觉闭环", "Final CrackMamba 到三维报告", "4 点采图全链路完成"],
            ["源码交付", "规划 飞行 采图 推理 量化 三维定位", "项目自有运行链路已整理"],
        ],
        widths=[1.25, 3.45, 2.25],
    )
    note = document.add_paragraph()
    note.add_run(
        "说明：本次只完成每项最基础的数据补全，不扩展多地图、大样本训练或真实相机标定。"
    )

    add_page_break(document)
    document.add_heading("路径规划算法对比", level=1)
    add_table(
        document,
        ["方法", "长度 格", "时间 ms", "展开节点", "净距 格", "转向", "累计转角"],
        [
            [
                row["method"],
                fmt_float(row["path_length_cells"]),
                fmt_float(row["planning_time_ms_mean"]),
                row["expanded_nodes"],
                fmt_float(row["minimum_obstacle_clearance_cells"]),
                row["turn_count"],
                fmt_float(row["cumulative_turn_angle_deg"]),
            ]
            for row in planning_rows
        ],
        widths=[1.05, 0.82, 0.82, 0.9, 0.72, 0.62, 0.92],
        font_size=8.6,
    )
    document.add_paragraph(
        "改进 A* 的路径长度为 350.127 格，最小净距提高到 2 格；其搜索状态包含入射方向，"
        "并同时应用安全距离、结构距离、转弯代价和路径平滑。"
    )
    add_image(
        document,
        package / "01_path_planning" / "algorithm_comparison.png",
        6.45,
        "图 1  三种路径规划方法对比",
    )

    add_page_break(document)
    document.add_heading("改进模块消融", level=1)
    add_table(
        document,
        ["组别", "长度 格", "时间 ms", "净距 格", "转向", "累计转角"],
        [
            [
                row["method"],
                fmt_float(row["path_length_cells"]),
                fmt_float(row["planning_time_ms_mean"]),
                fmt_float(row["minimum_obstacle_clearance_cells"]),
                row["turn_count"],
                fmt_float(row["cumulative_turn_angle_deg"]),
            ]
            for row in ablation_rows
        ],
        widths=[2.15, 0.9, 0.9, 0.82, 0.7, 1.0],
        font_size=8.7,
    )
    document.add_paragraph(
        "单独加入转弯代价后，转向次数由 62 次降至 16 次；完整方法加平滑后为 15 次，"
        "同时保持 2 格最小安全净距。"
    )
    add_image(
        document,
        package / "01_path_planning" / "ablation.png",
        6.45,
        "图 2  安全距离 结构距离 转弯代价和平滑消融",
    )

    add_page_break(document)
    document.add_heading("PX4 飞行执行与重复性", level=1)
    add_table(
        document,
        ["轮次", "状态", "巡检到达", "漏访", "重复", "安全触发", "AABB 碰撞", "RMSE m"],
        [
            [
                row["run_id"],
                row["status"],
                f"{float(row['inspection_arrival_rate']):.0%}",
                row["missed_inspection_count"],
                row["repeated_inspection_visit_count"],
                row["safety_boundary_trigger_count"],
                row["geometry_collision_event_count"],
                fmt_float(row["rmse_cross_track_error_m"]),
            ]
            for row in flight_rows
        ],
        widths=[0.62, 0.85, 0.78, 0.55, 0.55, 0.72, 0.78, 0.68],
        font_size=8.1,
    )
    successful = flight_summary["successful_runs"]
    document.add_paragraph(
        f"正式重复性统计采用 run_02 和 run_03：平均任务时间 "
        f"{successful['mean_duration_s']:.3f} s，平均轨迹 RMSE "
        f"{successful['mean_rmse_cross_track_error_m']:.3f} m，巡检点到达率 100%，"
        "漏访 0、重复访问 0、安全边界触发 0、AABB 几何碰撞事件 0。"
    )
    document.add_paragraph(
        "run_01 飞行日志显示已落地，但旧记录器未识别 armed 且最后人工停止，因此不作为完整成功样本。"
    )
    add_image(
        document,
        package / "02_flight_execution" / "flight_trajectory_comparison.png",
        6.45,
        "图 3  三轮实际轨迹与规划路线偏差",
    )

    add_page_break(document)
    document.add_heading("原始 A* 与改进 A* 动态对比", level=1)
    add_table(
        document,
        ["方法", "航点", "规划长度 m", "时间 s", "RMSE m", "滚转波动", "俯仰波动", "偏航波动"],
        [
            [
                row["method"],
                row["waypoint_count"],
                fmt_float(row["planned_route_length_m"]),
                fmt_float(row["duration_s"]),
                fmt_float(row["rmse_cross_track_error_m"]),
                fmt_float(row["cumulative_roll_variation_deg"], 1),
                fmt_float(row["cumulative_pitch_variation_deg"], 1),
                fmt_float(row["cumulative_yaw_variation_deg"], 1),
            ]
            for row in comparison_rows
        ],
        widths=[1.08, 0.52, 0.82, 0.72, 0.68, 0.85, 0.85, 0.85],
        font_size=7.8,
    )
    reductions = comparison_summary["improved_reductions"]
    tradeoff = comparison_summary["tracking_tradeoff"]
    document.add_paragraph(
        f"两种方法均完成相同 4 个巡检点，漏访、重复访问、安全边界触发和 AABB 几何碰撞事件均为 0。"
        f"改进任务将航点数减少 {reductions['waypoint_count']:.1%}，规划路线缩短 "
        f"{reductions['planned_route_length']:.2%}，累计滚转、俯仰和偏航波动分别降低 "
        f"{reductions['cumulative_roll_variation']:.1%}、{reductions['cumulative_pitch_variation']:.1%} "
        f"和 {reductions['cumulative_yaw_variation']:.1%}。"
    )
    document.add_paragraph(
        f"本次单轮中改进任务时间增加 {tradeoff['duration_change_s']:.3f} s，横向 RMSE 增加 "
        f"{tradeoff['rmse_change_m']:.3f} m，说明动态跟踪参数仍有优化空间，不作全面优于原始 A* 的表述。"
    )
    add_image(
        document,
        package / "06_algorithm_flight_comparison" / "planned_vs_actual_trajectory.png",
        6.45,
        "图 4  原始 A* 与改进 A* 规划路线和实际轨迹",
    )

    add_page_break(document)
    document.add_heading("位置姿态时间序列与指标定义", level=1)
    add_image(
        document,
        package / "06_algorithm_flight_comparison" / "position_attitude_timeseries.png",
        6.45,
        "图 5  两种任务的位置和姿态时间序列",
    )
    add_table(
        document,
        ["指标", "定义", "单位"],
        [[row["metric"], row["definition"], row["unit"]] for row in metric_rows],
        widths=[1.35, 4.65, 0.75],
        font_size=8.2,
    )

    add_page_break(document)
    document.add_heading("裂缝几何标定与角度修正", level=1)
    add_table(
        document,
        ["样例", "参考长度 mm", "估计长度 mm", "绝对误差 mm", "相对误差", "最大宽度 mm", "等级"],
        [
            [
                row["case_id"],
                fmt_float(row["reference_length_mm"], 3),
                fmt_float(row["estimated_length_mm"], 3),
                fmt_float(row["absolute_error_length_mm"], 3),
                f"{float(row['relative_error_length']):.2%}",
                fmt_float(row["estimated_maximum_width_mm"], 3),
                row["damage_grade"],
            ]
            for row in geometry_rows
        ],
        widths=[1.35, 0.9, 0.9, 0.88, 0.72, 0.88, 0.65],
        font_size=8.2,
    )
    document.add_heading("拍摄角度修正", level=2)
    add_table(
        document,
        ["角度", "参考长度 mm", "表观长度 mm", "修正长度 mm", "绝对误差 mm"],
        [
            [
                f"{float(row['angle_deg']):.0f}°",
                fmt_float(row["reference_length_mm"]),
                fmt_float(row["apparent_length_mm"]),
                fmt_float(row["corrected_length_mm"]),
                fmt_float(row["absolute_error_mm"]),
            ]
            for row in angle_rows
        ],
        widths=[0.8, 1.35, 1.35, 1.35, 1.35],
    )
    document.add_paragraph(
        "比例固定为 0.10 mm/px。60×5 和 40×3 矩形的长度相对误差分别为 8.33% 和 7.50%。"
        "该标定只用于合成计算能力演示，不能替代真实相机标定或工程规范阈值。"
    )

    add_page_break(document)
    document.add_heading("Final CrackMamba 端到端闭环", level=1)
    infer = closed_loop["stages"]["infer"]["result"]
    quantify = closed_loop["stages"]["quantify"]["result"]
    projection = closed_loop["stages"]["project"]["result"]
    add_table(
        document,
        ["环节", "实现", "结果"],
        [
            ["采图选择", "每个巡检点选择最后一张有效帧", "4 点 4 张"],
            ["分割", "Final CrackMamba CUDA", f"{infer['cases']} 张完成"],
            ["后处理", "验证集冻结几何规则和仿真辅助筛选", "4 张完成"],
            ["质量门", "前景比例和骨架长度", f"通过 {quantify['accepted_mask_cases']} 复核 {quantify['review_required_cases']}"],
            ["三维定位", "相机位姿反投影", f"{projection['capture_count']} 组 {projection['point_count']} 点"],
            ["报告", "缺陷图和 Markdown 报告", "已生成"],
        ],
        widths=[1.0, 3.55, 2.2],
    )
    document.add_heading("模型和质量门信息", level=2)
    quality_gate = model_information["quality_gate"]
    add_table(
        document,
        ["项目", "配置"],
        [
            ["模型", model_information["model"]],
            ["训练器", model_information["trainer"]],
            ["输入", model_information["input"]],
            ["输出", model_information["output"]],
            ["后处理", model_information["postprocessing"]],
            [
                "质量门",
                f"前景比例 <= {quality_gate['max_foreground_ratio']:.2f}；归一化骨架长度 "
                f"{quality_gate['min_normalized_skeleton_length']:.2f} 至 "
                f"{quality_gate['max_normalized_skeleton_length']:.2f}",
            ],
        ],
        widths=[1.15, 5.6],
        font_size=8.2,
    )

    add_page_break(document)
    add_image(
        document,
        package / "04_crackmamba_closed_loop" / "analysis" / "inspection_demo_contact_sheet.png",
        6.45,
        "图 6  新飞行采图的原图 分割叠加和掩码",
    )

    add_page_break(document)
    document.add_heading("三维投影和交付位置", level=1)
    add_image(
        document,
        package / "04_crackmamba_closed_loop" / "report" / "bridge_defect_3d_overview.png",
        6.15,
        "图 7  通过质量门结果的三维缺陷投影",
    )
    add_table(
        document,
        ["内容", "Windows 位置"],
        [
            ["完整交付包", r"C:\Users\gty\Desktop\路径规划补充实验_最小完整交付"],
            ["结果文档", r"C:\Users\gty\Desktop\路径规划补充实验_最小完整结果.docx"],
            ["WSL 项目", r"\\wsl.localhost\Ubuntu-22.04\home\gty\Projects\uav_crack_inspection"],
        ],
        widths=[1.25, 5.6],
        font_size=8.8,
    )

    add_page_break(document)
    document.add_heading("人工复核和复现材料", level=1)
    add_table(
        document,
        ["步骤", "最小复核内容"],
        [
            ["1", "核对原图、模型掩码和叠加图是否对应同一采图"],
            ["2", "排除梁板边缘、支撑、阴影和孔洞等结构性误检"],
            ["3", "检查前景比例和归一化骨架长度是否通过质量门"],
            ["4", "通过项进入量化和三维投影，待复核项保留但不计入正式缺陷"],
        ],
        widths=[0.65, 6.1],
        font_size=8.8,
    )
    add_table(
        document,
        ["材料", "交付包位置"],
        [
            ["原始 A* 航点与实飞记录", r"06_algorithm_flight_comparison\original_astar_*"],
            ["算法实飞对比数据和图片", r"06_algorithm_flight_comparison\flight_algorithm_comparison.*"],
            ["指标定义", r"06_algorithm_flight_comparison\metric_definitions.csv"],
            ["人工复核流程", r"06_algorithm_flight_comparison\manual_review_workflow.md"],
            ["复现命令", r"06_algorithm_flight_comparison\reproduction_commands.md"],
            ["完整运行源码", r"05_code\（80 个源码与说明文件）"],
            ["源码运行说明", r"05_code\RUNNING_GUIDE.md"],
            ["源码交付边界", r"05_code\SOURCE_CODE_SCOPE.md"],
        ],
        widths=[2.15, 4.6],
        font_size=8.4,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document.save(output_path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--package-copy", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    build_report(args.repo_root.resolve(), args.output.resolve())
    if args.package_copy is not None:
        args.package_copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.output, args.package_copy)
    print(args.output.resolve())


if __name__ == "__main__":
    main()
