from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from docx.document import Document as _Document
from docx.oxml.ns import nsmap
from docx.text.paragraph import Paragraph


@dataclass(frozen=True)
class ComplexObjectWarnings:
    floating_anchors: int = 0
    textboxes: int = 0
    nested_tables: int = 0


def _xpath(doc: _Document, expr: str):
    root = doc.element
    try:
        return root.xpath(expr, namespaces=nsmap)
    except Exception:
        return []


def detect_complex_objects(doc: _Document) -> ComplexObjectWarnings:
    anchors = _xpath(doc, ".//wp:anchor")
    txbx = _xpath(doc, ".//w:txbxContent")
    nested_tables = _xpath(doc, ".//w:tbl//w:tbl")
    return ComplexObjectWarnings(
        floating_anchors=len(anchors),
        textboxes=len(txbx),
        nested_tables=len(nested_tables),
    )


def iter_textbox_paragraphs(doc: _Document) -> Iterable[Paragraph]:
    """
    Yield paragraphs inside textboxes (w:txbxContent).

    Best-effort: python-docx does not officially expose these paragraphs, but wrapping the XML nodes
    as Paragraph objects is typically sufficient for style assignment.
    """
    txbx_ps = _xpath(doc, ".//w:txbxContent//w:p")
    parent = getattr(doc, "_body", None)
    if parent is None:
        return []
    out: list[Paragraph] = []
    for p in txbx_ps:
        try:
            out.append(Paragraph(p, parent))
        except Exception:
            continue
    return out

