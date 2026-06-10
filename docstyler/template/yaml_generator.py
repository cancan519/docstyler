from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

import yaml


@dataclass(frozen=True)
class GeneratedConfig:
    config: Dict[str, Any]


def _maybe_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _maybe_bool(v: Any) -> Optional[bool]:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    return None


def _non_empty_str(v: Any) -> Optional[str]:
    if isinstance(v, str) and v.strip():
        return v
    return None


def _style_index(dump: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    items = dump.get("styles") or []
    if not isinstance(items, list):
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        name = _non_empty_str(it.get("name"))
        if not name:
            continue
        out[name] = it
    return out


def _infer_heading_styles(style_names: Iterable[str]) -> Dict[int, str]:
    names = set(style_names)
    candidates = [
        ("Heading 1", 1),
        ("Heading 2", 2),
        ("Heading 3", 3),
        ("标题 1", 1),
        ("标题 2", 2),
        ("标题 3", 3),
        ("Title 1", 1),
        ("Title 2", 2),
        ("Title 3", 3),
    ]
    result: Dict[int, str] = {}
    for n, lvl in candidates:
        if n in names and lvl not in result:
            result[lvl] = n
    # fallback to defaults (even if not present)
    if 1 not in result:
        result[1] = "Heading 1"
    if 2 not in result:
        result[2] = "Heading 2"
    if 3 not in result:
        result[3] = "Heading 3"
    return result


def _infer_default_body_style(style_names: Iterable[str]) -> str:
    names = set(style_names)
    for cand in ("Normal", "正文", "Body Text"):
        if cand in names:
            return cand
    return "Normal"


def _default_text_patterns() -> list[dict[str, object]]:
    # A conservative starter set; user can refine in GUI.
    return [
        {"pattern": r"^[0-9]{1,2}\s+", "level": 1},
        {"pattern": r"^[0-9]{1,2}\.[0-9]{1,2}\s*", "level": 2},
        {"pattern": r"^[0-9]{1,2}\.[0-9]{1,2}\.[0-9]{1,2}\s*", "level": 3},
        {"pattern": r"^参考文献[:：]?\s*$", "level": 1},
        {"pattern": r"^致谢[:：]?\s*$", "level": 1},
        {"pattern": r"^摘要[:：]?\s*$", "level": 1},
    ]


def _style_to_yaml_rules(style_dump: Dict[str, Any]) -> Dict[str, Any]:
    font: Dict[str, Any] = {}
    para: Dict[str, Any] = {}

    ascii_name = _non_empty_str(style_dump.get("font_ascii"))
    east_asia = _non_empty_str(style_dump.get("font_east_asia"))
    size_pt = _maybe_float(style_dump.get("size_pt"))
    bold = _maybe_bool(style_dump.get("bold"))
    italic = _maybe_bool(style_dump.get("italic"))

    if ascii_name:
        font["ascii"] = ascii_name
    if east_asia:
        font["eastAsia"] = east_asia
    if size_pt is not None:
        font["size_pt"] = float(size_pt)
    if bold is not None:
        font["bold"] = bool(bold)
    if italic is not None:
        font["italic"] = bool(italic)

    alignment = _non_empty_str(style_dump.get("alignment"))
    if alignment:
        para["alignment"] = alignment
    line_spacing = _maybe_float(style_dump.get("line_spacing"))
    if line_spacing is not None:
        para["line_spacing"] = float(line_spacing)
    space_before = _maybe_float(style_dump.get("space_before_pt"))
    if space_before is not None:
        para["space_before_pt"] = float(space_before)
    space_after = _maybe_float(style_dump.get("space_after_pt"))
    if space_after is not None:
        para["space_after_pt"] = float(space_after)

    # Map indent pt -> chars if possible (style_apply supports first_line_indent_chars)
    first_line_indent_pt = _maybe_float(style_dump.get("first_line_indent_pt"))
    if first_line_indent_pt is not None and size_pt:
        # Approximate: 1 char ~= font size in points
        para["first_line_indent_chars"] = round(float(first_line_indent_pt) / float(size_pt), 3)

    out: Dict[str, Any] = {}
    if font:
        out["font"] = font
    if para:
        out["paragraph"] = para
    return out


def generate_config_from_template_dump(dump: Dict[str, Any]) -> GeneratedConfig:
    idx = _style_index(dump)
    style_names = list(idx.keys())

    styles: Dict[str, Any] = {}
    for name, sd in idx.items():
        if sd.get("style_type") != "paragraph":
            continue
        rules = _style_to_yaml_rules(sd)
        if rules:
            styles[name] = rules

    default_body_style = _infer_default_body_style(style_names)
    heading_styles = _infer_heading_styles(style_names)

    config: Dict[str, Any] = {
        "scope": {"include_table_paragraphs": True},
        "level_mapping": {
            "default_body_style": default_body_style,
            "heading_styles": heading_styles,
            "text_patterns": _default_text_patterns(),
        },
        "styles": styles,
    }

    return GeneratedConfig(config=config)


def save_generated_config_yaml(gen: GeneratedConfig, path: str | Path) -> None:
    p = Path(path)
    if not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(gen.config, allow_unicode=True, sort_keys=False), encoding="utf-8")

