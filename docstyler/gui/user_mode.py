from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml
from PySide6 import QtWidgets, QtCore

from docstyler.dsl.applier import apply_page_layout, apply_reference_formatting, apply_table_schema
from docstyler.dsl.yaml_loader import load_dsl_config_from_raw
from docstyler.engine.bleach import apply_reset, plan_paragraphs
from docstyler.pipeline_v2 import apply_dsl_inplace, apply_legacy_inplace, export_docx, plan_dsl
from docstyler.engine.numbering_builder import apply_multilevel_numbering_xml
from docstyler.engine.toc_builder import insert_toc_field
from docstyler.integrations import msword_com
from docstyler.integrations.doc_converter import convert_doc_to_docx_fallback
from docstyler.integrations.msword import MsWordUnavailable, locate_in_word, resave_as_docx
from docstyler.parser.docx_reader import load_docx
from docstyler.output.dry_run_report import build_rows_from_decisions, render_report_html, write_report
from docstyler.gui.dry_run_report_dialog import DryRunReportDialog
from docstyler.gui.workers import FnWorker, WorkerResult
from docstyler.errors import format_error
from docstyler.template.rule_applier import apply_template_rule_extras


class _UserModeBridge(QtCore.QObject):
    """Queued cross-thread signals (PySide6 invokeMethod does not accept Python callables)."""

    log_line = QtCore.Signal(str)


