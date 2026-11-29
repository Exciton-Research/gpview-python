"""Persistent input and calculation history; stores paths and logs, never file data."""
import json
from pathlib import Path
import time
from uuid import uuid4

from PySide6 import QtCore, QtWidgets as Q


class Workspace(Q.QWidget):
    open_requested = QtCore.Signal(str, bool)
    changed = QtCore.Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.inputs, self.jobs = [], []
        self.details_dialog = None
        try:
            saved = json.loads(settings.value('workspace/history', '{}'))
            if isinstance(saved, dict):
                self.inputs = [p for p in saved.get('inputs', []) if isinstance(p, str)][:50]
                self.jobs = [j for j in saved.get('jobs', []) if isinstance(j, dict)
                             and all(isinstance(j.get(k), str) for k in ('id', 'label', 'status', 'source'))
                             and isinstance(j.get('outputs'), list)
                             and all(isinstance(p, str) for p in j['outputs'])][:50]
            for job in self.jobs:
                if job['status'] == 'Running':
                    job['status'] = 'Interrupted'
        except (ValueError, TypeError):
            pass
        layout = Q.QVBoxLayout(self)
        self.search = Q.QLineEdit()
        self.search.setPlaceholderText('Filter files and calculations…')
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.tree = Q.QTreeWidget()
        self.tree.setHeaderLabels(['Name', 'Status'])
        self.tree.setColumnWidth(0, 215)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        layout.addWidget(self.tree, 1)
        row = Q.QHBoxLayout()
        open_button = Q.QPushButton('Open selected')
        open_button.clicked.connect(lambda: self.activate(self.tree.currentItem()))
        forget = Q.QPushButton('Clear history…')
        forget.clicked.connect(self.confirm_clear)
        row.addWidget(open_button)
        row.addWidget(forget)
        layout.addLayout(row)
        hint = Q.QLabel('Double-click a result to open it, or a calculation to inspect its log. Files stay on disk when history is cleared.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.tree.itemDoubleClicked.connect(lambda item, column: self.activate(item))
        self.search.textChanged.connect(self.filter)
        self.refresh()

    def save(self):
        self.settings.setValue('workspace/history', json.dumps({'inputs': self.inputs, 'jobs': self.jobs}))
        self.settings.sync()
        self.changed.emit()

    def add_input(self, path):
        path = str(Path(path).resolve())
        self.inputs = [path]+[p for p in self.inputs if p != path][:49]
        self.save()
        self.refresh()

    def begin_job(self, label, source, outputs):
        job = {'id': uuid4().hex, 'label': label, 'source': str(source),
               'created': time.strftime('%Y-%m-%d %H:%M:%S'), 'status': 'Running',
               'outputs': [str(p) for p in outputs], 'log': '', 'elapsed': 0}
        self.jobs = [job, *self.jobs[:49]]
        self.save()
        self.refresh()
        return job

    def finish_job(self, job, status, elapsed, outputs, log):
        job.update(status=status, elapsed=round(elapsed, 2), outputs=[str(p) for p in outputs], log=log[-30000:])
        self.save()
        self.refresh()

    def refresh(self):
        self.tree.clear()
        inputs = Q.QTreeWidgetItem(self.tree, ['Inputs', str(len(self.inputs))])
        calculations = Q.QTreeWidgetItem(self.tree, ['Calculations', str(len(self.jobs))])
        role = QtCore.Qt.ItemDataRole.UserRole
        for path in self.inputs:
            item = Q.QTreeWidgetItem(inputs, [Path(path).name, 'Input' if Path(path).is_file() else 'Missing'])
            item.setToolTip(0, path)
            item.setData(0, role, {'path': path, 'input': True})
        for index, job in enumerate(self.jobs):
            item = Q.QTreeWidgetItem(calculations, [job['label']+' · '+Path(job['source']).name, job['status']])
            item.setToolTip(0, f'{job.get("created", "")}\n{job["source"]}\nDouble-click for calculation details')
            item.setData(0, role, {'job': job['id']})
            for path in job['outputs']:
                child = Q.QTreeWidgetItem(item, [Path(path).name, Path(path).suffix.lstrip('.').upper() or 'Folder'])
                child.setToolTip(0, path)
                child.setData(0, role, {'path': path, 'input': False})
            item.setExpanded(index == 0)
        inputs.setExpanded(True)
        calculations.setExpanded(True)
        self.filter(self.search.text())

    def filter(self, text):
        text = text.casefold()

        def visit(item, inherited=False):
            match = inherited or bool(text and text in (item.text(0)+' '+item.text(1)+' '+item.toolTip(0)).casefold())
            children = [visit(item.child(i), match) for i in range(item.childCount())]
            visible = not text or match or any(children)
            item.setHidden(not visible)
            if text and children and any(children):
                item.setExpanded(True)
            return visible
        for i in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(i))

    def activate(self, item):
        if item is None:
            return
        data = item.data(0, QtCore.Qt.ItemDataRole.UserRole) or {}
        if 'path' in data:
            self.open_requested.emit(data['path'], data['input'])
        elif 'job' in data:
            job = next((j for j in self.jobs if j['id'] == data['job']), None)
            if job:
                self.show_details(job)

    def show_details(self, job):
        dialog = Q.QDialog(self)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle(job['label']+' — calculation details')
        dialog.resize(720, 480)
        layout = Q.QVBoxLayout(dialog)
        summary = Q.QLabel(f'{job["status"]} · {job.get("elapsed", 0):g}s · {job.get("created", "")}\n{job["source"]}')
        summary.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        summary.setWordWrap(True)
        summary.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(summary)
        text = Q.QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(job.get('log', '') or 'No saved log. Live calculations appear in the Calculations panel.')
        layout.addWidget(text)
        buttons = Q.QDialogButtonBox(Q.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.close)
        layout.addWidget(buttons)
        self.details_dialog = dialog
        dialog.show()

    def confirm_clear(self):
        if Q.QMessageBox.question(self, 'Clear workspace history?',
                'Forget previous inputs and completed calculations? Files on disk will be preserved.') == Q.QMessageBox.StandardButton.Yes:
            # Keep a live job attached so its completion can still be recorded.
            self.inputs = []
            self.jobs = [j for j in self.jobs if j['status'] == 'Running']
            self.save()
            self.refresh()
