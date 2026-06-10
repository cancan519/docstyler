from __future__ import annotations

import re
from typing import Optional


def detect_heading_level(text: str) -> Optional[int]:
    """
    检测标题级别
    
    Args:
        text: 段落文本
        
    Returns:
        标题级别 (1-3) 或 None
    """
    if re.match(r"^\d+\.\d+\.\d+\s", text):
        return 3
    if re.match(r"^\d+\.\d+\s", text):
        return 2
    if re.match(r"^\d+\s", text):
        return 1
    return None
