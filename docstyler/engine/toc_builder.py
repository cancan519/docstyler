from __future__ import annotations

import logging
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

log = logging.getLogger(__name__)


def _p_append_run_fld_char(paragraph_el: OxmlElement, fld_type: str) -> None:
    r = OxmlElement("w:r")
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), fld_type)
    r.append(fc)
    paragraph_el.append(r)


def _p_append_run_instr(paragraph_el: OxmlElement, text: str) -> None:
    r = OxmlElement("w:r")
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = text
    r.append(it)
    paragraph_el.append(r)


def _p_append_run_text(paragraph_el: OxmlElement, text: str) -> None:
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    r.append(t)
    paragraph_el.append(r)


def insert_toc_field(
    docx_path: str | Path,
    *,
    max_level: int = 3,
    title: str = "目录",
    generate_if_missing: bool = True,
) -> bool:
    """
    Insert a TOC field paragraph after the first paragraph whose text matches `title`.
    Word / WPS will render entries after the user updates fields.
    """
    p = Path(docx_path)
    if not p.exists():
        raise FileNotFoundError(str(p))

    doc = Document(str(p))
    norm_title = title.strip().replace("\u3000", " ")
    anchor_idx: int | None = None
    for i, para in enumerate(doc.paragraphs):
        t = (para.text or "").strip().replace("\u3000", " ")
        if t == norm_title:
            anchor_idx = i
            break

    if anchor_idx is None:
        if not generate_if_missing:
            log.warning("toc_builder: no title %r; skip", title)
            return False
        body = doc.element.body
        new_el = OxmlElement("w:p")
        body.insert(0, new_el)
        title_para = Paragraph(new_el, doc)
        title_para.add_run(title)
        anchor_idx = 0

    anchor = doc.paragraphs[anchor_idx]
    new_p_el = OxmlElement("w:p")
    anchor._element.addnext(new_p_el)

    ml = max(1, min(int(max_level), 9))
    _p_append_run_fld_char(new_p_el, "begin")
    _p_append_run_instr(new_p_el, f'TOC \\o "1-{ml}" \\h \\z \\u')
    _p_append_run_fld_char(new_p_el, "separate")
    _p_append_run_text(new_p_el, "（在 Word / WPS 中右键此域 → 更新域）")
    _p_append_run_fld_char(new_p_el, "end")

    doc.save(str(p))
    return True
