from __future__ import annotations

import re
from typing import Optional

from docx.text.paragraph import Paragraph

# 同时匹配方括号 [1]、[1-3] 与全角方括号 【1】、【1-3】，仅上标括号及其中数字
_CITATION_PATTERN = re.compile(
    r"[\【\[](\d+(?:[-,]\d+)*)[\】\]]"
)


def format_reference(paragraph: Paragraph, *, pattern: Optional[str] = None) -> int:
    """
    处理参考文献格式：仅将 [1]、[1-3]、【1】等引用标记设为上标，前后文字保持正文基线。

    通过按引用拆分 run 再重建，避免整段 run（如「等(2021)[9]在」）被整体设为上标。
    pattern 参数保留以兼容调用方，实际始终同时匹配 [] 与 【】。
    """
    text = paragraph.text or ""
    stripped = text.strip()
    # 参考文献列表项通常以 [1] 开头，不改为上标
    if stripped.startswith("[") or stripped.startswith("【"):
        return 0

    # 统一匹配 [] 与 【】，只对引用部分上标
    regex = _CITATION_PATTERN
    if not regex.search(text):
        return 0

    count = 0
    current_style = paragraph.style

    # 保存原 run 的格式，用于恢复非引用部分的格式
    original_runs = []
    for run in paragraph.runs:
        original_runs.append({
            "text": run.text,
            "bold": run.font.bold,
            "italic": run.font.italic,
            "underline": run.font.underline,
            "superscript": run.font.superscript,
            "subscript": run.font.subscript,
            "color": run.font.color.rgb if run.font.color and run.font.color.rgb else None,
        })

    # 清空原有 runs
    for r in list(paragraph.runs):
        paragraph._element.remove(r._element)

    run_index = 0
    last_end = 0
    for m in regex.finditer(text):
        if m.start() > last_end:
            normal = text[last_end : m.start()]
            if normal:
                run = paragraph.add_run(normal)
                if run_index < len(original_runs):
                    o = original_runs[run_index]
                    run.font.bold = o["bold"]
                    run.font.italic = o["italic"]
                    run.font.underline = o["underline"]
                    run.font.superscript = o["superscript"]
                    run.font.subscript = o["subscript"]
                    if o["color"]:
                        run.font.color.rgb = o["color"]
                run_index += 1
        cite_run = paragraph.add_run(m.group(0))
        cite_run.font.superscript = True
        if run_index < len(original_runs):
            o = original_runs[run_index]
            cite_run.font.bold = o["bold"]
            cite_run.font.italic = o["italic"]
            cite_run.font.underline = o["underline"]
            if o["color"]:
                cite_run.font.color.rgb = o["color"]
        run_index += 1
        count += 1
        last_end = m.end()

    if last_end < len(text):
        tail = text[last_end:]
        if tail:
            run = paragraph.add_run(tail)
            if run_index < len(original_runs):
                o = original_runs[run_index]
                run.font.bold = o["bold"]
                run.font.italic = o["italic"]
                run.font.underline = o["underline"]
                run.font.superscript = o["superscript"]
                run.font.subscript = o["subscript"]
                if o["color"]:
                    run.font.color.rgb = o["color"]

    paragraph.style = current_style
    return count


def process_references_in_document(doc, *, pattern: str = r"\[(\d+(-\d+)?)\]") -> int:
    """
    处理整个文档中的参考文献格式
    
    Args:
        doc: 文档对象
        
    Returns:
        处理的参考文献数量
    """
    total_count = 0
    
    for para in doc.paragraphs:
        total_count += format_reference(para, pattern=pattern)
    
    # 处理表格中的参考文献
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    total_count += format_reference(para, pattern=pattern)
    
    return total_count
