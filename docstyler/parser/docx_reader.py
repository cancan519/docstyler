from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, List, Literal, Optional, Tuple

from docx.document import Document as _Document
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph
from docx import Document


ParagraphSource = Literal["body", "table"]


@dataclass(frozen=True)
class ParagraphRef:
    paragraph: Paragraph
    source: ParagraphSource
    table_path: Optional[Tuple[int, int, int]] = None
    # table_path: (table_index, row_index, cell_index) when source == "table"


def load_docx(path: str | Path) -> _Document:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"文件不存在: {str(p)}")
    if p.stat().st_size == 0:
        raise ValueError(f"文件为空: {str(p)}")

    try:
        # python-docx will raise if not a valid docx package.
        return Document(str(p))
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"加载文档失败: {str(e)}") from e


def iter_body_paragraphs(doc: _Document) -> Iterator[ParagraphRef]:
    for p in doc.paragraphs:
        yield ParagraphRef(paragraph=p, source="body")


def _iter_table_cells_with_path(doc: _Document) -> Iterator[Tuple[int, int, int, _Cell]]:
    for t_i, table in enumerate(doc.tables):
        for r_i, row in enumerate(table.rows):
            for c_i, cell in enumerate(row.cells):
                yield t_i, r_i, c_i, cell


def iter_table_paragraphs(doc: _Document) -> Iterator[ParagraphRef]:
    for t_i, r_i, c_i, cell in _iter_table_cells_with_path(doc):
        for p in cell.paragraphs:
            yield ParagraphRef(paragraph=p, source="table", table_path=(t_i, r_i, c_i))


def iter_all_paragraphs(doc: _Document, include_table_paragraphs: bool) -> Iterator[ParagraphRef]:
    yield from iter_body_paragraphs(doc)
    if include_table_paragraphs:
        yield from iter_table_paragraphs(doc)


def collect_paragraphs(doc: _Document, include_table_paragraphs: bool) -> List[ParagraphRef]:
    return list(iter_all_paragraphs(doc, include_table_paragraphs=include_table_paragraphs))

