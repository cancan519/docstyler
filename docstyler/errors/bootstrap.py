from __future__ import annotations

import logging
import sys
import traceback
from typing import Any

from PySide6 import QtWidgets


def install_global_excepthook() -> None:
    log = logging.getLogger("docstyler")

    def _hook(exc_type: type[BaseException], exc_value: BaseException, exc_tb: Any) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        log.error("Unhandled exception\n%s", "".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
        try:
            app = QtWidgets.QApplication.instance()
            if app is not None:
                QtWidgets.QMessageBox.critical(
                    None,
                    "程序出错",
                    f"{exc_type.__name__}: {exc_value}\n\n详情已写入日志。",
                )
        except Exception:
            pass

    sys.excepthook = _hook
