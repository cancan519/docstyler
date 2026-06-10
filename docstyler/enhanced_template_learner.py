import yaml
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from datetime import date
import re
from pathlib import Path

def pt_to_cm(pt):
    return round(pt * 0.0352778, 2)

def get_alignment_name(alignment):
    mapping = {
        WD_ALIGN_PARAGRAPH.LEFT: "left",
        WD_ALIGN_PARAGRAPH.CENTER: "center",
        WD_ALIGN_PARAGRAPH.RIGHT: "right",
        WD_ALIGN_PARAGRAPH.JUSTIFY: "justify"
    }
    return mapping.get(alignment, "left")

def extract_paragraph_format(style):
    pf = style.paragraph_format
    data = {}
    if pf.alignment:
        data["alignment"] = get_alignment_name(pf.alignment)
    if pf.line_spacing:
        try:
            data["line_spacing"] = float(pf.line_spacing)
        except:
            pass
    if pf.first_line_indent:
        data["first_line_indent_chars"] = 2  # 默认为2字符缩进
    if pf.space_before:
        data["space_before_pt"] = pf.space_before.pt
    if pf.space_after:
        data["space_after_pt"] = pf.space_after.pt
    return data

def extract_font(style):
    font = style.font
    data = {}
    # 尝试获取中文字体名称
    try:
        rPr = style.element.rPr
        if rPr is not None:
            rFonts_elements = rPr.findall('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rFonts')
            for rFonts in rFonts_elements:
                east_asia = rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia')
                if east_asia:
                    data["font"] = east_asia
                    break
                ascii_font = rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}ascii')
                if ascii_font and "font" not in data:
                    data["font"] = ascii_font
                cs_font = rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}cs')
                if cs_font and "font" not in data:
                    data["font"] = cs_font
                h_ansi_font = rFonts.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}hAnsi')
                if h_ansi_font and "font" not in data:
                    data["font"] = h_ansi_font
    except Exception as e:
        pass
    # 如果没有中文字体，使用默认字体名称
    if "font" not in data and font.name:
        data["font"] = font.name
    # 处理字号
    if font.size:
        data["size"] = font.size.pt
    else:
        try:
            if style.base_style:
                base_font = style.base_style.font
                if base_font.size:
                    data["size"] = base_font.size.pt
        except:
            pass
    # 处理粗体
    data["bold"] = bool(font.bold)
    # 处理斜体
    data["italic"] = bool(font.italic)
    # 处理下划线
    data["underline"] = "none"  # 默认值
    # 处理颜色
    data["color"] = "black"  # 默认值
    # 添加默认字体设置
    style_name = style.name.lower()
    if "font" not in data:
        if any(keyword in style_name for keyword in ["heading", "title", "subtitle"]):
            data["font"] = "黑体"
        elif any(keyword in style_name for keyword in ["caption", "footer", "header"]):
            data["font"] = "宋体"
        else:
            data["font"] = "宋体"
    # 添加默认字号设置
    if "size" not in data:
        if "heading 1" in style_name or "标题 1" in style_name:
            data["size"] = 16.0
        elif "heading 2" in style_name or "标题 2" in style_name:
            data["size"] = 14.0
        elif "heading 3" in style_name or "标题 3" in style_name:
            data["size"] = 12.0
        elif any(keyword in style_name for keyword in ["caption", "footer", "header"]):
            data["size"] = 9.0
        else:
            data["size"] = 12.0
    return data

def detect_document_structure(doc):
    structure = {
        "has_cover": False,
        "has_abstract": False,
        "has_toc": False,
        "has_body": False,
        "has_references": False,
        "has_acknowledgement": False
    }
    # 简单的结构检测
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        if any(keyword in text for keyword in ["封面", "题目", "标题"]):
            structure["has_cover"] = True
        elif any(keyword in text for keyword in ["摘要", "abstract"]):
            structure["has_abstract"] = True
        elif any(keyword in text for keyword in ["目录", "contents", "toc"]):
            structure["has_toc"] = True
        elif any(keyword in text for keyword in ["参考文献", "references", "bibliography"]):
            structure["has_references"] = True
        elif any(keyword in text for keyword in ["致谢", "acknowledgement"]):
            structure["has_acknowledgement"] = True
    structure["has_body"] = True  # 默认为有正文
    return structure

def map_style_name(style_name):
    style_name_lower = style_name.lower()
    mappings = {
        "cover": ["封面", "cover"],
        "abstract": ["摘要", "abstract"],
        "toc": ["目录", "toc", "contents"],
        "heading1": ["标题 1", "heading 1", "一级标题"],
        "heading2": ["标题 2", "heading 2", "二级标题"],
        "heading3": ["标题 3", "heading 3", "三级标题"],
        "body_text": ["正文", "normal", "body text"],
        "reference": ["参考文献", "references"],
        "acknowledgement": ["致谢", "acknowledgement"]
    }
    for key, patterns in mappings.items():
        for pattern in patterns:
            if pattern in style_name_lower:
                return key
    return f"style_{style_name.replace(' ', '_')}"

