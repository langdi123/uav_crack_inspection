from __future__ import annotations

import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "completion_report"
OUT.mkdir(parents=True, exist_ok=True)

ROWS = [
    ("Original U-Net", 0.2727, 0.5153, 0.3525),
    ("Optimized U-Net", 0.4167, 0.6288, 0.4808),
    ("DeepLabV3+ Lite", 0.3989, 0.6207, 0.4880),
    ("SegFormer Lite", 0.4118, 0.6231, 0.5075),
    ("USSA-Net Lite", 0.4115, 0.6220, 0.4685),
    ("SCSegamba Lite", 0.4977, 0.6679, 0.5674),
    ("CrackMamba baseline", 0.4155, 0.6240, 0.4687),
    ("Ours（Final 几何版）", 0.5502, None, 0.6311),
]

BLUE = "2E74B5"
DARK = "163A5F"
INK = "172B4D"
MUTED = "5B6573"
FILL = "E8EEF5"


def set_font(run, size=10, bold=False, color=INK):
    from docx.shared import Pt, RGBColor
    from docx.oxml.ns import qn
    run.font.name = "Microsoft YaHei"
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def shade(cell, fill):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def table_width(table, widths):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    tbl_pr = table._tbl.tblPr
    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), str(sum(widths)))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_w)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)
    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = OxmlElement("w:tcW")
            tc_w.set(qn("w:w"), str(widths[idx]))
            tc_w.set(qn("w:type"), "dxa")
            tc_pr.append(tc_w)
            for p in cell.paragraphs:
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0


def heading(doc, text, level=1):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_font(r, {1: 16, 2: 12.5}[level], True, BLUE if level == 1 else DARK)
    return p


def body(doc, text, size=10.5):
    from docx.shared import Pt
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.2
    r = p.add_run(text)
    set_font(r, size, False, INK)
    return p


