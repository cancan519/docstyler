from __future__ import annotations

from typing import Optional

from docx.document import Document as _Document

from docstyler.dsl.models import DslConfig
from docstyler.dsl.utils import parse_length_to_docx
from docstyler.engine.table_mapper import apply_table_layout
import re

from docstyler.engine.reference_processor import process_references_in_document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH


def apply_page_layout(doc: _Document, cfg: DslConfig) -> None:
    page = cfg.document.page
    for section in doc.sections:
        if page.margin_top:
            section.top_margin = parse_length_to_docx(page.margin_top)
        if page.margin_bottom:
            section.bottom_margin = parse_length_to_docx(page.margin_bottom)
        if page.margin_left:
            section.left_margin = parse_length_to_docx(page.margin_left)
        if page.margin_right:
            section.right_margin = parse_length_to_docx(page.margin_right)


def apply_table_schema(doc: _Document, cfg: DslConfig, *, table_key: str = "default") -> None:
    t = cfg.table.get(table_key)
    if not t:
        return

    # Apply table width behavior (auto/fixed)
    if t.width:
        auto = t.width == "auto"
        for table in doc.tables:
            try:
                table.autofit = bool(auto)
            except Exception:
                pass

    # Apply table alignment
    if t.align:
        align_key = t.align.strip().lower()
        table_align = None
        para_align = None
        if align_key == "center":
            table_align = WD_TABLE_ALIGNMENT.CENTER
            para_align = WD_ALIGN_PARAGRAPH.CENTER
        elif align_key == "left":
            table_align = WD_TABLE_ALIGNMENT.LEFT
            para_align = WD_ALIGN_PARAGRAPH.LEFT
        elif align_key == "right":
            table_align = WD_TABLE_ALIGNMENT.RIGHT
            para_align = WD_ALIGN_PARAGRAPH.RIGHT

        for table in doc.tables:
            if table_align is not None:
                try:
                    table.alignment = table_align
                except Exception:
                    pass
            if para_align is not None:
                # Ensure cell paragraphs follow table align (common expectation in templates)
                try:
                    for row in table.rows:
                        for cell in row.cells:
                            for p in cell.paragraphs:
                                p.paragraph_format.alignment = para_align
                except Exception:
                    pass

    # Apply column widths if provided
    if not t.column_widths:
        return
    widths_pt = []
    for w in t.column_widths:
        length = parse_length_to_docx(w)
        widths_pt.append(float(length.pt))
    for table in doc.tables:
        apply_table_layout(table, widths_pt)


def apply_reference_formatting(doc: _Document, cfg: DslConfig) -> int:
    pattern = cfg.reference.detect if cfg.reference and cfg.reference.detect else r"\[(\d+(-\d+)?)\]"
    count = process_references_in_document(doc, pattern=pattern)
    if cfg.reference and cfg.reference.style:
        try:
            rx = re.compile(pattern)
        except Exception:
            rx = None

        def _apply_style_for_paragraph(p) -> None:  # noqa: ANN001
            if rx is None:
                return
            if rx.search((p.text or "").strip()):
                try:
                    p.style = cfg.reference.style
                except Exception:
                    pass

        for p in doc.paragraphs:
            _apply_style_for_paragraph(p)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        _apply_style_for_paragraph(p)
    return count