def generate_complete_dsl(docx_path):
    doc = Document(docx_path)
    structure = detect_document_structure(doc)
    # 提取页面设置
    section = doc.sections[0]
    page_settings = {
        "size": "A4",
        "orientation": "portrait",
        "margin": {
            "top": section.top_margin.pt,
            "bottom": section.bottom_margin.pt,
            "left": section.left_margin.pt,
            "right": section.right_margin.pt,
            "gutter": 0
        },
        "header": {
            "distance": section.header_distance.pt,
            "enabled": True,
            "declaration_page": False
        },
        "footer": {
            "distance": section.footer_distance.pt,
            "enabled": True
        },
        "pagination": {
            "declaration_page": "none",
            "pre_body": "roman",
            "main_body": "arabic",
            "exclude_from_pagination": [
                "^第[一二三四五六七八九十]+章：.*",
                r"^\d+：.*",
                "^.*主要介绍.*",
                "^.*将介绍.*"
            ],
            "toc_page_mapping": True
        }
    }
    # 提取样式
    styles = {}
    for style in doc.styles:
        if style.type != 1:  # 1 = paragraph style
            continue
        style_name = style.name
        style_key = map_style_name(style_name)
        font_data = extract_font(style)
        para_data = extract_paragraph_format(style)
        style_data = {
            "name": style_name,
            **font_data,
            **para_data,
            "text_indent": "0pt"
        }
        # 根据样式类型添加特定字段
        if "heading1" in style_key:
            style_data["numbering"] = "X "
            style_data["apply_to"] = "body_only"
            style_data["space_before_pt"] = 18
            style_data["space_after_pt"] = 12
        elif "heading2" in style_key:
            style_data["numbering"] = "X.X "
            style_data["apply_to"] = "body_only"
            style_data["space_before_pt"] = 12
            style_data["space_after_pt"] = 9
        elif "heading3" in style_key:
            style_data["numbering"] = "X.X.X "
            style_data["apply_to"] = "body_only"
            style_data["space_before_pt"] = 9
            style_data["space_after_pt"] = 6
        elif "body_text" in style_key:
            style_data["first_line_indent_chars"] = 2
            style_data["reference_annotation"] = "上标[数字]"
        styles[style_key] = style_data
    # 生成完整 DSL
    dsl = {
        "metadata": {
            "university": "学习自模板",
            "document_type": "学术文档",
            "version": "learned-2.0",
            "last_updated": date.today().strftime("%Y-%m-%d"),
            "language": "zh-CN",
            "encoding": "UTF-8"
        },
        "page": page_settings,
        "styles": styles,
        "scope": {
            "include_table_paragraphs": True,
            "include_figure_captions": True,
            "include_reference_annotations": True,
            "toc_include_only_headings": True,
            "toc_max_level": 3,
            "toc_style_mapping": {
                "heading1": "toc_heading1",
                "heading2": "toc_heading2",
                "heading3": "toc_heading2"
            },
            "force_no_indent": [
                "heading1",
                "heading2",
                "heading3",
                "keywords_label",
                "keywords_content",
                "abstract_title",
                "ref_entry",
                "table_note"
            ]
        },
        "detection": {
            "heading_patterns": {
                "heading1": [
                    r"^\d+\s+[\u4e00-\u9fa5]{2,}$",
                    r"^(摘\s*要|Abstract|目\s*录|参考文献|致\s*谢)$"
                ],
                "heading2": [
                    r"^\d+\.\d+\s+[\u4e00-\u9fa5]{2,}$"
                ],
                "heading3": [
                    r"^\d+\.\d+\.\d+\s+[\u4e00-\u9fa5]{2,}$"
                ]
            },
            "toc_heading_patterns": {
                "toc_heading1": [
                    r"^\d+\s+[\u4e00-\u9fa5]{2,}$"
                ],
                "toc_heading2": [
                    r"^\d+\.\d+\s+[\u4e00-\u9fa5]{2,}$"
                ]
            },
            "exclude_heading_patterns": [
                "^第[一二三四五六七八九十]+章：.*",
                r"^\d+：.*",
                "^.*主要介绍.*",
                "^.*将介绍.*",
                "^.*概述.*"
            ],
            "reference_patterns": [
                r"^\[\d+\]",
                r"^\d+\.",
                r"^[A-Z][a-z]+,\s\d{4}"
            ],
            "table_caption_patterns": [
                r"^表\d+-\d+",
                r"^表\d+"
            ],
            "figure_caption_patterns": [
                r"^图\d+-\d+",
                r"^图\d+"
            ],
            "annotation_patterns": [
                "^①",
                "^②"
            ],
            "no_indent_patterns": [
                "^关键词：",
                "^Keywords:",
                r"^\[\d+\]",
                "^注："
            ]
        },
        "processing": {
            "update_toc": True,
            "update_captions": False,
            "preserve_original_styles": False,
            "numbering": {
                "table": "连续编号/逐章编号",
                "figure": "连续编号/逐章编号",
                "reference": "连续编号"
            },
            "force_align_left": [
                "heading1",
                "heading2",
                "heading3",
                "ref_entry"
            ],
            "error_handling": {
                "missing_style": "warn",
                "invalid_font": "use_default",
                "log_level": "info"
            }
        },
        "output": {
            "format": "docx",
            "compression": True,
            "embed_fonts": False,
            "backup_original": True,
            "backup_suffix": "_backup",
            "save_path": "./output/",
            "auto_adjust_indent": True
        }
    }
    # 添加目录样式
    if structure["has_toc"]:
        dsl["styles"]["toc_title"] = {
            "name": "目录标题",
            "font": "黑体",
            "size": 18.0,
            "bold": True,
            "italic": False,
            "underline": "none",
            "color": "black",
            "alignment": "center",
            "line_spacing": 1.5,
            "priority": 100,
            "apply_to": "toc_only",
            "text_indent": "0pt"
        }
        dsl["styles"]["toc_heading1"] = {
            "name": "目录一级标题",
            "font": "黑体",
            "size": 12.0,
            "bold": True,
            "italic": False,
            "underline": "none",
            "color": "black",
            "alignment": "left",
            "line_spacing": 1.5,
            "priority": 90,
            "apply_to": "toc_only",
            "text_indent": "0pt",
            "alignment_center": True
        }
        dsl["styles"]["toc_heading2"] = {
            "name": "目录二级标题",
            "font": "宋体",
            "size": 12.0,
            "bold": False,
            "italic": False,
            "underline": "none",
            "color": "black",
            "alignment": "left",
            "line_spacing": 1.5,
            "priority": 80,
            "apply_to": "toc_only",
            "text_indent": "0pt"
        }
    # 添加参考文献样式
    if structure["has_references"]:
        dsl["styles"]["ref_title"] = {
            "name": "参考文献标题",
            "font": "黑体",
            "size": 15.0,
            "bold": True,
            "italic": False,
            "underline": "none",
            "color": "black",
            "alignment": "center",
            "line_spacing": 1.5,
            "text_indent": "0pt"
        }
        dsl["styles"]["ref_entry"] = {
            "name": "参考文献条目",
            "font": "宋体",
            "size": 10.5,
            "bold": False,
            "italic": False,
            "underline": "none",
            "color": "black",
            "alignment": "left",
            "line_spacing": 1.0,
            "numbering": "[数字]",
            "quantity": "≥15篇（英文≥5篇）",
            "author_rule": "≤3人全列，>3人加等/et al",
            "type_marker": [
                "专著[M]",
                "文档集[C]",
                "报纸文章[N]",
                "期刊文章[J]",
                "学位文档[D]",
                "报告[R]",
                "标准[S]",
                "专利[P]"
            ],
            "text_indent": "0pt"
        }
    # 添加致谢样式
    if structure["has_acknowledgement"]:
        dsl["styles"]["acknowledgement_title"] = {
            "name": "致谢标题",
            "font": "黑体",
            "size": 15.0,
            "bold": True,
            "italic": False,
            "underline": "none",
            "color": "black",
            "alignment": "center",
            "line_spacing": 1.5,
            "text_indent": "0pt"
        }
        dsl["styles"]["acknowledgement_body"] = {
            "name": "致谢正文",
            "font": "宋体",
            "size": 12.0,
            "bold": False,
            "italic": False,
            "underline": "none",
            "color": "black",
            "alignment": "justify",
            "line_spacing": 1.5,
            "first_line_indent_chars": 2,
            "text_indent": "0pt"
        }
    return dsl

def save_dsl_yaml(dsl, path):
    p = Path(path)
    if not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        yaml.dump(
            dsl,
            f,
            allow_unicode=True,
            sort_keys=False
        )

if __name__ == "__main__":
    import sys
    if len(sys.argv) != 3:
        print("Usage: python enhanced_template_learner.py <template.docx> <output.dsl.yaml>")
        sys.exit(1)
    template_path = sys.argv[1]
    output_path = sys.argv[2]
    dsl = generate_complete_dsl(template_path)
    save_dsl_yaml(dsl, output_path)
    print(f"增强版模板学习完成: {output_path}")
