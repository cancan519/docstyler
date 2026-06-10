from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from PySide6 import QtCore


@dataclass(frozen=True)
class WorkerResult:
    ok: bool
    message: str = ""
    # Dry run: open in-app viewer after thread exits (avoid cross-signal races with finished).
    dry_run_report: Optional[str] = None  # interactive HTML path (browser; full table + JS)
    dry_run_thesis: Optional[str] = None
    dry_run_preview_path: Optional[str] = None  # small static HTML for in-app QTextBrowser


class FnWorker(QtCore.QObject):
    """
    Run a Python callable in a QThread and report progress/logs back to UI.
    """

    progress = QtCore.Signal(int, int)  # done, total
    log = QtCore.Signal(str)
    finished = QtCore.Signal(object)  # WorkerResult

    def __init__(self, fn: Callable[[], WorkerResult]):
        super().__init__()
        self._fn = fn

    @QtCore.Slot()
    def run(self) -> None:
        try:
            res = self._fn()
        except Exception as e:  # noqa: BLE001
            res = WorkerResult(ok=False, message=str(e))
        self.finished.emit(res)

