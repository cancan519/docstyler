from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6 import QtCore, QtGui, QtWidgets

from docstyler.gui.wizard_controller import WizardController


class UploadPage(QtWidgets.QWidget):
    thesis_chosen = QtCore.Signal(object)

    def __init__(self, controller: WizardController, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._ctl = controller
        box = QtWidgets.QVBoxLayout(self)
        box.addWidget(QtWidgets.QLabel("<b>步骤 1</b>：上传论文（.docx / .doc）", self))
        self._edit = QtWidgets.QLineEdit(self)
        self._btn = QtWidgets.QPushButton("选择文件…", self)
        self._btn.clicked.connect(self._pick)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._edit, 1)
        row.addWidget(self._btn)
        box.addLayout(row)
        tip = QtWidgets.QLabel("也可将文件拖拽到输入框区域。", self)
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#666;")
        box.addWidget(tip)
        box.addStretch(1)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            for u in event.mimeData().urls():
                lp = u.toLocalFile()
                if lp.lower().endswith((".docx", ".doc")):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QtGui.QDropEvent) -> None:  # noqa: N802
        for u in event.mimeData().urls():
            lp = u.toLocalFile()
            if lp.lower().endswith((".docx", ".doc")):
                self._set_path(Path(lp))
                break

    def _pick(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "选择论文", "", "Word (*.docx *.doc)")
        if path:
            self._set_path(Path(path))

    def _set_path(self, p: Path) -> None:
        self._edit.setText(str(p))
        self._ctl.set_thesis(p)
        self.thesis_chosen.emit(p)

    def refresh_from_controller(self) -> None:
        st = self._ctl.state
        if st.thesis_path:
            self._edit.setText(str(st.thesis_path))


class RulePage(QtWidgets.QWidget):
    def __init__(self, controller: WizardController, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._ctl = controller
        root = QtWidgets.QVBoxLayout(self)
        root.addWidget(QtWidgets.QLabel("<b>步骤 2</b>：选择排版规则", self))

        self._grp = QtWidgets.QButtonGroup(self)
        self._rb_builtin = QtWidgets.QRadioButton("使用内置「通用毕业论文」规则（推荐）", self)
        self._rb_tpl = QtWidgets.QRadioButton("上传学校模板，自动生成规则", self)
        self._rb_yaml = QtWidgets.QRadioButton("选择已有规则文件（.yaml）", self)
        self._grp.addButton(self._rb_builtin, 0)
        self._grp.addButton(self._rb_tpl, 1)
        self._grp.addButton(self._rb_yaml, 2)
        self._rb_builtin.setChecked(True)
        root.addWidget(self._rb_builtin)
        root.addWidget(self._rb_tpl)
        self._tpl_edit = QtWidgets.QLineEdit(self)
        self._tpl_btn = QtWidgets.QPushButton("选择模板…", self)
        self._tpl_btn.clicked.connect(self._pick_tpl)
        ht = QtWidgets.QHBoxLayout()
        ht.addWidget(self._tpl_edit, 1)
        ht.addWidget(self._tpl_btn)
        root.addLayout(ht)
        root.addWidget(self._rb_yaml)
        self._yaml_edit = QtWidgets.QLineEdit(self)
        self._yaml_btn = QtWidgets.QPushButton("选择 YAML…", self)
        self._yaml_btn.clicked.connect(self._pick_yaml)
        hy = QtWidgets.QHBoxLayout()
        hy.addWidget(self._yaml_edit, 1)
        hy.addWidget(self._yaml_btn)
        root.addLayout(hy)
        self._rb_builtin.toggled.connect(lambda c: c and self._ctl.set_rule_builtin())
        self._rb_tpl.toggled.connect(lambda c: c and self._tpl_edit.text().strip() and self._ctl.set_rule_template(Path(self._tpl_edit.text().strip())))
        self._rb_yaml.toggled.connect(lambda c: c and self._yaml_edit.text().strip() and self._ctl.set_rule_file(Path(self._yaml_edit.text().strip())))
        root.addStretch(1)
        self.setAcceptDrops(True)

    def _pick_tpl(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "选择学校模板", "", "Word (*.docx)")
        if path:
            self._tpl_edit.setText(path)
            self._rb_tpl.setChecked(True)
            self._ctl.set_rule_template(Path(path))

    def _pick_yaml(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "选择规则 YAML", "", "YAML (*.yaml *.yml)")
        if path:
            self._yaml_edit.setText(path)
            self._rb_yaml.setChecked(True)
            self._ctl.set_rule_file(Path(path))

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QtGui.QDropEvent) -> None:  # noqa: N802
        for u in event.mimeData().urls():
            lp = u.toLocalFile()
            p = Path(lp)
            if p.suffix.lower() == ".docx":
                self._tpl_edit.setText(lp)
                self._rb_tpl.setChecked(True)
                self._ctl.set_rule_template(p)
            elif p.suffix.lower() in (".yaml", ".yml"):
                self._yaml_edit.setText(lp)
                self._rb_yaml.setChecked(True)
                self._ctl.set_rule_file(p)
            break

    def sync_to_controller(self) -> bool:
        if self._rb_builtin.isChecked():
            self._ctl.set_rule_builtin()
            return True
        if self._rb_tpl.isChecked():
            t = self._tpl_edit.text().strip()
            if not t:
                QtWidgets.QMessageBox.warning(self, "缺少模板", "请选择学校模板 .docx。")
                return False
            self._ctl.set_rule_template(Path(t))
            return True
        t = self._yaml_edit.text().strip()
        if not t:
            QtWidgets.QMessageBox.warning(self, "缺少规则", "请选择规则 YAML 文件。")
            return False
        self._ctl.set_rule_file(Path(t))
        return True


