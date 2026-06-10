from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from docstyler.gui.expert_mode import ExpertModeWidget
from docstyler.gui.wizard_widget import WizardWidget


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("DocStyler 文档排版助手")
        self.resize(960, 620)

        central = QtWidgets.QWidget(self)
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        self._stack = QtWidgets.QStackedWidget(self)
        self._wizard = WizardWidget(self)
        self._expert = ExpertModeWidget(self)
        self._stack.addWidget(self._wizard)
        self._stack.addWidget(self._expert)
        root.addWidget(self._stack, 1)

        bottom = QtWidgets.QHBoxLayout()
        self._btn_mode = QtWidgets.QPushButton("切换到高级模式（YAML / DSL）", self)
        self._btn_mode.clicked.connect(self._toggle_expert)
        bottom.addWidget(self._btn_mode)
        bottom.addStretch(1)
        root.addLayout(bottom)

        self.statusBar().showMessage(self._status_text())

    def _status_text(self) -> str:
        from docstyler import __version__ as doc_ver

        v = str(doc_ver)
        from docstyler.edition import is_student_edition

        ed = "Student" if is_student_edition() else "Pro"
        return f"DocStyler {v}  |  {ed}"

    def _toggle_expert(self) -> None:
        if self._stack.currentWidget() is self._wizard:
            self._stack.setCurrentWidget(self._expert)
            self._btn_mode.setText("返回向导模式")
        else:
            self._stack.setCurrentWidget(self._wizard)
            self._btn_mode.setText("切换到高级模式（YAML / DSL）")

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self._wizard.is_background_format_running() or self._expert.is_background_format_running():
            ans = QtWidgets.QMessageBox.question(
                self,
                "排版进行中",
                "排版任务仍在后台执行。若现在关闭窗口，将等待当前步骤结束后再退出。\n是否仍要关闭？",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No,
            )
            if ans == QtWidgets.QMessageBox.StandardButton.No:
                event.ignore()
                return
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            try:
                if not self._wizard.wait_for_format_worker(600_000):
                    QtWidgets.QApplication.restoreOverrideCursor()
                    QtWidgets.QMessageBox.warning(self, "暂时无法关闭", "等待后台排版超时。")
                    event.ignore()
                    return
                if not self._expert.wait_for_format_worker(600_000):
                    QtWidgets.QApplication.restoreOverrideCursor()
                    QtWidgets.QMessageBox.warning(self, "暂时无法关闭", "等待后台排版超时。")
                    event.ignore()
                    return
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        super().closeEvent(event)
        app = QtWidgets.QApplication.instance()
        if app is not None and event.isAccepted():
            app.quit()

    @staticmethod
    def _hbox(*widgets: QtWidgets.QWidget) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        for x in widgets:
            layout.addWidget(x)
        return w


def run() -> None:
    import logging
    import sys

    from docstyler.errors.bootstrap import install_global_excepthook
    from docstyler.licensing.ui_activation import ensure_licensed_or_exit

    install_global_excepthook()
    logging.basicConfig(level=logging.INFO)

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ensure_licensed_or_exit(app)
    win = MainWindow()
    win.show()
    app.exec()
