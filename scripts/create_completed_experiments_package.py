from __future__ import annotations

import argparse
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


BLUE = "2E74B5"
DARK_BLUE = "1F4D78"
HEADER_FILL = "E8EEF5"
LIGHT_FILL = "F4F6F9"
INK = "172B4D"
MUTED = "5B6573"


def set_run_font(run, size=10, bold=False, color=None):
    run.font.name = "Microsoft YaHei"
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths, indent=120):
    tbl_pr = table._tbl.tblPr
    total = sum(widths)
    for tag, attrs in (("tblW", {"w:w": str(total), "w:type": "dxa"}),
                       ("tblInd", {"w:w": str(indent), "w:type": "dxa"}),
                       ("tblLayout", {"w:type": "fixed"})):
        node = tbl_pr.find(qn(f"w:{tag}"))
        if node is None:
            node = OxmlElement(f"w:{tag}")
            tbl_pr.append(node)
        for key, value in attrs.items():
            node.set(qn(key), value)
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
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths[idx]))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def add_heading(doc, text, level=1):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, size={1: 16, 2: 13, 3: 11.5}[level], bold=True,
                 color=BLUE if level < 3 else DARK_BLUE)
    return p


def add_body(doc, text, size=10.5):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.25
    r = p.add_run(text)
    set_run_font(r, size=size, color=INK)
    return p


def add_note(doc, text):
    table = doc.add_table(rows=1, cols=1)
    set_table_geometry(table, [9360])
    cell = table.cell(0, 0)
    set_cell_shading(cell, LIGHT_FILL)
    p = cell.paragraphs[0]
    r = p.add_run(text)
    set_run_font(r, size=9.2, color=MUTED)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def add_table(doc, headers, rows, widths, font_size=8.0):
    table = doc.add_table(rows=1, cols=len(headers))
    for idx, value in enumerate(headers):
        table.rows[0].cells[idx].text = str(value)
    for row_data in rows:
        cells = table.add_row().cells
        for idx, value in enumerate(row_data):
            cells[idx].text = str(value)
    set_table_geometry(table, widths)
    for row_idx, row in enumerate(table.rows):
        for cell in row.cells:
            if row_idx == 0:
                set_cell_shading(cell, HEADER_FILL)
            for p in cell.paragraphs:
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                for run in p.runs:
                    set_run_font(run, size=font_size, bold=row_idx == 0, color=INK)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run(text)
    set_run_font(r, size=9.5, bold=True, color=DARK_BLUE)


