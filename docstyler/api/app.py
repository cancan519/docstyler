from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from docstyler.config.yaml_loader import load_config
from docstyler.dsl.applier import apply_page_layout, apply_reference_formatting, apply_table_schema
from docstyler.dsl.engine import plan_paragraphs_by_dsl
from docstyler.dsl.translator import dsl_to_docstyler_config
from docstyler.dsl.yaml_loader import load_dsl_config
from docstyler.engine.bleach import apply_reset, plan_paragraphs
from docstyler.engine.style_apply import apply_styles
from docstyler.engine.toc_builder import insert_toc_field
from docstyler.integrations.doc_converter import convert_doc_to_docx_fallback
from docstyler.integrations import msword_com
from docstyler.integrations.msword import MsWordUnavailable, resave_as_docx
from docstyler.output.writer import save_document
from docstyler.parser.docx_reader import load_docx
from docstyler.template.dsl_generator import generate_dsl_from_template_docx
from docstyler.template.parser import dump_styles_from_docx
from docstyler.template.yaml_generator import generate_config_from_template_dump


app = FastAPI(title="DocStyler API", version="0.2.0")

# In-memory IDs (demo). Replace with persistent storage for production.
_uploaded: Dict[str, Path] = {}


def _uploads_dir() -> Path:
    p = Path(os.getcwd()) / "uploads"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _save_upload(upload: UploadFile) -> Path:
    suffix = Path(upload.filename or "").suffix or ".docx"
    path = _uploads_dir() / f"{uuid.uuid4().hex}{suffix}"
    upload.file.seek(0)
    path.write_bytes(upload.file.read())
    return path


def _ensure_docx(path: Path) -> Path:
    if path.suffix.lower() == ".doc":
        conv = convert_doc_to_docx_fallback(path, path.with_suffix(".converted.docx"))
        if conv is None:
            raise MsWordUnavailable("无法转换 .doc：请安装 Pandoc、LibreOffice 或 Word。")
        return conv
    return path


def _load_docx_with_repair(path: Path):
    try:
        return load_docx(path)
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "Package not found" in msg or "not a zip file" in msg:
            repaired = resave_as_docx(path, path.with_suffix(".repaired.docx"))
            return load_docx(repaired)
        raise


@app.post("/upload-template")
async def upload_template(file: UploadFile = File(...)) -> JSONResponse:
    """
    v2.md: 上传模板 -> template_id
    """
    p = _save_upload(file)
    try:
        p = _ensure_docx(p)
    except MsWordUnavailable as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    template_id = f"t_{uuid.uuid4().hex[:10]}"
    _uploaded[template_id] = p
    return JSONResponse({"template_id": template_id})


@app.post("/upload-doc")
async def upload_doc(file: UploadFile = File(...)) -> JSONResponse:
    """
    v2.md: 上传文档 -> doc_id
    """
    p = _save_upload(file)
    try:
        p = _ensure_docx(p)
    except MsWordUnavailable as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    doc_id = f"d_{uuid.uuid4().hex[:10]}"
    _uploaded[doc_id] = p
    return JSONResponse({"doc_id": doc_id})


@app.post("/parse-template")
async def parse_template(file: UploadFile = File(...)) -> JSONResponse:
    """
    上传模板 .docx，返回：
    - template_dump（完整样式 dump）
    - generated_config（legacy DocStyler YAML 结构，JSON 形式）
    - generated_dsl（DSL YAML 结构，JSON 形式）
    """
    p = _save_upload(file)
    try:
        p = _ensure_docx(p)
    except MsWordUnavailable as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    doc = _load_docx_with_repair(p)
    dump = dump_styles_from_docx(doc)
    legacy = generate_config_from_template_dump(dump)
    dsl = generate_dsl_from_template_docx(p)
    return JSONResponse({"template_dump": dump, "generated_config": legacy.config, "generated_dsl": dsl})


