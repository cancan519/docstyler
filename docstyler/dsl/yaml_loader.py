from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import yaml

from docstyler.dsl.models import (
    BleachDslConfig,
    CaptionsConfig,
    CaptionDetectConfig,
    DocumentConfig,
    DslConfig,
    MultilevelHeadingNumbering,
    NumberingConfig,
    PageConfig,
    ReferenceConfig,
    SectionPaginationRule,
    SectionsConfig,
    StructureRule,
    TableConfig,
    TocConfig,
)


def _as_mapping(v: Any, *, name: str) -> Mapping[str, Any]:
    if v is None:
        return {}
    if isinstance(v, dict):
        return v
    raise ValueError(f"{name} must be a mapping")


def _as_str(v: Any, *, name: str) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, str) and v.strip():
        return v.strip()
    raise ValueError(f"{name} must be a non-empty string")


def _as_list_str(v: Any, *, name: str) -> Optional[List[str]]:
    if v is None:
        return None
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        return [x for x in v]
    raise ValueError(f"{name} must be a list of strings")


def _as_int(v: Any, *, name: str) -> Optional[int]:
    if v is None:
        return None
    if isinstance(v, int):
        return v
    raise ValueError(f"{name} must be an int")


def _as_bool(v: Any, *, name: str) -> Optional[bool]:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    raise ValueError(f"{name} must be a boolean")


def load_dsl_config(path: str | Path) -> DslConfig:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    return load_dsl_config_from_raw(raw)


