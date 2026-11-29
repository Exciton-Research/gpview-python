"""Atom coordinates, ordered selections and geometry measurements."""
from PySide6 import QtCore, QtWidgets as Q

from .measurements import measure
from .structures import ELEMENTS


class AtomModel(QtCore.QAbstractTableModel):
    def __init__(self, frame, parent=None):
        super().__init__(parent)
        self.frame = frame

    def rowCount(self, parent=QtCore.QModelIndex()):
        return len(self.frame.numbers) if self.frame is not None and not parent.isValid() else 0

    def columnCount(self, parent=QtCore.QModelIndex()):
        return 4 if not parent.isValid() else 0

    def data(self, index, role=QtCore.Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role == QtCore.Qt.ItemDataRole.DisplayRole:
            return (f'{ELEMENTS.GetSymbol(self.frame.numbers[index.row()])}{index.row()+1}' if index.column() == 0
                    else f'{self.frame.xyz[index.row(), index.column()-1]:.5f}')

    def headerData(self, section, orientation, role=QtCore.Qt.ItemDataRole.DisplayRole):
        if role == QtCore.Qt.ItemDataRole.DisplayRole:
            return (('Atom', 'X (Å)', 'Y (Å)', 'Z (Å)')[section]
                    if orientation == QtCore.Qt.Orientation.Horizontal else str(section+1))


class AtomInspector(Q.QWidget):
    selection_changed = QtCore.Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.frame = None
        self.selected = []
        layout = Q.QVBoxLayout(self)
        hint = Q.QLabel('Click atoms in the viewport or select table rows. Selection order defines the angle and dihedral; select up to four atoms.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.table = Q.QTableView()
        self.table.setSelectionBehavior(Q.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(Q.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(Q.QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        layout.addWidget(self.table, 1)
        self.summary = Q.QLabel('Open a molecule to inspect atoms.')
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.summary)
        clear = Q.QPushButton('Clear selection')
        clear.clicked.connect(lambda: self.select([]))
        layout.addWidget(clear)
        self.set_frame(None)

    def set_frame(self, frame, selected=()):
        self.frame = frame
        old = self.table.model()
        selection = self.table.selectionModel()
        self.table.setModel(AtomModel(frame, self.table))
        if selection:
            selection.deleteLater()
        if old:
            old.deleteLater()
        self.table.selectionModel().selectionChanged.connect(self._table_selection)
        self.select([i for i in selected if frame is not None and 0 <= i < len(frame.numbers)])

    def _table_selection(self, *_):
        rows = [index.row() for index in self.table.selectionModel().selectedRows()]
        self.select([i for i in self.selected if i in rows]+[i for i in rows if i not in self.selected])

    def select(self, indices):
        count = len(self.frame.numbers) if self.frame is not None else 0
        self.selected = list(dict.fromkeys(i for i in indices if 0 <= i < count))[-4:]
        model = self.table.selectionModel()
        blocker = QtCore.QSignalBlocker(model)
        model.clearSelection()
        for index in self.selected:
            model.select(self.table.model().index(index, 0), QtCore.QItemSelectionModel.SelectionFlag.Select |
                         QtCore.QItemSelectionModel.SelectionFlag.Rows)
        del blocker
        if not self.selected:
            text = f'{count} atoms · coordinates in Å' if count else 'No atom coordinates in this view.'
        else:
            text = ' → '.join(f'{ELEMENTS.GetSymbol(self.frame.numbers[i])}{i+1}' for i in self.selected)
            for name, value in measure(self.frame.xyz[self.selected]).items():
                text += '\n'+name.capitalize()+': '+('undefined (degenerate geometry)' if value is None else
                    f'{value:.4f} Å' if name == 'distance' else f'{value:.2f}°')
        self.summary.setText(text)
        self.selection_changed.emit(self.selected)
