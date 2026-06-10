from __future__ import annotations

import re
from typing import Iterable, Literal, Optional

from docx.document import Document as _Document
from docx.shared import Cm

from docstyler.parser.docx_reader import collect_paragraphs


ListKind = Literal["bullet", "numbered"]


_BULLET_PREFIX = re.compile(r"^\s*(?:[•·▪\-\*\u2192]|●|○|■)\s+")
_NUMBER_PREFIX = re.compile(r"^\s*(?:\(?\d+\)?[.)]|[一二三四五六七八九十]+[、.．])\s+")


def _has_numpr(p) -> bool:  # noqa: ANN001
    try:
        pPr = p._p.pPr  # type: ignore[attr-defined]
        if pPr is None:
            return False
        return pPr.numPr is not None
    except Exception:
        return False


def detect_list_kind(paragraph) -> Optional[ListKind]:  # noqa: ANN001
    """
    Detect whether a paragraph is a list item.

    Priority:
    1) Word native numbering (numPr) if present
    2) Text prefix heuristic as fallback
    """
    txt = (paragraph.text or "").strip()
    if not txt:
        return None

    if _has_numpr(paragraph):
        # Can't easily distinguish bullet/numbered from python-docx alone; fallback to text.
        if _BULLET_PREFIX.search(txt):
            return "bullet"
        if _NUMBER_PREFIX.search(txt):
            return "numbered"
        return "bullet"

    if _BULLET_PREFIX.search(txt):
        return "bullet"
    if _NUMBER_PREFIX.search(txt):
        return "numbered"
    return None


def apply_list_formatting(
    doc: _Document,
    *,
    include_table_paragraphs: bool,
    left_indent_cm: float = 1.0,
    hanging_indent_cm: float = 1.0,
) -> int:
    """
    Best-effort list unification by normalizing indent/hanging indent.
    """
    changed = 0
    refs = collect_paragraphs(doc, include_table_paragraphs=include_table_paragraphs)
    for ref in refs:
        p = ref.paragraph
        kind = detect_list_kind(p)
        if kind is None:
            continue
        try:
            pf = p.paragraph_format
            pf.left_indent = Cm(float(left_indent_cm))
            pf.first_line_indent = Cm(-float(hanging_indent_cm))
            changed += 1
        except Exception:
            continue
    return changed