def write_markdown(out_dir):
    lines = [
        "# 已完成实验表格与理论支持", "",
        "## 结果口径", "",
        "本材料只收录已经完成并生成统一结果的实验。评价对象为固定 60 张测试图，标签为人工抽查后的 AI 修订弱标签，当前 `verified_cases=0`，因此结果用于项目阶段性验证和答辩材料，不表述为人工真值下的正式科研精度。", "",
        "## 一、已完成模型对比", "",
        "| Method | Backbone | Normalization / Config | F1 / Dice | mIoU | Precision | Recall | clDice | Boundary F1 |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        "| Original U-Net | CNN | BN / 原始受控基线 | 0.2727 | 0.5153 | 0.1905 | 0.7598 | 0.3288 | 0.3525 |",
        "| Optimized U-Net | CNN | GN + 验证集阈值 | 0.4167 | 0.6288 | 0.4089 | 0.4719 | 0.4738 | 0.4808 |",
        "| CrackMamba baseline | Mamba | 原始受控配置 | 0.4155 | 0.6240 | 0.3559 | 0.5526 | 0.4654 | 0.4687 |",
        "| Ours（Final 几何版） | CrackMamba + 几何后处理 | Final + 验证集冻结规则 | 0.5502 | —* | 0.5355 | 0.6123 | 0.5970 | 0.6311 |",
        "", "`*` Final 几何版当前导出文件提供 `IoU=0.4050`，未单独导出 mean IoU，因此不将 IoU 冒充 mIoU。", "",
        "## 二、已完成 CrackMamba 受控消融", "",
        "| Method | Topology | Boundary | Geometry | F1 | mIoU | clDice | Boundary F1 | Connectivity / Completeness |",
        "| --- | :---: | :---: | :---: | ---: | ---: | ---: | ---: | ---: |",
        "| A0 基础 Mamba | × | × | × | 0.4155 | 0.6240 | 0.4654 | 0.4687 | 0.5218 |",
        "| A1 Mamba + 拓扑 | √ | × | × | 0.4033 | 0.6158 | 0.4672 | 0.4495 | 0.5174 |",
        "| A2 Mamba + 边界 | × | √ | × | 0.3757 | 0.6008 | 0.3883 | 0.4416 | 0.4781 |",
        "| 联合约束已完成版 | √ | √ | × | 0.4256 | 0.6307 | 0.4704 | 0.4853 | 0.5371 |",
        "", "联合约束结果使用验证集选阈值；这里只展示现有结果，不宣称 A0–A7 八组正式矩阵已经全部完成。", "",
        "## 三、Final CrackMamba 演进", "",
        "| 阶段 | Dice | IoU | Precision | Recall | clDice | Boundary F1 | Connectivity |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        "| Final 原始 | 0.4978 | 0.3507 | 0.4373 | 0.6437 | 0.5647 | 0.5736 | 0.1786 |",
        "| Final 阈值优化 | 0.5030 | 0.3565 | 0.4870 | 0.5738 | 0.5557 | 0.5760 | 0.2066 |",
        "| Final 几何版 | 0.5502 | 0.4050 | 0.5355 | 0.6123 | 0.5970 | 0.6311 | 0.4433 |",
        "", "## 四、理论支持", "",
        "### 1. U-Net 编解码结构", "U-Net 通过编码器提取语义特征、解码器恢复空间分辨率，并使用跳跃连接保留裂缝边缘和细节，是像素级裂缝分割的经典基线。", "",
        "### 2. CrackMamba 与状态空间建模", "Mamba 类模型使用选择性状态空间机制建模长距离依赖。对细长、断续、低对比裂缝而言，长距离上下文有助于判断局部暗线是否属于同一裂缝结构。", "",
        "### 3. 拓扑连续性约束", "裂缝不仅要求像素重合，还要求中心线连续。soft-clDice 通过预测掩码与参考掩码的软骨架一致性约束，减少断裂和碎片化。", "",
        "### 4. 容差边界约束", "本项目在全分辨率输出上增加两像素容差的 soft Boundary F1，允许弱标签边界存在轻微偏移，同时约束裂缝外轮廓。当前组合损失为原始 Dice+CE、`0.2 × soft-clDice` 和 `0.1 × soft Boundary F1`。", "",
        "### 5. 几何一致性后处理", "模型输出之后，根据连通域面积、细长程度和填充率筛除明显的圆孔、阴影和结构边缘误检。参数只由独立验证集选择，测试集不参与选参，因此该结果应称为验证集选择的几何后处理，不能称为网络原始输出。", "",
        "### 6. 工程闭环理论", "系统将结构感知规划、三维航点、PX4/Gazebo 执行、相机采图、分割、骨架量化和相机模型反投影连接到统一坐标体系，形成从任务生成到缺陷报告的原型闭环。", "",
        "理论参考：Ronneberger et al., U-Net, MICCAI 2015；Gu and Dao, Mamba: Linear-Time Sequence Modeling with Selective State Spaces, 2023；Shit et al., clDice, CVPR 2021。边界项、几何筛选和闭环编排为本项目当前实现的工程组合。", "",
        "## 五、当前边界", "", "- 数据标签仍是弱标签，不能写成像素级人工真值。", "- 当前没有相机标定，长度和宽度只能作为像素级或仿真演示量化。", "- DeepLabV3+、SegFormer、USSA-Net、SCSegamba 未训练。", "- A3、A5、A6、A7 及完整 A0–A7 正式矩阵未完成。", "- 未新增真机外场实验，也未新增模型结构开发。", "",
        "## 六、图片", "", "1. `01_controlled_ablation.png`：受控消融对比。", "2. `02_crackmamba_evolution.png`：CrackMamba 版本演进。", "3. `03_final_threshold_selection.png`：Final 验证集阈值选择。", "4. `04_qualitative_best_case.png`：典型样例定性结果。", "",
    ]
    (out_dir / "completed_experiments_tables_and_theory.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_docx(out_dir, image_dir):
    doc = Document()
    section = doc.sections[0]
    for attr in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(section, attr, Inches(0.75))
    section.header_distance = Inches(0.35)
    section.footer_distance = Inches(0.35)
    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25
    for style_name, size, color, before, after in (("Heading 1", 16, BLUE, 18, 10), ("Heading 2", 13, BLUE, 14, 7), ("Heading 3", 11.5, DARK_BLUE, 10, 5)):
        style = doc.styles[style_name]
        style.font.name = "Microsoft YaHei"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("已完成实验表格与理论支持汇总")
    set_run_font(r, size=20, bold=True, color=INK)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("无人机桥梁裂缝巡检 · CrackMamba 实验整理")
    set_run_font(r, size=11, color=MUTED)
    add_note(doc, "交付边界：本材料只整理已经完成、已经生成统一结果的实验；未完成模型、未完成消融和新增技术开发不纳入本轮交付。")
    add_heading(doc, "一、已完成模型对比", 1)
    add_body(doc, "表中所有结果均来自固定 60 张测试图的统一评价。标签为人工抽查后的 AI 修订弱标签，当前 verified_cases=0，因此这些数据用于项目阶段性验证和答辩材料，不表述为人工真值下的正式科研精度。")
    add_table(doc, ["Method", "Backbone", "Normalization / Config", "F1 / Dice", "mIoU", "Precision", "Recall", "clDice", "Boundary F1"], [
        ["Original U-Net", "CNN", "BN / 原始受控基线", "0.2727", "0.5153", "0.1905", "0.7598", "0.3288", "0.3525"],
        ["Optimized U-Net", "CNN", "GN + 验证集阈值", "0.4167", "0.6288", "0.4089", "0.4719", "0.4738", "0.4808"],
        ["CrackMamba baseline", "Mamba", "原始受控配置", "0.4155", "0.6240", "0.3559", "0.5526", "0.4654", "0.4687"],
        ["Ours（Final 几何版）", "CrackMamba + 几何后处理", "Final + 验证集冻结规则", "0.5502", "—*", "0.5355", "0.6123", "0.5970", "0.6311"],
    ], [1650, 1150, 1800, 760, 760, 900, 760, 850, 730], 7.8)
    add_body(doc, "* Final 几何版当前导出文件提供 IoU=0.4050，未单独导出 mean IoU，因此不将 IoU 冒充 mIoU。", 9.2)
    add_heading(doc, "二、已完成 CrackMamba 受控消融", 1)
    add_body(doc, "该表沿用客户文档中的 Topology、Boundary、Geometry 三列。当前只列已经完成的组合；联合约束行包含验证集阈值选择，不代表 A0–A7 八组正式矩阵已经全部完成。")
    add_table(doc, ["Method", "Topology", "Boundary", "Geometry", "F1", "mIoU", "clDice", "Boundary F1", "Connectivity / Completeness"], [
        ["A0 基础 Mamba", "×", "×", "×", "0.4155", "0.6240", "0.4654", "0.4687", "0.5218"],
        ["A1 Mamba + 拓扑", "√", "×", "×", "0.4033", "0.6158", "0.4672", "0.4495", "0.5174"],
        ["A2 Mamba + 边界", "×", "√", "×", "0.3757", "0.6008", "0.3883", "0.4416", "0.4781"],
        ["联合约束已完成版", "√", "√", "×", "0.4256", "0.6307", "0.4704", "0.4853", "0.5371"],
    ], [1850, 750, 750, 750, 760, 760, 850, 950, 1940], 7.8)
    add_heading(doc, "三、Final CrackMamba 演进", 1)
    add_table(doc, ["阶段", "Dice", "IoU", "Precision", "Recall", "clDice", "Boundary F1", "Connectivity"], [
        ["Final 原始", "0.4978", "0.3507", "0.4373", "0.6437", "0.5647", "0.5736", "0.1786"],
        ["Final 阈值优化", "0.5030", "0.3565", "0.4870", "0.5738", "0.5557", "0.5760", "0.2066"],
        ["Final 几何版", "0.5502", "0.4050", "0.5355", "0.6123", "0.5970", "0.6311", "0.4433"],
    ], [2100, 1000, 1000, 1100, 1000, 1100, 1250, 810], 8.4)
    add_heading(doc, "四、理论支持", 1)
    for title, body in (("1. U-Net 编解码结构", "U-Net 通过编码器提取语义特征、解码器恢复空间分辨率，并使用跳跃连接保留裂缝边缘和细节，是像素级裂缝分割的经典基线。"), ("2. CrackMamba 与状态空间建模", "Mamba 类模型使用选择性状态空间机制建模长距离依赖。对于细长、断续、低对比裂缝，长距离上下文有助于判断局部暗线是否属于同一裂缝结构。"), ("3. 拓扑连续性约束", "裂缝分割不仅要求像素重合，还要求中心线连续。soft-clDice 通过预测掩码与参考掩码的软骨架一致性约束，减少断裂和碎片化。"), ("4. 容差边界约束", "本项目在全分辨率输出上增加两像素容差的 soft Boundary F1，允许弱标签边界存在轻微偏移，同时约束裂缝外轮廓。当前组合损失为原始 Dice+CE、0.2 × soft-clDice 和 0.1 × soft Boundary F1。"), ("5. 几何一致性后处理", "模型输出之后，根据连通域面积、细长程度和填充率筛除明显的圆孔、阴影和结构边缘误检。参数只由独立验证集选择，测试集不参与选参，因此该结果应称为验证集选择的几何后处理，不能称为网络原始输出。"), ("6. 工程闭环理论", "系统将结构感知规划、三维航点、PX4/Gazebo 执行、相机采图、分割、骨架量化和相机模型反投影连接到统一坐标体系，形成从任务生成到缺陷报告的原型闭环。")):
        add_heading(doc, title, 2)
        add_body(doc, body)
    add_note(doc, "理论参考：Ronneberger et al., U-Net, MICCAI 2015；Gu and Dao, Mamba: Linear-Time Sequence Modeling with Selective State Spaces, 2023；Shit et al., clDice, CVPR 2021。边界项、几何筛选和闭环编排为本项目当前实现的工程组合。")
    add_heading(doc, "五、当前边界与未纳入内容", 1)
    for item in ("数据标签仍是弱标签，不能写成像素级人工真值。", "当前没有相机标定，长度和宽度只能作为像素级或仿真演示量化。", "DeepLabV3+、SegFormer、USSA-Net、SCSegamba 未训练。", "A3、A5、A6、A7 及完整 A0–A7 正式矩阵未完成。", "未新增真机外场实验，也未新增模型结构开发。"):
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(item)
        set_run_font(r, size=10.2, color=INK)
    add_heading(doc, "六、图片附件", 1)
    for name, caption in (("01_controlled_ablation.png", "图 1 受控消融对比"), ("02_crackmamba_evolution.png", "图 2 CrackMamba 版本演进"), ("03_final_threshold_selection.png", "图 3 Final 验证集阈值选择"), ("04_qualitative_best_case.png", "图 4 典型样例定性结果")):
        img = image_dir / name
        if not img.exists():
            continue
        doc.add_page_break()
        add_caption(doc, caption)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(img), width=Inches(6.35))
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = footer.add_run("已完成实验整理 · 仅收录现有结果")
    set_run_font(fr, size=8.5, color=MUTED)
    out_path = out_dir / "completed_experiments_tables_and_theory.docx"
    doc.save(out_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--image-dir", required=True)
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    image_dir = Path(args.image_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_markdown(out_dir)
    build_docx(out_dir, image_dir)
    (out_dir / "README.txt").write_text("已完成实验整理包\n\n包含 Word、Markdown、理论说明和四张汇报图。未完成模型和完整 A0-A7 矩阵没有补写结果。\n", encoding="utf-8")


if __name__ == "__main__":
    main()
