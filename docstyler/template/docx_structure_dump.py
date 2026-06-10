"""
Stage 1: docx → full structure JSON for LLM (sections + styles + optional paragraphs).

Output shape: { "sections": [...], "styles": [...], "paragraphs": [...] }
Used as user message input for the docx→YAML LLM pipeline.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from docx.document import Document as _Document

from docstyler.parser.docx_reader import load_docx
from docstyler.template.parser import dump_styles_from_docx, _pt_value


def _margin_pt(m) -> float:
    if m is None:
        return 72.0
    try:
        return float(m.pt)
    except Exception:
        return 72.0


def _section_to_dict(sec) -> Dict[str, Any]:
    """Extract first section's page/layout info for LLM."""
    try:
        orientation = "portrait"
        try:
            if sec.page_width and sec.page_height:
                if float(sec.page_width.pt) > float(sec.page_height.pt):
                    orientation = "landscape"
        except Exception:
            pass
        return {
            "size": "A4",
            "orientation": orientation,
            "margin": {
                "top": _margin_pt(sec.top_margin),
                "bottom": _margin_pt(sec.bottom_margin),
                "left": _margin_pt(sec.left_margin),
                "right": _margin_pt(sec.right_margin),
                "gutter": 0,
            },
            "header": {
                "distance": 15,
                "enabled": sec.header is not None,
            },
            "footer": {
                "distance": 15,
                "enabled": sec.footer is not None,
            },
        }
    except Exception:
        return {
            "size": "A4",
            "orientation": "portrait",
            "margin": {"top": 72, "bottom": 72, "left": 90, "right": 90, "gutter": 0},
            "header": {"distance": 15, "enabled": True},
            "footer": {"distance": 15, "enabled": True},
        }


def _para_alignment(p) -> Optional[str]:
    try:
        a = p.paragraph_format.alignment
        if a is None:
            return None
        name = getattr(a, "name", None)
        if not isinstance(name, str):
            return None
        key = name.lower()
        if "left" in key:
            return "left"
        if "center" in key or "centre" in key:
            return "center"
        if "right" in key:
            return "right"
        if "justify" in key:
            return "justify"
        return key
    except Exception:
        return None


def _para_format_from_paragraph(p) -> Dict[str, Any]:
    """Get paragraph format from a paragraph (direct or from style)."""
    out: Dict[str, Any] = {}
    try:
        pf = p.paragraph_format
        sb = _pt_value(pf.space_before)
        sa = _pt_value(pf.space_after)
        fi = _pt_value(pf.first_line_indent)
        li = _pt_value(pf.left_indent)
        ri = _pt_value(pf.right_indent)
        if sb is not None:
            out["space_before_pt"] = sb
        if sa is not None:
            out["space_after_pt"] = sa
        if fi is not None:
            out["first_line_indent_pt"] = fi
        if li is not None:
            out["left_indent_pt"] = li
        if ri is not None:
            out["right_indent_pt"] = ri
        if pf.line_spacing is not None:
            try:
                out["line_spacing"] = float(pf.line_spacing)
            except Exception:
                pass
    except Exception:
        pass
    return out


def _font_from_run(run) -> Dict[str, Any]:
    """Get font info from first run of a paragraph (for sample)."""
    out: Dict[str, Any] = {}
    try:
        if run.font.name:
            out["font"] = str(run.font.name)
        size = _pt_value(run.font.size)
        if size is not None:
            out["size_pt"] = size
        if run.font.bold is not None:
            out["bold"] = bool(run.font.bold)
        if run.font.italic is not None:
            out["italic"] = bool(run.font.italic)
    except Exception:
        pass
    return out


def _paragraph_sample(p, max_text_len: int = 120) -> Dict[str, Any]:
    """One paragraph entry for LLM: text snippet + style_name + format + optional font from first run."""
    text = (p.text or "").strip()
    if len(text) > max_text_len:
        text = text[:max_text_len] + "..."
    entry: Dict[str, Any] = {
        "text": text,
        "style_name": p.style.name if p.style is not None else None,
    }
    entry.update(_para_format_from_paragraph(p))
    align = _para_alignment(p)
    if align:
        entry["alignment"] = align
    if p.runs:
        font_info = _font_from_run(p.runs[0])
        if font_info:
            entry["font"] = font_info.get("font")
            entry["size_pt"] = font_info.get("size_pt")
            entry["bold"] = font_info.get("bold")
            entry["italic"] = font_info.get("italic")
    return entry


def dump_docx_structure(
    doc_or_path: _Document | str | Path,
    *,
    include_paragraphs: bool = True,
    max_paragraphs: int = 150,
    paragraph_text_max_len: int = 120,
) -> Dict[str, Any]:
    """
    Build full structure JSON for LLM: sections + styles + optional paragraph list.

    - sections: first section's page/margin/header/footer.
    - styles: from dump_styles_from_docx (paragraph + character styles).
    - paragraphs: sampled body paragraphs (text + style_name + format + font) when include_paragraphs=True.
    """
    if isinstance(doc_or_path, (str, Path)):
        doc = load_docx(doc_or_path)
    else:
        doc = doc_or_path

    styles_dump = dump_styles_from_docx(doc)
    styles = styles_dump.get("styles") or []

    sections: List[Dict[str, Any]] = []
    if doc.sections:
        sections.append(_section_to_dict(doc.sections[0]))

    paragraphs: List[Dict[str, Any]] = []
    if include_paragraphs:
        for i, p in enumerate(doc.paragraphs):
            if i >= max_paragraphs:
                break
            paragraphs.append(_paragraph_sample(p, max_text_len=paragraph_text_max_len))

    return {
        "sections": sections,
        "styles": styles,
        "paragraphs": paragraphs,
    }


def dump_docx_structure_to_json(
    doc_or_path: _Document | str | Path,
    *,
    include_paragraphs: bool = True,
    max_paragraphs: int = 150,
    paragraph_text_max_len: int = 120,
) -> str:
    """Serialize structure to JSON string for LLM user message."""
    data = dump_docx_structure(
        doc_or_path,
        include_paragraphs=include_paragraphs,
        max_paragraphs=max_paragraphs,
        paragraph_text_max_len=paragraph_text_max_len,
    )
    return json.dumps(data, ensure_ascii=False, indent=2)
