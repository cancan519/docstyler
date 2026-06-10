from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Optional

from PySide6 import QtCore

RuleSource = Literal["builtin", "template", "file"]


@dataclass
class WizardState:
    step: int = 0
    thesis_path: Optional[Path] = None
    rule_source: RuleSource = "builtin"
    rule_path: Optional[Path] = None  # template docx or yaml path
    dsl_raw: Optional[dict[str, Any]] = None
    output_path: Optional[Path] = None
    extras: dict[str, Any] = field(default_factory=dict)


class WizardController(QtCore.QObject):
    step_changed = QtCore.Signal(int, object)
    state_changed = QtCore.Signal(object)

    def __init__(self, parent: Optional[QtCore.QObject] = None) -> None:
        super().__init__(parent)
        self._state = WizardState()

    @property
    def state(self) -> WizardState:
        return self._state

    def _emit(self) -> None:
        self.state_changed.emit(self._state)

    def go_step(self, step: int) -> None:
        self._state.step = int(step)
        self.step_changed.emit(self._state.step, self._state)
        self._emit()

    def set_thesis(self, path: Path) -> None:
        self._state.thesis_path = path
        if self._state.output_path is None:
            self._state.output_path = path.with_name(path.stem + "_formatted.docx")
        self._emit()

    def set_rule_builtin(self) -> None:
        self._state.rule_source = "builtin"
        self._state.rule_path = None
        self._state.dsl_raw = None
        self._emit()

    def set_rule_template(self, template_path: Path) -> None:
        self._state.rule_source = "template"
        self._state.rule_path = template_path
        self._state.dsl_raw = None
        self._emit()

    def set_rule_file(self, yaml_path: Path) -> None:
        self._state.rule_source = "file"
        self._state.rule_path = yaml_path
        self._state.dsl_raw = None
        self._emit()

    def set_output(self, path: Path) -> None:
        self._state.output_path = path
        self._emit()

    def set_generated_dsl(self, raw: dict[str, Any]) -> None:
        self._state.dsl_raw = raw
        self._state.rule_source = "template"
        self._emit()
