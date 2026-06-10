from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from docx.document import Document as _Document
from docx.enum.style import WD_STYLE_TYPE

from docstyler.parser.docx_reader import load_docx


@dataclass(frozen=True)
class StyleDump:
    name: str
    style_type: str  # "paragraph" | "character" | "other"
    based_on: Optional[str]

    # font
    font_ascii: Optional[str]
    font_east_asia: Optional[str]
    size_pt: Optional[float]
    bold: Optional[bool]
    italic: Optional[bool]

    # paragraph format
    alignment: Optional[str]  # left/center/right/justify
    line_spacing: Optional[float]
    space_before_pt: Optional[float]
    space_after_pt: Optional[float]
    first_line_indent_pt: Optional[float]
    left_indent_pt: Optional[float]
    right_indent_pt: Optional[float]


def _pt_value(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        # python-docx uses Length objects supporting .pt
        pt = getattr(v, "pt", None)
        if pt is not None:
            return float(pt)
        if isinstance(v, (int, float)):
            return float(v)
    except Exception:
        return None
    return None


def _alignment_name(style) -> Optional[str]:
    try:
        a = style.paragraph_format.alignment
    except Exception:
        return None
    if a is None:
        return None
    name = getattr(a, "name", None)
    if not isinstance(name, str):
        return None
    key = name.lower()
    if "left" in key:
        return "left"
    if "center" in key:
        return "center"
    if "right" in key:
        return "right"
    if "justify" in key:
        return "justify"
    return key


def _style_type_name(style) -> str:
    try:
        if style.type == WD_STYLE_TYPE.PARAGRAPH:
            return "paragraph"
        if style.type == WD_STYLE_TYPE.CHARACTER:
            return "character"
    except Exception:
        return "other"
    return "other"


def dump_styles_from_docx(doc: _Document) -> Dict[str, Any]:
    styles: list[StyleDump] = []
    for s in doc.styles:
        s_type = _style_type_name(s)
        if s_type not in {"paragraph", "character"}:
            continue

        based_on = None
        try:
            if s.base_style is not None and s.base_style.name:
                based_on = str(s.base_style.name)
        except Exception:
            based_on = None

        # font
        font_ascii = None
        size_pt = None
        bold = None
        italic = None
        try:
            if s.font is not None:
                if s.font.name:
                    font_ascii = str(s.font.name)
                size_pt = _pt_value(s.font.size)
                if s.font.bold is not None:
                    bold = bool(s.font.bold)
                if s.font.italic is not None:
                    italic = bool(s.font.italic)
        except Exception:
            pass

        # east asia font from low-level rFonts if available
        font_ea = None
        try:
            rPr = s.element.rPr
            if rPr is not None:
                rFonts = rPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rFonts")
                if rFonts is not None:
                    v = rFonts.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia")
                    if isinstance(v, str) and v.strip():
                        font_ea = v
        except Exception:
            pass

        # paragraph format
        alignment = _alignment_name(s)
        line_spacing = None
        space_before = None
        space_after = None
        first_indent = None
        left_indent = None
        right_indent = None
        try:
            pf = s.paragraph_format
            line_spacing = float(pf.line_spacing) if pf.line_spacing is not None else None
            space_before = _pt_value(pf.space_before)
            space_after = _pt_value(pf.space_after)
            first_indent = _pt_value(pf.first_line_indent)
            left_indent = _pt_value(pf.left_indent)
            right_indent = _pt_value(pf.right_indent)
        except Exception:
            pass

        styles.append(
            StyleDump(
                name=str(s.name),
                style_type=s_type,
                based_on=based_on,
                font_ascii=font_ascii,
                font_east_asia=font_ea,
                size_pt=size_pt,
                bold=bold,
                italic=italic,
                alignment=alignment,
                line_spacing=line_spacing,
                space_before_pt=space_before,
                space_after_pt=space_after,
                first_line_indent_pt=first_indent,
                left_indent_pt=left_indent,
                right_indent_pt=right_indent,
            )
        )

    return {"styles": [asdict(s) for s in styles]}


def dump_template_styles(template_path: str | Path) -> Dict[str, Any]:
    doc = load_docx(template_path)
    return dump_styles_from_docx(doc)


def save_template_dump(dump: Dict[str, Any], path: str | Path) -> None:
    p = Path(path)
    if not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(dump, ensure_ascii=False, indent=2), encoding="utf-8")

