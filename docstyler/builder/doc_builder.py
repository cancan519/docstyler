from __future__ import annotations

from docx import Document
from typing import List, Dict, Any


def build_document(structure: List[Dict[str, Any]], template: Dict[str, Any]) -> Document:
    """
    根据文档结构构建新的文档
    
    Args:
        structure: 文档结构列表
        template: 模板结构
        
    Returns:
        新的Document对象
    """
    doc = Document()
    
    # 应用页面布局
    section = doc.sections[0]
    page = template.get("page", {})
    from docx.shared import Inches
    section.top_margin = Inches(page.get("top", 2.5) / 72)
    section.bottom_margin = Inches(page.get("bottom", 2.5) / 72)
    section.left_margin = Inches(page.get("left", 3) / 72)
    section.right_margin = Inches(page.get("right", 2) / 72)
    
    # 添加内容
    for block in structure:
        if block["type"] == "heading":
            level = block["level"]
            text = block["text"]
            doc.add_heading(text, level=level)
        elif block["type"] == "paragraph":
            text = block["text"]
            doc.add_paragraph(text)
        elif block["type"] == "abstract":
            text = block["text"]
            para = doc.add_paragraph(text)
            para.style = "Abstract"
        elif block["type"] == "reference_section":
            text = block["text"]
            doc.add_heading(text, level=1)
        elif block["type"] == "acknowledgement":
            text = block["text"]
            doc.add_heading(text, level=1)
    
    return doc
