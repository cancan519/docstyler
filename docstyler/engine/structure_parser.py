from __future__ import annotations

import re
from typing import Optional


def detect_structure(text: str) -> str:
    """
    基于规则识别文档结构
    
    Args:
        text: 段落文本
        
    Returns:
        识别的结构类型
    """
    if not text:
        return "Normal"
    
    # 三级标题: 1.1.1
    if re.match(r"^\d+\.\d+\.\d+", text):
        return "Heading3"
    
    # 二级标题: 1.1
    if re.match(r"^\d+\.\d+", text):
        return "Heading2"
    
    # 一级标题: 1
    if re.match(r"^\d+\s", text):
        return "Heading1"
    
    # 参考文献: [1]
    if re.match(r"^\[\d+\]", text):
        return "Reference"
    
    # 图标题: 图1
    if re.match(r"^图\d+", text):
        return "Caption"
    
    # 表标题: 表1
    if re.match(r"^表\d+", text):
        return "Caption"
    
    return "Normal"


def detect_heading_level(text: str) -> Optional[int]:
    """
    检测标题级别
    
    Args:
        text: 段落文本
        
    Returns:
        标题级别 (1-3) 或 None
    """
    if re.match(r"^\d+\.\d+\.\d+", text):
        return 3
    if re.match(r"^\d+\.\d+", text):
        return 2
    if re.match(r"^\d+\s", text):
        return 1
    return None