def load_dsl_config_from_raw(raw: Any) -> DslConfig:
    """
    Load DSL config from an in-memory YAML object (dict) or None.

    This enables pipelines like:
    template.docx -> generate_dsl_from_template_docx() -> apply to thesis
    without writing intermediate files.
    """
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("DSL config root must be a mapping")

    # Compatibility: allow loading from "school template" YAML shape like:
    # {metadata, page{margin{top..}}, styles{...}, detection{...}, ...}
    raw = _normalize_school_template_yaml_to_dsl_raw(raw)

    doc_raw = _as_mapping(raw.get("document"), name="document")
    page_raw = _as_mapping(doc_raw.get("page"), name="document.page")
    bleach_raw = doc_raw.get("bleach")
    bleach = None
    if bleach_raw is not None:
        if not isinstance(bleach_raw, dict):
            raise ValueError("document.bleach must be a mapping")
        preserve_raw = bleach_raw.get("preserve_run_styles")
        strip_raw = bleach_raw.get("strip_manual_heading_numbering")
        strip_bool = None
        if strip_raw is not None:
            if isinstance(strip_raw, bool):
                strip_bool = strip_raw
            else:
                raise ValueError("document.bleach.strip_manual_heading_numbering must be a boolean")
        if preserve_raw is not None:
            if not isinstance(preserve_raw, list) or not all(isinstance(x, str) for x in preserve_raw):
                raise ValueError("document.bleach.preserve_run_styles must be a list of strings")
            bleach = BleachDslConfig(
                preserve_run_styles=[x.strip() for x in preserve_raw if isinstance(x, str) and x.strip()],
                strip_manual_heading_numbering=strip_bool,
            )
        else:
            bleach = BleachDslConfig(preserve_run_styles=None, strip_manual_heading_numbering=strip_bool)
    document = DocumentConfig(
        page=PageConfig(
            margin_top=_as_str(page_raw.get("margin_top"), name="document.page.margin_top")
            if page_raw.get("margin_top") is not None
            else None,
            margin_bottom=_as_str(page_raw.get("margin_bottom"), name="document.page.margin_bottom")
            if page_raw.get("margin_bottom") is not None
            else None,
            margin_left=_as_str(page_raw.get("margin_left"), name="document.page.margin_left")
            if page_raw.get("margin_left") is not None
            else None,
            margin_right=_as_str(page_raw.get("margin_right"), name="document.page.margin_right")
            if page_raw.get("margin_right") is not None
            else None,
        ),
        bleach=bleach,
    )

    # numbering (optional)
    numbering_cfg = None
    numbering_raw = raw.get("numbering")
    if numbering_raw is not None:
        if not isinstance(numbering_raw, dict):
            raise ValueError("numbering must be a mapping")
        headings_raw = numbering_raw.get("headings") or {}
        if not isinstance(headings_raw, dict):
            raise ValueError("numbering.headings must be a mapping")
        enabled = bool(headings_raw.get("enabled", False))
        max_level = int(headings_raw.get("max_level", 3))
        styles = _as_list_str(headings_raw.get("styles"), name="numbering.headings.styles") if headings_raw.get("styles") is not None else None
        formats = _as_list_str(headings_raw.get("formats"), name="numbering.headings.formats") if headings_raw.get("formats") is not None else None
        separator = headings_raw.get("separator", ".")
        if not isinstance(separator, str):
            raise ValueError("numbering.headings.separator must be a string")
        numbering_cfg = NumberingConfig(
            headings=MultilevelHeadingNumbering(
                enabled=enabled,
                max_level=max_level,
                styles=styles,
                formats=formats,
                separator=separator,
            )
        )

    # toc (optional)
    toc_cfg = None
    toc_raw = raw.get("toc")
    if toc_raw is not None:
        if not isinstance(toc_raw, dict):
            raise ValueError("toc must be a mapping")
        toc_cfg = TocConfig(
            enabled=bool(toc_raw.get("enabled", False)),
            max_level=int(toc_raw.get("max_level", 3)),
            title=str(toc_raw.get("title", "目录")),
            generate_if_missing=bool(toc_raw.get("generate_if_missing", False)),
        )

    # captions (optional)
    captions_cfg = None
    captions_raw = raw.get("captions")
    if captions_raw is not None:
        if not isinstance(captions_raw, dict):
            raise ValueError("captions must be a mapping")

        def _cap_detect(k: str) -> CaptionDetectConfig:
            blk = captions_raw.get(k) or {}
            if not isinstance(blk, dict):
                raise ValueError(f"captions.{k} must be a mapping")
            patterns = _as_list_str(blk.get("patterns"), name=f"captions.{k}.patterns") if blk.get("patterns") is not None else None
            style = _as_str(blk.get("style"), name=f"captions.{k}.style") if blk.get("style") is not None else None
            return CaptionDetectConfig(patterns=patterns, style=style)

        captions_cfg = CaptionsConfig(
            figure=_cap_detect("figure"),
            table=_cap_detect("table"),
            equation=_cap_detect("equation"),
            chapter_numbering=bool(captions_raw.get("chapter_numbering", False)),
            chapter_heading_style=str(captions_raw.get("chapter_heading_style", "Heading 1")),
            chapter_separator=str(captions_raw.get("chapter_separator", "-")),
        )

    # sections (optional, MVP parser)
    sections_cfg = None
    sections_raw = raw.get("sections")
    if sections_raw is not None:
        if not isinstance(sections_raw, dict):
            raise ValueError("sections must be a mapping")
        rules_raw = sections_raw.get("rules")
        rules = None
        if rules_raw is not None:
            if not isinstance(rules_raw, list):
                raise ValueError("sections.rules must be a list")
            rules = []
            for i, it in enumerate(rules_raw):
                if not isinstance(it, dict):
                    raise ValueError(f"sections.rules[{i}] must be a mapping")
                name = it.get("name")
                if not isinstance(name, str) or not name.strip():
                    raise ValueError(f"sections.rules[{i}].name must be a non-empty string")
                detect = it.get("detect")
                if detect is not None and not isinstance(detect, (str, list, dict)):
                    raise ValueError(f"sections.rules[{i}].detect must be string/list/dict")
                rules.append(
                    SectionPaginationRule(
                        name=name.strip(),
                        detect=detect,
                        number_format=_as_str(it.get("number_format"), name=f"sections.rules[{i}].number_format") if it.get("number_format") is not None else None,
                        start_at=_as_int(it.get("start_at"), name=f"sections.rules[{i}].start_at"),
                        show_page_number=_as_bool(it.get("show_page_number"), name=f"sections.rules[{i}].show_page_number"),
                    )
                )
        sections_cfg = SectionsConfig(rules=rules)

    structure_raw = raw.get("structure") or {}
    if not isinstance(structure_raw, dict):
        raise ValueError("structure must be a mapping of ruleName -> rule")
    structure: List[StructureRule] = []
    for name, rule_raw in structure_raw.items():
        if not isinstance(name, str) or not name.strip():
            continue
        if not isinstance(rule_raw, dict):
            raise ValueError(f"structure.{name} must be a mapping")
        detect = rule_raw.get("detect")
        if detect is not None and not isinstance(detect, (str, list, dict)):
            raise ValueError(f"structure.{name}.detect must be string/list/dict")
        if isinstance(detect, list) and not all(isinstance(x, str) for x in detect):
            raise ValueError(f"structure.{name}.detect must be list of strings")
        if isinstance(detect, dict):
            # Supported forms:
            # - {regex: "..."} or {keyword: "..."} or {length: {min: 3, max: 20}}
            if not any(k in detect for k in ("regex", "keyword", "length")):
                raise ValueError(f"structure.{name}.detect dict must contain regex/keyword/length")
            if "regex" in detect and not isinstance(detect.get("regex"), str):
                raise ValueError(f"structure.{name}.detect.regex must be a string")
            if "keyword" in detect and not isinstance(detect.get("keyword"), str):
                raise ValueError(f"structure.{name}.detect.keyword must be a string")
            if "length" in detect:
                length = detect.get("length")
                if not isinstance(length, dict):
                    raise ValueError(f"structure.{name}.detect.length must be a mapping")
                if "min" in length and not isinstance(length.get("min"), int):
                    raise ValueError(f"structure.{name}.detect.length.min must be int")
                if "max" in length and not isinstance(length.get("max"), int):
                    raise ValueError(f"structure.{name}.detect.length.max must be int")
        style = rule_raw.get("style")
        style_name = _as_str(style, name=f"structure.{name}.style") if style is not None else None
        structure.append(StructureRule(name=name, detect=detect, style=style_name))

    style_raw = raw.get("style") or raw.get("styles") or {}
    if not isinstance(style_raw, dict):
        raise ValueError("style must be a mapping of styleName -> rules")

    # table is optional; support table.default
    table_root = raw.get("table") or {}
    if not isinstance(table_root, dict):
        raise ValueError("table must be a mapping")
    table: Dict[str, TableConfig] = {}
    for k, v in table_root.items():
        if not isinstance(k, str) or not isinstance(v, dict):
            continue
        width = v.get("width")
        if width is not None and not (isinstance(width, str) and width.strip()):
            raise ValueError(f"table.{k}.width must be a string")
        if isinstance(width, str):
            w = width.strip().lower()
            if w not in {"auto", "fixed"}:
                raise ValueError(f"table.{k}.width must be 'auto' or 'fixed'")
        table[k] = TableConfig(
            align=_as_str(v.get("align"), name=f"table.{k}.align") if v.get("align") is not None else None,
            width=width.strip().lower() if isinstance(width, str) else None,
            column_widths=_as_list_str(v.get("column_widths"), name=f"table.{k}.column_widths")
            if v.get("column_widths") is not None
            else None,
        )

    ref_raw = raw.get("reference")
    reference: Optional[ReferenceConfig] = None
    if ref_raw is not None:
        if not isinstance(ref_raw, dict):
            raise ValueError("reference must be a mapping")
        reference = ReferenceConfig(
            detect=_as_str(ref_raw.get("detect"), name="reference.detect") if ref_raw.get("detect") is not None else None,
            style=_as_str(ref_raw.get("style"), name="reference.style") if ref_raw.get("style") is not None else None,
        )

    return DslConfig(
        document=document,
        structure=structure,
        style=style_raw,
        table=table,
        reference=reference,
        numbering=numbering_cfg,
        toc=toc_cfg,
        captions=captions_cfg,
        sections=sections_cfg,
    )


