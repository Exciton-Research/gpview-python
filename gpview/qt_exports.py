"""Ordered image and trajectory exports through the desktop's cancellable worker."""
import json
from pathlib import Path
from PySide6 import QtCore, QtWidgets as Q
from .tasks import prepare_task

LABELS = {'xyz':'Export geometry to XYZ', 'mulliken':'Export Mulliken charges',
          'trajectory-movie':'Export trajectory movie', 'trajectory-frames':'Export trajectory frames',
          'images-movie':'Images to movie'}


class ExportDialog(Q.QDialog):
    def __init__(self, owner, kind):
        super().__init__(owner)
        self.owner, self.kind = owner, kind
        self.setWindowTitle(LABELS[kind]); self.resize(600, 420)
        layout = Q.QVBoxLayout(self)
        self.inputs = Q.QListWidget()
        self.inputs.setSelectionMode(Q.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.inputs.setDragDropMode(Q.QAbstractItemView.DragDropMode.InternalMove)
        if kind == 'images-movie':
            layout.addWidget(Q.QLabel('Frames play in the order below. Drag rows or use Move up/down.'))
            layout.addWidget(self.inputs)
            row = Q.QHBoxLayout()
            for label, callback in [('Add images…', self.add_images), ('Remove', self.remove_images),
                                    ('Move up', lambda: self.move_image(-1)), ('Move down', lambda: self.move_image(1))]:
                button = Q.QPushButton(label); button.clicked.connect(callback); row.addWidget(button)
            layout.addLayout(row)
        self.path = Q.QLineEdit(str(owner.current_path or ''))
        if kind != 'images-movie':
            layout.addWidget(Q.QLabel('Input geometry / trajectory'))
            layout.addWidget(owner.path_row(self.path))
        self.output = Q.QLineEdit()
        layout.addWidget(Q.QLabel('Output directory' if kind == 'trajectory-frames' else 'Output file'))
        layout.addWidget(owner.path_row(self.output, directory=kind=='trajectory-frames', save=True))
        self.fps = owner.decimal(20, .001, 1000)
        self.quality = owner.combo(['coarse','medium','fine'], 'fine')
        if kind.endswith('movie'):
            form = Q.QFormLayout(); form.addRow('Frames / second', self.fps); form.addRow('Encoding quality', self.quality)
            layout.addLayout(form)
        self.feedback = Q.QLabel(''); self.feedback.setWordWrap(True); layout.addWidget(self.feedback)
        buttons = Q.QDialogButtonBox(Q.QDialogButtonBox.StandardButton.Save | Q.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.submit); buttons.rejected.connect(self.reject); layout.addWidget(buttons)

    def add_images(self):
        paths, _ = Q.QFileDialog.getOpenFileNames(self, 'Add movie frames', '', 'Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.pnm)')
        self.inputs.addItems(paths)

    def remove_images(self):
        for item in self.inputs.selectedItems():
            self.inputs.takeItem(self.inputs.row(item))

    def move_image(self, delta):
        row = self.inputs.currentRow()
        if row >= 0 and 0 <= row+delta < self.inputs.count():
            item = self.inputs.takeItem(row); self.inputs.insertItem(row+delta,item); self.inputs.setCurrentItem(item)

    def request(self):
        request = {'kind':self.kind, 'path':self.path.text(), 'output':self.output.text(),
                   'paths':[self.inputs.item(i).text() for i in range(self.inputs.count())],
                   'fps':self.fps.value(), 'quality':self.quality.currentData()}
        if self.kind.startswith('trajectory'):
            request.update(self.owner.export_view())
        return prepare_task(request)

    def submit(self):
        try:
            request = self.request()
            if self.owner.start_export(request):
                self.accept()
        except (OSError, ValueError) as exc:
            self.feedback.setText(str(exc))


class ExportMixin:
    def choose_export(self, kind):
        if self.running:
            self.statusBar().showMessage('Wait for the current calculation or cancel it first')
            return
        self.export_dialog = ExportDialog(self,kind)
        self.export_dialog.open()

    def export_view(self):
        request = {'view':{'style':self.style.currentData(), 'bond_mode':self.bonds.currentData(),
                           'labels':self.labels.isChecked(), 'charges':self.charges.isChecked(),
                           'vdw_overlay':self.vdw_overlay.isChecked(),
                           'background':(.95,.96,.98) if self.background.currentData()=='soft' else (1,1,1),
                           'size':list(self.vtk_widget.GetRenderWindow().GetSize())}, 'axes':self.axes.isChecked()}
        if self.scene:
            camera = self.scene.renderers[0].GetActiveCamera()
            request['camera'] = {name:getattr(camera, 'Get'+name)() for name in
                                 ('Position','FocalPoint','ViewUp','ParallelScale','ParallelProjection','ViewAngle')}
        return request

    def start_export(self, request):
        if self.running:
            raise ValueError('Wait for the current calculation or cancel it first')
        request = prepare_task(request)
        output = Path(request['output'])
        if output.is_file() or (output.is_dir() and any(output.iterdir())):
            if Q.QMessageBox.question(self, 'Replace export outputs?', f'Existing outputs may be replaced:\n{output}') != Q.QMessageBox.StandardButton.Yes:
                return False
        (output if request['kind']=='trajectory-frames' else output.parent).mkdir(parents=True,exist_ok=True)
        self.task_directory = QtCore.QTemporaryDir()
        if not self.task_directory.isValid():
            raise OSError('Could not create the export request directory')
        path = Path(self.task_directory.path())/'request.json'
        path.write_text(json.dumps(request), encoding='utf-8')
        self.start_plan([['desktop-task',str(path)]], [output], label=LABELS[request['kind']], source=request['paths'][0])
        return True
