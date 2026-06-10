from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union, Literal


LengthSpec = Dict[str, int]  # {"min": 10} or {"max": 20} or {"min": 10, "max": 20}
DetectSpec = Union[str, Sequence[str], Mapping[str, Any]]


@dataclass(frozen=True)
class BleachDslConfig:
    preserve_run_styles: Optional[List[str]] = None
    strip_manual_heading_numbering: Optional[bool] = None


@dataclass(frozen=True)
class PageConfig:
    margin_top: Optional[str] = None
    margin_bottom: Optional[str] = None
    margin_left: Optional[str] = None
    margin_right: Optional[str] = None


@dataclass(frozen=True)
class DocumentConfig:
    page: PageConfig = PageConfig()
    bleach: Optional[BleachDslConfig] = None


@dataclass(frozen=True)
class StructureRule:
    name: str
    detect: Optional[DetectSpec] = None
    style: Optional[str] = None


@dataclass(frozen=True)
class TableConfig:
    align: Optional[str] = None
    width: Optional[str] = None  # "auto" | "fixed"
    column_widths: Optional[List[str]] = None


@dataclass(frozen=True)
class ReferenceConfig:
    detect: Optional[str] = None
    style: Optional[str] = None


CaptionKind = Literal["figure", "table", "equation"]


@dataclass(frozen=True)
class TocConfig:
    enabled: bool = False
    max_level: int = 3
    title: str = "目录"
    # If true, generate TOC when missing (Windows+Word only)
    generate_if_missing: bool = False


@dataclass(frozen=True)
class MultilevelHeadingNumbering:
    enabled: bool = False
    max_level: int = 3
    # bind numbering to these paragraph styles (typically Heading 1..N)
    styles: Optional[List[str]] = None
    # formats per level like ["%1", "%1.%2", "%1.%2.%3"]
    formats: Optional[List[str]] = None
    separator: str = "."


@dataclass(frozen=True)
class NumberingConfig:
    headings: MultilevelHeadingNumbering = MultilevelHeadingNumbering()


@dataclass(frozen=True)
class CaptionDetectConfig:
    patterns: Optional[List[str]] = None
    style: Optional[str] = None


@dataclass(frozen=True)
class CaptionsConfig:
    figure: CaptionDetectConfig = CaptionDetectConfig()
    table: CaptionDetectConfig = CaptionDetectConfig()
    equation: CaptionDetectConfig = CaptionDetectConfig()
    # Windows+Word only: use chapter numbering like 3-1
    chapter_numbering: bool = False
    chapter_heading_style: str = "Heading 1"
    chapter_separator: str = "-"


@dataclass(frozen=True)
class SectionPaginationRule:
    name: str
    # detect rule by keyword/regex; for MVP accept keyword str
    detect: Optional[DetectSpec] = None
    # page number format: "roman" | "arabic"
    number_format: Optional[str] = None
    start_at: Optional[int] = None
    show_page_number: Optional[bool] = None


@dataclass(frozen=True)
class SectionsConfig:
    rules: Optional[List[SectionPaginationRule]] = None


@dataclass(frozen=True)
class DslConfig:
    document: DocumentConfig
    structure: List[StructureRule]
    style: Mapping[str, Mapping[str, Any]]
    table: Mapping[str, TableConfig]
    reference: Optional[ReferenceConfig] = None
    numbering: Optional[NumberingConfig] = None
    toc: Optional[TocConfig] = None
    captions: Optional[CaptionsConfig] = None
    sections: Optional[SectionsConfig] = None