def looks_like_dsl(raw: Any) -> bool:
    if not isinstance(raw, dict):
        return False
    # `reference: {}` must not skip school-template normalization (empty dict is falsy).
    return bool(
        ("structure" in raw and raw.get("structure"))
        or ("document" in raw and raw.get("document"))
        or ("style" in raw and raw.get("style"))
        or ("table" in raw and raw.get("table"))
        or bool(raw.get("reference"))
    )


def _default_word_paragraph_style_name(template_key: str) -> Optional[str]:
    """
    Map common template-rule keys (from LLM / school YAML) to built-in Word paragraph style names.

    Without this, structure rules assign e.g. \"Heading 1\" while style: may only define rules under
    key \"heading1\", so apply_styles updates the wrong style definition.
    """
    k = template_key.strip().lower().replace(" ", "_").replace("-", "_")
    if k in {"heading1", "h1", "一级标题", "标题1"}:
        return "Heading 1"
    if k in {"heading2", "h2", "二级标题", "标题2"}:
        return "Heading 2"
    if k in {"heading3", "h3", "三级标题", "标题3"}:
        return "Heading 3"
    if k in {"heading4", "h4", "四级标题", "标题4"}:
        return "Heading 4"
    if k in {"body_text", "body_chinese", "body", "正文", "论文正文"}:
        return "Normal"
    return None


