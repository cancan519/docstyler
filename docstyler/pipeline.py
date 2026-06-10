from __future__ import annotations

from typing import Any, Dict, List, Optional

from docx import Document

from .loader import InternalConfig, load_and_normalize_config
from .models import DocModel, DocParagraph, ParagraphContext
from .rules import RuleEngine


def _build_doc_model(doc: Document) -> DocModel:
    """Pass1: scan the document and build a simple paragraph list."""
    paragraphs: List[DocParagraph] = []
    for idx, p in enumerate(doc.paragraphs):
        text = p.text or ""
        style_name = p.style.name if p.style is not None else ""
        paragraphs.append(
            DocParagraph(
                index=idx,
                text=text,
                original_style_name=style_name,
                in_table=False,
            )
        )
    return DocModel(paragraphs=paragraphs)


def _analyze_structure(model: DocModel, cfg: InternalConfig, engine: RuleEngine) -> None:
    """
    Pass2/3: infer heading levels and coarse sections (toc, references, body).

    This is intentionally conservative: we rely on detection rules and a few
    simple heuristics (e.g. section title keywords).
    """
    in_references = False
    in_toc = False

    for para in model.paragraphs:
        ctx = ParagraphContext(
            index=para.index,
            in_table=para.in_table,
            in_figure=False,
            section=None,
            heading_level=None,
        )

        # Rough pre-section detection from raw text
        txt = (para.text or "").strip()
        if not in_references and "参考文献" in txt:
            in_references = True
            in_toc = False
        if not in_toc and ("目 录" in txt or txt == "目录"):
            in_toc = True

        if in_references:
            ctx.section = "references"
        elif in_toc:
            ctx.section = "toc"

        match = engine.match(para.text, ctx)
        if match:
            para.inferred_role = match.role
            para.inferred_level = match.level
            para.inferred_style_key = match.style_key
            if match.role == "heading":
                ctx.heading_level = match.level
        else:
            para.inferred_role = None
            para.inferred_level = None
            para.inferred_style_key = None


def _apply_styles(doc: Document, model: DocModel, cfg: InternalConfig) -> None:
    """
    Final pass: apply paragraph styles based on inferred roles + style keys.

    This layer delegates to the existing ensure_paragraph_style logic in
    apply_yaml_styles (for backward compatibility) by assigning paragraph.style
    names；之后再按角色处理文中引用上标，避免覆盖段落样式。
    """
    from apply_yaml_styles import (  # type: ignore
        ensure_paragraph_style,
        normalize_inline_citations,
        rebuild_paragraph_with_citations,
    )

    # Prepare style definitions from InternalConfig
    style_defs: Dict[str, Dict[str, Any]] = {}
    for key, style_cfg in cfg.styles.items():
        style_defs[key] = style_cfg

    # Map style key -> actual style name
    style_name_map: Dict[str, str] = {}
    for key, style_cfg in style_defs.items():
        style_name_map[key] = style_cfg.get("name", key)

    # Ensure all styles exist in the document
    for key, style_cfg in style_defs.items():
        actual_name = style_name_map[key]
        ensure_paragraph_style(doc, actual_name, style_cfg)

    for para in model.paragraphs:
        if para.inferred_style_key:
            style_key = para.inferred_style_key
            actual_name = style_name_map.get(style_key, style_key)
        else:
            # 优先使用body_chinese样式
            if "body_chinese" in style_name_map:
                actual_name = style_name_map["body_chinese"]
            # 其次使用配置文件中指定的 default_body_style
            elif "level_mapping" in cfg.raw and "default_body_style" in cfg.raw["level_mapping"]:
                default_body_style = cfg.raw["level_mapping"]["default_body_style"]
                if default_body_style in style_name_map:
                    actual_name = style_name_map[default_body_style]
                else:
                    actual_name = default_body_style
            else:
                continue

        try:
            paragraph = doc.paragraphs[para.index]
            paragraph.style = actual_name
        except Exception:
            # Best-effort: skip if style cannot be applied
            continue

        # 在应用样式之后，再做引用上标处理，避免 run 重建破坏段落样式
        if para.inferred_role in ("reference", "references", None, "body"):
            original_text = paragraph.text or ""
            normalized = normalize_inline_citations(original_text)
            rebuild_paragraph_with_citations(paragraph, normalized)


def run_docstyler(input_path: str, output_path: str, config_path: str) -> None:
    """
    High-level engine entry used by CLI:

        run_docstyler(input.docx, output.docx, config.yaml)
    """
    from apply_yaml_styles import apply_page_settings  # type: ignore

    cfg = load_and_normalize_config(config_path)
    doc = Document(input_path)

    rule_engine = RuleEngine(cfg)
    model = _build_doc_model(doc)
    _analyze_structure(model, cfg, rule_engine)
    _apply_styles(doc, model, cfg)
    apply_page_settings(doc, cfg.raw)

    doc.save(output_path)
