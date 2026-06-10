from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import yaml


@dataclass(frozen=True)
class BleachConfig:
    """
    Control what run-level formatting should be preserved during bleach/reset.

    preserve_run_styles items are symbolic names, e.g.:
    - italic, bold, underline, size, name, color, highlight
    """

    preserve_run_styles: List[str] = None  # type: ignore[assignment]
    strip_manual_heading_numbering: bool = True


@dataclass(frozen=True)
class TextPatternRule:
    pattern: str
    level: int


@dataclass(frozen=True)
class ScopeConfig:
    include_table_paragraphs: bool = True


@dataclass(frozen=True)
class LevelMappingConfig:
    default_body_style: str = "Normal"
    heading_styles: Mapping[int, str] = None  # type: ignore[assignment]
    text_patterns: List[TextPatternRule] = None  # type: ignore[assignment]


@dataclass(frozen=True)
class DocStylerConfig:
    scope: ScopeConfig
    level_mapping: LevelMappingConfig
    styles: Mapping[str, Mapping[str, Any]]
    bleach: BleachConfig = BleachConfig()


def _as_bool(v: Any, default: bool) -> bool:
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in {"true", "1", "yes", "y", "on"}:
            return True
        if s in {"false", "0", "no", "n", "off"}:
            return False
    raise ValueError(f"Invalid boolean value: {v!r}")


def load_config(path: str | Path) -> DocStylerConfig:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(str(p))

    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("Config root must be a mapping")

    scope_raw = raw.get("scope") or {}
    if not isinstance(scope_raw, dict):
        raise ValueError("scope must be a mapping")
    scope = ScopeConfig(
        include_table_paragraphs=_as_bool(scope_raw.get("include_table_paragraphs"), True)
    )

    lm_raw = raw.get("level_mapping") or {}
    if not isinstance(lm_raw, dict):
        raise ValueError("level_mapping must be a mapping")

    default_body_style = lm_raw.get("default_body_style") or "Normal"
    if not isinstance(default_body_style, str):
        raise ValueError("level_mapping.default_body_style must be a string")

    heading_styles_raw = lm_raw.get("heading_styles") or {1: "Heading 1", 2: "Heading 2", 3: "Heading 3"}
    if not isinstance(heading_styles_raw, dict):
        raise ValueError("level_mapping.heading_styles must be a mapping")
    heading_styles: Dict[int, str] = {}
    for k, v in heading_styles_raw.items():
        try:
            ik = int(k)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"heading_styles key must be int-like, got {k!r}") from e
        if not isinstance(v, str):
            raise ValueError(f"heading_styles[{k!r}] must be a string")
        heading_styles[ik] = v

    text_patterns_raw = lm_raw.get("text_patterns") or []
    if not isinstance(text_patterns_raw, list):
        raise ValueError("level_mapping.text_patterns must be a list")
    text_patterns: List[TextPatternRule] = []
    for i, item in enumerate(text_patterns_raw):
        if not isinstance(item, dict):
            raise ValueError(f"text_patterns[{i}] must be a mapping")
        pat = item.get("pattern")
        lvl = item.get("level")
        if not isinstance(pat, str) or not pat.strip():
            raise ValueError(f"text_patterns[{i}].pattern must be non-empty string")
        if lvl is None:
            raise ValueError(f"text_patterns[{i}].level is required")
        try:
            ilvl = int(lvl)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"text_patterns[{i}].level must be int-like") from e
        text_patterns.append(TextPatternRule(pattern=pat, level=ilvl))

    level_mapping = LevelMappingConfig(
        default_body_style=default_body_style,
        heading_styles=heading_styles,
        text_patterns=text_patterns,
    )

    styles_raw = raw.get("styles") or {}
    if not isinstance(styles_raw, dict):
        raise ValueError("styles must be a mapping of styleName -> rules")
    # Keep raw dict for flexibility; downstream code validates fields as needed.
    styles: Dict[str, Mapping[str, Any]] = {}
    for name, rules in styles_raw.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("styles keys must be non-empty strings")
        if not isinstance(rules, dict):
            raise ValueError(f"styles[{name!r}] must be a mapping")
        styles[name] = rules

    bleach_raw = raw.get("bleach") or {}
    if not isinstance(bleach_raw, dict):
        raise ValueError("bleach must be a mapping")
    preserve_raw = bleach_raw.get("preserve_run_styles") or []
    if not isinstance(preserve_raw, list) or not all(isinstance(x, str) for x in preserve_raw):
        raise ValueError("bleach.preserve_run_styles must be a list of strings")
    strip_manual = bleach_raw.get("strip_manual_heading_numbering")
    if strip_manual is None:
        strip_manual_bool = True
    else:
        strip_manual_bool = _as_bool(strip_manual, True)
    bleach = BleachConfig(
        preserve_run_styles=[x.strip() for x in preserve_raw if isinstance(x, str) and x.strip()],
        strip_manual_heading_numbering=strip_manual_bool,
    )

    return DocStylerConfig(scope=scope, level_mapping=level_mapping, styles=styles, bleach=bleach)

