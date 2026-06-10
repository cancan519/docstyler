from __future__ import annotations

from typing import Mapping, Optional

from docx.document import Document as _Document
from docx.oxml.ns import qn
from docx.oxml.shared import OxmlElement
from docx.shared import Pt
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH

from docstyler.config.yaml_loader import DocStylerConfig


_ALIGNMENT_MAP = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
}


def _get_or_create_paragraph_style(doc: _Document, name: str):
    styles = doc.styles
    try:
        return styles[name]
    except KeyError:
        return styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)


def _set_style_fonts(style, font_cfg: Mapping[str, object]) -> None:
    font = style.font

    ascii_name = font_cfg.get("ascii")
    east_asia_name = font_cfg.get("eastAsia") or font_cfg.get("east_asia")
    size_pt = font_cfg.get("size_pt")
    color = font_cfg.get("color")
    underline = font_cfg.get("underline")

    # If only one font is specified, treat it as both ascii and eastAsia.
    # Word uses w:eastAsia for Chinese; missing it commonly falls back to "等线".
    if not isinstance(east_asia_name, str) or not east_asia_name.strip():
        if isinstance(ascii_name, str) and ascii_name.strip():
            east_asia_name = ascii_name

    if isinstance(ascii_name, str):
        font.name = ascii_name
    if isinstance(size_pt, (int, float)):
        font.size = Pt(float(size_pt))

    # Bold / italic
    if "bold" in font_cfg:
        font.bold = bool(font_cfg.get("bold"))
    if "italic" in font_cfg:
        font.italic = bool(font_cfg.get("italic"))

    # Underline
    if isinstance(underline, str):
        underline = underline.strip().lower()
        if underline == "single":
            font.underline = True
        elif underline == "none":
            font.underline = False

    # Color
    if isinstance(color, str):
        color = color.strip().lower()
        # 简单处理颜色，仅支持基本颜色
        if color == "black":
            font.color.rgb = None  # 使用默认黑色
        # 可以扩展支持更多颜色

    # Low-level rFonts for better EastAsia / ascii control
    rPr = style.element.rPr
    if rPr is None:
        rPr = OxmlElement("w:rPr")
        style.element.append(rPr)
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)

    if isinstance(ascii_name, str):
        rFonts.set(qn("w:ascii"), ascii_name)
        rFonts.set(qn("w:hAnsi"), ascii_name)
    if isinstance(east_asia_name, str):
        rFonts.set(qn("w:eastAsia"), east_asia_name)
        rFonts.set(qn("w:cs"), east_asia_name)


def _set_style_paragraph_format(style, para_cfg: Mapping[str, object], font_cfg: Mapping[str, object]) -> None:
    pf = style.paragraph_format

    alignment = para_cfg.get("alignment")
    if isinstance(alignment, str):
        key = alignment.strip().lower()
        wd = _ALIGNMENT_MAP.get(key)
        if wd is not None:
            pf.alignment = wd

    line_spacing = para_cfg.get("line_spacing")
    if isinstance(line_spacing, (int, float)):
        # 验证行距值在合理范围内（0.1 到 3 之间）
        line_spacing = float(line_spacing)
        if 0.1 <= line_spacing <= 3:
            pf.line_spacing = line_spacing
        else:
            # 使用默认值 1.0（单倍行距）
            pf.line_spacing = 1.0

    before = para_cfg.get("space_before_pt")
    if isinstance(before, (int, float)):
        # 验证段前间距在合理范围内（0 到 50 之间）
        before = float(before)
        if 0 <= before <= 50:
            pf.space_before = Pt(before)
    after = para_cfg.get("space_after_pt")
    if isinstance(after, (int, float)):
        # 验证段后间距在合理范围内（0 到 50 之间）
        after = float(after)
        if 0 <= after <= 50:
            pf.space_after = Pt(after)

    # 支持厘米单位的首行缩进
    first_indent_cm = para_cfg.get("first_line_indent_cm")
    if isinstance(first_indent_cm, (int, float)):
        # 1厘米 = 28.3465点
        first_indent_pt = float(first_indent_cm) * 28.3465
        pf.first_line_indent = Pt(first_indent_pt)

    # 支持厘米单位的左缩进
    left_indent_cm = para_cfg.get("left_indent_cm")
    if isinstance(left_indent_cm, (int, float)):
        left_indent_pt = float(left_indent_cm) * 28.3465
        pf.left_indent = Pt(left_indent_pt)

    # 支持厘米单位的右缩进
    right_indent_cm = para_cfg.get("right_indent_cm")
    if isinstance(right_indent_cm, (int, float)):
        right_indent_pt = float(right_indent_cm) * 28.3465
        pf.right_indent = Pt(right_indent_pt)

    first_indent_chars = para_cfg.get("first_line_indent_chars")
    if isinstance(first_indent_chars, (int, float)):
        # Approximate: 1 char ~= font size in points
        size_pt = font_cfg.get("size_pt")
        if isinstance(size_pt, (int, float)):
            pf.first_line_indent = Pt(float(first_indent_chars) * float(size_pt))


def apply_styles(doc: _Document, config: DocStylerConfig) -> None:
    for style_name, rules in config.styles.items():
        style = _get_or_create_paragraph_style(doc, style_name)

        # 处理直接存储在样式对象中的字体信息
        font_cfg = {}
        if isinstance(rules, Mapping):
            # 检查是否有直接的字体属性
            if "font" in rules:
                font_cfg["eastAsia"] = rules["font"]
            if "size" in rules:
                font_cfg["size_pt"] = rules["size"]
            if "bold" in rules:
                font_cfg["bold"] = rules["bold"]
            if "italic" in rules:
                font_cfg["italic"] = rules["italic"]
            # 也支持传统的font子对象格式
            font_sub_cfg = rules.get("font")
            if isinstance(font_sub_cfg, Mapping):
                font_cfg.update(font_sub_cfg)

        # 优先使用顶层的段落属性，如果没有则使用paragraph子对象
        para_cfg = rules if isinstance(rules, Mapping) else None
        if isinstance(rules, Mapping) and "paragraph" in rules:
            para_cfg = rules["paragraph"]

        if font_cfg:
            _set_style_fonts(style, font_cfg)

        if isinstance(para_cfg, Mapping):
            _set_style_paragraph_format(style, para_cfg, font_cfg)

