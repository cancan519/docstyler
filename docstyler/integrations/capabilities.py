from __future__ import annotations

import shutil
import subprocess
from typing import Any


def _has_cmd(name: str) -> bool:
    return shutil.which(name) is not None


def _check_win32() -> bool:
    try:
        import win32com.client  # noqa: F401, WPS433

        return True
    except Exception:
        return False


def detect_capabilities() -> dict[str, Any]:
    """Runtime tools for doc conversion / optional Word COM."""
    return {
        "word_com": _check_win32(),
        "pandoc": _has_cmd("pandoc"),
        "libreoffice": _has_cmd("soffice") or _has_cmd("soffice.bin"),
        "toc_xml": True,
        "numbering_xml": True,
    }


def pandoc_version_line() -> str | None:
    if not _has_cmd("pandoc"):
        return None
    try:
        r = subprocess.run(["pandoc", "--version"], capture_output=True, text=True, timeout=5, check=False)
        if r.stdout:
            return r.stdout.splitlines()[0].strip()
    except OSError:
        return None
    return None
