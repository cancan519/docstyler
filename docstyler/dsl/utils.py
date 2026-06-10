from __future__ import annotations

import re
from typing import Optional

from docx.shared import Cm, Inches, Pt


_LEN_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(cm|mm|in|pt)?\s*$", re.IGNORECASE)


def parse_length_to_docx(value: str):
    """
    Parse lengths like '2.5cm', '10mm', '1in', '12pt' into python-docx Length.
    Defaults to cm if unit missing.
    """
    m = _LEN_RE.match(value or "")
    if not m:
        raise ValueError(f"Invalid length: {value!r}")
    num = float(m.group(1))
    unit = (m.group(2) or "cm").lower()
    if unit == "cm":
        return Cm(num)
    if unit == "mm":
        return Cm(num / 10.0)
    if unit == "in":
        return Inches(num)
    if unit == "pt":
        return Pt(num)
    raise ValueError(f"Unsupported unit: {unit!r}")


def is_regex_pattern(s: str) -> bool:
    # Heuristic: treat strings containing typical regex metacharacters as regex
    return any(ch in s for ch in ("^", "$", "\\", ".", "*", "+", "?", "[", "]", "(", ")", "{", "}", "|"))