class FormatPage(QtWidgets.QWidget):
    format_requested = QtCore.Signal()

    def __init__(self, controller: WizardController, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._ctl = controller
        root = QtWidgets.QVBoxLayout(self)
        root.addWidget(QtWidgets.QLabel("<b>步骤 3</b>：排版与导出", self))
        self._chk_bleach = QtWidgets.QCheckBox("清除原文直接格式（推荐）", self)
        self._chk_bleach.setChecked(True)
        self._chk_toc = QtWidgets.QCheckBox("插入目录 TOC 域（XML；请在 Word/WPS 中更新域）", self)
        self._chk_num = QtWidgets.QCheckBox("多级标题编号（XML，实验性）", self)
        root.addWidget(self._chk_bleach)
        root.addWidget(self._chk_toc)
        root.addWidget(self._chk_num)
        out_row = QtWidgets.QHBoxLayout()
        out_row.addWidget(QtWidgets.QLabel("输出：", self))
        self._out_edit = QtWidgets.QLineEdit(self)
        self._out_btn = QtWidgets.QPushButton("另存为…", self)
        self._out_btn.clicked.connect(self._pick_out)
        out_row.addWidget(self._out_edit, 1)
        out_row.addWidget(self._out_btn)
        root.addLayout(out_row)
        self._log = QtWidgets.QPlainTextEdit(self)
        self._log.setReadOnly(True)
        self._log.setMaximumBlockCount(200)
        root.addWidget(self._log, 1)
        self._btn_run = QtWidgets.QPushButton("开始排版", self)
        self._btn_run.clicked.connect(self.format_requested.emit)
        root.addWidget(self._btn_run)
        self._hint = QtWidgets.QLabel("", self)
        self._hint.setWordWrap(True)
        self._hint.setStyleSheet("color:#666;font-size:11px;")
        root.addWidget(self._hint)

    def _pick_out(self) -> None:
        st = self._ctl.state
        start = str(st.output_path or st.thesis_path or Path.home())
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "保存排版结果", start, "Word (*.docx)")
        if path:
            p = Path(path)
            if p.suffix.lower() != ".docx":
                p = p.with_suffix(".docx")
            self._out_edit.setText(str(p))
            self._ctl.set_output(p)

    def refresh_from_controller(self) -> None:
        st = self._ctl.state
        if st.output_path:
            self._out_edit.setText(str(st.output_path))
        if st.rule_source == "template" and st.dsl_raw is not None:
            self._hint.setText("已从学校模板生成排版规则（无需保存 YAML）。")
        elif st.rule_source == "builtin":
            self._hint.setText("使用内置通用毕业论文规则。")
        else:
            self._hint.setText("")

    def append_log(self, s: str) -> None:
        self._log.appendPlainText(s)

    def options(self) -> tuple[bool, bool, bool]:
        return self._chk_bleach.isChecked(), self._chk_toc.isChecked(), self._chk_num.isChecked()

    def set_running(self, running: bool) -> None:
        self._btn_run.setEnabled(not running)
