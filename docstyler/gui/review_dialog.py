from __future__ import annotations

from typing import Iterable, Optional

from PySide6 import QtCore, QtGui, QtWidgets

from docstyler.gui.models import ReviewRow


class ReviewTableModel(QtCore.QAbstractTableModel):
    COL_SOURCE = 0
    COL_LOCATION = 1
    COL_PREVIEW = 2
    COL_CURRENT_STYLE = 3
    COL_INFERRED_LEVEL = 4
    COL_SUGGESTED_STYLE = 5
    COL_CONFLICT = 6
    COL_RULE = 7
    COL_OVERRIDE_LEVEL = 8
    COL_SKIP = 9

    HEADERS = [
        "来源",
        "位置",
        "文本预览",
        "当前样式",
        "推断级别",
        "建议样式",
        "冲突",
        "规则",
        "覆盖级别",
        "跳过",
    ]

    def __init__(self, rows: list[ReviewRow], level_choices: list[int], parent: Optional[QtCore.QObject] = None):
        super().__init__(parent)
        self._rows = rows
        self._level_choices = level_choices

    def rowCount(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        return len(self.HEADERS)

    def headerData(self, section: int, orientation: QtCore.Qt.Orientation, role: int = QtCore.Qt.DisplayRole):
        if role != QtCore.Qt.DisplayRole:
            return None
        if orientation == QtCore.Qt.Horizontal:
            if 0 <= section < len(self.HEADERS):
                return self.HEADERS[section]
        return int(section + 1)

    def flags(self, index: QtCore.QModelIndex) -> QtCore.Qt.ItemFlags:
        if not index.isValid():
            return QtCore.Qt.ItemIsEnabled
        base = super().flags(index)
        col = index.column()
        if col in (self.COL_OVERRIDE_LEVEL, self.COL_SKIP):
            return base | QtCore.Qt.ItemIsEditable
        return base

    def data(self, index: QtCore.QModelIndex, role: int = QtCore.Qt.DisplayRole):
        if not index.isValid():
            return None
        row = self._rows[index.row()]
        col = index.column()

        current_style = (row.current_style or "").strip()
        suggested_style = (row.suggested_style or "").strip()
        is_conflict = bool(current_style and suggested_style and current_style != suggested_style)

        if role == QtCore.Qt.DisplayRole:
            if col == self.COL_SOURCE:
                return "表格" if row.source == "table" else "正文"
            if col == self.COL_LOCATION:
                return "" if row.table_path is None else f"T{row.table_path[0]} R{row.table_path[1]} C{row.table_path[2]}"
            if col == self.COL_PREVIEW:
                return row.text_preview
            if col == self.COL_CURRENT_STYLE:
                return row.current_style
            if col == self.COL_INFERRED_LEVEL:
                return "" if row.inferred_level is None else str(row.inferred_level)
            if col == self.COL_SUGGESTED_STYLE:
                return row.suggested_style
            if col == self.COL_CONFLICT:
                return "是" if is_conflict else "否"
            if col == self.COL_RULE:
                return row.rule_name or ""
            if col == self.COL_OVERRIDE_LEVEL:
                return "" if row.override_level is None else str(row.override_level)
            if col == self.COL_SKIP:
                return "是" if row.skip else "否"

        if role == QtCore.Qt.EditRole:
            if col == self.COL_OVERRIDE_LEVEL:
                return "" if row.override_level is None else row.override_level
            if col == self.COL_SKIP:
                return row.skip

        if role == QtCore.Qt.BackgroundRole:
            # Highlight conflicts (unless skipped)
            if not row.skip and is_conflict and col in (
                self.COL_CURRENT_STYLE,
                self.COL_SUGGESTED_STYLE,
                self.COL_CONFLICT,
            ):
                return QtWidgets.QApplication.palette().brush(QtGui.QPalette.ColorRole.AlternateBase)

        if role == QtCore.Qt.CheckStateRole and col == self.COL_SKIP:
            return QtCore.Qt.Checked if row.skip else QtCore.Qt.Unchecked

        return None

    def setData(self, index: QtCore.QModelIndex, value, role: int = QtCore.Qt.EditRole) -> bool:  # noqa: ANN001
        if not index.isValid():
            return False
        row = self._rows[index.row()]
        col = index.column()

        if col == self.COL_SKIP and role in (QtCore.Qt.EditRole, QtCore.Qt.CheckStateRole):
            row.skip = bool(value) if role == QtCore.Qt.EditRole else (value == QtCore.Qt.Checked)
            self.dataChanged.emit(index, index, [role])
            return True

        if col == self.COL_OVERRIDE_LEVEL and role == QtCore.Qt.EditRole:
            if value is None or value == "":
                row.override_level = None
            else:
                try:
                    lvl = int(value)
                except Exception:
                    return False
                if lvl not in self._level_choices:
                    return False
                row.override_level = lvl
            self.dataChanged.emit(index, index, [role])
            return True

        return False

    def rows(self) -> list[ReviewRow]:
        return self._rows


class OverrideLevelDelegate(QtWidgets.QStyledItemDelegate):
    def __init__(self, level_choices: list[int], parent: Optional[QtCore.QObject] = None):
        super().__init__(parent)
        self._levels = level_choices

    def createEditor(self, parent, option, index):  # noqa: ANN001
        combo = QtWidgets.QComboBox(parent)
        combo.addItem("", userData=None)
        for lvl in self._levels:
            combo.addItem(str(lvl), userData=lvl)
        combo.setEditable(False)
        return combo

    def setEditorData(self, editor, index):  # noqa: ANN001
        value = index.model().data(index, QtCore.Qt.EditRole)
        if value in (None, ""):
            editor.setCurrentIndex(0)
            return
        for i in range(editor.count()):
            if editor.itemData(i) == value:
                editor.setCurrentIndex(i)
                return
        editor.setCurrentIndex(0)

    def setModelData(self, editor, model, index):  # noqa: ANN001
        val = editor.currentData()
        model.setData(index, val, QtCore.Qt.EditRole)


class ReviewFilterProxy(QtCore.QSortFilterProxyModel):
    def __init__(self, parent: Optional[QtCore.QObject] = None):
        super().__init__(parent)
        self.only_conflicts = False
        self.only_headings = False

    def set_only_conflicts(self, on: bool) -> None:
        self.only_conflicts = bool(on)
        self.invalidateFilter()

    def set_only_headings(self, on: bool) -> None:
        self.only_headings = bool(on)
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QtCore.QModelIndex) -> bool:  # noqa: N802
        m = self.sourceModel()
        if m is None:
            return True
        idx_lvl = m.index(source_row, ReviewTableModel.COL_INFERRED_LEVEL, source_parent)
        idx_cur = m.index(source_row, ReviewTableModel.COL_CURRENT_STYLE, source_parent)
        idx_sug = m.index(source_row, ReviewTableModel.COL_SUGGESTED_STYLE, source_parent)

        inferred_level = m.data(idx_lvl, QtCore.Qt.DisplayRole) or "0"
        current_style = (m.data(idx_cur, QtCore.Qt.DisplayRole) or "").strip()
        suggested_style = (m.data(idx_sug, QtCore.Qt.DisplayRole) or "").strip()

        if self.only_headings:
            try:
                if int(inferred_level) <= 0:
                    return False
            except Exception:
                return False

        if self.only_conflicts:
            if not current_style or not suggested_style:
                return True
            if current_style == suggested_style:
                return False

        return True


