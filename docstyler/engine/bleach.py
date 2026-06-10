from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from docx.document import Document as _Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from docstyler.config.yaml_loader import DocStylerConfig, TextPatternRule
from docstyler.parser.docx_reader import ParagraphRef, collect_paragraphs


@dataclass(frozen=True)
class ParagraphDecision:
    ref: ParagraphRef
    target_style: str
    level: int


_HEADING_NAME_RE = re.compile(r"heading\s*(\d+)", re.IGNORECASE)


def _compile_text_patterns(rules: Sequence[TextPatternRule]) -> List[Tuple[re.Pattern[str], int]]:
    compiled: List[Tuple[re.Pattern[str], int]] = []
    for r in rules:
        compiled.append((re.compile(r.pattern), r.level))
    return compiled


def _infer_level_from_style_name(style_name: str, heading_styles: Dict[int, str]) -> int:
    # Exact match in configured heading styles
    for lvl, name in heading_styles.items():
        if style_name == name:
            return lvl

    # Match common Heading N naming by regex
    m = _HEADING_NAME_RE.search(style_name)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass

    return 0


def _infer_level_from_text(text: str, compiled_patterns: Sequence[Tuple[re.Pattern[str], int]]) -> int:
    stripped = text.strip()
    if not stripped:
        return 0
    for pattern, level in compiled_patterns:
        if pattern.search(stripped):
            return level
    return 0


def detect_paragraph_level(
    paragraph: Paragraph,
    *,
    heading_styles: Dict[int, str],
    text_patterns: Sequence[Tuple[re.Pattern[str], int]],
) -> int:
    """
    Heuristic mixed detection:
    1) by style.name / Heading N
    2) by text patterns (configurable)
    """
    style_name = ""
    if paragraph.style is not None and paragraph.style.name:
        style_name = paragraph.style.name

    # 1) by style name
    level = _infer_level_from_style_name(style_name, heading_styles)
    if level > 0:
        return level

    # 2) by text patterns
    text = paragraph.text or ""
    level = _infer_level_from_text(text, text_patterns)
    if level > 0:
        return level

    # 0 means body
    return 0


def map_level_to_style(level: int, config: DocStylerConfig) -> str:
    if level <= 0:
        return config.level_mapping.default_body_style
    name = config.level_mapping.heading_styles.get(level)
    if not name:
        # Fallback to default Heading N naming if not configured
        return f"Heading {level}"
    return name


def plan_paragraphs(doc: _Document, config: DocStylerConfig) -> List[ParagraphDecision]:
    compiled_patterns = _compile_text_patterns(config.level_mapping.text_patterns or [])
    heading_styles = dict(config.level_mapping.heading_styles or {})

    include_table = config.scope.include_table_paragraphs
    refs = collect_paragraphs(doc, include_table_paragraphs=include_table)

    decisions: List[ParagraphDecision] = []
    for ref in refs:
        lvl = detect_paragraph_level(
            ref.paragraph,
            heading_styles=heading_styles,
            text_patterns=compiled_patterns,
        )
        target_style = map_level_to_style(lvl, config)
        decisions.append(ParagraphDecision(ref=ref, target_style=target_style, level=lvl))
    return decisions


def _clear_run_formatting(paragraph: Paragraph, *, preserve: Optional[Set[str]] = None) -> None:
    """
    Remove hard-coded formatting from runs so that styles can take effect.
    """
    preserve = preserve or set()
    for run in paragraph.runs:
        font = run.font
        # High-level attributes
        if "name" not in preserve:
            font.name = None
        if "size" not in preserve:
            font.size = None
        if "bold" not in preserve:
            font.bold = None
        if "italic" not in preserve:
            font.italic = None
        if "underline" not in preserve:
            font.underline = None
        if "color" not in preserve:
            font.color.rgb = None if font.color is not None else None

        r = run._r  # low-level element
        rPr = r.rPr
        if rPr is None:
            continue
        # Remove typical direct formatting elements
        for tag in (
            "w:rFonts",
            "w:sz",
            "w:szCs",
            "w:b",
            "w:i",
            "w:u",
            "w:color",
            "w:highlight",
        ):
            # Respect preserve list at low-level too
            if tag == "w:rFonts" and "name" in preserve:
                continue
            if tag in ("w:sz", "w:szCs") and "size" in preserve:
                continue
            if tag == "w:b" and "bold" in preserve:
                continue
            if tag == "w:i" and "italic" in preserve:
                continue
            if tag == "w:u" and "underline" in preserve:
                continue
            if tag == "w:color" and "color" in preserve:
                continue
            if tag == "w:highlight" and "highlight" in preserve:
                continue
            el = rPr.find(qn(tag))
            if el is not None:
                rPr.remove(el)


def apply_reset(decisions: Sequence[ParagraphDecision], *, preserve_run_styles: Optional[Set[str]] = None) -> None:
    """
    Reset each paragraph's style to the target style and clear runs' direct formatting.
    """
    for decision in decisions:
        p = decision.ref.paragraph
        try:
            p.style = decision.target_style
        except Exception:
            # If the style name does not exist yet, we still clear formatting;
            # later style application can create/update the style.
            pass
        _clear_run_formatting(p, preserve=preserve_run_styles)

