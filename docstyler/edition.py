from __future__ import annotations

import os


def is_student_edition() -> bool:
    """
    Student / Community build: no forced activation (see 商业版.md).
    Set DOCSTYLER_EDITION=pro for Pro / Institutional behavior.
    """
    return os.environ.get("DOCSTYLER_EDITION", "student").strip().lower() != "pro"


def is_pro_edition() -> bool:
    return not is_student_edition()
