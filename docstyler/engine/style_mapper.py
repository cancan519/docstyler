from __future__ import annotations

from typing import Dict, Any, Optional


def map_style(block: Dict[str, Any], template: Dict[str, Any]) -> Optional[str]:
    """
    映射文档结构到模板样式
    
    Args:
        block: 文档块信息
        template: 模板结构
        
    Returns:
        映射后的样式名称
    """
    if block["type"] == "heading":
        level = block["level"]
        heading_styles = template.get("headings", {})
        return heading_styles.get(level)
    
    if block["type"] == "paragraph":
        return template.get("paragraph", {}).get("body", "Normal")
    
    if block["type"] == "abstract":
        return "Abstract"
    
    if block["type"] == "reference_section":
        return template.get("headings", {}).get(1, "Heading 1")
    
    if block["type"] == "acknowledgement":
        return template.get("headings", {}).get(1, "Heading 1")
    
    return None