@app.post("/scan")
async def scan(
    docx: UploadFile = File(...),
    config_yaml: UploadFile = File(...),
    config_type: str = Form("legacy"),
    include_table_paragraphs: Optional[bool] = Form(None),
) -> JSONResponse:
    """
    上传文档 + 配置，返回“校对清单”。
    - config_type=legacy：沿用现有 level_mapping/styles
    - config_type=dsl：使用 DSL 的 structure.detect -> style
    """
    doc_path = _save_upload(docx)
    cfg_path = _save_upload(config_yaml)
    try:
        doc_path = _ensure_docx(doc_path)
    except MsWordUnavailable:
        pass
    try:
        doc = _load_docx_with_repair(doc_path)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)}, status_code=400)

    if config_type.lower() == "dsl":
        dsl_cfg = load_dsl_config(cfg_path)
        decisions = plan_paragraphs_by_dsl(
            doc,
            dsl_cfg,
            include_table_paragraphs=include_table_paragraphs if include_table_paragraphs is not None else True,
        )
        payload: list[Dict[str, Any]] = []
        for d in decisions:
            p = d.ref.paragraph
            cur = ""
            try:
                if p.style is not None and p.style.name:
                    cur = str(p.style.name)
            except Exception:
                cur = ""
            payload.append(
                {
                    "source": d.ref.source,
                    "table_path": d.ref.table_path,
                    "text": p.text or "",
                    "current_style": cur,
                    "rule": d.rule_name,
                    "suggested_style": d.target_style,
                }
            )
        return JSONResponse({"count": len(payload), "decisions": payload})

    cfg = load_config(cfg_path)
    if include_table_paragraphs is not None:
        cfg = cfg.__class__(
            scope=cfg.scope.__class__(include_table_paragraphs=include_table_paragraphs),
            level_mapping=cfg.level_mapping,
            styles=cfg.styles,
        )
    decisions = plan_paragraphs(doc, cfg)
    payload = []
    for d in decisions:
        p = d.ref.paragraph
        cur = ""
        try:
            if p.style is not None and p.style.name:
                cur = str(p.style.name)
        except Exception:
            cur = ""
        payload.append(
            {
                "source": d.ref.source,
                "table_path": d.ref.table_path,
                "text": p.text or "",
                "current_style": cur,
                "inferred_level": d.level,
                "suggested_style": d.target_style,
            }
        )
    return JSONResponse({"count": len(payload), "decisions": payload})


@app.post("/format", response_model=None)
async def format_doc(
    template_id: Optional[str] = Form(None),
    doc_id: Optional[str] = Form(None),
    docx: Optional[UploadFile] = File(None),
    config_yaml: Optional[UploadFile] = File(None),
    config_type: str = Form("legacy"),
    bleach: bool = Form(False),
    refresh_toc: bool = Form(False),
):
    """
    v2.md: 支持两种调用方式
    1) template_id + doc_id（重建式排版 pipeline）
    2) docx + config_yaml（样式应用 pipeline，legacy 或 DSL）
    """
    if docx is None or config_yaml is None:
        if not template_id or not doc_id:
            return JSONResponse({"error": "provide docx+config_yaml or template_id+doc_id"}, status_code=400)
        t = _uploaded.get(template_id)
        d = _uploaded.get(doc_id)
        if t is None or d is None:
            return JSONResponse({"error": "invalid template_id/doc_id"}, status_code=400)
        from docstyler.engine.layout_mapper import format_document as rebuild_format

        new_doc = rebuild_format(str(d), str(t))
        out_path = d.with_name("formatted.docx")
        new_doc.save(str(out_path))
        if refresh_toc:
            try:
                insert_toc_field(out_path, max_level=3, title="目录", generate_if_missing=True)
            except Exception:
                pass
            try:
                msword_com.update_toc(out_path)
            except Exception:
                pass
        return FileResponse(
            path=str(out_path),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename="formatted.docx",
        )

    doc_path = _save_upload(docx)
    cfg_path = _save_upload(config_yaml)
    try:
        doc_path = _ensure_docx(doc_path)
    except MsWordUnavailable:
        pass
    doc = _load_docx_with_repair(doc_path)

    if config_type.lower() == "dsl":
        dsl_cfg = load_dsl_config(cfg_path)
        apply_page_layout(doc, dsl_cfg)
        apply_table_schema(doc, dsl_cfg)
        apply_reference_formatting(doc, dsl_cfg)

        decisions = plan_paragraphs_by_dsl(doc, dsl_cfg)
        for d in decisions:
            if not d.target_style:
                continue
            try:
                d.ref.paragraph.style = d.target_style
            except Exception:
                pass

        cfg = dsl_to_docstyler_config(dsl_cfg)
        apply_styles(doc, cfg)
    else:
        cfg = load_config(cfg_path)
        if bleach:
            decisions = plan_paragraphs(doc, cfg)
            preserve = set((cfg.bleach.preserve_run_styles or []))
            apply_reset(decisions, preserve_run_styles=preserve)
        apply_styles(doc, cfg)

    out_path = doc_path.with_name("formatted.docx")
    save_document(doc, out_path)
    if refresh_toc:
        try:
            insert_toc_field(out_path, max_level=3, title="目录", generate_if_missing=True)
        except Exception:
            pass
        try:
            msword_com.update_toc(out_path)
        except Exception:
            pass
    return FileResponse(
        path=str(out_path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename="formatted.docx",
    )