class ReviewDialog(QtWidgets.QDialog):
    def __init__(
        self,
        rows: list[ReviewRow],
        *,
        level_choices: list[int],
        parent: Optional[QtWidgets.QWidget] = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("校对识别结果")
        self.resize(1050, 650)

        self._model = ReviewTableModel(rows, level_choices, self)
        self._proxy = ReviewFilterProxy(self)
        self._proxy.setSourceModel(self._model)

        self._table = QtWidgets.QTableView(self)
        self._table.setModel(self._proxy)
        self._table.setSortingEnabled(True)
        self._table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self._table.setAlternatingRowColors(True)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Interactive)
        self._table.setWordWrap(False)

        delegate = OverrideLevelDelegate(level_choices, self._table)
        self._table.setItemDelegateForColumn(ReviewTableModel.COL_OVERRIDE_LEVEL, delegate)

        self._chk_only_conflicts = QtWidgets.QCheckBox("只看冲突(当前样式≠建议样式)", self)
        self._chk_only_headings = QtWidgets.QCheckBox("只看标题(推断级别>0)", self)

        self._chk_only_conflicts.toggled.connect(self._proxy.set_only_conflicts)
        self._chk_only_headings.toggled.connect(self._proxy.set_only_headings)

        self._btn_skip_selected = QtWidgets.QPushButton("跳过所选", self)
        self._btn_unskip_selected = QtWidgets.QPushButton("取消跳过所选", self)
        self._btn_clear_override = QtWidgets.QPushButton("清空覆盖(所选)", self)

        self._btn_skip_selected.clicked.connect(lambda: self._set_selected(skip=True))
        self._btn_unskip_selected.clicked.connect(lambda: self._set_selected(skip=False))
        self._btn_clear_override.clicked.connect(self._clear_override_selected)

        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel, self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        top_bar = QtWidgets.QHBoxLayout()
        top_bar.addWidget(self._chk_only_conflicts)
        top_bar.addWidget(self._chk_only_headings)
        top_bar.addStretch(1)
        top_bar.addWidget(self._btn_skip_selected)
        top_bar.addWidget(self._btn_unskip_selected)
        top_bar.addWidget(self._btn_clear_override)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top_bar)
        layout.addWidget(self._table, 1)
        layout.addWidget(buttons)

    def _selected_source_row(self) -> Optional[int]:
        sel = self._table.selectionModel()
        if sel is None or not sel.hasSelection():
            return None
        proxy_idx = sel.selectedRows()[0]
        src_idx = self._proxy.mapToSource(proxy_idx)
        if not src_idx.isValid():
            return None
        return src_idx.row()

    def _set_selected(self, *, skip: bool) -> None:
        src_row = self._selected_source_row()
        if src_row is None:
            return
        idx = self._model.index(src_row, ReviewTableModel.COL_SKIP)
        self._model.setData(idx, QtCore.Qt.Checked if skip else QtCore.Qt.Unchecked, QtCore.Qt.CheckStateRole)

    def _clear_override_selected(self) -> None:
        src_row = self._selected_source_row()
        if src_row is None:
            return
        idx = self._model.index(src_row, ReviewTableModel.COL_OVERRIDE_LEVEL)
        self._model.setData(idx, None, QtCore.Qt.EditRole)

    def get_rows(self) -> list[ReviewRow]:
        return self._model.rows()

