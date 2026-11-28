"""Native Qt controls, embedded VTK views, and asynchronous Python analyses."""
import json
from pathlib import Path
import sys
import time

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets as Q
import vtk
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

from .workbench import COMMAND_OPTIONS, DIRECTORY_OUTPUTS, PATH_OPTIONS, analysis_plan
from .runtime import analysis_command

ANALYSES = [('FCHK → WFX', 'fchk-to-wfx'), ('Wavefunction grid', 'grid'),
            ('Natural orbitals (NO)', 'no'), ('Natural difference orbitals (NDO)', 'ndo'),
            ('Natural transition orbitals (NTO)', 'nto'), ('Bond orders', 'bond-order'),
            ('Transition-density analysis', 'transition'), ('RWF dump extraction', 'rwf')]
GRID_JOBS = ['orbital', 'density', 'gradient-norm', 'laplacian', 'hole-particle', 'transition',
             'hole-full', 'particle-full', 'transition-full', 'attachment', 'detachment']
GRID_JOBS += [f'{stem}-{spin}' for stem in ('density', 'gradient', 'laplacian', 'hole-full',
              'particle-full', 'transition-full', 'attachment', 'detachment')
             for spin in ('alpha', 'beta', 'total', 'spin')]


class ArrayModel(QtCore.QAbstractTableModel):
    def __init__(self, values, parent=None):
        super().__init__(parent)
        self.values = np.atleast_2d(values)

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else self.values.shape[0]

    def columnCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else self.values.shape[1]

    def data(self, index, role=QtCore.Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role == QtCore.Qt.ItemDataRole.DisplayRole:
            return f'{self.values[index.row(), index.column()]:.10g}'
        if role == QtCore.Qt.ItemDataRole.TextAlignmentRole:
            return QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter

    def headerData(self, section, orientation, role=QtCore.Qt.ItemDataRole.DisplayRole):
        return str(section+1) if role == QtCore.Qt.ItemDataRole.DisplayRole else None


class MainWindow(Q.QMainWindow):
    analysis_finished = QtCore.Signal(bool)

    def __init__(self):
        super().__init__()
        self.setWindowTitle('GPView Python — Wavefunction analysis')
        self.resize(1280, 850)
        self.scene = None
        self.current_path = None
        self.plot_canvas = None
        self.plot_request = None
        self.process = QtCore.QProcess(self)
        self.process.setProgram(sys.executable)
        self.process.readyReadStandardOutput.connect(self._read_stdout)
        self.process.readyReadStandardError.connect(self._read_stderr)
        self.process.finished.connect(self._stage_finished)
        self.process.errorOccurred.connect(self._process_error)
        self.queue = []
        self.running = False
        self.cancelled = False
        self.last_analysis_ok = None
        self.plan_outputs = []
        self.stage_stdout = ''
        self.play_timer = QtCore.QTimer(self)
        self.play_timer.setInterval(100)
        self.play_timer.timeout.connect(self._advance)
        splitter = Q.QSplitter()
        self.setCentralWidget(splitter)
        self.controls = Q.QTabWidget()
        self.controls.setMinimumWidth(350)
        splitter.addWidget(self.controls)
        self.views = Q.QTabWidget()
        splitter.addWidget(self.views)
        splitter.setSizes([365, 915])
        splitter.setStretchFactor(1, 1)
        self.vtk_widget = QVTKRenderWindowInteractor(self)
        self.views.addTab(self.vtk_widget, '3D view')
        self.table = Q.QTableView()
        self.table.setAlternatingRowColors(True)
        self.views.addTab(self.table, 'Matrix / table')
        self.plot_area = Q.QWidget()
        self.plot_layout = Q.QVBoxLayout(self.plot_area)
        self.views.addTab(self.plot_area, 'Plot')
        self.log = Q.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self.views.addTab(self.log, 'Analysis log')
        self._build_view_controls()
        self._build_analysis_controls()
        self.outputs = Q.QListWidget()
        self.outputs.itemDoubleClicked.connect(lambda item: self.open_path(Path(item.text())))
        self.controls.addTab(self.outputs, 'Output files')
        self._menus()
        self.statusBar().showMessage('Open an input or load a reference molecule')
        self.vtk_widget.Initialize()
        self.vtk_widget.GetRenderWindow().GetInteractor().SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())
        self.setAcceptDrops(True)

    @staticmethod
    def combo(values, current=None):
        widget = Q.QComboBox()
        for value in values:
            if isinstance(value, tuple):
                widget.addItem(*value)
            else:
                widget.addItem(value, value)
        if current is not None:
            widget.setCurrentIndex(widget.findData(current))
        return widget

    @staticmethod
    def number(value, minimum=0, maximum=100000):
        widget = Q.QSpinBox()
        widget.setRange(minimum, maximum)
        widget.setValue(value)
        return widget

    @staticmethod
    def decimal(value, minimum=-10000, maximum=10000):
        widget = Q.QDoubleSpinBox()
        widget.setDecimals(6)
        widget.setRange(minimum, maximum)
        widget.setValue(value)
        return widget

    def path_row(self, line, directory=False, save=False):
        row = Q.QWidget()
        layout = Q.QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(line)
        button = Q.QPushButton('Browse…')
        layout.addWidget(button)
        def browse():
            if directory:
                path = Q.QFileDialog.getExistingDirectory(self, 'Output directory', line.text())
            elif save:
                path, _ = Q.QFileDialog.getSaveFileName(self, 'Output file', line.text())
            else:
                path, _ = Q.QFileDialog.getOpenFileName(self, 'Select input', line.text())
            if path:
                line.setText(path)
        button.clicked.connect(browse)
        return row

    def _build_view_controls(self):
        page = Q.QWidget()
        form = Q.QFormLayout(page)
        self.path = Q.QLineEdit()
        form.addRow('Input', self.path_row(self.path))
        button = Q.QPushButton('Open in viewer')
        button.clicked.connect(lambda: self.open_path(Path(self.path.text())))
        form.addRow(button)
        self.references = self.combo([('Water · RHF', 'water'), ('H₂ · RHF', 'h2'), ('OH · UHF', 'oh')])
        form.addRow('Reference molecule', self.references)
        reference = Q.QPushButton('Load reference')
        reference.clicked.connect(lambda: self.open_path(Path(__file__).with_name('reference_data')/
                                                        self.references.currentData()/'wavefunction.fchk'))
        form.addRow(reference)
        self.style = self.combo(['ball-stick', 'liquorice', 'vdw', 'fast', 'ribbon', 'sphere-tube', 'point-line'])
        self.bonds = self.combo(['single', 'multiple', 'none'])
        self.labels = Q.QCheckBox('Atom labels')
        self.charges = Q.QCheckBox('Mulliken charges')
        self.axes = Q.QCheckBox('Orientation axes'); self.axes.setChecked(True)
        form.addRow('Molecule style', self.style)
        form.addRow('Bonds', self.bonds)
        form.addRow(self.labels); form.addRow(self.charges); form.addRow(self.axes)
        self.other_cube = Q.QLineEdit()
        form.addRow('Paired cube', self.path_row(self.other_cube))
        self.field = self.number(1, 1)
        form.addRow('Cube field (1-based)', self.field)
        self.iso_low, self.iso_high = self.decimal(-.03), self.decimal(.03)
        form.addRow('Isovalue minimum', self.iso_low)
        form.addRow('Isovalue maximum', self.iso_high)
        self.opacity = self.decimal(.65, 0, 1)
        self.contours = self.number(2, 1, 100)
        self.wireframe = Q.QCheckBox('Wireframe')
        self.bounds = Q.QCheckBox('Bounding box'); self.bounds.setChecked(True)
        form.addRow('Opacity', self.opacity)
        form.addRow('Contour count', self.contours)
        form.addRow(self.wireframe); form.addRow(self.bounds)
        apply = Q.QPushButton('Apply view settings')
        apply.clicked.connect(lambda: self.open_path(self.current_path) if self.current_path else None)
        form.addRow(apply)
        reset = Q.QPushButton('Reset camera')
        reset.clicked.connect(self.reset_camera)
        form.addRow(reset)
        self.frame = Q.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.frame.setRange(1, 1)
        self.frame.valueChanged.connect(self._frame_changed)
        self.frame_label = Q.QLabel('Frame 1 / 1')
        form.addRow(self.frame_label, self.frame)
        self.play = Q.QPushButton('Play / pause')
        self.play.clicked.connect(lambda: self.play_timer.stop() if self.play_timer.isActive() else self.play_timer.start())
        form.addRow(self.play)
        self.controls.addTab(page, 'View')

    def _build_analysis_controls(self):
        page = Q.QWidget()
        layout = Q.QVBoxLayout(page)
        self.analysis = self.combo(ANALYSES, 'grid')
        layout.addWidget(self.analysis)
        scroll = Q.QScrollArea(); scroll.setWidgetResizable(True)
        self.analysis_body = Q.QWidget()
        form = Q.QFormLayout(self.analysis_body)
        self.source, self.output = Q.QLineEdit(), Q.QLineEdit()
        form.addRow('Source', self.path_row(self.source))
        self.output_row = self.path_row(self.output, save=True)
        form.addRow('Output', self.output_row)
        self.fields, self.rows = {}, {}
        labels = {'unrestricted':'Separate alpha / beta MOs', 'job':'Grid field', 'quality':'Grid quality',
                  'orbital':'Orbital (1-based)', 'method':'Density occupations', 'overlap':'AO overlap',
                  'mode':'Density / contraction mode', 'nstates':'States', 'source':'NTO source',
                  'x_plus_y':'X+Y matrix', 'x_minus_y':'X−Y matrix', 'matrix':'Transition matrix',
                  'kind':'Bond order', 'heavy':'Heavy atoms only', 'alpha':'Alpha density', 'beta':'Beta density',
                  'record':'RWF record', 'nbasis':'Basis functions', 'mseek':'Response offset',
                  'nfc':'Frozen occupied', 'nfv':'Frozen virtual', 'noa':'Active alpha occupied',
                  'nva':'Active alpha virtual', 'nob':'Active beta occupied', 'nvb':'Active beta virtual'}
        choices = {'job':GRID_JOBS, 'quality':[('Coarse · 0.9 bohr', 0), ('Medium · 0.6 bohr', 1), ('Fine · 0.3 bohr', 2)],
                   'method':['SCF', 'CI'], 'source':['cis', 'tdm', 'unrestricted', 'energies'],
                   'kind':['mayer', 'wiberg', 'mulliken']}
        names = dict.fromkeys(name for options in COMMAND_OPTIONS.values() for name in options)
        for name in names:
            if name in choices:
                widget = self.combo(choices[name], 2 if name == 'quality' else 'density' if name == 'job' else None)
            elif name in PATH_OPTIONS:
                widget = Q.QLineEdit()
            elif name in ('unrestricted', 'heavy'):
                widget = Q.QCheckBox()
            elif name == 'mode':
                widget = self.combo(['ci', 'rho', 'unrestricted'])
            else:
                widget = self.number(514 if name == 'record' else 1 if name in ('nstates','orbital','nbasis') else 0,
                                     1 if name in ('nstates','orbital','nbasis') else 0)
            self.fields[name] = widget
            row = Q.QWidget(); box = Q.QVBoxLayout(row); box.setContentsMargins(0,0,0,0)
            box.addWidget(Q.QLabel(labels[name]))
            box.addWidget(self.path_row(widget) if name in PATH_OPTIONS else widget)
            form.addRow(row)
            self.rows[name] = row
        scroll.setWidget(self.analysis_body)
        layout.addWidget(scroll)
        buttons = Q.QHBoxLayout()
        self.run_button, self.cancel_button = Q.QPushButton('Run analysis'), Q.QPushButton('Cancel')
        self.run_button.clicked.connect(self.run_analysis)
        self.cancel_button.clicked.connect(self.cancel_analysis)
        self.cancel_button.setEnabled(False)
        buttons.addWidget(self.run_button); buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self.controls.addTab(page, 'Analysis')
        self.analysis.currentIndexChanged.connect(self._analysis_changed)
        self._analysis_changed()

    def _analysis_changed(self):
        command = self.analysis.currentData()
        for name, row in self.rows.items():
            row.setVisible(name in COMMAND_OPTIONS[command])
        modes = ['charge-transfer','sctnm','square','rms','absolute','diagonal'] if command == 'transition' else ['ci','rho','unrestricted']
        self.fields['mode'].clear()
        for mode in modes:
            self.fields['mode'].addItem(mode, mode)
        # Rebuild only the output picker: orbital analyses write a directory.
        old_button = self.output_row.layout().itemAt(1).widget()
        old_button.clicked.disconnect()
        def choose_output():
            if command in DIRECTORY_OUTPUTS:
                path = Q.QFileDialog.getExistingDirectory(self, 'Output directory', self.output.text())
            else:
                path, _ = Q.QFileDialog.getSaveFileName(self, 'Output file', self.output.text())
            if path:
                self.output.setText(path)
        old_button.clicked.connect(choose_output)
        stem = Path(self.source.text()).stem or 'analysis'
        suffix = '.cub' if command == 'grid' else '.wfx' if command == 'fchk-to-wfx' else '.txt'
        self.output.setText(str(Path.cwd()/'experiments'/(stem+'-'+command+('' if command in DIRECTORY_OUTPUTS else suffix))))

    def _menus(self):
        toolbar = self.addToolBar('Files')
        open_action = QtGui.QAction('Open…', self)
        open_action.setShortcut(QtGui.QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.choose_file)
        toolbar.addAction(open_action)
        save = QtGui.QAction('Save screenshot…', self); save.triggered.connect(self.save_screenshot)
        toolbar.addAction(save)
        plot_menu = self.menuBar().addMenu('Plots')
        for label, kind in [('Matrix contours','matrix'), ('Density of states','dos'),
                            ('Absorption spectrum','spectrum'), ('Optimization energy','optimization')]:
            action = plot_menu.addAction(label)
            action.triggered.connect(lambda checked=False, kind=kind: self.choose_plot(kind))
        self.plot_sigma = self.decimal(.01, .000001, 100)
        self.plot_kernel = self.combo(['gaussian', 'lorentzian'])
        row = Q.QHBoxLayout(); row.addWidget(Q.QLabel('Broadening width'))
        row.addWidget(self.plot_sigma); row.addWidget(self.plot_kernel)
        redraw = Q.QPushButton('Replot'); redraw.clicked.connect(self.redraw_plot)
        row.addWidget(redraw); self.plot_layout.addLayout(row)

    def choose_file(self):
        path, _ = Q.QFileDialog.getOpenFileName(self, 'Open GPView input', str(Path.cwd()))
        if path:
            self.open_path(Path(path))

    def open_path(self, path):
        try:
            self.load_path(path)
        except (OSError, ValueError) as exc:
            self.show_error(str(exc))

    def load_path(self, path, update_analysis=True):
        path = Path(path).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f'Input file does not exist: {path}')
        if path.suffix.lower() in ('.txt', '.dat', '.csv'):
            values = np.loadtxt(path, ndmin=2, delimiter=',' if path.suffix.lower() == '.csv' else None)
            self.table.setModel(ArrayModel(values, self.table))
            self.views.setCurrentWidget(self.table)
            self.statusBar().showMessage(f'{path.name} · {values.shape[0]} × {values.shape[1]}')
            return
        if path.suffix.lower() in ('.cub', '.cube'):
            from .cubes import CubeSettings, cube_scene
            settings = CubeSettings(count=self.contours.value(), iso=(self.iso_low.value(),self.iso_high.value()),
                                    opacity=self.opacity.value(), wireframe=self.wireframe.isChecked(),
                                    box=self.bounds.isChecked())
            scene = cube_scene(path, self.other_cube.text() or None, field=self.field.value(), settings=settings)
        else:
            from .scene import molecule_scene
            scene = molecule_scene(path, style=self.style.currentData(), bond_mode=self.bonds.currentData(),
                                   labels=self.labels.isChecked(), charges=self.charges.isChecked())
        self.play_timer.stop()
        window = self.vtk_widget.GetRenderWindow()
        if self.scene:
            for widget in self.scene.widgets:
                widget.SetEnabled(0)
            for renderer in self.scene.renderers:
                window.RemoveRenderer(renderer)
        standalone = scene.window
        for renderer in scene.renderers:
            standalone.RemoveRenderer(renderer)
            window.AddRenderer(renderer)
        standalone.Finalize()
        scene.window = window
        scene.interactor = window.GetInteractor()
        self.scene = scene
        if self.axes.isChecked():
            scene.axes()
        self.current_path = path
        self.path.setText(str(path))
        if update_analysis:
            self.source.setText(str(path))
        if update_analysis and path.suffix.lower() in ('.fch','.fchk'):
            from .fchk_wfx import read_fchk
            unrestricted = 'beta mo coefficients' in read_fchk(path)['arrays']
            self.fields['unrestricted'].setChecked(unrestricted)
            self.fields['job'].setCurrentIndex(self.fields['job'].findData('density-total' if unrestricted else 'density'))
        self.frame.blockSignals(True); self.frame.setRange(1, scene.count); self.frame.setValue(1); self.frame.blockSignals(False)
        self.frame.setEnabled(scene.count > 1); self.play.setEnabled(scene.count > 1)
        self.frame_label.setText(f'Frame 1 / {scene.count}')
        self.views.setCurrentWidget(self.vtk_widget)
        window.Render()
        self.statusBar().showMessage(f'Loaded {path.name}')

    def reset_camera(self):
        if self.scene:
            self.scene.fit(); self.scene.window.Render()

    def _frame_changed(self, value):
        if self.scene:
            self.scene.select(value-1); self.scene.window.Render()
            self.frame_label.setText(f'Frame {value} / {self.scene.count}')

    def _advance(self):
        if self.scene and self.scene.count > 1:
            self.frame.setValue(self.frame.value() % self.scene.count + 1)

    def save_screenshot(self):
        if not self.scene:
            return
        path, _ = Q.QFileDialog.getSaveFileName(self, 'Save PNG screenshot', 'gpview.png', 'PNG (*.png)')
        if path:
            try:
                self.scene.image().save(path)
            except OSError as exc:
                self.show_error(str(exc))

    def choose_plot(self, kind):
        path, _ = Q.QFileDialog.getOpenFileName(self, 'Select plot input')
        if path:
            self.plot_request = kind, Path(path)
            self.redraw_plot()

    def redraw_plot(self):
        if not self.plot_request:
            return
        try:
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
            from matplotlib import pyplot as plt
            from . import plots
            kind, path = self.plot_request
            if kind == 'matrix':
                figure = plots.matrix_plot(path)
            elif kind == 'optimization':
                figure = plots.optimization_plot(path)
            else:
                figure = plots.spectrum_plot(path, spectrum=kind == 'spectrum', sigma=self.plot_sigma.value(),
                                             kind=self.plot_kernel.currentData())
            if self.plot_canvas:
                self.plot_layout.removeWidget(self.plot_canvas)
                plt.close(self.plot_canvas.figure)
                self.plot_canvas.deleteLater()
            self.plot_canvas = FigureCanvasQTAgg(figure)
            self.plot_layout.addWidget(self.plot_canvas)
            self.plot_canvas.draw()
            self.views.setCurrentWidget(self.plot_area)
        except (OSError, ValueError) as exc:
            self.show_error(str(exc))

    def run_analysis(self):
        if self.running:
            return
        try:
            command = self.analysis.currentData()
            options = {}
            for name in COMMAND_OPTIONS[command]:
                widget = self.fields[name]
                options[name] = (widget.currentData() if isinstance(widget,Q.QComboBox) else widget.isChecked()
                                 if isinstance(widget,Q.QCheckBox) else widget.value() if isinstance(widget,Q.QSpinBox)
                                 else widget.text())
            plan = analysis_plan(command, self.source.text(), self.output.text(), options)
            outputs = [Path(stage[stage.index('-o')+1]) for stage in plan]
            existing = [p for p in outputs if p.is_file() or (p.is_dir() and any(p.iterdir()))]
            if existing and Q.QMessageBox.question(self, 'Replace analysis outputs?',
                    'Existing analysis outputs may be replaced:\n'+'\n'.join(map(str,existing))) != Q.QMessageBox.StandardButton.Yes:
                return
            for path in outputs:
                (path if command in DIRECTORY_OUTPUTS else path.parent).mkdir(parents=True, exist_ok=True)
            self.start_plan(plan, outputs)
        except (OSError, ValueError) as exc:
            self.show_error(str(exc))

    def start_plan(self, plan, outputs):
        self.queue = list(plan)
        self.plan_outputs = list(outputs)
        self.running = True; self.cancelled = False; self.last_analysis_ok = None
        self.started_at = time.perf_counter()
        self.analysis_body.setEnabled(False); self.analysis.setEnabled(False)
        self.run_button.setEnabled(False); self.cancel_button.setEnabled(True)
        self.log.clear()
        self.views.setCurrentWidget(self.log)
        self._next_stage()

    def _next_stage(self):
        stage = self.queue.pop(0)
        self.stage_stdout = ''
        self.log.appendPlainText(f'Running {stage[0]}…')
        self.statusBar().showMessage(f'Running {stage[0]}…')
        command = analysis_command(stage)
        self.process.setProgram(command[0])
        self.process.setArguments(command[1:])
        self.process.start()

    def _read_stdout(self):
        text = bytes(self.process.readAllStandardOutput()).decode('utf-8', errors='replace')
        self.stage_stdout += text
        self.log.moveCursor(QtGui.QTextCursor.MoveOperation.End)
        self.log.insertPlainText(text)

    def _read_stderr(self):
        text = bytes(self.process.readAllStandardError()).decode('utf-8', errors='replace')
        self.log.moveCursor(QtGui.QTextCursor.MoveOperation.End)
        self.log.insertPlainText(text)

    def _stage_finished(self, code, status):
        self._read_stdout(); self._read_stderr()
        if not self.running:
            return
        if code != 0 or self.cancelled or status != QtCore.QProcess.ExitStatus.NormalExit:
            self._finish(False)
        elif self.queue:
            self._next_stage()
        else:
            self._finish(True)

    def _process_error(self, error):
        if error == QtCore.QProcess.ProcessError.FailedToStart and self.running:
            self.log.appendPlainText(self.process.errorString())
            self._finish(False)

    def _finish(self, success):
        self.running = False; self.queue.clear(); self.last_analysis_ok = success
        self.analysis_body.setEnabled(True); self.analysis.setEnabled(True)
        self.run_button.setEnabled(True); self.cancel_button.setEnabled(False)
        elapsed = time.perf_counter()-self.started_at
        self.statusBar().showMessage(f'{"Completed" if success else "Cancelled" if self.cancelled else "Analysis failed"} · {elapsed:.2f}s')
        if success:
            self.outputs.clear()
            for path in self.plan_outputs:
                files = sorted(p for p in path.iterdir() if p.is_file()) if path.is_dir() else [path]
                for file in files:
                    self.outputs.addItem(str(file))
            last = self.plan_outputs[-1]
            if last.is_file() and last.suffix.lower() in ('.cub','.cube','.txt'):
                try:
                    self.load_path(last, update_analysis=False)
                except (OSError, ValueError) as exc:
                    self.log.appendPlainText(f'Output saved; automatic preview unavailable: {exc}')
        self.analysis_finished.emit(success)

    def cancel_analysis(self):
        if self.running:
            self.cancelled = True; self.queue.clear()
            self.process.terminate()
            QtCore.QTimer.singleShot(2000, lambda: self.process.kill() if self.running and self.cancelled else None)

    def show_error(self, text):
        self.statusBar().showMessage(text)
        Q.QMessageBox.warning(self, 'GPView', text)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls and urls[0].isLocalFile():
            self.open_path(Path(urls[0].toLocalFile()))

    def closeEvent(self, event):
        self.play_timer.stop()
        if self.running:
            self.cancelled = True; self.queue.clear()
            self.process.kill(); self.process.waitForFinished(3000)
        if self.scene:
            for widget in self.scene.widgets:
                widget.SetEnabled(0)
        self.vtk_widget.Finalize()
        event.accept()
