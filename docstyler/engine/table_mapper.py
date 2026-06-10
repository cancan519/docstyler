from __future__ import annotations

from docx import Document
from docx.shared import Inches
from typing import List


def apply_table_layout(table, schema: List[float]):
    """
    应用表格布局
    
    Args:
        table: 表格对象
        schema: 列宽列表
    """
    for row in table.rows:
        for i, cell in enumerate(row.cells):
            if i < len(schema):
                # 转换为Inches单位
                cell.width = Inches(schema[i] / 72)  # 1 inch = 72 points
