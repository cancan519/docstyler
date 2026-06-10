from __future__ import annotations

import re
from docx.text.paragraph import Paragraph


def process_figure_captions(doc) -> dict:
    """
    处理图表标题，自动编号
    
    Args:
        doc: 文档对象
        
    Returns:
        处理结果，包含图表数量
    """
    figure_count = 0
    table_count = 0
    
    for para in doc.paragraphs:
        if is_figure_caption(para.text):
            figure_count += 1
            update_figure_caption(para, figure_count)
        elif is_table_caption(para.text):
            table_count += 1
            update_table_caption(para, table_count)
    
    return {
        "figures": figure_count,
        "tables": table_count
    }


def is_figure_caption(text: str) -> bool:
    """
    判断是否为图标题
    """
    return bool(re.match(r"^图\d+", text.strip()))


def is_table_caption(text: str) -> bool:
    """
    判断是否为表标题
    """
    return bool(re.match(r"^表\d+", text.strip()))


def update_figure_caption(paragraph: Paragraph, number: int) -> None:
    """
    更新图标题编号
    """
    text = paragraph.text
    # 替换编号部分
    new_text = re.sub(r"^图\d+", f"图{number}", text)
    if new_text != text:
        _replace_paragraph_text_keep_first_run(paragraph, new_text)


def update_table_caption(paragraph: Paragraph, number: int) -> None:
    """
    更新表标题编号
    """
    text = paragraph.text
    # 替换编号部分
    new_text = re.sub(r"^表\d+", f"表{number}", text)
    if new_text != text:
        _replace_paragraph_text_keep_first_run(paragraph, new_text)


def _replace_paragraph_text_keep_first_run(paragraph: Paragraph, new_text: str) -> None:
    """
    Replace paragraph text without using paragraph.clear() / paragraph.text assignment,
    to avoid wiping paragraph properties or unexpectedly dropping content in other runs.

    Strategy:
    - If there are runs: set first run text, remove remaining runs.
    - Else: add a run with the new text.
    """
    runs = list(paragraph.runs)
    if not runs:
        paragraph.add_run(new_text)
        return

    runs[0].text = new_text
    for r in runs[1:]:
        try:
            paragraph._p.remove(r._r)  # type: ignore[attr-defined]
        except Exception:
            pass
