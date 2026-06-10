from __future__ import annotations

from pathlib import Path

from docx.document import Document as _Document


def save_document(doc: _Document, path: str | Path) -> None:
    p = Path(path)
    if not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(p))

