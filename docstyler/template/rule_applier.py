from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from docx.document import Document as _Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from docstyler.engine.figure_processor import process_figure_captions
from docstyler.engine.style_apply import _get_or_create_paragraph_style  # type: ignore
from docstyler.engine.style_apply import _set_style_fonts, _set_style_paragraph_format  # type: ignore


def _as_dict(v: Any) -> Dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _as_str(v: Any) -> Optional[str]:
    if isinstance(v, str) and v.strip():
        return v.strip()
    return None


def _as_bool(v: Any, *, default: bool = False) -> bool:
    if isinstance(v, bool):
        return v
    return default


def _as_float(v: Any) -> Optional[float]:
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _set_paragraph_font(p, *, font_name: Optional[str], size_pt: Optional[float], bold: Optional[bool] = None) -> None:  # noqa: ANN001
    for run in p.runs:
        if font_name:
            run.font.name = font_name
            rFonts = run._r.get_or_add_rPr().get_or_add_rFonts()
            rFonts.set(qn("w:eastAsia"), font_name)
            rFonts.set(qn("w:ascii"), font_name)
            rFonts.set(qn("w:hAnsi"), font_name)
        if size_pt is not None:
            run.font.size = Pt(size_pt)
        if bold is not None:
            run.bold = bool(bold)
    if not p.runs:
        r = p.add_run("")
        if font_name:
            r.font.name = font_name
            rFonts = r._r.get_or_add_rPr().get_or_add_rFonts()
            rFonts.set(qn("w:eastAsia"), font_name)
            rFonts.set(qn("w:ascii"), font_name)
            rFonts.set(qn("w:hAnsi"), font_name)
        if size_pt is not None:
            r.font.size = Pt(size_pt)
        if bold is not None:
            r.bold = bool(bold)


def _add_field_run(paragraph, instr: str) -> None:  # noqa: ANN001
    """
    Insert a Word field (e.g., PAGE, NUMPAGES) into paragraph.
    """
    r = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    r._r.append(fld_begin)

    r2 = paragraph.add_run()
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = instr
    r2._r.append(instr_text)

    r3 = paragraph.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    r3._r.append(fld_sep)

    r4 = paragraph.add_run("1")

    r5 = paragraph.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r5._r.append(fld_end)


def _set_page_number_footer(
    paragraph,  # noqa: ANN001
    *,
    fmt: str,
    include_total: bool,
    font: Optional[str],
    size_pt: Optional[float],
    align: str,
) -> None:
    paragraph.text = ""
    if align.strip().lower() == "center":
        paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align.strip().lower() == "right":
        paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    else:
        paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    # Build: "第 " + PAGE + " 页" (+ " 共 " + NUMPAGES + " 页")
    if "{page}" in fmt:
        before, after = fmt.split("{page}", 1)
        paragraph.add_run(before)
        _add_field_run(paragraph, " PAGE ")
        paragraph.add_run(after)
    else:
        paragraph.add_run(fmt)

    if include_total:
        paragraph.add_run(" 共 ")
        _add_field_run(paragraph, " NUMPAGES ")
        paragraph.add_run(" 页")

    _set_paragraph_font(paragraph, font_name=font, size_pt=size_pt)


def _apply_header_footer(doc: _Document, raw: Dict[str, Any]) -> None:
    hf = _as_dict(raw.get("header_footer"))
    header = _as_dict(hf.get("header"))
    footer = _as_dict(hf.get("footer"))
    if not header and not footer:
        return

    section = doc.sections[0]

    # first page different
    d_first = _as_bool(header.get("different_first_page"), default=_as_bool(footer.get("different_first_page"), default=False))
    try:
        section.different_first_page_header_footer = bool(d_first)
    except Exception:
        pass

    # odd/even different
    odd_even = _as_bool(header.get("different_odd_even"), default=False)
    try:
        section.odd_and_even_pages_header_footer = bool(odd_even)
    except Exception:
        pass

    def _fill(part, cfg: Dict[str, Any]) -> None:  # noqa: ANN001
        enabled = _as_bool(cfg.get("enabled"), default=True)
        if not enabled:
            return
        content = _as_str(cfg.get("content"))
        font = _as_str(cfg.get("font"))
        size_pt = _as_float(cfg.get("size"))
        align = _as_str(cfg.get("align")) or "center"
        dist = _as_float(cfg.get("distance"))
        if dist is not None:
            try:
                part.distance = Pt(dist)
            except Exception:
                pass

        # Page number field support
        pn = _as_dict(cfg.get("page_number"))
        if pn:
            fmt = _as_str(pn.get("format")) or (content or "第 {page} 页")
            include_total = _as_bool(pn.get("include_total_pages"), default=False)
            paragraph = part.paragraphs[0] if part.paragraphs else part.add_paragraph()
            _set_page_number_footer(
                paragraph,
                fmt=fmt,
                include_total=include_total,
                font=font,
                size_pt=size_pt,
                align=align,
            )
            return

        if content is None:
            return
        paragraph = part.paragraphs[0] if part.paragraphs else part.add_paragraph()
        paragraph.text = content
        if align.strip().lower() == "center":
            paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align.strip().lower() == "right":
            paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        else:
            paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        _set_paragraph_font(paragraph, font_name=font, size_pt=size_pt)

    # header content
    _fill(section.header, header)
    if d_first:
        _fill(section.first_page_header, {**header, "content": _as_str(header.get("first_page_content"))})
        _fill(section.first_page_footer, {**footer, "content": _as_str(footer.get("first_page_content"))})

    # footer content
    _fill(section.footer, footer)

    if odd_even:
        _fill(section.even_page_header, {**header, "content": _as_str(header.get("even_content")) or _as_str(header.get("content"))})
        _fill(section.even_page_footer, {**footer, "content": _as_str(footer.get("even_content")) or _as_str(footer.get("content"))})