def _first_float(*vals: Any) -> Optional[float]:
    for v in vals:
        if isinstance(v, (int, float)):
            return float(v)
    return None


def _normalize_school_template_yaml_to_dsl_raw(raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    Accept a richer "template rule" YAML and convert it into DSL raw dict shape.

    Input example keys (subset):
    - page.margin.top/bottom/left/right (pt as number)
    - styles: mapping; each style has fields like name/font/size/bold/alignment/line_spacing/spacing_before/after
    - detection.heading_patterns.*: list of regex strings
    - detection.reference_patterns: list of regex strings

    Output DSL raw keys:
    - document.page.margin_* (string lengths like '72pt' or '2.54cm')
    - structure: mapping name -> {detect, style}
    - style: mapping styleName -> ruleMapping
    - reference: {detect, style}
    """
    # If it's already DSL-like, keep as-is.
    if looks_like_dsl(raw):
        return raw

    page = raw.get("page")
    styles = raw.get("styles")
    detection = raw.get("detection")
    reference = raw.get("reference")
    if page is None and styles is None and detection is None and reference is None:
        return raw

    def _len_pt(v: Any) -> Optional[str]:
        if isinstance(v, (int, float)):
            return f"{float(v):g}pt"
        return None

    # page -> document.page
    doc_page: Dict[str, Any] = {}
    if isinstance(page, dict):
        margin = page.get("margin")
        if isinstance(margin, dict):
            top = _len_pt(margin.get("top"))
            bottom = _len_pt(margin.get("bottom"))
            left = _len_pt(margin.get("left"))
            right = _len_pt(margin.get("right"))
            if top:
                doc_page["margin_top"] = top
            if bottom:
                doc_page["margin_bottom"] = bottom
            if left:
                doc_page["margin_left"] = left
            if right:
                doc_page["margin_right"] = right

    # styles -> DSL style rules
    dsl_style: Dict[str, Any] = {}
    style_name_map: Dict[str, str] = {}
    if isinstance(styles, dict):
        for key, cfg in styles.items():
            if not isinstance(key, str) or not isinstance(cfg, dict):
                continue
            explicit = cfg.get("name") if isinstance(cfg.get("name"), str) and cfg.get("name").strip() else None
            mapped = _default_word_paragraph_style_name(key)
            # Prefer explicit Word name, then logical-key mapping, else raw key.
            style_name = (explicit.strip() if explicit else None) or mapped or key
            style_name_map[key] = style_name
            rules: Dict[str, Any] = {}
            font = cfg.get("font")
            if isinstance(font, str) and font.strip():
                rules["font"] = font.strip()
            size = cfg.get("size")
            if isinstance(size, (int, float)):
                rules["size"] = float(size)
            if cfg.get("bold") is not None:
                rules["bold"] = bool(cfg.get("bold"))
            if cfg.get("italic") is not None:
                rules["italic"] = bool(cfg.get("italic"))
            alignment = cfg.get("alignment") or cfg.get("align")
            if isinstance(alignment, str) and alignment.strip():
                rules["align"] = alignment.strip().lower()
            line_spacing = cfg.get("line_spacing")
            if isinstance(line_spacing, (int, float)):
                rules["line_spacing"] = float(line_spacing)
            before = _first_float(
                cfg.get("space_before_pt"),
                cfg.get("spacing_before"),
                cfg.get("space_before"),
            )
            if before is not None:
                rules["space_before_pt"] = before
            after = _first_float(
                cfg.get("space_after_pt"),
                cfg.get("spacing_after"),
                cfg.get("space_after"),
            )
            if after is not None:
                rules["space_after_pt"] = after
            fl_chars = cfg.get("first_line_indent_chars")
            if isinstance(fl_chars, (int, float)):
                rules["first_line_indent_chars"] = float(fl_chars)
            first_indent = cfg.get("first_line_indent")
            if isinstance(first_indent, (int, float)) and "first_line_indent_chars" not in rules:
                # Legacy: template YAML used first_line_indent as \"chars\" for body indent.
                rules["first_line_indent_chars"] = float(first_indent)
            first_pt = _first_float(cfg.get("first_line_indent_pt"), cfg.get("first_line_indent_points"))
            if first_pt is not None:
                rules["first_line_indent_cm"] = first_pt / 28.3465
            if rules:
                if style_name in dsl_style:
                    merged = dict(dsl_style[style_name])
                    merged.update(rules)
                    dsl_style[style_name] = merged
                else:
                    dsl_style[style_name] = rules

    # detection -> structure rules
    structure: Dict[str, Any] = {}
    if isinstance(detection, dict):
        heading_patterns = detection.get("heading_patterns")
        if isinstance(heading_patterns, dict):
            for k, v in heading_patterns.items():
                if not isinstance(k, str):
                    continue
                if isinstance(v, list) and all(isinstance(x, str) for x in v) and v:
                    # map: heading1 -> Heading 1, heading2 -> Heading 2, ...
                    style = None
                    if k.lower().startswith("heading"):
                        suffix = k.lower().replace("heading", "").strip()
                        if suffix.isdigit():
                            style = f"Heading {int(suffix)}"
                    # also support abstract/toc/reference/ack keywords via regex list but default style to Heading 1
                    structure[k] = {"detect": [x for x in v if isinstance(x, str) and x.strip()], "style": style or "Heading 1"}

        # fallback default body rule
        if "paragraph" not in structure:
            body_style = None
            if "body_chinese" in style_name_map:
                body_style = style_name_map["body_chinese"]
            elif "body_text" in style_name_map:
                body_style = style_name_map["body_text"]
            structure["paragraph"] = {"style": body_style or "Normal"}

    # reference -> DSL reference detect/style
    ref_block = None
    detect_pat: Optional[str] = None
    if isinstance(reference, dict):
        supported = reference.get("supported_formats")
        if isinstance(supported, list) and supported:
            pats = []
            for it in supported:
                if isinstance(it, dict) and isinstance(it.get("pattern"), str) and it.get("pattern").strip():
                    pats.append(it.get("pattern").strip())
            if pats:
                detect_pat = "(" + ")|(".join(pats) + ")"
    if detect_pat is None and isinstance(detection, dict):
        ref_pats = detection.get("reference_patterns")
        if isinstance(ref_pats, list) and all(isinstance(x, str) for x in ref_pats) and ref_pats:
            detect_pat = "(" + ")|(".join([x.strip() for x in ref_pats if x.strip()]) + ")"
    if detect_pat:
        ref_block = {"detect": detect_pat, "style": "Reference"}

    out: Dict[str, Any] = {}
    if doc_page:
        out["document"] = {"page": doc_page}
    if structure:
        out["structure"] = structure
    if dsl_style:
        out["style"] = dsl_style
    if ref_block:
        out["reference"] = ref_block

    # Plain-thesis path: school-template YAML usually targets \"reset + apply styles\".
    # Default document.bleach so run-level junk does not block template fonts (GUI may still control bleach).
    if out:
        doc_blk = out.get("document")
        if not isinstance(doc_blk, dict):
            doc_blk = {}
        if "bleach" not in doc_blk:
            doc_blk["bleach"] = {"strip_manual_heading_numbering": True}
        out["document"] = doc_blk

    # Map school-template `processing` block into DSL `toc` / `numbering` (builtin_thesis.yaml).
    proc = raw.get("processing")
    if isinstance(proc, dict) and out:
        toc_p = proc.get("toc")
        if isinstance(toc_p, dict) and toc_p:
            out["toc"] = {
                "enabled": bool(toc_p.get("enabled", False)),
                "max_level": int(toc_p.get("max_level", 3)),
                "title": str(toc_p.get("title", "目录")),
                "generate_if_missing": bool(toc_p.get("generate_if_missing", True)),
            }
        hn = proc.get("heading_numbering")
        if isinstance(hn, dict) and hn:
            out["numbering"] = {
                "headings": {
                    "enabled": bool(hn.get("enabled", False)),
                    "max_level": int(hn.get("max_level", 3)),
                }
            }

    # Pass through blocks that school-template YAML may define alongside page/styles/detection.
    if out and isinstance(raw, dict):
        if raw.get("captions") is not None and "captions" not in out:
            out["captions"] = raw["captions"]
        if raw.get("sections") is not None and "sections" not in out:
            out["sections"] = raw["sections"]

    # table remains empty; can be extended from richer YAML later.
    return out or raw

