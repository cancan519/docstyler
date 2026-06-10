"""
Optional: cluster styles by (font, size, bold, alignment) for stable LLM naming.

Produces a compact summary: cluster_id -> representative attributes, reducing tokens
and letting the LLM focus on naming (正文, 一级标题, etc.) instead of raw style list.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple


def _style_key(style: Dict[str, Any]) -> Tuple[Any, ...]:
    """Hash key from style dict (font + size + bold + alignment)."""
    font = style.get("font_east_asia") or style.get("font_ascii") or ""
    size = style.get("size_pt")
    bold = style.get("bold")
    align = style.get("alignment") or ""
    return (str(font).strip(), size, bold, str(align).strip())


def cluster_styles(styles: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """
    Group styles by (font, size_pt, bold, alignment). Return mapping:
    cluster_1 -> { font, size_pt, bold, alignment, style_names: [...] }, ...
    """
    groups: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for s in styles:
        if not isinstance(s, dict):
            continue
        if s.get("style_type") != "paragraph":
            continue
        key = _style_key(s)
        groups.setdefault(key, []).append(s)

    result: Dict[str, Dict[str, Any]] = {}
    for i, (key, group) in enumerate(groups.items(), 1):
        rep = group[0]
        names = [x.get("name") for x in group if x.get("name")]
        result[f"cluster_{i}"] = {
            "font": rep.get("font_east_asia") or rep.get("font_ascii"),
            "size_pt": rep.get("size_pt"),
            "bold": rep.get("bold"),
            "italic": rep.get("italic"),
            "alignment": rep.get("alignment"),
            "line_spacing": rep.get("line_spacing"),
            "space_before_pt": rep.get("space_before_pt"),
            "space_after_pt": rep.get("space_after_pt"),
            "first_line_indent_pt": rep.get("first_line_indent_pt"),
            "style_names": names,
        }
    return result


def structure_with_clusters(
    structure: Dict[str, Any],
    *,
    max_paragraphs: int = 80,
) -> Dict[str, Any]:
    """
    Replace raw styles with cluster summary and optionally trim paragraphs
    for a shorter LLM payload. sections unchanged; styles -> style_clusters.
    """
    styles = structure.get("styles") or []
    clusters = cluster_styles(styles)
    paragraphs = structure.get("paragraphs") or []
    if len(paragraphs) > max_paragraphs:
        paragraphs = paragraphs[:max_paragraphs]
    return {
        "sections": structure.get("sections") or [],
        "style_clusters": clusters,
        "paragraphs": paragraphs,
    }