def apply_template_rule_extras(doc: _Document, raw: Dict[str, Any]) -> None:
    """
    Apply non-style, non-structure extras from a learned template rule YAML:
    - header/footer
    - (later) cover, toc styles, caption numbering
    """
    cover = _as_dict(raw.get("cover"))
    if cover:
        _apply_cover(doc, cover, raw)

    _apply_header_footer(doc, raw)

    toc = _as_dict(raw.get("toc"))
    if toc:
        _apply_toc_styles(doc, toc, raw)

    processing = _as_dict(raw.get("processing"))
    update_captions = _as_bool(processing.get("update_captions"), default=False)
    if update_captions:
        process_figure_captions(doc)


def _apply_cover(doc: _Document, cover: Dict[str, Any], raw: Dict[str, Any]) -> None:
    """
    Minimal cover insertion:
    - Prepend a few centered paragraphs if document doesn't already start with the expected cover marker.
    - Insert a page break after cover.

    This is intentionally conservative to avoid destroying existing content.
    """
    # Heuristic: if first 10 non-empty paragraphs already contain university/title strings, skip.
    expected = []
    uni = _as_dict(cover.get("university"))
    title = _as_dict(cover.get("title"))
    if _as_str(uni.get("text")):
        expected.append(_as_str(uni.get("text")) or "")
    if _as_str(title.get("text")):
        expected.append(_as_str(title.get("text")) or "")
    expected = [x for x in expected if x]
    if expected:
        seen = []
        for p in doc.paragraphs[:10]:
            t = (p.text or "").strip()
            if t:
                seen.append(t)
        if any(e in s for e in expected for s in seen):
            return

    # Insert paragraphs before the first paragraph (reverse order).
    first = doc.paragraphs[0] if doc.paragraphs else doc.add_paragraph()

    def _insert_centered(text: str, cfg: Dict[str, Any]) -> None:
        p = first.insert_paragraph_before(text)
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_paragraph_font(
            p,
            font_name=_as_str(cfg.get("font")),
            size_pt=_as_float(cfg.get("size")),
            bold=cfg.get("bold") if isinstance(cfg.get("bold"), bool) else None,
        )
        sb = _as_float(cfg.get("spacing_before"))
        sa = _as_float(cfg.get("spacing_after"))
        ls = _as_float(cfg.get("line_spacing"))
        if sb is not None:
            p.paragraph_format.space_before = Pt(sb)
        if sa is not None:
            p.paragraph_format.space_after = Pt(sa)
        if ls is not None:
            p.paragraph_format.line_spacing = float(ls)

    # Build cover content (top -> bottom)
    parts = []
    if _as_str(uni.get("text")):
        parts.append((_as_str(uni.get("text")) or "", uni))
    if _as_str(title.get("text")):
        parts.append((_as_str(title.get("text")) or "", title))

    # Insert in reverse so final order is correct
    for text, cfg in reversed(parts):
        _insert_centered(text, cfg)

    # Page break after cover
    pb = first.insert_paragraph_before("")
    pb.runs[0].add_break() if pb.runs else pb.add_run().add_break()

def _apply_toc_styles(doc: _Document, toc: Dict[str, Any], raw: Dict[str, Any]) -> None:
    levels = _as_dict(toc.get("levels"))
    if not levels:
        return

    # Map 1..3 to Word built-in styles: TOC 1/2/3.
    # Also apply to lowercase "toc 1/2/3" which may exist in learned templates.
    for lvl in (1, 2, 3):
        cfg = levels.get(lvl) if isinstance(levels.get(lvl), dict) else None
        if not cfg:
            continue
        for style_name in (f"TOC {lvl}", f"toc {lvl}"):
            style = _get_or_create_paragraph_style(doc, style_name)

            font_cfg: Dict[str, object] = {}
            para_cfg: Dict[str, object] = {}

            font = _as_str(cfg.get("font"))
            size = _as_float(cfg.get("size"))
            if font:
                font_cfg["ascii"] = font
                font_cfg["eastAsia"] = font
            if size is not None:
                font_cfg["size_pt"] = float(size)

            indent_chars = _as_float(cfg.get("indent"))
            if indent_chars is not None:
                # Approximate by chars using font size; style_apply supports first_line_indent_chars
                # For TOC, we treat indent as left indent in chars -> convert to pt via first_line_indent_chars
                # using same field, which maps to first line indent; left indent is not supported by style_apply.
                para_cfg["first_line_indent_chars"] = float(indent_chars)

            _set_style_fonts(style, font_cfg)
            _set_style_paragraph_format(style, para_cfg, font_cfg)

