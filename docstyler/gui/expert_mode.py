from __future__ import annotations

import sys
import yaml
from dataclasses import replace
from pathlib import Path
from typing import Optional

from PySide6 import QtCore, QtWidgets

from docstyler.config.yaml_loader import DocStylerConfig, ScopeConfig, load_config
from docstyler.dsl.applier import apply_page_layout, apply_reference_formatting, apply_table_schema
from docstyler.dsl.engine import DslDecision, plan_paragraphs_by_dsl
from docstyler.dsl.translator import dsl_to_docstyler_config
from docstyler.dsl.yaml_loader import load_dsl_config
from docstyler.engine.bleach import ParagraphDecision, apply_reset, map_level_to_style, plan_paragraphs
from docstyler.integrations.llm_yaml import generate_yaml_from_structure_json, is_llm_configured
from docstyler.template.docx_structure_dump import dump_docx_structure_to_json
from docstyler.engine.style_apply import apply_styles
from docstyler.gui.models import build_review_rows, build_review_rows_from_dsl
from docstyler.gui.review_dialog import ReviewDialog
from docstyler.engine.toc_builder import insert_toc_field
from docstyler.integrations.doc_converter import convert_doc_to_docx_fallback
from docstyler.integrations.msword import MsWordUnavailable, resave_as_docx
from docstyler.output.writer import save_document
from docstyler.parser.docx_reader import load_docx
from docstyler.gui.ui_flags import SHOW_AI_YAML_UI


