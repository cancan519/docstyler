from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import yaml


JsonDict = Dict[str, Any]


@dataclass
class DetectionRule:
    """Normalized detection rule used by the rule engine."""

    id: str
    role: str  # heading|toc|reference|caption_figure|caption_table|body|other
    level: Optional[int] = None
    detect_patterns: List[str] = field(default_factory=list)
    exclude_patterns: List[str] = field(default_factory=list)
    priority: int = 0
    apply_style_key: Optional[str] = None
    apply_to: Optional[JsonDict] = None  # e.g. {"section": "references"} / {"range": {...}}


@dataclass
class PageConfig:
    raw: JsonDict


@dataclass
class InternalConfig:
    """Engine-facing unified configuration."""

    styles: Dict[str, JsonDict]
    rules: List[DetectionRule]
    scope: JsonDict
    page: PageConfig
    raw: JsonDict


def _load_yaml(path: str) -> JsonDict:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"YAML config root must be a mapping, got {type(data)!r}")
    return data


def _normalize_styles(raw: JsonDict) -> Dict[str, JsonDict]:
    """
    Normalize various style blocks into a unified styles mapping:

    - School DSL like `styles.body_chinese: { name, font, ... }`
    - Legacy `styles` from config.example.yaml
    """
    styles: Dict[str, JsonDict] = {}

    raw_styles = raw.get("styles") or {}
    if isinstance(raw_styles, dict):
        for key, cfg in raw_styles.items():
            if not isinstance(cfg, dict):
                continue
            normalized = cfg.copy()

            # For DSL 样式, 常见字段是扁平的: font / size / alignment / line_spacing 等
            # 引擎内部希望有两层: font / paragraph
            font_cfg = normalized.get("font")
            paragraph_cfg: Dict[str, Any] = {}

            # 把常见段落字段归到 paragraph 下（即使外层也保留，方便兼容旧逻辑）
            for para_key in [
                "alignment",
                "align",
                "line_spacing",
                "spacing_before",
                "spacing_after",
                "space_before_pt",
                "space_after_pt",
                "first_line_indent",
                "first_line_indent_chars",
                "hanging_indent",
                "hanging_indent_chars",
            ]:
                if para_key in normalized:
                    paragraph_cfg[para_key] = normalized[para_key]

            if paragraph_cfg:
                existing_para = normalized.get("paragraph") or {}
                if isinstance(existing_para, dict):
                    merged = existing_para.copy()
                    merged.update(paragraph_cfg)
                    normalized["paragraph"] = merged
                else:
                    normalized["paragraph"] = paragraph_cfg

            # 确保 font 子 dict 存在
            if isinstance(font_cfg, dict):
                normalized["font"] = font_cfg

            styles[str(key)] = normalized

    return styles


def _collect_list(obj: Any) -> List[str]:
    if obj is None:
        return []
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, Sequence):
        return [str(x) for x in obj if isinstance(x, (str, bytes)) or x is not None]
    return []


