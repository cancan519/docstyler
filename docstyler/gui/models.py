from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from docstyler.engine.bleach import ParagraphDecision
from docstyler.parser.docx_reader import ParagraphRef
from docstyler.dsl.engine import DslDecision


@dataclass
class ReviewRow:
    index: int
    ref: ParagraphRef
    text_preview: str
    current_style: str
    inferred_level: Optional[int]
    suggested_style: str
    rule_name: Optional[str] = None
    override_level: Optional[int] = None
    skip: bool = False

    @property
    def source(self) -> str:
        return self.ref.source

    @property
    def table_path(self) -> Optional[Tuple[int, int, int]]:
        return self.ref.table_path

    def effective_level(self) -> int:
        base = self.inferred_level if self.inferred_level is not None else 0
        return self.override_level if self.override_level is not None else base


def _paragraph_style_name(ref: ParagraphRef) -> str:
    p = ref.paragraph
    try:
        if p.style is not None and p.style.name:
            return str(p.style.name)
    except Exception:
        pass
    return ""


def _preview_text(ref: ParagraphRef, max_len: int = 60) -> str:
    text = (ref.paragraph.text or "").strip().replace("\n", " ")
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def build_review_rows(decisions: list[ParagraphDecision]) -> list[ReviewRow]:
    rows: list[ReviewRow] = []
    for i, d in enumerate(decisions):
        rows.append(
            ReviewRow(
                index=i,
                ref=d.ref,
                text_preview=_preview_text(d.ref),
                current_style=_paragraph_style_name(d.ref),
                inferred_level=d.level,
                suggested_style=d.target_style,
            )
        )
    return rows


def build_review_rows_from_dsl(decisions: list[DslDecision]) -> list[ReviewRow]:
    rows: list[ReviewRow] = []
    for i, d in enumerate(decisions):
        rows.append(
            ReviewRow(
                index=i,
                ref=d.ref,
                text_preview=_preview_text(d.ref),
                current_style=_paragraph_style_name(d.ref),
                inferred_level=None,
                suggested_style=d.target_style or "",
                rule_name=d.rule_name,
            )
        )
    return rows