class ExpertModeWidget(QtWidgets.QWidget):
    """
    V3.md 模式3（专家模式）：
    保留现有 YAML/DSL + 扫描校对 + 日志等能力，作为开发工具。
    """

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None):
        super().__init__(parent)

        self._input_path: Optional[Path] = None
        self._config_path: Optional[Path] = None
        self._output_path: Optional[Path] = None

        self._doc = None
        self._cfg: Optional[DocStylerConfig] = None
        self._decisions: Optional[list[ParagraphDecision]] = None
        self._dsl_cfg = None
        self._dsl_decisions: Optional[list[DslDecision]] = None

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        form_box = QtWidgets.QGroupBox("专家模式（YAML/DSL）", self)
        form = QtWidgets.QFormLayout(form_box)

        self._input_edit = QtWidgets.QLineEdit(self)
        self._btn_input = QtWidgets.QPushButton("选择…", self)
        self._btn_input.clicked.connect(self._pick_input)
        form.addRow("输入 .docx", self._hbox(self._input_edit, self._btn_input))

        self._config_edit = QtWidgets.QLineEdit(self)
        self._btn_config = QtWidgets.QPushButton("选择…", self)
        self._btn_config.clicked.connect(self._pick_config)
        self._btn_gen_from_docx = QtWidgets.QPushButton("从 docx 生成", self)
        self._btn_gen_from_docx.clicked.connect(self._generate_yaml_from_docx)
        self._btn_gen_from_docx.setEnabled(is_llm_configured())
        if not SHOW_AI_YAML_UI:
            self._btn_gen_from_docx.setVisible(False)
        form.addRow("配置 .yaml", self._hbox(self._config_edit, self._btn_config, self._btn_gen_from_docx))

        self._config_type = QtWidgets.QComboBox(self)
        self._config_type.addItem("legacy（level_mapping/styles）", userData="legacy")
        self._config_type.addItem("DSL（document/structure/style/table）", userData="dsl")
        form.addRow("配置类型", self._config_type)

        self._output_edit = QtWidgets.QLineEdit(self)
        self._btn_output = QtWidgets.QPushButton("选择…", self)
        self._btn_output.clicked.connect(self._pick_output)
        form.addRow("输出 .docx", self._hbox(self._output_edit, self._btn_output))

        self._chk_include_tables = QtWidgets.QCheckBox("包含表格内段落（覆盖 YAML）", self)
        self._chk_include_tables.setTristate(True)
        self._chk_include_tables.setCheckState(QtCore.Qt.PartiallyChecked)  # default: follow YAML
        self._chk_bleach = QtWidgets.QCheckBox("启用漂白（reset 段落样式 + 清 run 直设格式）", self)
        self._chk_update_toc = QtWidgets.QCheckBox("导出后插入目录 TOC 域（XML；在 Word/WPS 中更新域）", self)

        opt_box = QtWidgets.QGroupBox("选项", self)
        opt_layout = QtWidgets.QVBoxLayout(opt_box)
        opt_layout.addWidget(self._chk_include_tables)
        opt_layout.addWidget(self._chk_bleach)
        opt_layout.addWidget(self._chk_update_toc)
        form.addRow(opt_box)

        self._btn_scan = QtWidgets.QPushButton("扫描/校对", self)
        self._btn_apply = QtWidgets.QPushButton("应用并导出", self)
        self._btn_apply.setEnabled(False)
        self._btn_scan.clicked.connect(self._scan_and_review)
        self._btn_apply.clicked.connect(self._apply_and_export)

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.addStretch(1)
        btn_row.addWidget(self._btn_scan)
        btn_row.addWidget(self._btn_apply)
        form.addRow(btn_row)

        root.addWidget(form_box)

        self._status = QtWidgets.QPlainTextEdit(self)
        self._status.setReadOnly(True)
        self._status.setMaximumBlockCount(300)
        root.addWidget(self._status, 1)

        self._set_defaults()

    @staticmethod
    def _hbox(*widgets: QtWidgets.QWidget) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        for x in widgets:
            layout.addWidget(x)
        return w

    def _log(self, msg: str) -> None:
        self._status.appendPlainText(msg)

    def _set_defaults(self) -> None:
        if getattr(sys, "frozen", False):
            root = Path(sys._MEIPASS)
        else:
            root = Path(__file__).resolve().parents[2]
        example = root / "config.example.yaml"
        if example.exists():
            self._config_path = example
            self._config_edit.setText(str(example))

    def _pick_input(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "选择输入文档", "", "Word 文档 (*.docx *.doc)")
        if not path:
            return
        self._input_path = Path(path)
        self._input_edit.setText(path)
        if self._output_path is None:
            out = self._input_path.with_name(self._input_path.stem + "_styled.docx")
            self._output_path = out
            self._output_edit.setText(str(out))

    def _pick_config(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "选择配置 .yaml", "", "YAML (*.yaml *.yml)")
        if not path:
            return
        self._config_path = Path(path)
        self._config_edit.setText(path)

    def _generate_yaml_from_docx(self) -> None:
        if not is_llm_configured():
            QtWidgets.QMessageBox.warning(
                self,
                "未配置 LLM",
                "请设置环境变量 DOCSTYLER_LLM_API_KEY（以及可选的 DOCSTYLER_LLM_BASE_URL、DOCSTYLER_LLM_MODEL）后重试。",
            )
            return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "选择 docx 以生成 YAML", "", "Word 文档 (*.docx *.doc)")
        if not path:
            return
        docx_path = Path(path)
        self._log("正在提取文档结构…")
        QtWidgets.QApplication.processEvents()
        try:
            structure_json = dump_docx_structure_to_json(
                docx_path,
                include_paragraphs=True,
                max_paragraphs=150,
                paragraph_text_max_len=120,
            )
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "结构提取失败", str(e))
            return
        self._log("正在调用大模型生成 YAML…")
        QtWidgets.QApplication.processEvents()
        yaml_dict, err = generate_yaml_from_structure_json(structure_json, validate_with_dsl=True)
        if err and not yaml_dict:
            QtWidgets.QMessageBox.critical(self, "AI 生成失败", err)
            return
        if err:
            QtWidgets.QMessageBox.warning(self, "DSL 校验提示", err)
        default_name = docx_path.stem + "_generated.dsl.yaml"
        save_path = self._config_edit.text().strip()
        if save_path:
            save_path = str(Path(save_path).parent / default_name)
        else:
            save_path = default_name
        out_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "保存生成的 YAML", save_path, "YAML (*.yaml *.yml)"
        )
        if not out_path:
            self._log("已取消保存。")
            return
        p = Path(out_path)
        if p.suffix.lower() not in (".yaml", ".yml"):
            p = p.with_suffix(".yaml")
        try:
            p.write_text(yaml.safe_dump(yaml_dict, allow_unicode=True, sort_keys=False), encoding="utf-8")
            self._config_path = p
            self._config_edit.setText(str(p))
            self._log(f"已保存并设为当前配置：{p}")
            QtWidgets.QMessageBox.information(self, "已保存", f"YAML 已保存：\n{p}\n并已设为当前配置 .yaml。")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "保存失败", str(e))

    def _pick_output(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "选择输出 .docx", "", "Word 文档 (*.docx)")
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() != ".docx":
            p = p.with_suffix(".docx")
        self._output_path = p
        self._output_edit.setText(str(p))

    def _read_paths_from_ui(self) -> bool:
        ip = self._input_edit.text().strip()
        cp = self._config_edit.text().strip()
        op = self._output_edit.text().strip()

        if ip:
            self._input_path = Path(ip)
        if cp:
            self._config_path = Path(cp)
        if op:
            self._output_path = Path(op)

        if self._input_path is None or not self._input_path.exists():
            QtWidgets.QMessageBox.warning(self, "缺少输入文件", "请选择有效的输入 Word 文件（.docx 或 .doc）。")
            return False
        if self._config_path is None or not self._config_path.exists():
            QtWidgets.QMessageBox.warning(self, "缺少配置文件", "请选择有效的配置 .yaml 文件。")
            return False
        if self._output_path is None:
            QtWidgets.QMessageBox.warning(self, "缺少输出路径", "请选择输出 .docx 路径。")
            return False
        return True

    def _resolve_cfg(self) -> DocStylerConfig:
        assert self._config_path is not None
        cfg = load_config(self._config_path)
        state = self._chk_include_tables.checkState()
        if state == QtCore.Qt.Checked:
            cfg = replace(cfg, scope=ScopeConfig(include_table_paragraphs=True))
        elif state == QtCore.Qt.Unchecked:
            cfg = replace(cfg, scope=ScopeConfig(include_table_paragraphs=False))
        return cfg

    def _scan_and_review(self) -> None:
        if not self._read_paths_from_ui():
            return

        self._btn_apply.setEnabled(False)
        self._decisions = None
        self._dsl_decisions = None
        self._doc = None
        self._cfg = None
        self._dsl_cfg = None

        try:
            cfg_type = str(self._config_type.currentData() or "legacy")
            if cfg_type == "legacy":
                self._cfg = self._resolve_cfg()

            assert self._input_path is not None
            input_path = self._input_path
            if input_path.suffix.lower() == ".doc":
                converted = convert_doc_to_docx_fallback(input_path, input_path.with_suffix(".converted.docx"))
                if converted is None:
                    raise RuntimeError(
                        "该文件为 .doc，但本机未检测到可用的转换工具（Pandoc / LibreOffice / Word）。"
                    )
                self._log(f"已将 .doc 转换为 .docx：{converted}")
                input_path = converted
                self._input_path = input_path
                self._input_edit.setText(str(input_path))

            try:
                self._doc = load_docx(input_path)
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                if "Package not found" in msg or "not a zip file" in msg:
                    try:
                        repaired = resave_as_docx(input_path, input_path.with_suffix(".repaired.docx"))
                        self._log(f"检测到无效 docx 包，已尝试用 Word 重新保存：{repaired}")
                        input_path = repaired
                        self._input_path = input_path
                        self._input_edit.setText(str(input_path))
                        self._doc = load_docx(input_path)
                    except MsWordUnavailable:
                        raise RuntimeError(
                            "该文件存在但不是合法的 .docx 包。请用 Microsoft Word 打开后“另存为 .docx”再试。"
                        ) from e
                else:
                    raise

            if cfg_type == "dsl":
                assert self._config_path is not None
                self._dsl_cfg = load_dsl_config(self._config_path)
                include_tables = True
                state = self._chk_include_tables.checkState()
                if state == QtCore.Qt.Checked:
                    include_tables = True
                elif state == QtCore.Qt.Unchecked:
                    include_tables = False
                dsl_decisions = plan_paragraphs_by_dsl(self._doc, self._dsl_cfg, include_table_paragraphs=include_tables)
                self._dsl_decisions = dsl_decisions
                self._log(f"扫描完成(DSL)：共 {len(dsl_decisions)} 个段落（含表格={include_tables}）。")
                rows = build_review_rows_from_dsl(dsl_decisions)
                level_choices = [0, 1, 2, 3]
            else:
                assert self._cfg is not None
                decisions = plan_paragraphs(self._doc, self._cfg)
                self._log(f"扫描完成：共 {len(decisions)} 个段落（含表格={self._cfg.scope.include_table_paragraphs}）。")
                rows = build_review_rows(decisions)
                level_choices = [0] + sorted(self._cfg.level_mapping.heading_styles.keys())
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "扫描失败", str(e))
            return

        dlg = ReviewDialog(rows, level_choices=level_choices, parent=self)
        if dlg.exec() != QtWidgets.QDialog.Accepted:
            self._log("已取消校对。")
            return

        cfg_type = str(self._config_type.currentData() or "legacy")
        reviewed = dlg.get_rows()
        if cfg_type == "dsl":
            assert self._dsl_cfg is not None
            assert self._dsl_decisions is not None
            final_dsl: list[DslDecision] = []
            for r in reviewed:
                if r.skip:
                    continue
                target = r.suggested_style
                if r.override_level is not None:
                    target = f"Heading {int(r.override_level)}" if int(r.override_level) > 0 else (target or "")
                final_dsl.append(DslDecision(ref=r.ref, rule_name=r.rule_name, target_style=target or None))
            self._dsl_decisions = final_dsl
            self._log(f"校对完成(DSL)：将处理 {len(final_dsl)} 个段落（跳过 {len(rows) - len(final_dsl)}）。")
        else:
            assert self._cfg is not None
            decisions = plan_paragraphs(self._doc, self._cfg)
            final: list[ParagraphDecision] = []
            for r in reviewed:
                if r.skip:
                    continue
                level = r.effective_level()
                target_style = decisions[r.index].target_style if r.override_level is None else map_level_to_style(level, self._cfg)
                final.append(ParagraphDecision(ref=r.ref, target_style=target_style, level=level))
            self._decisions = final
            self._log(f"校对完成：将处理 {len(final)} 个段落（跳过 {len(rows) - len(final)}）。")

        self._btn_apply.setEnabled(True)

    def _apply_and_export(self) -> None:
        cfg_type = str(self._config_type.currentData() or "legacy")
        if self._doc is None:
            QtWidgets.QMessageBox.warning(self, "尚未扫描", "请先点击“扫描/校对”。")
            return
        if cfg_type == "dsl":
            if self._dsl_cfg is None or self._dsl_decisions is None:
                QtWidgets.QMessageBox.warning(self, "尚未扫描", "请先点击“扫描/校对”。")
                return
        else:
            if self._cfg is None or self._decisions is None:
                QtWidgets.QMessageBox.warning(self, "尚未扫描", "请先点击“扫描/校对”。")
                return
        if not self._read_paths_from_ui():
            return

        try:
            if cfg_type == "dsl":
                assert self._dsl_cfg is not None
                assert self._dsl_decisions is not None

                if self._chk_bleach.isChecked():
                    pseudo = [
                        ParagraphDecision(ref=d.ref, target_style=d.target_style or "", level=0)
                        for d in self._dsl_decisions
                        if d.target_style
                    ]
                    preserve = set()
                    if self._dsl_cfg and self._dsl_cfg.document.bleach and self._dsl_cfg.document.bleach.preserve_run_styles:
                        preserve = set(self._dsl_cfg.document.bleach.preserve_run_styles)
                    apply_reset(pseudo, preserve_run_styles=preserve)
                    self._log("已执行漂白(DSL)：清除 run 直设格式，并 reset 段落样式。")
                else:
                    for d in self._dsl_decisions:
                        if not d.target_style:
                            continue
                        try:
                            d.ref.paragraph.style = d.target_style
                        except Exception:
                            pass
                    self._log("已设置段落样式(DSL)（未漂白 run 直设格式）。")

                apply_page_layout(self._doc, self._dsl_cfg)
                apply_table_schema(self._doc, self._dsl_cfg)
                apply_reference_formatting(self._doc, self._dsl_cfg)

                legacy_cfg = dsl_to_docstyler_config(self._dsl_cfg)
                apply_styles(self._doc, legacy_cfg)
            else:
                assert self._cfg is not None
                assert self._decisions is not None
                if self._chk_bleach.isChecked():
                    preserve = set((self._cfg.bleach.preserve_run_styles or []))
                    apply_reset(self._decisions, preserve_run_styles=preserve)
                    self._log("已执行漂白：reset 段落样式并清除 run 直设格式。")
                else:
                    for d in self._decisions:
                        try:
                            d.ref.paragraph.style = d.target_style
                        except Exception:
                            pass
                    self._log("已设置段落样式（未漂白 run 直设格式）。")
                apply_styles(self._doc, self._cfg)

            assert self._output_path is not None
            save_document(self._doc, self._output_path)

            if self._chk_update_toc.isChecked():
                try:
                    insert_toc_field(self._output_path, max_level=3, title="目录", generate_if_missing=True)
                    self._log("已插入目录 TOC 域（请在 Word/WPS 中更新域）。")
                except Exception as e:  # noqa: BLE001
                    self._log(f"插入目录域失败：{e}")

            self._log(f"导出完成：{self._output_path}")
            QtWidgets.QMessageBox.information(self, "完成", f"已导出：\n{self._output_path}")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "导出失败", str(e))

    def is_background_format_running(self) -> bool:
        return False

    def wait_for_format_worker(self, timeout_ms: int) -> bool:  # noqa: ARG002
        return True

