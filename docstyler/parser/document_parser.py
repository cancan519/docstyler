from __future__ import annotations

from docx import Document
from typing import List, Dict, Any
from docstyler.engine.structure_detector import detect_heading_level


def parse_document(doc: Document) -> List[Dict[str, Any]]:
    """
    解析文档，提取文档结构
    
    Args:
        doc: Document对象
        
    Returns:
        文档结构列表
    """
    blocks = []
    
    for p in doc.paragraphs:
        text = p.text.strip()
        
        if not text:
            continue
        
        block = classify_paragraph(text)
        blocks.append(block)
    
    return blocks


def classify_paragraph(text: str) -> Dict[str, Any]:
    """
    分类段落类型
    
    Args:
        text: 段落文本
        
    Returns:
        段落块信息
    """
    # 检测标题级别
    level = detect_heading_level(text)
    
    if level:
        return {
            "type": "heading",
            "level": level,
            "text": text,
            "style": f"Heading {level}"
        }
    
    # 检测其他类型
    if "摘要" in text or "Abstract" in text:
        return {
            "type": "abstract",
            "text": text,
            "style": "Abstract"
        }
    
    if "参考文献" in text or "References" in text:
        return {
            "type": "reference_section",
            "text": text,
            "style": "Heading 1"
        }
    
    if "致谢" in text or "Acknowledgements" in text:
        return {
            "type": "acknowledgement",
            "text": text,
            "style": "Heading 1"
        }
    
    # 默认为正文段落
    return {
        "type": "paragraph",
        "text": text,
        "style": "Normal"
    }
