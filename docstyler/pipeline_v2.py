from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import time
from typing import Callable, Iterable, Literal, Optional

from docx.document import Document as _Document

from docstyler.config.yaml_loader import DocStylerConfig
from docstyler.dsl.engine import DslDecision, plan_paragraphs_by_dsl
from docstyler.dsl.models import DslConfig
from docstyler.dsl.translator import dsl_to_docstyler_config
from docstyler.engine.bleach import ParagraphDecision, apply_reset, plan_paragraphs
from docstyler.engine.complex_objects import detect_complex_objects, iter_textbox_paragraphs
from docstyler.engine.list_processor import apply_list_formatting
from docstyler.engine.manual_numbering import strip_manual_heading_numbering
from docstyler.engine.style_apply import apply_styles
from docstyler.output.writer import save_document


ConfigType = Literal["legacy", "dsl"]


@dataclass(frozen=True)
class ApplyStats:
    paragraphs_total: int
    paragraphs_styled: int
    paragraphs_failed: int


@dataclass(frozen=True)
class ParagraphFailure:
    source: str
    table_path: Optional[tuple[int, int, int]]
    text_preview: str
    error: str


def _preview(text: str, max_len: int = 120) -> str:
    t = (text or "").strip().replace("\n", " ")
    if len(t) <= max_len:
        return t
    return t[: max_len - 1] + "…"


def apply_legacy_inplace(
    doc: _Document,
    cfg: DocStylerConfig,
    *,
    bleach: bool,
    include_table_paragraphs: Optional[bool] = None,
    progress: Optional[Callable[[int, int], None]] = None,
    timeout_seconds: Optional[float] = 120.0,
) -> tuple[list[ParagraphDecision], ApplyStats, list[ParagraphFailure]]:
    """
    Apply legacy config to an in-memory doc.

    Returns:
    - decisions (for reporting / debugging)
    - stats
    - failures (best-effort)
    """
    if include_table_paragraphs is not None:
        cfg = cfg.__class__(
            scope=cfg.scope.__class__(include_table_paragraphs=include_table_paragraphs),
            level_mapping=cfg.level_mapping,
            styles=cfg.styles,
        )

    decisions = plan_paragraphs(doc, cfg)
    total = len(decisions)
    failures: list[ParagraphFailure] = []
    styled = 0
    _warnings = detect_complex_objects(doc)
    t0 = time.perf_counter()

    if bleach:
        preserve = set((cfg.bleach.preserve_run_styles or []))
        apply_reset(decisions, preserve_run_styles=preserve)
        if getattr(cfg, "bleach", None) is not None and bool(cfg.bleach.strip_manual_heading_numbering):
            for d in decisions:
                if d.level > 0:
                    strip_manual_heading_numbering(d.ref.paragraph)

    for i, d in enumerate(decisions):
        if timeout_seconds is not None and (time.perf_counter() - t0) > float(timeout_seconds):
            raise TimeoutError(f"E102 processing timed out after {timeout_seconds:.0f}s")
        if progress and (i % 50 == 0 or i + 1 == total):
            progress(i + 1, total)
        try:
            d.ref.paragraph.style = d.target_style
            styled += 1
        except Exception as e:  # noqa: BLE001
            failures.append(
                ParagraphFailure(
                    source=d.ref.source,
                    table_path=d.ref.table_path,
                    text_preview=_preview(d.ref.paragraph.text or ""),
                    error=str(e),
                )
            )

    apply_styles(doc, cfg)
    # Best-effort: apply body style to textbox internal paragraphs
    if _warnings.textboxes:
        body_style = cfg.level_mapping.default_body_style
        for p in iter_textbox_paragraphs(doc):
            try:
                p.style = body_style
            except Exception:
                continue
    apply_list_formatting(doc, include_table_paragraphs=cfg.scope.include_table_paragraphs)
    stats = ApplyStats(paragraphs_total=total, paragraphs_styled=styled, paragraphs_failed=len(failures))
    return decisions, stats, failures


def plan_dsl(doc: _Document, dsl_cfg: DslConfig, *, include_table_paragraphs: bool = True) -> list[DslDecision]:
    return plan_paragraphs_by_dsl(doc, dsl_cfg, include_table_paragraphs=include_table_paragraphs)


def apply_dsl_inplace(
    doc: _Document,
    dsl_cfg: DslConfig,
    decisions: Optional[Iterable[DslDecision]] = None,
    *,
    bleach: bool,
    progress: Optional[Callable[[int, int], None]] = None,
    apply_dsl_extras: Optional[Callable[[_Document, DslConfig], None]] = None,
    timeout_seconds: Optional[float] = 120.0,
) -> tuple[list[DslDecision], ApplyStats, list[ParagraphFailure]]:
    """
    Apply DSL config + decisions to an in-memory doc.

    `apply_dsl_extras` is used by GUI/API to run:
      - apply_page_layout
      - apply_table_schema
      - apply_reference_formatting
    """
    if decisions is None:
        decisions_list = plan_dsl(doc, dsl_cfg, include_table_paragraphs=True)
    else:
        decisions_list = list(decisions)

    if apply_dsl_extras is not None:
        apply_dsl_extras(doc, dsl_cfg)

    total = len(decisions_list)
    failures: list[ParagraphFailure] = []
    styled = 0
    t0 = time.perf_counter()

    if bleach:
        preserve = set()
        if dsl_cfg.document.bleach and dsl_cfg.document.bleach.preserve_run_styles:
            preserve = set(dsl_cfg.document.bleach.preserve_run_styles)
        pseudo = [
            ParagraphDecision(ref=d.ref, target_style=d.target_style or "", level=0)
            for d in decisions_list
            if d.target_style
        ]
        apply_reset(pseudo, preserve_run_styles=preserve)
        strip_manual = True
        if dsl_cfg.document.bleach and isinstance(getattr(dsl_cfg.document.bleach, "strip_manual_heading_numbering", None), bool):
            strip_manual = bool(dsl_cfg.document.bleach.strip_manual_heading_numbering)  # type: ignore[attr-defined]
        if strip_manual:
            for d in decisions_list:
                # Best-effort: treat Heading N as "heading"
                if d.target_style and d.target_style.lower().startswith("heading"):
                    strip_manual_heading_numbering(d.ref.paragraph)

    for i, d in enumerate(decisions_list):
        if timeout_seconds is not None and (time.perf_counter() - t0) > float(timeout_seconds):
            raise TimeoutError(f"E102 processing timed out after {timeout_seconds:.0f}s")
        if progress and (i % 50 == 0 or i + 1 == total):
            progress(i + 1, total)
        if not d.target_style:
            continue
        try:
            d.ref.paragraph.style = d.target_style
            styled += 1
        except Exception as e:  # noqa: BLE001
            failures.append(
                ParagraphFailure(
                    source=d.ref.source,
                    table_path=d.ref.table_path,
                    text_preview=_preview(d.ref.paragraph.text or ""),
                    error=str(e),
                )
            )

    legacy_cfg = dsl_to_docstyler_config(dsl_cfg)
    apply_styles(doc, legacy_cfg)
    _warnings = detect_complex_objects(doc)
    if _warnings.textboxes:
        for p in iter_textbox_paragraphs(doc):
            try:
                p.style = "Normal"
            except Exception:
                continue
    apply_list_formatting(doc, include_table_paragraphs=True)
    stats = ApplyStats(paragraphs_total=total, paragraphs_styled=styled, paragraphs_failed=len(failures))
    return decisions_list, stats, failures


def export_docx(doc: _Document, output_path: str | Path) -> None:
    save_document(doc, output_path)

