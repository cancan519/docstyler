from __future__ import annotations

from docx import Document
from typing import Dict, Any


def parse_template(template_path: str) -> Dict[str, Any]:
    """
    解析模板文档，提取模板结构
    
    Args:
        template_path: 模板文件路径
        
    Returns:
        模板结构字典
    """
    doc = Document(template_path)
    
    schema = {}
    schema["page"] = extract_page(doc)
    schema["headings"] = extract_heading_styles(doc)
    schema["tables"] = extract_table_layout(doc)
    
    return schema


def extract_page(doc: Document) -> Dict[str, Any]:
    """
    提取页面布局信息
    
    Args:
        doc: Document对象
        
    Returns:
        页面布局字典
    """
    section = doc.sections[0]
    
    return {
        "top": section.top_margin.pt,
        "bottom": section.bottom_margin.pt,
        "left": section.left_margin.pt,
        "right": section.right_margin.pt
    }


def extract_heading_styles(doc: Document) -> Dict[int, str]:
    """
    提取标题样式
    
    Args:
        doc: Document对象
        
    Returns:
        标题级别到样式名称的映射
    """
    styles = {}
    
    for style in doc.styles:
        if style.name.startswith("Heading") or style.name.startswith("标题"):
            try:
                if style.name.startswith("Heading"):
                    level = int(style.name.split(" ")[1])
                elif style.name.startswith("标题"):
                    level = int(style.name.split(" ")[1])
                styles[level] = style.name
            except:
                pass
    
    return styles


def extract_table_layout(doc: Document) -> Dict[str, Any]:
    """
    提取表格布局
    
    Args:
        doc: Document对象
        
    Returns:
        表格布局信息
    """
    for table in doc.tables:
        widths = []
        for cell in table.rows[0].cells:
            widths.append(cell.width.pt)
        return {"widths": widths}
    
    return {"widths": []}
