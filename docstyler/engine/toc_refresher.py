from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def refresh_toc(docx_path: str | Path) -> bool:
    """
    刷新 Word 文档的目录
    
    Args:
        docx_path: 文档路径
        
    Returns:
        是否刷新成功
    """
    try:
        import win32com.client
    except ImportError:
        # 非 Windows 环境或未安装 pywin32
        return False
    
    try:
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        
        # 打开文档
        doc = word.Documents.Open(str(docx_path))
        
        # 刷新目录
        if doc.TablesOfContents.Count > 0:
            for i in range(1, doc.TablesOfContents.Count + 1):
                doc.TablesOfContents(i).Update()
        
        # 保存并关闭
        doc.Save()
        doc.Close()
        word.Quit()
        
        return True
    except Exception as e:
        # 发生错误时尝试关闭 Word
        try:
            word.Quit()
        except:
            pass
        return False


def ensure_toc_refreshed(docx_path: str | Path) -> bool:
    """
    确保目录已刷新
    
    Args:
        docx_path: 文档路径
        
    Returns:
        是否刷新成功
    """
    if not os.name == 'nt':
        # 非 Windows 环境
        return False
    
    return refresh_toc(docx_path)
