from __future__ import annotations

import re
from typing import Optional

from docx.text.paragraph import Paragraph


_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\d+(\.\d+)*\s+"),  # 1. / 1.2.3
    re.compile(r"^第[一二三四五六七八九十]+章\s*"),  # 第一章
    re.compile(r"^[一二三四五六七八九十]+[、.．]\s*"),  # 一、 / 一. / 一．
]


def _strip_prefix_chars_inplace(paragraph: Paragraph, n: int) -> None:
    """
    Remove first n characters from the paragraph text while preserving remaining runs as much as possible.
    """
    if n <= 0:
        return
    remain = n
    for run in list(paragraph.runs):
        if remain <= 0:
            break
        t = run.text or ""
        if not t:
            continue
        if len(t) <= remain:
            remain -= len(t)
            run.text = ""
        else:
            run.text = t[remain:]
            remain = 0


def strip_manual_heading_numbering(paragraph: Paragraph) -> Optional[str]:
    """
    Strip common manual heading numbering prefixes like '1. ', '第一章', '一、'.

    Returns removed prefix if stripped, else None.
    """
    txt = paragraph.text or ""
    stripped = txt.lstrip()
    leading_ws = len(txt) - len(stripped)
    for pat in _PATTERNS:
        m = pat.match(stripped)
        if not m:
            continue
        prefix_len = leading_ws + m.end()
        _strip_prefix_chars_inplace(paragraph, prefix_len)
        return txt[:prefix_len]
    return None

