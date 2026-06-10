from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import yaml
from datetime import date

from docstyler.template.parser import dump_template_styles


def _pt_to_cm_str(pt: float) -> str:
    # 1 inch = 72pt, 1 inch = 2.54cm
    cm = float(pt) * 2.54 / 72.0
    return f"{cm:.2f}cm"


def generate_dsl_from_template_docx(template_path: str | Path) -> Dict[str, Any]:
    """
    Generate a "learned template rule" YAML dict from a template .docx.

    Output shape follows `yaml模版结构.yaml` (subset):
    - metadata
    - page.margin (pt numbers)
    - styles (basic paragraph style extraction)
    - detection (default regex patterns)

    Note: The runtime engine can load this richer YAML via compatibility adapter
    in `docstyler.dsl.yaml_loader`.
    """
    dump = dump_template_styles(template_path)
    styles = dump.get("styles") or []
    style_rules: Dict[str, Any] = {}
    for s in styles:
        if not isinstance(s, dict):
            continue
        if s.get("style_type") != "paragraph":
            continue
        name = s.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        rules: Dict[str, Any] = {}
        font = s.get("font_east_asia") or s.get("font_ascii")
        if isinstance(font, str) and font.strip():
            rules["font"] = font.strip()
        size = s.get("size_pt")
        if isinstance(size, (int, float)):
            # 统一字号到常见值，避免 11.9 这类浮点误差导致显示成 10.5/12 不准确
            size_val = float(size)
            common_sizes = [8.0, 9.0, 10.0, 10.5, 12.0, 14.0, 15.0, 16.0, 18.0, 20.0, 22.0]
            # 特殊处理12pt（小四），确保11.7-12.3之间的值都对齐到12pt
            if 11.7 <= size_val <= 12.3:
                size_val = 12.0
            else:
                snapped = min(common_sizes, key=lambda v: abs(v - size_val))
                if abs(snapped - size_val) <= 0.3:
                    size_val = snapped
            rules["size"] = size_val
        if s.get("bold") is not None:
            rules["bold"] = bool(s.get("bold"))
        if s.get("italic") is not None:
            rules["italic"] = bool(s.get("italic"))
        align = s.get("alignment")
        if isinstance(align, str) and align.strip():
            rules["align"] = align.strip().lower()
        ls = s.get("line_spacing")
        if isinstance(ls, (int, float)):
            rules["line_spacing"] = float(ls)

        # 段前/段后间距（pt）
        before_pt = s.get("space_before_pt")
        if isinstance(before_pt, (int, float)):
            rules["space_before_pt"] = float(before_pt)
        after_pt = s.get("space_after_pt")
        if isinstance(after_pt, (int, float)):
            rules["space_after_pt"] = float(after_pt)

        # 首行缩进 / 左右缩进：从 pt 推导为 cm 和字符数，便于后续 engine 精确套用
        first_indent_pt = s.get("first_line_indent_pt")
        if isinstance(first_indent_pt, (int, float)):
            # 1cm ≈ 28.3465pt
            first_cm = float(first_indent_pt) / 28.3465
            rules["first_line_indent_cm"] = round(first_cm, 2)
            # 估算“多少个字符”的首行缩进（常见是 2 个中文字符）
            font_size = rules.get("size", 12.0)  # 默认使用12pt（小四）计算
            if font_size > 0:
                approx_chars = float(first_indent_pt) / float(font_size)
                rules["first_line_indent_chars"] = round(approx_chars, 1)

        left_indent_pt = s.get("left_indent_pt")
        if isinstance(left_indent_pt, (int, float)):
            rules["left_indent_cm"] = round(float(left_indent_pt) / 28.3465, 2)
        right_indent_pt = s.get("right_indent_pt")
        if isinstance(right_indent_pt, (int, float)):
            rules["right_indent_cm"] = round(float(right_indent_pt) / 28.3465, 2)

        if rules:
            style_rules[name] = rules

    # Margins: read via python-docx for accuracy (export in pt)
    from docx import Document

    doc = Document(str(template_path))
    sec = doc.sections[0]

    def _margin_pt(m) -> float:  # noqa: ANN001
        if m is None:
            return 72.0
        try:
            return float(m.pt)
        except Exception:
            return 72.0

    learned: Dict[str, Any] = {
        "metadata": {
            "university": "",
            "document_type": "",
            "version": "learned-1.0",
            "last_updated": date.today().strftime("%Y-%m"),
            "language": "zh-CN",
            "encoding": "UTF-8",
        },
        "page": {
            "size": "A4",
            "orientation": "portrait",
            "margin": {
                "top": _margin_pt(sec.top_margin),
                "bottom": _margin_pt(sec.bottom_margin),
                "left": _margin_pt(sec.left_margin),
                "right": _margin_pt(sec.right_margin),
                "gutter": 0,
            },
            "header": {"distance": 15, "enabled": True},
            "footer": {"distance": 15, "enabled": True},
        },
        "styles": {},
        "detection": {
            "heading_patterns": {
                "heading1": [
                    r"^第[一二三四五六七八九十]+章",
                    r"^[一二三四五六七八九十]、",
                    r"^\d+\s",
                    r"^(摘\s*要|Abstract|目\s*录|参考文献|致\s*谢)$",
                ],
                "heading2": [r"^\d+\.\d+\s", r"^\([一二三四五六七八九十]+\)"],
                "heading3": [r"^\d+\.\d+\.\d+\s"],
            },
            "reference_patterns": [r"^\[\d+\]", r"^\d+\.", r"^[A-Z][a-z]+,\s\d{4}"],
        },
        "processing": {
            "update_toc": True,
            "update_captions": False,
            "preserve_original_styles": False,
            "error_handling": {"missing_style": "warn", "invalid_font": "use_default", "log_level": "info"},
        },
        "output": {"format": "docx", "compression": True, "embed_fonts": False, "backup_original": True, "backup_suffix": "_backup"},
    }

    # Map extracted paragraph styles into learned["styles"]
    # Keep it simple: emit a subset fields compatible with the adapter.
    for style_name, rules in style_rules.items():
        # try infer role keys by common names
        key = None
        n = style_name.lower()
        if n in {"normal", "正文", "body text"}:
            key = "body_chinese"
        elif "heading 1" in n or "标题 1" in n or "title 1" in n:
            key = "heading1"
        elif "heading 2" in n or "标题 2" in n or "title 2" in n:
            key = "heading2"
        elif "heading 3" in n or "标题 3" in n or "title 3" in n:
            key = "heading3"
        else:
            # store the rest by sanitized style name
            key = f"style_{style_name}"

        entry: Dict[str, Any] = {"name": style_name}
        if "font" in rules:
            entry["font"] = rules.get("font")
        if "size" in rules:
            entry["size"] = rules.get("size")
        if "bold" in rules:
            entry["bold"] = rules.get("bold")
        if "italic" in rules:
            entry["italic"] = rules.get("italic")
        if "align" in rules:
            # template uses alignment
            entry["alignment"] = rules.get("align")
        if "line_spacing" in rules:
            entry["line_spacing"] = rules.get("line_spacing")
        if "first_line_indent_chars" in rules:
            entry["first_line_indent_chars"] = rules.get("first_line_indent_chars")
        if "space_before_pt" in rules:
            entry["space_before_pt"] = rules.get("space_before_pt")
        if "space_after_pt" in rules:
            entry["space_after_pt"] = rules.get("space_after_pt")
        learned["styles"][key] = entry

    return learned


def save_dsl_yaml(dsl: Dict[str, Any], path: str | Path) -> None:
    p = Path(path)
    if not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(dsl, allow_unicode=True, sort_keys=False), encoding="utf-8")

