from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml
from PySide6 import QtCore, QtWidgets

from docstyler.config.yaml_loader import load_config
from docstyler.dsl.applier import apply_page_layout, apply_reference_formatting, apply_table_schema
from docstyler.dsl.yaml_loader import load_dsl_config_from_raw
from docstyler.engine.toc_builder import insert_toc_field
from docstyler.engine.numbering_builder import apply_multilevel_numbering_xml
from docstyler.gui.workers import FnWorker, WorkerResult
from docstyler.gui.wizard_controller import WizardController
from docstyler.gui.wizard_pages import FormatPage, RulePage, UploadPage
from docstyler.integrations.doc_converter import convert_doc_to_docx_fallback
from docstyler.integrations.msword import MsWordUnavailable, resave_as_docx
from docstyler.loader import detect_config_format, load_builtin_dsl_config
from docstyler.parser.docx_reader import load_docx
from docstyler.pipeline_v2 import apply_dsl_inplace, apply_legacy_inplace, export_docx, plan_dsl
from docstyler.template.dsl_generator import generate_dsl_from_template_docx
from docstyler.template.rule_applier import apply_template_rule_extras


class _LogBridge(QtCore.QObject):
    line = QtCore.Signal(str)


class WizardWidget(QtWidgets.QWidget):
    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._ctl = WizardController(self)
        self._thread: Optional[QtCore.QThread] = None
        self._worker: Optional[FnWorker] = None

        app = QtWidgets.QApplication.instance()
        self._bridge = _LogBridge(app or self)

        layout = QtWidgets.QVBoxLayout(self)
        self._steps = QtWidgets.QLabel("", self)
        layout.addWidget(self._steps)

        self._stack = QtWidgets.QStackedWidget(self)
        self._page_upload = UploadPage(self._ctl, self)
        self._page_rule = RulePage(self._ctl, self)
        self._page_format = FormatPage(self._ctl, self)
        self._bridge.line.connect(self._page_format.append_log)
        self._stack.addWidget(self._page_upload)
        self._stack.addWidget(self._page_rule)
        self._stack.addWidget(self._page_format)
        layout.addWidget(self._stack, 1)

        nav = QtWidgets.QHBoxLayout()
        self._btn_back = QtWidgets.QPushButton("上一步", self)
        self._btn_next = QtWidgets.QPushButton("下一步", self)
        self._btn_back.clicked.connect(self._prev)
        self._btn_next.clicked.connect(self._next)
        nav.addWidget(self._btn_back)
        nav.addStretch(1)
        nav.addWidget(self._btn_next)
        layout.addLayout(nav)

        self._page_format.format_requested.connect(self._run_format)
        self._ctl.step_changed.connect(self._on_step)
        self._refresh_steps()

    def is_background_format_running(self) -> bool:
        t = self._thread
        return t is not None and t.isRunning()

    def wait_for_format_worker(self, timeout_ms: int) -> bool:
        t = self._thread
        if t is None or not t.isRunning():
            return True
        return t.wait(int(timeout_ms))

    def _refresh_steps(self) -> None:
        s = self._ctl.state.step
        labels = ["① 上传论文", "② 选择规则", "③ 排版导出"]
        parts = []
        for i in range(3):
            parts.append(f"【{labels[i]}】" if i == s else labels[i])
        self._steps.setText("  →  ".join(parts))
        self._stack.setCurrentIndex(s)
        self._btn_back.setEnabled(s > 0)
        self._btn_next.setVisible(s < 2)
        if s == 2:
            self._page_format.refresh_from_controller()

    def _on_step(self, _i: int, _st: object) -> None:
        self._refresh_steps()

    def _prev(self) -> None:
        if self._ctl.state.step > 0:
            self._ctl.go_step(self._ctl.state.step - 1)

    def _next(self) -> None:
        st = self._ctl.state
        if st.step == 0:
            if not st.thesis_path or not st.thesis_path.exists():
                QtWidgets.QMessageBox.warning(self, "缺少论文", "请先选择论文文件。")
                return
            self._ctl.go_step(1)
            return
        if st.step == 1:
            if not self._page_rule.sync_to_controller():
                return
            if st.rule_source == "template":
                assert st.rule_path is not None
                try:
                    dsl = generate_dsl_from_template_docx(st.rule_path)
                    self._ctl.set_generated_dsl(dsl)
                except Exception as e:  # noqa: BLE001
                    QtWidgets.QMessageBox.critical(self, "模板分析失败", str(e))
                    return
            self._ctl.go_step(2)
            self._page_format.refresh_from_controller()
            return

    def _run_format(self) -> None:
        if self.is_background_format_running():
            QtWidgets.QMessageBox.information(self, "请稍候", "排版任务进行中。")
            return
        st = self._ctl.state
        if not st.thesis_path or not st.thesis_path.exists():
            QtWidgets.QMessageBox.warning(self, "缺少论文", "请返回步骤 1 选择论文。")
            return
        if st.output_path is None:
            QtWidgets.QMessageBox.warning(self, "缺少输出路径", "请选择输出 .docx。")
            return

        bleach, want_toc, want_num = self._page_format.options()

        def work() -> WorkerResult:
            def log(msg: str) -> None:
                self._bridge.line.emit(msg)

            thesis = st.thesis_path
            assert thesis is not None
            out = st.output_path
            assert out is not None

            log("检查文档格式…")
            if thesis.suffix.lower() == ".doc":
                conv = convert_doc_to_docx_fallback(thesis)
                if conv is None:
                    return WorkerResult(ok=False, message="无法将 .doc 转为 .docx。请安装 Pandoc 或 LibreOffice，或在 Windows 上使用 Word。")
                thesis = conv

            try:
                doc_try = load_docx(thesis)
                del doc_try
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                if "Package not found" in msg or "not a zip file" in msg:
                    try:
                        thesis = resave_as_docx(thesis, thesis.with_suffix(".repaired.docx"))
                    except MsWordUnavailable:
                        return WorkerResult(ok=False, message="文档包损坏且无法自动修复（缺少 Word）。请用 Word 另存为 .docx 后重试。")
                else:
                    return WorkerResult(ok=False, message=f"无法打开文档：{e}")

            log("加载文档到内存…")
            doc = load_docx(thesis)

            if st.rule_source == "builtin":
                dsl_cfg = load_builtin_dsl_config()
                raw_extras: dict = {}
            elif st.rule_source == "template":
                raw = st.dsl_raw or {}
                dsl_cfg = load_dsl_config_from_raw(raw)
                raw_extras = raw if isinstance(raw, dict) else {}
            else:
                assert st.rule_path is not None
                raw_yaml = yaml.safe_load(Path(st.rule_path).read_text(encoding="utf-8"))
                if not isinstance(raw_yaml, dict):
                    return WorkerResult(ok=False, message="规则 YAML 无效")
                fmt = detect_config_format(raw_yaml)
                if fmt == "legacy":
                    cfg = load_config(st.rule_path)
                    log("排版（脚本模式）…")

                    def prog(a: int, b: int) -> None:
                        log(f"进度：{a}/{b}")

                    _d, stats, _f = apply_legacy_inplace(doc, cfg, bleach=bleach, progress=prog, timeout_seconds=120.0)
                    export_docx(doc, out)
                    if want_toc:
                        try:
                            insert_toc_field(out, max_level=3, title="目录", generate_if_missing=True)
                        except Exception as e:  # noqa: BLE001
                            log(f"目录域：{e}")
                    if want_num:
                        apply_multilevel_numbering_xml(out, max_level=3)
                    return WorkerResult(
                        ok=True,
                        message=f"导出完成：{out}（legacy，styled={stats.paragraphs_styled}/{stats.paragraphs_total}）",
                    )
                if fmt != "dsl":
                    return WorkerResult(ok=False, message="无法识别 YAML 规则类型（需 DSL 或 legacy）。")
                dsl_cfg = load_dsl_config_from_raw(raw_yaml)
                raw_extras = raw_yaml

            if raw_extras:
                apply_template_rule_extras(doc, raw_extras)

            log("匹配段落并应用 DSL…")
            decisions = plan_dsl(doc, dsl_cfg, include_table_paragraphs=True)

            def _extras(d, c):  # noqa: ANN001
                apply_page_layout(d, c)
                apply_table_schema(d, c)
                apply_reference_formatting(d, c)

            def prog2(a: int, b: int) -> None:
                log(f"进度：{a}/{b}")

            _dec, stats, _fail = apply_dsl_inplace(
                doc,
                dsl_cfg,
                decisions,
                bleach=bleach,
                apply_dsl_extras=_extras,
                progress=prog2,
                timeout_seconds=120.0,
            )
            export_docx(doc, out)
            toc_title = "目录"
            toc_level = 3
            if dsl_cfg.toc:
                if dsl_cfg.toc.title:
                    toc_title = str(dsl_cfg.toc.title)
                toc_level = int(dsl_cfg.toc.max_level or 3)
            if want_toc:
                log("插入目录域…")
                try:
                    insert_toc_field(out, max_level=toc_level, title=toc_title, generate_if_missing=True)
                except Exception as e:  # noqa: BLE001
                    log(f"目录域插入失败（可忽略）：{e}")
            if want_num:
                log("应用多级编号（XML）…")
                nl = 3
                if dsl_cfg.numbering and dsl_cfg.numbering.headings:
                    nl = int(dsl_cfg.numbering.headings.max_level or 3)
                if not apply_multilevel_numbering_xml(out, max_level=nl):
                    log("多级编号未应用（样式可能不匹配）。")
            return WorkerResult(
                ok=True,
                message=f"导出完成：{out}（styled={stats.paragraphs_styled}/{stats.paragraphs_total}）",
            )

        self._page_format.set_running(True)
        self._page_format.append_log("任务已启动…")

        worker = FnWorker(work)
        thread = QtCore.QThread()
        self._thread = thread
        self._worker = worker
        worker.moveToThread(thread)
        thread.started.connect(worker.run, QtCore.Qt.ConnectionType.QueuedConnection)

        def _done(res: WorkerResult) -> None:
            t = self._thread
            w = self._worker
            self._thread = None
            self._worker = None
            if t is not None:
                t.quit()
                t.wait(60_000)
            if w is not None:
                w.deleteLater()
            self._page_format.set_running(False)
            self._page_format.append_log(res.message)
            if res.ok:
                QtWidgets.QMessageBox.information(self, "完成", res.message)
            else:
                QtWidgets.QMessageBox.critical(self, "失败", res.message)

        worker.finished.connect(_done)
        thread.finished.connect(thread.deleteLater)
        thread.start()
