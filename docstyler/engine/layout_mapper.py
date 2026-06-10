from __future__ import annotations

from docx import Document
from typing import Dict, Any
from docstyler.parser.template_parser import parse_template
from docstyler.parser.document_parser import parse_document
from docstyler.engine.style_mapper import map_style
from docstyler.engine.table_mapper import apply_table_layout
from docstyler.builder.doc_builder import build_document


def format_document(thesis_path: str, template_path: str) -> Document:
    """
    格式化文档
    
    Args:
        thesis_path: 文档文件路径
        template_path: 模板文件路径
        
    Returns:
        格式化后的Document对象
    """
    # 解析模板
    template_schema = parse_template(template_path)
    
    # 加载文档文档
    doc = Document(thesis_path)
    
    # 解析文档结构
    structure = parse_document(doc)
    
    # 映射样式
    for block in structure:
        block["style"] = map_style(block, template_schema)
    
    # 构建新文档
    new_doc = build_document(structure, template_schema)
    
    # 应用表格布局
    table_schema = template_schema.get("tables", {}).get("widths", [])
    if table_schema:
        for table in new_doc.tables:
            apply_table_layout(table, table_schema)
    
    return new_doc