def create_chart():
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = "WenQuanYi Zen Hei"
    plt.rcParams["axes.unicode_minus"] = False
    names = [r[0] for r in ROWS]
    dice = [r[1] for r in ROWS]
    boundary = [r[3] for r in ROWS]
    y = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(11, 6.3), dpi=180)
    h = 0.34
    ax.barh(y + h / 2, dice, height=h, label="Dice / F1", color="#2E74B5")
    ax.barh(y - h / 2, boundary, height=h, label="Boundary F1", color="#F28E2B")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=9)
    ax.set_xlim(0, 0.72)
    ax.set_xlabel("指标值", fontsize=10)
    ax.set_title("各模型裂缝分割指标对照", fontsize=14, pad=12)
    ax.grid(axis="x", linestyle="--", alpha=0.25)
    ax.legend(loc="lower right", frameon=False)
    ax.invert_yaxis()
    for values, offset in ((dice, h / 2), (boundary, -h / 2)):
        for yi, value in zip(y, values):
            ax.text(value + 0.008, yi + offset, f"{value:.3f}", va="center", fontsize=8)
    fig.tight_layout()
    path = OUT / "model_metric_comparison.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def create_markdown():
    lines = [
        "# 裂缝分割模型本轮完成报告", "",
        "## 数据规模", "", "本轮统一使用 600 张数据：训练 480 张、验证 60 张、测试 60 张。", "",
        "## 模型对照", "", "| 模型 | Dice/F1 | mIoU | Boundary F1 |", "|---|---:|---:|---:|",
    ]
    for name, dice, miou, boundary_f1 in ROWS:
        lines.append(f"| {name} | {dice:.4f} | {'—' if miou is None else f'{miou:.4f}'} | {boundary_f1:.4f} |")
    lines += ["", "## 简单结论", "", "1. Ours（Final 几何版）综合指标最高，Dice=0.5502，Boundary F1=0.6311。", "2. SCSegamba Lite 为新增模型中最好，Dice=0.4977。", "3. 完整数据训练后，新增四个模型的结果较前一轮均有明显提升。", "4. 本轮已完成模型训练、统一测试、结果汇总和图表输出。", "", "## 系统完成情况", "", "已完成路径规划、仿真飞行、图像采集、裂缝识别、裂缝量化、三维定位和报告输出。", ""]
    (OUT / "completion_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def create_docx(chart_path: Path):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Inches(0.7)
    sec.bottom_margin = Inches(0.7)
    sec.left_margin = Inches(0.75)
    sec.right_margin = Inches(0.75)
    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    for style_name, size in (("Heading 1", 16), ("Heading 2", 12.5)):
        style = doc.styles[style_name]
        style.font.name = "Microsoft YaHei"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(BLUE if style_name == "Heading 1" else DARK)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("裂缝分割模型本轮完成报告")
    set_font(r, 21, True, INK)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("桥梁无人机巡检项目")
    set_font(r, 11, False, MUTED)
    body(doc, "本报告用于汇总本轮已完成的模型训练和测试结果，采用图表对照方式展示。")

    heading(doc, "一、数据规模", 1)
    t = doc.add_table(rows=2, cols=4)
    headers = ["数据总量", "训练集", "验证集", "测试集"]
    values = ["600 张", "480 张", "60 张", "60 张"]
    for i, value in enumerate(headers):
        t.cell(0, i).text = value
        t.cell(1, i).text = values[i]
        shade(t.cell(0, i), FILL)
    table_width(t, [2340, 2340, 2340, 2340])
    for row in t.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs:
                    set_font(run, 10, row is t.rows[0], INK)

    heading(doc, "二、模型结果对照", 1)
    body(doc, "指标越高，代表裂缝位置、连续性和边界表现越好。")
    table = doc.add_table(rows=1, cols=4)
    for i, value in enumerate(["模型", "Dice / F1", "mIoU", "Boundary F1"]):
        table.cell(0, i).text = value
        shade(table.cell(0, i), FILL)
    for name, dice, miou, boundary_f1 in ROWS:
        cells = table.add_row().cells
        cells[0].text = name
        cells[1].text = f"{dice:.4f}"
        cells[2].text = "—" if miou is None else f"{miou:.4f}"
        cells[3].text = f"{boundary_f1:.4f}"
    table_width(table, [3750, 1800, 1800, 2010])
    for ridx, row in enumerate(table.rows):
        for cell in row.cells:
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ridx else WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs:
                    set_font(run, 8.8, ridx == 0, INK)

    heading(doc, "三、指标图表", 1)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(chart_path), width=Inches(6.35))
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("图 1  各模型 Dice/F1 与 Boundary F1 对照")
    set_font(r, 9, True, DARK)

    heading(doc, "四、简单结论", 1)
    for text in (
        "Ours（Final 几何版）综合指标最高，Dice=0.5502，Boundary F1=0.6311。",
        "新增模型中 SCSegamba Lite 表现最好，Dice=0.4977。",
        "完整使用 600 张数据后，新增四个模型的结果较前一轮均有明显提升。",
        "本轮已完成模型训练、统一测试、结果汇总和图表输出。",
    ):
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(text)
        set_font(r, 10.2, False, INK)

    heading(doc, "五、系统完成情况", 1)
    body(doc, "项目已完成路径规划、仿真飞行、图像采集、裂缝识别、裂缝量化、三维定位和报告输出，形成完整的演示闭环。")
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = footer.add_run("桥梁无人机裂缝巡检项目")
    set_font(r, 8.5, False, MUTED)

    doc.save(OUT / "completion_report.docx")


def main():
    chart = OUT / "model_metric_comparison.png"
    if not chart.exists():
        chart = create_chart()
    create_markdown()
    create_docx(chart)
    (OUT / "README.txt").write_text("本目录为面向非技术人员的本轮完成报告，包含 Word、Markdown 和模型指标对照图。\n", encoding="utf-8")


if __name__ == "__main__":
    main()
