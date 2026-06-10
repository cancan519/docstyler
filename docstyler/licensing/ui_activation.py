from __future__ import annotations

from pathlib import Path

import json

from PySide6 import QtWidgets

from docstyler.edition import is_student_edition
from docstyler.licensing.machine_id import get_machine_id
from docstyler.licensing.trial import try_install_signed_trial
from docstyler.licensing.verify import default_license_path, verify_license_dict, verify_license_file


class ActivationDialog(QtWidgets.QDialog):
    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("DocStyler — 激活")
        self.resize(520, 420)
        self._machine_id = get_machine_id()
        self._license_path = default_license_path()

        layout = QtWidgets.QVBoxLayout(self)
        info = QtWidgets.QLabel(
            "请向销售方提供下方机器码，获取许可证后粘贴到文本框或导入文件，然后点击「激活」。",
            self,
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        mid_row = QtWidgets.QHBoxLayout()
        mid_row.addWidget(QtWidgets.QLabel("机器码:", self))
        self._mid_edit = QtWidgets.QLineEdit(self._machine_id, self)
        self._mid_edit.setReadOnly(True)
        mid_row.addWidget(self._mid_edit, 1)
        copy_btn = QtWidgets.QPushButton("复制", self)
        copy_btn.clicked.connect(self._copy_machine_id)
        mid_row.addWidget(copy_btn)
        layout.addLayout(mid_row)

        layout.addWidget(QtWidgets.QLabel("许可证（JSON）:", self))
        self._text = QtWidgets.QPlainTextEdit(self)
        self._text.setPlaceholderText('{"payload": {...}, "signature_b64": "..."}')
        layout.addWidget(self._text, 1)

        btn_row = QtWidgets.QHBoxLayout()
        imp = QtWidgets.QPushButton("从文件导入…", self)
        imp.clicked.connect(self._import_file)
        btn_row.addWidget(imp)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        ok = QtWidgets.QPushButton("激活", self)
        cancel = QtWidgets.QPushButton("退出", self)
        ok.clicked.connect(self._try_activate)
        cancel.clicked.connect(self.reject)
        bottom = QtWidgets.QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(ok)
        bottom.addWidget(cancel)
        layout.addLayout(bottom)

        self._status = QtWidgets.QLabel("", self)
        self._status.setWordWrap(True)
        layout.addWidget(self._status)

        self._try_prefill_from_disk()

    def _try_prefill_from_disk(self) -> None:
        p = self._license_path
        if p.is_file():
            try:
                self._text.setPlainText(p.read_text(encoding="utf-8"))
            except OSError:
                pass

    def _copy_machine_id(self) -> None:
        QtWidgets.QApplication.clipboard().setText(self._machine_id)

    def _import_file(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "选择许可证文件",
            "",
            "JSON (*.json);;All (*.*)",
        )
        if path:
            try:
                self._text.setPlainText(Path(path).read_text(encoding="utf-8"))
                self._status.setText("")
            except OSError as e:
                self._status.setText(f"读取失败: {e}")

    def _try_activate(self) -> None:
        raw = self._text.toPlainText().strip()
        if not raw:
            self._status.setText("请粘贴许可证内容或导入文件。")
            return
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            self._status.setText(f"JSON 解析失败: {e}")
            return
        if not isinstance(data, dict):
            self._status.setText("许可证必须是 JSON 对象。")
            return
        ok, msg = verify_license_dict(data, machine_id=self._machine_id)
        if not ok:
            self._status.setText(msg)
            return
        try:
            self._license_path.parent.mkdir(parents=True, exist_ok=True)
            self._license_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as e:
            self._status.setText(f"保存许可证失败: {e}")
            return
        self.accept()


def ensure_licensed_or_exit(app: QtWidgets.QApplication) -> None:
    if is_student_edition():
        return

    mid = get_machine_id()
    path = default_license_path()
    ok, _ = verify_license_file(path, machine_id=mid)
    if ok:
        return

    if not path.exists():
        if try_install_signed_trial(machine_id=mid, license_path=path):
            mb = QtWidgets.QMessageBox(
                QtWidgets.QMessageBox.Icon.Information,
                "DocStyler",
                "已为您启用 14 天试用版（本机）。",
                QtWidgets.QMessageBox.StandardButton.Ok,
            )
            mb.show()

    ok2, _ = verify_license_file(path, machine_id=mid)
    if ok2:
        return

    while True:
        dlg = ActivationDialog()
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            raise SystemExit(0)
        ok3, msg = verify_license_file(path, machine_id=mid)
        if ok3:
            return
        QtWidgets.QMessageBox.warning(None, "DocStyler", msg or "许可证仍无效，请重试。")
