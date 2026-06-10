from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


JsonDict = Dict[str, Any]


@dataclass
class ParagraphContext:
    """Lightweight context information for rule matching."""

    index: int
    in_table: bool = False
    in_figure: bool = False
    section: Optional[str] = None  # e.g. "toc", "references"
    heading_level: Optional[int] = None


@dataclass
class MatchResult:
    rule_id: str
    role: str
    level: Optional[int]
    style_key: Optional[str]


@dataclass
class DocParagraph:
    """Intermediate model representing a paragraph in the document."""

    index: int
    text: str
    original_style_name: str
    in_table: bool = False
    inferred_role: Optional[str] = None
    inferred_level: Optional[int] = None
    inferred_style_key: Optional[str] = None
    section: Optional[str] = None


@dataclass
class DocModel:
    """In-memory representation of the document used for multi-pass analysis."""

    paragraphs: List[DocParagraph]

