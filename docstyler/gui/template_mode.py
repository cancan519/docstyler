from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from PySide6 import QtWidgets

from docstyler.integrations.llm_yaml import generate_yaml_from_structure_json, is_llm_configured
from docstyler.template.docx_structure_dump import dump_docx_structure, dump_docx_structure_to_json
from docstyler.template.dsl_generator import generate_dsl_from_template_docx, save_dsl_yaml
from docstyler.template.style_cluster import structure_with_clusters
from docstyler.template.parser import dump_template_styles, save_template_dump
from docstyler.template.yaml_generator import generate_config_from_template_dump, save_generated_config_yaml
from docstyler.gui.ui_flags import SHOW_AI_YAML_UI


class TemplateModeWidget(QtWidgets.QWidget):
    """
    V3.md 模式2（模板学习模式）：
    上传模板 -> 自动解析样式 -> 生成 YAML/DSL 规则 -> 保存为文件
    """

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None):
        super().__init__(parent)
        self._template_path: Optional[Path] = None
        self._dump: Optional[Dict[str, Any]] = None
        self._legacy_cfg: Optional[Dict[str, Any]] = None
        self._dsl_cfg: Optional[Dict[str, Any]] = None

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        box = QtWidgets.QGroupBox("模板学习", self)
        form = QtWidgets.QFormLayout(box)

        self._tpl_edit = QtWidgets.QLineEdit(self)
        self._btn_tpl = QtWidgets.QPushButton("选择…", self)
        self._btn_tpl.clicked.connect(self._pick_template)
        form.addRow("上传模板", self._hbox(self._tpl_edit, self._btn_tpl))

        self._btn_analyze = QtWidgets.QPushButton("分析模板", self)
        self._btn_analyze.clicked.connect(self._analyze)
        form.addRow("", self._btn_analyze)

        self._chk_cluster_first = QtWidgets.QCheckBox("AI 生成前先聚类样式（更稳定）", self)
        self._btn_ai_yaml = QtWidgets.QPushButton("AI 生成 YAML", self)
        self._btn_ai_yaml.clicked.connect(self._ai_generate_yaml)
        self._btn_ai_yaml.setEnabled(is_llm_configured())
        form.addRow("", self._chk_cluster_first)
        form.addRow("", self._btn_ai_yaml)
        if not SHOW_AI_YAML_UI:
            self._chk_cluster_first.setVisible(False)
            self._btn_ai_yaml.setVisible(False)

        btns = QtWidgets.QHBoxLayout()
        self._btn_save_legacy = QtWidgets.QPushButton("保存 legacy YAML", self)
        self._btn_save_dsl = QtWidgets.QPushButton("保存 DSL YAML", self)
        self._btn_save_dump = QtWidgets.QPushButton("保存样式 dump（json）", self)
        self._btn_save_legacy.clicked.connect(self._save_legacy)
        self._btn_save_dsl.clicked.connect(self._save_dsl)
        self._btn_save_dump.clicked.connect(self._save_dump)
        for b in (self._btn_save_legacy, self._btn_save_dsl, self._btn_save_dump):
            b.setEnabled(False)
            btns.addWidget(b)
        btns.addStretch(1)
        form.addRow("保存模板", btns)

        root.addWidget(box)

        self._preview = QtWidgets.QPlainTextEdit(self)
        self._preview.setReadOnly(True)
        self._preview.setMaximumBlockCount(800)
        root.addWidget(self._preview, 1)

    @staticmethod
    def _hbox(*widgets: QtWidgets.QWidget) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        for x in widgets:
            layout.addWidget(x)
        return w

    def _append(self, msg: str) -> None:
        self._preview.appendPlainText(msg)

    def _pick_template(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "选择模板", "", "Word 模板 (*.docx)")
        if not path:
            return
        self._template_path = Path(path)
        self._tpl_edit.setText(path)
        self._dump = None
        self._legacy_cfg = None
        self._dsl_cfg = None
        self._preview.setPlainText("")
        for b in (self._btn_save_legacy, self._btn_save_dsl, self._btn_save_dump):
            b.setEnabled(False)
        self._btn_ai_yaml.setEnabled(is_llm_configured())

    def _read_template(self) -> bool:
        p = self._tpl_edit.text().strip()
        if p:
            self._template_path = Path(p)
        if self._template_path is None or not self._template_path.exists():
            QtWidgets.QMessageBox.warning(self, "缺少模板", "请选择有效的模板 .docx 文件。")
            return False
        if self._template_path.suffix.lower() != ".docx":
            QtWidgets.QMessageBox.warning(self, "模板格式不支持", "模板学习模式目前仅支持 .docx。")
            return False
        return True

    def _analyze(self) -> None:
        if not self._read_template():
            return
        assert self._template_path is not None

        try:
            dump = dump_template_styles(self._template_path)
            legacy = generate_config_from_template_dump(dump)
            dsl = generate_dsl_from_template_docx(self._template_path)
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "分析失败", str(e))
            return

        self._dump = dump
        self._legacy_cfg = legacy.config
        self._dsl_cfg = dsl

        for b in (self._btn_save_legacy, self._btn_save_dsl, self._btn_save_dump):
            b.setEnabled(True)

        style_count = 0
        try:
            items = dump.get("styles") or []
            if isinstance(items, list):
                style_count = len(items)
        except Exception:
            style_count = 0

        self._preview.setPlainText("")
        self._append(f"分析完成：样式数（paragraph+character）≈ {style_count}")
        self._append("")
        self._append("=== DSL YAML（预览） ===")
        self._append(yaml.safe_dump(dsl, allow_unicode=True, sort_keys=False))
        self._append("")
        self._append("=== legacy YAML（预览） ===")
        self._append(yaml.safe_dump(self._legacy_cfg, allow_unicode=True, sort_keys=False))

    def _ai_generate_yaml(self) -> None:
        if not self._read_template():
            return
        assert self._template_path is not None
        if not is_llm_configured():
            QtWidgets.QMessageBox.warning(
                self,
                "未配置 LLM",
                "请设置环境变量 DOCSTYLER_LLM_API_KEY（以及可选的 DOCSTYLER_LLM_BASE_URL、DOCSTYLER_LLM_MODEL）后重试。",
            )
            return
        self._preview.setPlainText("")
        self._append("正在提取文档结构…")
        QtWidgets.QApplication.processEvents()
        try:
            structure = dump_docx_structure(
                self._template_path,
                include_paragraphs=True,
                max_paragraphs=150,
                paragraph_text_max_len=120,
            )
            if self._chk_cluster_first.isChecked():
                structure = structure_with_clusters(structure, max_paragraphs=80)
            structure_json = json.dumps(structure, ensure_ascii=False, indent=2)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "结构提取失败", str(e))
            return
        self._append("正在调用大模型生成 YAML…")
        QtWidgets.QApplication.processEvents()
        yaml_dict, err = generate_yaml_from_structure_json(
            structure_json,
            validate_with_dsl=True,
        )
        if err and not yaml_dict:
            QtWidgets.QMessageBox.critical(self, "AI 生成失败", err)
            return
        if err:
            QtWidgets.QMessageBox.warning(self, "DSL 校验提示", err)
        self._dsl_cfg = yaml_dict
        self._legacy_cfg = yaml_dict
        for b in (self._btn_save_legacy, self._btn_save_dsl, self._btn_save_dump):
            b.setEnabled(True)
        self._preview.setPlainText("")
        self._append("=== AI 生成 YAML（预览） ===")
        self._append(yaml.safe_dump(yaml_dict, allow_unicode=True, sort_keys=False))
        if err:
            self._append("")
            self._append(f"（提示：{err}）")

    def _save_legacy(self) -> None:
        if self._legacy_cfg is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "保存 legacy YAML", "school_template.yaml", "YAML (*.yaml)")
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() != ".yaml":
            p = p.with_suffix(".yaml")
        try:
            from docstyler.template.yaml_generator import GeneratedConfig  # noqa: WPS433

            save_generated_config_yaml(GeneratedConfig(config=self._legacy_cfg), p)
            QtWidgets.QMessageBox.information(self, "已保存", f"已保存：\n{p}")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "保存失败", str(e))

    def _save_dsl(self) -> None:
        if self._dsl_cfg is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "保存 DSL YAML", "school_template.dsl.yaml", "YAML (*.yaml)")
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() != ".yaml":
            p = p.with_suffix(".yaml")
        try:
            save_dsl_yaml(self._dsl_cfg, p)
            QtWidgets.QMessageBox.information(self, "已保存", f"已保存：\n{p}")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "保存失败", str(e))

    def _save_dump(self) -> None:
        if self._dump is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "保存样式 dump", "template_dump.json", "JSON (*.json)")
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() != ".json":
            p = p.with_suffix(".json")
        try:
            save_template_dump(self._dump, p)
            # extra: pretty preview for quick grep
            if not p.exists():
                p.write_text(json.dumps(self._dump, ensure_ascii=False, indent=2), encoding="utf-8")
            QtWidgets.QMessageBox.information(self, "已保存", f"已保存：\n{p}")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "保存失败", str(e))

