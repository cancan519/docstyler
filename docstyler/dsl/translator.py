from __future__ import annotations

from typing import Any, Dict, Mapping

from docstyler.config.yaml_loader import DocStylerConfig, LevelMappingConfig, ScopeConfig
from docstyler.dsl.models import DslConfig


def dsl_style_to_docstyler_styles(style: Mapping[str, Mapping[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """
    Translate DSL style rules into DocStylerConfig.styles format used by engine/style_apply.py.

    DSL example:
      style:
        Heading 1:
          font: 黑体
          size: 16
          bold: true
          align: center
          line_spacing: 1.5
    """
    out: Dict[str, Dict[str, Any]] = {}
    for style_name, rules in style.items():
        if not isinstance(style_name, str) or not isinstance(rules, Mapping):
            continue

        font: Dict[str, Any] = {}
        para: Dict[str, Any] = {}

        font_name = rules.get("font")
        if isinstance(font_name, str) and font_name.strip():
            # DSL doesn't split eastAsia/ascii; set both via eastAsia for better CN docs
            font["ascii"] = font_name.strip()
            font["eastAsia"] = font_name.strip()

        size = rules.get("size") or rules.get("size_pt")
        if isinstance(size, (int, float)):
            font["size_pt"] = float(size)

        if "bold" in rules:
            font["bold"] = bool(rules.get("bold"))
        if "italic" in rules:
            font["italic"] = bool(rules.get("italic"))

        align = rules.get("align") or rules.get("alignment")
        if isinstance(align, str) and align.strip():
            para["alignment"] = align.strip().lower()

        line_spacing = rules.get("line_spacing")
        if isinstance(line_spacing, (int, float)):
            para["line_spacing"] = float(line_spacing)

        space_before = rules.get("space_before_pt")
        if isinstance(space_before, (int, float)):
            para["space_before_pt"] = float(space_before)
        space_after = rules.get("space_after_pt")
        if isinstance(space_after, (int, float)):
            para["space_after_pt"] = float(space_after)

        # 首行缩进 / 左右缩进：从 DSL 透传到 DocStylerConfig，交给 engine/style_apply 处理
        first_chars = rules.get("first_line_indent_chars")
        if isinstance(first_chars, (int, float)):
            para["first_line_indent_chars"] = float(first_chars)
        first_cm = rules.get("first_line_indent_cm")
        if isinstance(first_cm, (int, float)):
            para["first_line_indent_cm"] = float(first_cm)
        left_cm = rules.get("left_indent_cm")
        if isinstance(left_cm, (int, float)):
            para["left_indent_cm"] = float(left_cm)
        right_cm = rules.get("right_indent_cm")
        if isinstance(right_cm, (int, float)):
            para["right_indent_cm"] = float(right_cm)

        item: Dict[str, Any] = {}
        if font:
            item["font"] = font
        if para:
            item["paragraph"] = para
        if item:
            out[style_name] = item

    return out


def dsl_to_docstyler_config(dsl: DslConfig) -> DocStylerConfig:
    """
    Convert DSL config into DocStylerConfig for reusing existing apply_styles().
    The structure mapping (detect->style) is handled by dsl.engine for scanning.
    """
    styles = dsl_style_to_docstyler_styles(dsl.style)
    # Keep level mapping minimal; DSL scan does not depend on it.
    level_mapping = LevelMappingConfig(default_body_style="Normal", heading_styles={1: "Heading 1", 2: "Heading 2", 3: "Heading 3"}, text_patterns=[])
    return DocStylerConfig(scope=ScopeConfig(include_table_paragraphs=True), level_mapping=level_mapping, styles=styles)