def _normalize_detection_rules(raw: JsonDict, styles: Dict[str, JsonDict]) -> List[DetectionRule]:
    """
    Turn various detection sections into a flat list of DetectionRule.

    Supported sources:
    - detection.heading_patterns / reference_patterns / toc_patterns / caption_patterns
    - legacy level_mapping.text_patterns + heading_styles
    """
    rules: List[DetectionRule] = []
    detection = raw.get("detection") or {}

    # --------- heading_patterns (DSL) ----------
    heading_patterns = detection.get("heading_patterns") or {}
    exclude_heading_patterns = detection.get("exclude_heading_patterns") or {}
    priority_cfg = detection.get("priority", {}) or {}

    if isinstance(heading_patterns, dict):
        for key, patterns in heading_patterns.items():
            include = _collect_list(patterns)
            if not include:
                continue
            exclude = _collect_list(exclude_heading_patterns.get(key)) if isinstance(
                exclude_heading_patterns, dict
            ) else []

            # Infer level from key suffix like heading1/heading2/heading3
            level: Optional[int] = None
            for prefix in ("heading", "title"):
                if str(key).lower().startswith(prefix):
                    tail = str(key)[len(prefix) :]
                    if tail.isdigit():
                        level = int(tail)
                        break

            # Try to map to style key; default to same key name
            style_key = str(key)
            if style_key not in styles:
                for s_key, cfg in styles.items():
                    if str(cfg.get("name", "")).lower() == str(key).lower():
                        style_key = s_key
                        break

            prio = 0
            if isinstance(priority_cfg, dict):
                try:
                    prio = int(priority_cfg.get(key, 0))
                except Exception:
                    prio = 0

            rules.append(
                DetectionRule(
                    id=f"heading:{key}",
                    role="heading",
                    level=level,
                    detect_patterns=include,
                    exclude_patterns=exclude,
                    priority=prio,
                    apply_style_key=style_key,
                    apply_to=None,
                )
            )

    # --------- reference_patterns (DSL) ----------
    ref_patterns = detection.get("reference_patterns")
    if ref_patterns:
        include = _collect_list(ref_patterns)
        if include:
            # 找到一个最合理的参考文献样式
            ref_style_key = "reference"
            for s_key, cfg in styles.items():
                key_l = s_key.lower()
                name_l = str(cfg.get("name", "")).lower()
                if "reference" in key_l or "参考文献" in name_l:
                    ref_style_key = s_key
                    break

            rules.append(
                DetectionRule(
                    id="reference:paragraph",
                    role="reference",
                    level=None,
                    detect_patterns=include,
                    exclude_patterns=[],
                    priority=0,
                    apply_style_key=ref_style_key,
                    apply_to={"section": "references"},
                )
            )

    # --------- toc_patterns (DSL) ----------
    toc_patterns = detection.get("toc_patterns")
    if toc_patterns:
        include = _collect_list(toc_patterns)
        if include:
            rules.append(
                DetectionRule(
                    id="toc:paragraph",
                    role="toc",
                    level=None,
                    detect_patterns=include,
                    exclude_patterns=[],
                    priority=0,
                    apply_style_key=None,
                    apply_to={"section": "toc"},
                )
            )

    # --------- caption_patterns (DSL) ----------
    caption_patterns = detection.get("caption_patterns") or {}
    if isinstance(caption_patterns, dict):
        fig_pat = caption_patterns.get("figure")
        if fig_pat:
            rules.append(
                DetectionRule(
                    id="caption:figure",
                    role="caption_figure",
                    level=None,
                    detect_patterns=_collect_list(fig_pat),
                    exclude_patterns=[],
                    priority=0,
                    apply_style_key=None,
                    apply_to=None,
                )
            )
        tab_pat = caption_patterns.get("table")
        if tab_pat:
            rules.append(
                DetectionRule(
                    id="caption:table",
                    role="caption_table",
                    level=None,
                    detect_patterns=_collect_list(tab_pat),
                    exclude_patterns=[],
                    priority=0,
                    apply_style_key=None,
                    apply_to=None,
                )
            )

    # --------- legacy level_mapping (config.example.yaml) ----------
    level_mapping = raw.get("level_mapping") or {}
    text_patterns = level_mapping.get("text_patterns") or []
    heading_styles = level_mapping.get("heading_styles") or {}
    if isinstance(text_patterns, list) and heading_styles:
        for item in text_patterns:
            if not isinstance(item, dict):
                continue
            pattern = item.get("pattern")
            level = item.get("level")
            if not pattern or level is None:
                continue
            try:
                level_int = int(level)
            except Exception:
                level_int = None

            style_name = heading_styles.get(level)
            style_key: Optional[str] = None
            if style_name:
                # Find a style key whose name matches this heading style
                for s_key, cfg in styles.items():
                    if cfg.get("name") == style_name or s_key == style_name:
                        style_key = s_key
                        break

            rules.append(
                DetectionRule(
                    id=f"legacy-heading:{level}",
                    role="heading",
                    level=level_int,
                    detect_patterns=[str(pattern)],
                    exclude_patterns=[],
                    priority=0,
                    apply_style_key=style_key,
                    apply_to=None,
                )
            )

    return rules


def load_and_normalize_config(path: str) -> InternalConfig:
    """
    Load a YAML template (school DSL or legacy config) and convert it into
    a unified InternalConfig that the engine and rule layer can consume.
    """
    raw = _load_yaml(path)

    styles = _normalize_styles(raw)
    rules = _normalize_detection_rules(raw, styles)
    scope = raw.get("scope") or {}
    page_cfg = PageConfig(raw=raw.get("page") or {})

    return InternalConfig(
        styles=styles,
        rules=rules,
        scope=scope,
        page=page_cfg,
        raw=raw,
    )


def builtin_thesis_yaml_path() -> Path:
    return Path(__file__).resolve().parent / "builtin_thesis.yaml"


def load_builtin_rules_raw() -> JsonDict:
    """Load built-in thesis YAML (school-template shape; normalized by load_dsl_config_from_raw)."""
    p = builtin_thesis_yaml_path()
    return _load_yaml(str(p))


def load_builtin_dsl_config():
    """Return DslConfig for the bundled 通用毕业论文 rule."""
    from docstyler.dsl.yaml_loader import load_dsl_config_from_raw

    return load_dsl_config_from_raw(load_builtin_rules_raw())


def detect_config_format(raw: JsonDict) -> str:
    """Return 'dsl' | 'legacy' | 'unknown' for a YAML root dict (before or after partial normalize)."""
    if not isinstance(raw, dict):
        return "unknown"
    if "document" in raw or "structure" in raw:
        return "dsl"
    style_blk = raw.get("style")
    if isinstance(style_blk, dict) and style_blk:
        return "dsl"
    if isinstance(raw.get("styles"), dict) and isinstance(raw.get("detection"), dict):
        return "dsl"
    if "scope" in raw or "level_mapping" in raw:
        return "legacy"
    return "unknown"