class UserModeWidget(QtWidgets.QWidget):
    """
    V3.md 模式1（默认用户模式）：
    上传文档 + 模板规则 YAML -> 一键排版 -> 导出 docx
    """

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None):
        super().__init__(parent)
        self._thesis_path: Optional[Path] = None
        self._template_rules_path: Optional[Path] = None
        self._output_path: Optional[Path] = None

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        form_box = QtWidgets.QGroupBox("一键排版", self)
        form = QtWidgets.QFormLayout(form_box)

        self._thesis_edit = QtWidgets.QLineEdit(self)
        self._btn_thesis = QtWidgets.QPushButton("选择…", self)
        self._btn_thesis.clicked.connect(self._pick_thesis)
        form.addRow("文档文件", self._hbox(self._thesis_edit, self._btn_thesis))

        self._rules_edit = QtWidgets.QLineEdit(self)
        self._btn_rules = QtWidgets.QPushButton("选择…", self)
        self._btn_rules.clicked.connect(self._pick_rules)
        form.addRow("模板规则(.yaml)", self._hbox(self._rules_edit, self._btn_rules))

        self._rules_type = QtWidgets.QComboBox(self)
        self._rules_type.addItem("DSL（document/structure/style/table）", userData="dsl")
        self._rules_type.addItem("脚本模式（legacy YAML）", userData="legacy")
        form.addRow("规则类型", self._rules_type)

        self._output_edit = QtWidgets.QLineEdit(self)
        self._btn_output = QtWidgets.QPushButton("选择…", self)
        self._btn_output.clicked.connect(self._pick_output)
        form.addRow("排版结果", self._hbox(self._output_edit, self._btn_output))

        self._chk_refresh_toc = QtWidgets.QCheckBox("导出后仅尝试用 Word 更新已有目录域（可选，需 Word）", self)
        self._chk_bleach = QtWidgets.QCheckBox("启用漂白（reset 段落样式 + 清 run 直设格式）", self)
        # 无格式/粘贴稿一键排版：默认开启，否则直设格式会盖住模板样式。
        self._chk_bleach.setChecked(True)
        self._chk_dry_run = QtWidgets.QCheckBox("试运行 Dry Run（仅生成报告，不导出 docx）", self)
        self._chk_paper_numbering = QtWidgets.QCheckBox("文档级：多级标题编号（XML，实验性；不依赖 Word）", self)
        self._chk_paper_toc = QtWidgets.QCheckBox("文档级：插入目录 TOC 域（XML；在 Word/WPS 中更新域）", self)
        form.addRow("", self._chk_refresh_toc)
        form.addRow("", self._chk_bleach)
        form.addRow("", self._chk_dry_run)
        form.addRow("", self._chk_paper_numbering)
        form.addRow("", self._chk_paper_toc)

        self._btn_format = QtWidgets.QPushButton("开始排版", self)
        self._btn_format.clicked.connect(self._format)
        form.addRow("", self._btn_format)

        root.addWidget(form_box)

        self._log = QtWidgets.QPlainTextEdit(self)
        self._log.setReadOnly(True)
        self._log.setMaximumBlockCount(300)
        root.addWidget(self._log, 1)

        # Parent to the app so closing/reparenting the page does not destroy the bridge
        # while a background worker may still emit log/dry_run signals.
        _app = QtWidgets.QApplication.instance()
        self._bridge = _UserModeBridge(_app or self)
        self._bridge.log_line.connect(self._append)

        self._format_thread: Optional[QtCore.QThread] = None
        # Keep a strong Python reference: a QObject with no parent can be GC'd after _format()
        # returns, so worker.run never runs (looks like “点了没反应”).
        self._format_worker: Optional[FnWorker] = None

    @staticmethod
    def _hbox(*widgets: QtWidgets.QWidget) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        for x in widgets:
            layout.addWidget(x)
        return w

    def _append(self, msg: str) -> None:
        self._log.appendPlainText(msg)

    def is_background_format_running(self) -> bool:
        t = self._format_thread
        return t is not None and t.isRunning()

    def wait_for_format_worker(self, timeout_ms: int) -> bool:
        """
        Block until the format QThread stops, or timeout. Returns True if not running or finished in time.
        """
        t = self._format_thread
        if t is None or not t.isRunning():
            return True
        return t.wait(int(timeout_ms))

    def _pick_thesis(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "选择文档文件", "", "Word 文档 (*.docx *.doc)")
        if not path:
            return
        self._thesis_path = Path(path)
        self._thesis_edit.setText(path)
        self._autofill_output()

    def _pick_rules(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "选择模板规则 YAML", "", "YAML (*.yaml *.yml)")
        if not path:
            return
        self._template_rules_path = Path(path)
        self._rules_edit.setText(path)
        self._autofill_output()

    def _pick_output(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "选择输出 .docx", "", "Word 文档 (*.docx)")
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() != ".docx":
            p = p.with_suffix(".docx")
        self._output_path = p
        self._output_edit.setText(str(p))

    def _autofill_output(self) -> None:
        if self._output_path is not None:
            return
        if self._thesis_path is None:
            return
        out = self._thesis_path.with_name(self._thesis_path.stem + "_formatted.docx")
        self._output_path = out
        self._output_edit.setText(str(out))

    def _read_paths(self) -> bool:
        t = self._thesis_edit.text().strip()
        r = self._rules_edit.text().strip()
        o = self._output_edit.text().strip()

        if t:
            self._thesis_path = Path(t)
        if r:
            self._template_rules_path = Path(r)
        if o:
            self._output_path = Path(o)

        if self._thesis_path is None or not self._thesis_path.exists():
            QtWidgets.QMessageBox.warning(self, "缺少文档文件", "请选择有效的文档文件（.docx 或 .doc）。")
            return False

        if not self._template_rules_path or not self._template_rules_path.exists():
            QtWidgets.QMessageBox.warning(self, "缺少规则文件", "请选择有效的模板规则 YAML 文件。")
            return False

        if self._output_path is None:
            QtWidgets.QMessageBox.warning(self, "缺少输出路径", "请选择输出 .docx 路径。")
            return False
        return True

    @staticmethod
    def _ensure_docx(path: Path) -> Path:
        if path.suffix.lower() == ".doc":
            conv = convert_doc_to_docx_fallback(path, path.with_suffix(".converted.docx"))
            if conv is None:
                raise MsWordUnavailable("无法转换 .doc：请安装 Pandoc、LibreOffice 或 Microsoft Word。")
            return conv
        return path

    @staticmethod
    def _repair_docx_if_needed(path: Path) -> Path:
        # layout_mapper.format_document uses python-docx Document(path) which can fail on broken packages.
        # If Word is available, try a quick re-save.
        try:
            from docx import Document  # noqa: WPS433

            Document(str(path))
            return path
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if "Package not found" in msg or "not a zip file" in msg:
                return resave_as_docx(path, path.with_suffix(".repaired.docx"))
            return path

    def _format(self) -> None:
        if not self._read_paths():
            return
        assert self._thesis_path is not None
        assert self._output_path is not None

        if self.is_background_format_running():
            QtWidgets.QMessageBox.information(self, "请稍候", "已有排版任务在后台执行，请等待完成后再试。")
            return

        # Run heavy work in a background thread to keep UI responsive.
        self._btn_format.setEnabled(False)
        self._append("任务已启动（后台执行），请稍候…")

        def _run() -> WorkerResult:
            def ui_log(msg: str) -> None:
                self._bridge.log_line.emit(msg)

            ui_log("后台：正在检查文档（转换/修复可能较慢）…")
            try:
                thesis = self._ensure_docx(self._thesis_path)
            except MsWordUnavailable as e:
                return WorkerResult(ok=False, message=f"检测到 .doc 文件，转换需要 Word + pywin32。\n\n{e}")

            thesis = self._repair_docx_if_needed(thesis)
            cfg_type = str(self._rules_type.currentData() or "dsl").lower()

            if cfg_type == "legacy":
                if not self._template_rules_path:
                    return WorkerResult(ok=False, message="脚本模式需要选择模板规则 YAML 文件。")
                ui_log(f"开始排版（脚本模式）：\n- 文档：{thesis}\n- 规则：{self._template_rules_path}\n- 输出：{self._output_path}")
                from docstyler.config.yaml_loader import load_config

                cfg = load_config(self._template_rules_path)
                ui_log("后台：正在将文档加载到内存（长文档可能需数十秒）…")
                doc = load_docx(thesis)

                def _progress(done: int, total: int) -> None:
                    ui_log(f"进度：{done}/{total}")

                decisions, stats, _failures = apply_legacy_inplace(
                    doc, cfg, bleach=self._chk_bleach.isChecked(), progress=_progress, timeout_seconds=120.0
                )

                if self._chk_dry_run.isChecked():
                    normalized = []
                    for i, d in enumerate(decisions):
                        cur = ""
                        try:
                            if d.ref.paragraph.style is not None and d.ref.paragraph.style.name:
                                cur = str(d.ref.paragraph.style.name)
                        except Exception:
                            cur = ""
                        normalized.append(
                            {
                                "source": d.ref.source,
                                "table_path": d.ref.table_path,
                                "para_index": i,
                                "text": d.ref.paragraph.text or "",
                                "current_style": cur,
                                "suggested_style": d.target_style,
                                "rule": str(d.level),
                            }
                        )
                    rows = build_rows_from_decisions(doc_path=str(thesis), decisions=normalized, config_type="legacy")
                    report_path = Path(thesis).with_name(Path(thesis).stem + "_dry_run_report.html")
                    preview_path = report_path.parent / f"{report_path.stem}_preview.html"
                    html_disk = render_report_html(
                        input_filename=str(Path(thesis).name),
                        doc_path=str(thesis),
                        config_type="legacy",
                        rows=rows,
                        include_tables=cfg.scope.include_table_paragraphs,
                        for_qtext_browser=False,
                    )
                    html_preview = render_report_html(
                        input_filename=str(Path(thesis).name),
                        doc_path=str(thesis),
                        config_type="legacy",
                        rows=rows,
                        include_tables=cfg.scope.include_table_paragraphs,
                        for_qtext_browser=True,
                        full_report_disk_path=str(report_path),
                    )
                    write_report(report_path, html_disk)
                    write_report(preview_path, html_preview)
                    return WorkerResult(
                        ok=True,
                        message=f"试运行完成：{report_path}",
                        dry_run_report=str(report_path),
                        dry_run_thesis=str(thesis),
                        dry_run_preview_path=str(preview_path),
                    )

                export_docx(doc, self._output_path)
                if self._chk_paper_numbering.isChecked():
                    if apply_multilevel_numbering_xml(self._output_path, max_level=3):
                        ui_log("已应用：多级标题编号（XML）。")
                    else:
                        ui_log("多级标题编号（XML）未应用。")
                if self._chk_paper_toc.isChecked():
                    try:
                        insert_toc_field(self._output_path, max_level=3, title="目录", generate_if_missing=True)
                        ui_log("已插入目录 TOC 域（请在 Word/WPS 中更新域）。")
                    except Exception as e:  # noqa: BLE001
                        ui_log(f"目录域：{e}")
                if self._chk_refresh_toc.isChecked():
                    try:
                        msword_com.update_toc(self._output_path)
                        ui_log("已尝试用 Word 更新目录域。")
                    except Exception as e:  # noqa: BLE001
                        ui_log(f"Word 更新目录跳过：{e}")
                return WorkerResult(
                    ok=True,
                    message=f"导出完成：{self._output_path}（styled={stats.paragraphs_styled}/{stats.paragraphs_total}, failed={stats.paragraphs_failed}）",
                )

            # DSL mode
            assert self._template_rules_path is not None
            ui_log("后台：正在将文档加载到内存（长文档可能需数十秒）…")
            doc = load_docx(thesis)
            ui_log(f"开始排版（DSL YAML）：\n- 文档：{thesis}\n- 规则：{self._template_rules_path}")
            raw_yaml = yaml.safe_load(self._template_rules_path.read_text(encoding="utf-8"))  # type: ignore[assignment]
            dsl_cfg = load_dsl_config_from_raw(raw_yaml)
            if isinstance(raw_yaml, dict):
                apply_template_rule_extras(doc, raw_yaml)

            ui_log("后台：正在根据 DSL 规则匹配段落（段落很多时可能较慢）…")
            decisions = plan_dsl(doc, dsl_cfg, include_table_paragraphs=True)

            def _extras(d, c):  # noqa: ANN001
                apply_page_layout(d, c)
                apply_table_schema(d, c)
                apply_reference_formatting(d, c)

            def _progress(done: int, total: int) -> None:
                ui_log(f"进度：{done}/{total}")

            _decisions, stats, _failures = apply_dsl_inplace(
                doc,
                dsl_cfg,
                decisions,
                bleach=self._chk_bleach.isChecked(),
                apply_dsl_extras=_extras,
                progress=_progress,
                timeout_seconds=120.0,
            )

            if self._chk_dry_run.isChecked():
                normalized = []
                for i, d in enumerate(_decisions):
                    cur = ""
                    try:
                        if d.ref.paragraph.style is not None and d.ref.paragraph.style.name:
                            cur = str(d.ref.paragraph.style.name)
                    except Exception:
                        cur = ""
                    normalized.append(
                        {
                            "source": d.ref.source,
                            "table_path": d.ref.table_path,
                            "para_index": i,
                            "text": d.ref.paragraph.text or "",
                            "current_style": cur,
                            "suggested_style": d.target_style or "",
                            "rule": d.rule_name or "",
                        }
                    )
                rows = build_rows_from_decisions(doc_path=str(thesis), decisions=normalized, config_type="dsl")
                report_path = Path(thesis).with_name(Path(thesis).stem + "_dry_run_report.html")
                preview_path = report_path.parent / f"{report_path.stem}_preview.html"
                html_disk = render_report_html(
                    input_filename=str(Path(thesis).name),
                    doc_path=str(thesis),
                    config_type="dsl",
                    rows=rows,
                    include_tables=True,
                    for_qtext_browser=False,
                )
                html_preview = render_report_html(
                    input_filename=str(Path(thesis).name),
                    doc_path=str(thesis),
                    config_type="dsl",
                    rows=rows,
                    include_tables=True,
                    for_qtext_browser=True,
                    full_report_disk_path=str(report_path),
                )
                write_report(report_path, html_disk)
                write_report(preview_path, html_preview)
                return WorkerResult(
                    ok=True,
                    message=f"试运行完成：{report_path}",
                    dry_run_report=str(report_path),
                    dry_run_thesis=str(thesis),
                    dry_run_preview_path=str(preview_path),
                )

            export_docx(doc, self._output_path)
            if self._chk_paper_numbering.isChecked():
                if apply_multilevel_numbering_xml(self._output_path, max_level=3):
                    ui_log("已应用：多级标题编号（XML）。")
                else:
                    ui_log("多级标题编号（XML）未应用。")
            if self._chk_paper_toc.isChecked():
                try:
                    insert_toc_field(self._output_path, max_level=3, title="目录", generate_if_missing=True)
                    ui_log("已插入目录 TOC 域（请在 Word/WPS 中更新域）。")
                except Exception as e:  # noqa: BLE001
                    ui_log(f"目录域：{e}")
            if self._chk_refresh_toc.isChecked():
                try:
                    msword_com.update_toc(self._output_path)
                    ui_log("已尝试用 Word 更新目录域。")
                except Exception as e:  # noqa: BLE001
                    ui_log(f"Word 更新目录跳过：{e}")
            return WorkerResult(
                ok=True,
                message=f"导出完成：{self._output_path}（styled={stats.paragraphs_styled}/{stats.paragraphs_total}, failed={stats.paragraphs_failed}）",
            )

        worker = FnWorker(_run)
        # Do NOT parent QThread to this widget: closing the main window would destroy the QThread
        # while worker.run() is still executing -> "QThread: Destroyed while thread is still running".
        thread = QtCore.QThread()
        self._format_thread = thread
        self._format_worker = worker
        worker.moveToThread(thread)
        thread.started.connect(worker.run, QtCore.Qt.ConnectionType.QueuedConnection)

        def _finish(res: WorkerResult) -> None:
            t = self._format_thread
            w = self._format_worker
            self._format_thread = None
            self._format_worker = None
            if t is not None:
                t.quit()
                if not t.wait(60_000):
                    pass
            if w is not None:
                w.deleteLater()
            self._btn_format.setEnabled(True)
            self._append(res.message)
            if res.ok and res.dry_run_preview_path is not None and res.dry_run_thesis is not None:
                th = Path(res.dry_run_thesis)
                DryRunReportDialog(
                    res.dry_run_preview_path,
                    full_report_path=res.dry_run_report,
                    on_locate=lambda payload, doc_path=th: locate_in_word(
                        doc_path,
                        source=payload.get("source", "body"),
                        index=int(payload.get("index", "0")),
                        table_path=(int(payload["t"]), int(payload["r"]), int(payload["c"]))
                        if "t" in payload and "r" in payload and "c" in payload
                        else None,
                        preview=payload.get("preview", ""),
                    ),
                    parent=self,
                ).exec()
            if res.ok:
                # 试运行：仅以报告窗口为准，用户点「关闭」结束，不再跟出「完成」消息框。
                if res.dry_run_preview_path is None:
                    QtWidgets.QMessageBox.information(self, "完成", res.message)
            else:
                msg = res.message
                if msg.startswith("E102"):
                    msg = format_error("E102")
                QtWidgets.QMessageBox.critical(self, "排版失败", msg)

        worker.finished.connect(_finish)
        thread.finished.connect(thread.deleteLater)
        try:
            thread.start()
        except Exception as e:  # noqa: BLE001
            self._format_thread = None
            self._format_worker = None
            worker.deleteLater()
            thread.deleteLater()
            self._btn_format.setEnabled(True)
            self._append(f"启动后台线程失败：{e}")
            QtWidgets.QMessageBox.critical(self, "排版失败", f"启动后台线程失败：\n{e}")

