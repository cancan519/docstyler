from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse

from PySide6 import QtCore, QtGui, QtWidgets


class DryRunReportDialog(QtWidgets.QDialog):
    """
    Lightweight HTML report viewer for Dry Run.

    Loads a **small** preview file via setSource to avoid main-thread freezes from setHtml megabytes.
    Full interactive report should be opened in a browser (button provided).
    """

    def __init__(
        self,
        preview_path: str | Path,
        *,
        full_report_path: str | Path | None = None,
        on_locate: Optional[Callable[[dict[str, str]], None]] = None,
        parent: Optional[QtWidgets.QWidget] = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Dry Run 报告（试运行）")
        self.resize(1100, 720)
        self._on_locate = on_locate
        self._preview_path = Path(preview_path)
        self._full_report_path = Path(full_report_path) if full_report_path is not None else None

        self._browser = QtWidgets.QTextBrowser(self)
        self._browser.setOpenExternalLinks(False)
        self._browser.anchorClicked.connect(self._on_anchor_clicked)

        self._btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close, self)
        self._btns.rejected.connect(self.reject)
        self._btns.accepted.connect(self.accept)
        if self._full_report_path is not None:
            open_full = self._btns.addButton("用浏览器打开完整报告", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
            open_full.clicked.connect(self._open_full_report)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self._browser, 1)
        layout.addWidget(self._btns)

        self._browser.setPlainText("正在加载预览…")
        # Let the window paint before QTextBrowser parses HTML (still can be heavy).
        QtCore.QTimer.singleShot(120, self._apply_preview_file)

    def _apply_preview_file(self) -> None:
        self._browser.setSource(QtCore.QUrl.fromLocalFile(str(self._preview_path.resolve())))

    def _open_full_report(self) -> None:
        if self._full_report_path is None:
            return
        url = QtCore.QUrl.fromLocalFile(str(self._full_report_path.resolve()))
        QtGui.QDesktopServices.openUrl(url)

    def _on_anchor_clicked(self, url: QtCore.QUrl) -> None:
        u = url.toString()
        parsed = urlparse(u)
        if parsed.scheme != "docstyler" or parsed.netloc != "locate":
            self._browser.setSource(url)
            return
        if self._on_locate is None:
            QtWidgets.QMessageBox.information(self, "定位不可用", "当前环境未启用定位能力。")
            return
        qs = parse_qs(parsed.query)
        payload: dict[str, str] = {}
        for k, v in qs.items():
            if not v:
                continue
            payload[k] = v[0]
        self._on_locate(payload)
