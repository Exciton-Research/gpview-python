"""Native Qt controls, embedded VTK views, and asynchronous Python analyses."""
import json
from pathlib import Path
import sys
import time

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets as Q
import vtk
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

from .workbench import COMMAND_OPTIONS, DIRECTORY_OUTPUTS, PATH_OPTIONS, analysis_plan, validate_inputs
from .runtime import analysis_command
from .qt_widgets import Section, CompactDoubleSpinBox
from .qt_workspace import Workspace
from .qt_inspector import AtomInspector
from .qt_exports import ExportMixin
from .qt_dynamics import DynamicsMixin
from .qt_menus import WorkflowMenus

ANALYSES = [('FCHK → WFX', 'fchk-to-wfx'), ('Wavefunction grid', 'grid'),
            ('Natural orbitals (NO)', 'no'), ('Natural difference orbitals (NDO)', 'ndo'),
            ('Natural transition orbitals (NTO)', 'nto'), ('Bond orders', 'bond-order'),
            ('Transition-density analysis', 'transition'), ('RWF dump extraction', 'rwf'), ('Cube arithmetic / units', 'cube')]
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


class MainWindow(ExportMixin, DynamicsMixin, WorkflowMenus, Q.QMainWindow):
    analysis_finished = QtCore.Signal(bool)

    def __init__(self, settings=None):
        super().__init__()
        self.setWindowTitle('GPView Python — Wavefunction analysis')
        self.resize(1280, 850)
        screen = Q.QApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            self.resize(min(1280, available.width()), min(850, available.height()))
        self.settings = settings if settings is not None else QtCore.QSettings('GPView', 'GPView Python')
        font = self.font()
        font.setPointSizeF(max(10, font.pointSizeF()))
        self.setFont(font)
        self.setStyleSheet('''
            QToolButton[sectionHeading="true"] { border: none; font-weight: 600; padding: 6px 2px; text-align: left; }
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { min-height: 25px; }
            QPushButton { padding: 5px 10px; }
            QTabBar::tab { padding: 7px 10px; }
            QToolBar { spacing: 7px; padding: 4px; }
        ''')
        self.scene = None
        self.current_path = None
        self.plot_canvas = None
        self.plot_toolbar = None
        self.plot_request = None
        self.table_path = None
        self.selection_panel = 0
        self.selection_actors = []
        self._press_position = None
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
        splitter = self.splitter = Q.QSplitter()
        self.setCentralWidget(splitter)
        self.controls = Q.QTabWidget()
        self.controls.setMinimumWidth(320)
        splitter.addWidget(self.controls)
        view_area = Q.QWidget()
        view_layout = Q.QVBoxLayout(view_area)
        view_layout.setContentsMargins(8, 4, 4, 0)
        self.file_caption = Q.QLabel('Open a molecule, wavefunction or cube')
        self.file_caption.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.file_caption.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        font = self.file_caption.font()
        font.setBold(True)
        self.file_caption.setFont(font)
        view_layout.addWidget(self.file_caption)
        self.views = Q.QTabWidget()
        view_layout.addWidget(self.views, 1)
        self.legend = Q.QLabel('Drag to rotate · scroll to zoom · click atoms to measure')
        self.legend.setWordWrap(True)
        view_layout.addWidget(self.legend)
        splitter.addWidget(view_area)
        splitter.setSizes([365, 915])
        splitter.setStretchFactor(1, 1)
        self.vtk_widget = QVTKRenderWindowInteractor(self)
        self.views.addTab(self.vtk_widget, '3D view')
        self.table = Q.QTableView()
        self.table.setAlternatingRowColors(True)
        self.views.addTab(self.table, 'Matrix / table')
        self.plot_area = Q.QWidget()
        self.plot_layout = Q.QVBoxLayout(self.plot_area)
        self.plot_empty = Q.QLabel('Choose Matrix contours, Density of states, Absorption spectrum or Optimization energy from the Plots menu.')
        self.plot_empty.setWordWrap(True)
        self.plot_layout.addWidget(self.plot_empty)
        self.views.addTab(self.plot_area, 'Plot')
        self.views.currentChanged.connect(self._view_caption)
        self.log = Q.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self._build_job_dock()
        self._build_view_controls()
        self._build_analysis_controls()
        self.workspace = Workspace(self.settings)
        self.workspace.open_requested.connect(lambda path, source: self.open_path(Path(path), update_analysis=source))
        self.controls.addTab(self.workspace, 'Workspace')
        self.atoms = AtomInspector()
        self.atoms.selection_changed.connect(self._selection_changed)
        self.controls.addTab(self.atoms, 'Atoms')
        self.build_dynamics()
        self.current_job = None
        self._menus()
        self._build_camera_toolbar()
        self.statusBar().showMessage('Open an input or load a reference molecule')
        self.vtk_widget.Initialize()
        self.vtk_widget.GetRenderWindow().GetInteractor().SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())
        self.vtk_widget.installEventFilter(self)
        self.setAcceptDrops(True)
        if self.settings.value('window/geometry'):
            self.restoreGeometry(self.settings.value('window/geometry'))
        if self.settings.value('window/splitter'):
            self.splitter.restoreState(self.settings.value('window/splitter'))
        self._view_context()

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
        widget = CompactDoubleSpinBox()
        widget.setDecimals(6)
        widget.setRange(minimum, maximum)
        widget.setValue(value)
        return widget

    def _build_job_dock(self):
        self.job_dock = Q.QDockWidget('Calculations', self)
        self.job_dock.setObjectName('calculationsDock')
        self.job_dock.setAllowedAreas(QtCore.Qt.DockWidgetArea.BottomDockWidgetArea)
        body = Q.QWidget()
        layout = Q.QVBoxLayout(body)
        row = Q.QHBoxLayout()
        self.job_status = Q.QLabel('No calculation running')
        self.job_progress = Q.QProgressBar()
        self.job_progress.setMaximumWidth(190)
        self.job_progress.setRange(0, 1)
        self.job_progress.setTextVisible(False)
        self.job_cancel = Q.QPushButton('Cancel')
        self.job_cancel.setEnabled(False)
        self.job_cancel.clicked.connect(self.cancel_analysis)
        self.log_toggle = Q.QToolButton()
        self.log_toggle.setText('Show log')
        self.log_toggle.setCheckable(True)
        self.log_toggle.toggled.connect(self.log.setVisible)
        self.log_toggle.toggled.connect(lambda checked: self.log_toggle.setText('Hide log' if checked else 'Show log'))
        row.addWidget(self.job_status, 1)
        row.addWidget(self.job_progress)
        row.addWidget(self.job_cancel)
        row.addWidget(self.log_toggle)
        layout.addLayout(row)
        self.log.setMinimumHeight(100)
        self.log.hide()
        layout.addWidget(self.log)
        self.job_dock.setWidget(body)
        self.addDockWidget(QtCore.Qt.DockWidgetArea.BottomDockWidgetArea, self.job_dock)
        self.job_dock.hide()
        self.job_clock = QtCore.QTimer(self)
        self.job_clock.setInterval(500)
        self.job_clock.timeout.connect(self._job_feedback)

    def _job_feedback(self):
        if self.running:
            elapsed = time.perf_counter()-self.started_at
            self.job_status.setText(f'{"Cancelling" if self.cancelled else self.stage_title} · step {self.stage_number}/{self.stage_count} · {elapsed:.0f}s')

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
        scroll = Q.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(Q.QFrame.Shape.NoFrame)
        page = Q.QWidget()
        layout = Q.QVBoxLayout(page)
        layout.setSpacing(8)
        source = Section('Open data')
        self.path = Q.QLineEdit()
        self.path.setPlaceholderText('Molecule, wavefunction or cube file')
        self.path.returnPressed.connect(lambda: self.open_path(Path(self.path.text())))
        source.form.addRow(self.path_row(self.path))
        button = Q.QPushButton('Open in viewer')
        button.clicked.connect(lambda: self.open_path(Path(self.path.text())))
        source.form.addRow(button)
        self.references = self.combo([('Water · RHF', 'water'), ('H₂ · RHF', 'h2'), ('OH · UHF', 'oh')])
        reference = Q.QPushButton('Load example')
        reference.clicked.connect(lambda: self.open_path(Path(__file__).with_name('reference_data')/
                                                        self.references.currentData()/'wavefunction.fchk'))
        source.form.addRow(self.references, reference)
        layout.addWidget(source)
        self.molecule_section = Section('Molecule appearance')
        form = self.molecule_section.form
        self.style = self.combo([('Ball and stick', 'ball-stick'), ('Sticks', 'liquorice'),
                                 ('Space filling', 'vdw'), ('Fast', 'fast'),
                                 ('Protein ribbon', 'ribbon'), ('Spheres and tubes', 'sphere-tube'),
                                 ('Points and lines', 'point-line')])
        self.bonds = self.combo([('Single', 'single'), ('Multiple', 'multiple'), ('Hidden', 'none')])
        self.labels = Q.QCheckBox('Atom labels')
        self.charges = Q.QCheckBox('Mulliken charges')
        self.vdw_overlay = Q.QCheckBox('VDW surface overlay')
        self.charges.setToolTip('Available when Mulliken charges are present in a Gaussian log.')
        form.addRow('Representation', self.style)
        form.addRow('Bonds', self.bonds)
        form.addRow(self.labels)
        form.addRow(self.charges)
        form.addRow(self.vdw_overlay)
        layout.addWidget(self.molecule_section)
        self.cube_section = Section('Cube surfaces')
        form = self.cube_section.form
        self.other_cube = Q.QLineEdit()
        self.other_cube.setPlaceholderText('Optional second cube')
        form.addRow('Compare with', self.path_row(self.other_cube))
        self.field = self.number(1, 1)
        self.other_field = self.number(1, 1)
        form.addRow('Field index', self.field)
        form.addRow('Comparison field', self.other_field)
        self.field.setToolTip('One-based field index in a multi-field cube.')
        self.iso_low, self.iso_high = self.decimal(-.03), self.decimal(.03)
        self.iso_low.setSingleStep(.005)
        self.iso_high.setSingleStep(.005)
        form.addRow('Negative isovalue', self.iso_low)
        form.addRow('Positive isovalue', self.iso_high)
        self.opacity = self.decimal(.65, 0, 1)
        self.opacity.setDecimals(2)
        self.opacity.setSingleStep(.05)
        self.contours = self.number(2, 1, 100)
        self.wireframe = Q.QCheckBox('Wireframe')
        self.bounds = Q.QCheckBox('Bounding box')
        self.bounds.setChecked(True)
        form.addRow('Opacity', self.opacity)
        form.addRow('Contour count', self.contours)
        form.addRow(self.wireframe)
        form.addRow(self.bounds)
        note = Q.QLabel('Isovalues use the scalar units stored in the cube file.')
        note.setWordWrap(True)
        form.addRow(note)
        from .qt_cubes import CubeControls
        self.cube_advanced = CubeControls(self)
        form.addRow(self.cube_advanced)
        layout.addWidget(self.cube_section)
        self.view_section = Section('Display')
        self.axes = Q.QCheckBox('Orientation axes')
        self.axes.setChecked(True)
        self.background = self.combo([('Soft gray', 'soft'), ('White', 'white'), ('C++ light blue', 'legacy')])
        self.view_section.form.addRow(self.axes)
        self.view_section.form.addRow('Background', self.background)
        apply = Q.QPushButton('Apply appearance')
        apply.clicked.connect(self.apply_view_settings)
        self.view_section.form.addRow(apply)
        layout.addWidget(self.view_section)
        self.trajectory_section = Section('Trajectory')
        self.frame = Q.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.frame.setRange(1, 1)
        self.frame.valueChanged.connect(self._frame_changed)
        self.frame_label = Q.QLabel('Frame 1 / 1')
        self.trajectory_section.form.addRow(self.frame_label)
        self.trajectory_section.form.addRow(self.frame)
        self.play = Q.QPushButton('Play / pause')
        self.play.clicked.connect(lambda: self.play_timer.stop() if self.play_timer.isActive() else self.play_timer.start())
        self.trajectory_section.form.addRow(self.play)
        layout.addWidget(self.trajectory_section)
        layout.addStretch()
        scroll.setWidget(page)
        self.controls.addTab(scroll, 'View')

    def _view_context(self):
        cube = bool(self.current_path and self.current_path.suffix.lower() in ('.cub', '.cube'))
        self.cube_section.setVisible(cube)
        self.molecule_section.setVisible(bool(self.scene) and not cube)
        self.view_section.setVisible(bool(self.scene))
        self.trajectory_section.setVisible(bool(self.scene and self.scene.count > 1))
        self.charges.setEnabled(bool(self.current_path and self.current_path.suffix.lower() in ('.log', '.out')))

    def apply_view_settings(self):
        if self.current_path:
            try:
                self.load_path(self.current_path, update_analysis=False, preserve_camera=True)
            except (OSError, ValueError) as exc:
                self.show_error(str(exc))

    def _build_analysis_controls(self):
        page = Q.QWidget()
        layout = Q.QVBoxLayout(page)
        self.analysis = self.combo(ANALYSES, 'grid')
        layout.addWidget(self.analysis)
        self.analysis_help = Q.QLabel()
        self.analysis_help.setWordWrap(True)
        layout.addWidget(self.analysis_help)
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
                  'nva':'Active alpha virtual', 'nob':'Active beta occupied', 'nvb':'Active beta virtual',
                  'operation':'Cube operation', 'other':'Second cube / density', 'factor':'Scale factor',
                  'field':'First cube field (1-based)', 'other_field':'Second cube field (1-based)'}
        choices = {'job':GRID_JOBS, 'quality':[('Coarse · 0.9 bohr', 0), ('Medium · 0.6 bohr', 1), ('Fine · 0.3 bohr', 2)],
                   'method':['SCF', 'CI'], 'source':['cis', 'tdm', 'unrestricted', 'energies'],
                   'kind':['mayer', 'wiberg', 'mulliken'],
                   'operation':[('Square', 'square'), ('Scale', 'scale'), ('First + second', 'add'),
                                ('First − second', 'subtract'), ('Bohr → angstrom', 'bohr-to-angstrom'),
                                ('Angstrom → bohr', 'angstrom-to-bohr'), ('Reduced density gradient', 'rdg')]}
        names = dict.fromkeys(name for options in COMMAND_OPTIONS.values() for name in options)
        self.advanced = Section('Advanced options', expanded=False)
        advanced_names = {'nfc', 'nfv', 'noa', 'nva', 'nob', 'nvb', 'mseek'}
        for name in names:
            if name in choices:
                widget = self.combo(choices[name], 2 if name == 'quality' else 'density' if name == 'job' else None)
            elif name in PATH_OPTIONS:
                widget = Q.QLineEdit()
            elif name in ('unrestricted', 'heavy'):
                widget = Q.QCheckBox()
            elif name == 'factor':
                widget = self.decimal(1)
            elif name == 'mode':
                widget = self.combo(['ci', 'rho', 'unrestricted'])
            else:
                widget = self.number(514 if name == 'record' else 1 if name in ('nstates','orbital','nbasis','field','other_field') else 0,
                                     1 if name in ('nstates','orbital','nbasis','field','other_field') else 0)
            self.fields[name] = widget
            row = Q.QWidget(); box = Q.QVBoxLayout(row); box.setContentsMargins(0,0,0,0)
            box.addWidget(Q.QLabel(labels[name]))
            box.addWidget(self.path_row(widget) if name in PATH_OPTIONS else widget)
            (self.advanced.form if name in advanced_names else form).addRow(row)
            self.rows[name] = row
            widget.setToolTip(labels[name]+(' · select a local text matrix file' if name in PATH_OPTIONS else ''))
        form.addRow(self.advanced)
        scroll.setWidget(self.analysis_body)
        layout.addWidget(scroll)
        self.analysis_feedback = Q.QLabel()
        self.analysis_feedback.setWordWrap(True)
        layout.addWidget(self.analysis_feedback)
        buttons = Q.QHBoxLayout()
        self.run_button, self.cancel_button = Q.QPushButton('Run analysis'), Q.QPushButton('Cancel')
        self.run_button.clicked.connect(self.run_analysis)
        self.cancel_button.clicked.connect(self.cancel_analysis)
        self.cancel_button.setEnabled(False)
        buttons.addWidget(self.run_button); buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self.controls.addTab(page, 'Analysis')
        self.analysis.currentIndexChanged.connect(self._analysis_changed)
        self.validation_timer = QtCore.QTimer(self)
        self.validation_timer.setSingleShot(True)
        self.validation_timer.setInterval(120)
        self.validation_timer.timeout.connect(self._validate_analysis)
        for widget in [self.source, self.output, *self.fields.values()]:
            signal = (widget.textChanged if isinstance(widget, Q.QLineEdit) else
                      widget.currentIndexChanged if isinstance(widget, Q.QComboBox) else
                      widget.toggled if isinstance(widget, Q.QCheckBox) else widget.valueChanged)
            signal.connect(lambda *_: self.validation_timer.start())
        self.fields['source'].currentIndexChanged.connect(self._analysis_context)
        self.fields['job'].currentIndexChanged.connect(self._analysis_context)
        self.fields['operation'].currentIndexChanged.connect(self._analysis_context)
        self._analysis_changed()

    def _analysis_options(self):
        return {name: (widget.currentData() if isinstance(widget, Q.QComboBox) else
                       widget.isChecked() if isinstance(widget, Q.QCheckBox) else
                       widget.value() if isinstance(widget, (Q.QSpinBox, Q.QDoubleSpinBox)) else widget.text())
                for name in COMMAND_OPTIONS[self.analysis.currentData()] if name in self.active_options
                for widget in [self.fields[name]]}

    def _validate_analysis(self):
        try:
            validate_inputs(self.analysis.currentData(), self.source.text(), self.output.text(), self._analysis_options())
            text, ready = 'Ready to calculate. Input files will be preserved.', True
        except (OSError, ValueError) as exc:
            text, ready = str(exc), False
        self.analysis_feedback.setText(text)
        self.run_button.setEnabled(ready and not self.running)
        return ready

    def _analysis_context(self):
        command = self.analysis.currentData()
        visible = set(COMMAND_OPTIONS[command])
        if command == 'cube':
            operation = self.fields['operation'].currentData()
            if operation not in ('add', 'subtract', 'rdg'):
                visible -= {'other', 'other_field'}
            if operation != 'scale':
                visible.discard('factor')
        if command == 'grid' and self.fields['job'].currentData() not in ('orbital', 'hole-particle', 'transition'):
            visible.discard('orbital')
        if command == 'nto':
            source = self.fields['source'].currentData()
            if source != 'cis':
                visible -= {'x_plus_y', 'x_minus_y'}
            if source == 'energies':
                visible = {'source'}
            elif source == 'cis':
                visible -= {'overlap', 'nstates', 'nob', 'nvb'}
            elif source == 'tdm':
                visible -= {'nob', 'nvb'}
        self.active_options = visible
        for name, row in self.rows.items():
            row.setVisible(name in visible)
        self.advanced.setVisible(bool(visible.intersection({'nfc','nfv','noa','nva','nob','nvb','mseek'})))

    def _analysis_changed(self):
        command = self.analysis.currentData()
        descriptions = {
            'grid': 'Create a cube from a wavefunction. FCHK files are converted automatically. Grid spacing is in bohr.',
            'fchk-to-wfx': 'Convert a Gaussian formatted checkpoint to a wavefunction file.',
            'no': 'Compute natural orbitals using the AO overlap matrix.',
            'ndo': 'Compute natural difference orbitals using the AO overlap matrix.',
            'nto': 'Compute natural transition orbitals. Required files depend on the selected source.',
            'bond-order': 'Compute an atom-by-atom bond-order matrix using the AO overlap.',
            'transition': 'Analyze a transition-density matrix and its atomic contributions.',
            'rwf': 'Extract records from Gaussian RWF dump text. Advanced counts must match the calculation.',
            'cube': 'Operate on selected scalar cube fields. Pair operations require matching grids and units. RDG uses a gradient cube first and a density cube second.'}
        self.analysis_help.setText(descriptions[command])
        self._analysis_context()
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
        suffix = '.cub' if command in ('grid', 'cube') else '.wfx' if command == 'fchk-to-wfx' else '.txt'
        self.output.setText(str(Path.cwd()/'experiments'/(stem+'-'+command+('' if command in DIRECTORY_OUTPUTS else suffix))))
        self._validate_analysis()

    def _menus(self):
        toolbar = self.addToolBar('Files')
        open_action = QtGui.QAction('Open…', self)
        open_action.setShortcut(QtGui.QKeySequence.StandardKey.Open)
        open_action.setIcon(Q.QApplication.style().standardIcon(Q.QStyle.StandardPixmap.SP_DialogOpenButton))
        open_action.triggered.connect(self.choose_file)
        toolbar.addAction(open_action)
        save = QtGui.QAction('Save screenshot…', self); save.triggered.connect(self.save_screenshot)
        save.setShortcut(QtGui.QKeySequence.StandardKey.Save)
        save.setIcon(Q.QApplication.style().standardIcon(Q.QStyle.StandardPixmap.SP_DialogSaveButton))
        toolbar.addAction(save)
        file_menu = self.menuBar().addMenu('File')
        file_menu.addAction(open_action)
        self.recent_menu = file_menu.addMenu('Recent files')
        file_menu.addAction(save)
        file_menu.addSeparator()
        quit_action = file_menu.addAction('Quit')
        quit_action.setShortcut(QtGui.QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        self.workspace.changed.connect(self._recent_files)
        self._recent_files()
        plot_menu = self.menuBar().addMenu('Plots')
        self.plot_actions = {}
        for label, kind in [('Matrix contours','matrix'), ('Density of states','dos'),
                            ('Absorption spectrum','spectrum'), ('Optimization energy','optimization')]:
            action = plot_menu.addAction(label)
            self.plot_actions[kind] = action
            action.triggered.connect(lambda checked=False, kind=kind: self.choose_plot(kind))
        from .qt_plots import PlotControls
        self.plot_controls = PlotControls(self)
        self.plot_sigma, self.plot_kernel = self.plot_controls.fields['sigma'], self.plot_controls.fields['kind']
        self.plot_layout.addWidget(self.plot_controls)
        self.plot_controls.hide()
        self.workflow_menus(file_menu, open_action, save, quit_action)

    def _recent_files(self):
        self.recent_menu.clear()
        for path in self.workspace.inputs[:10]:
            action = self.recent_menu.addAction(Path(path).name)
            action.setToolTip(path)
            action.triggered.connect(lambda checked=False, path=path: self.open_path(Path(path)))
        self.recent_menu.setEnabled(bool(self.workspace.inputs))

    def choose_file(self):
        path, _ = Q.QFileDialog.getOpenFileName(self, 'Open GPView input', str(Path.cwd()))
        if path:
            self.open_path(Path(path))

    def open_path(self, path, update_analysis=True):
        try:
            path = Path(path)
            if path.suffix.lower() in ('.png','.jpg','.jpeg','.bmp','.tif','.tiff','.mp4','.avi','.ogv'):
                if not path.is_file() or not QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path.resolve()))):
                    raise ValueError(f'Could not open exported file: {path}')
                return
            self.load_path(path, update_analysis=update_analysis)
        except (OSError, ValueError) as exc:
            self.show_error(str(exc))

    def load_path(self, path, update_analysis=True, preserve_camera=False):
        path = Path(path).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f'Input file does not exist: {path}')
        if path.suffix.lower() in ('.txt', '.dat', '.csv'):
            values = np.loadtxt(path, ndmin=2, delimiter=',' if path.suffix.lower() == '.csv' else None)
            previous_model = self.table.model()
            previous_selection = self.table.selectionModel()
            self.table.setModel(ArrayModel(values, self.table))
            if previous_selection:
                previous_selection.deleteLater()
            if previous_model:
                previous_model.deleteLater()
            self.table_path = path
            self.views.setCurrentWidget(self.table)
            self.statusBar().showMessage(f'{path.name} · {values.shape[0]} × {values.shape[1]}')
            self.file_caption.setText(f'{path.name} · {values.shape[0]} × {values.shape[1]} matrix')
            self.file_caption.setToolTip(str(path))
            if update_analysis:
                self.workspace.add_input(path)
            return
        camera = None
        old_frame = self.scene.index if self.scene else 0
        if preserve_camera and self.scene:
            camera = vtk.vtkCamera()
            camera.DeepCopy(self.scene.renderers[0].GetActiveCamera())
        if path.suffix.lower() in ('.cub', '.cube'):
            from .cubes import CubeSettings, cube_scene
            settings = self.cube_advanced.values()
            scene = cube_scene(path, self.other_cube.text() or None, field=self.field.value(),
                               other_field=self.other_field.value(), settings=settings)
        else:
            from .scene import molecule_scene
            scene = molecule_scene(path, style=self.style.currentData(), bond_mode=self.bonds.currentData(),
                                   labels=self.labels.isChecked(), charges=self.charges.isChecked() and path.suffix.lower() in ('.log','.out'),
                                   vdw_overlay=self.vdw_overlay.isChecked())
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
        if camera:
            if old_frame < scene.count:
                scene.select(old_frame)
            for renderer in scene.renderers:
                renderer.SetActiveCamera(camera)
                renderer.ResetCameraClippingRange()
        else:
            scene.renderers[0].GetActiveCamera().SetParallelProjection(self.parallel.isChecked())
            scene.fit()
            scene.renderers[0].GetActiveCamera().Zoom(.85)
        for renderer in scene.renderers:
            renderer.SetBackground(*self.background_rgb())
        if self.axes.isChecked():
            scene.axes()
        self.current_path = path
        if not preserve_camera and self.dynamics_geometry and path != self.dynamics_geometry:
            self.clear_dynamics()
        self.path.setText(str(path))
        if update_analysis:
            self.source.setText(str(path))
        if update_analysis and path.suffix.lower() in ('.fch','.fchk'):
            from .fchk_wfx import read_fchk
            unrestricted = 'beta mo coefficients' in read_fchk(path)['arrays']
            self.fields['unrestricted'].setChecked(unrestricted)
            self.fields['job'].setCurrentIndex(self.fields['job'].findData('density-total' if unrestricted else 'density'))
        self.frame.blockSignals(True); self.frame.setRange(1, scene.count); self.frame.setValue(scene.index+1); self.frame.blockSignals(False)
        self.frame.setEnabled(scene.count > 1); self.play.setEnabled(scene.count > 1)
        self.frame_label.setText(f'Frame {scene.index+1} / {scene.count}')
        previous = self.atoms.selected if preserve_camera else []
        self.selection_panel = 0
        self.atoms.set_frame(scene.atom_frame(), previous)
        frame = scene.atom_frame()
        count = len(frame.numbers) if frame is not None else 0
        self.file_caption.setText(f'{path.name} · {count} atoms'+(f' · {scene.count} frames' if scene.count > 1 else ''))
        self.file_caption.setToolTip(str(path))
        self._cube_legend()
        self._view_context()
        self.views.setCurrentWidget(self.vtk_widget)
        window.Render()
        self.statusBar().showMessage(f'Loaded {path.name}')
        if update_analysis:
            self.workspace.add_input(path)

    def _view_caption(self):
        current = self.views.currentWidget()
        self.legend.setVisible(current is self.vtk_widget)
        if current is self.table and self.table_path:
            model = self.table.model()
            self.file_caption.setText(f'{self.table_path.name} · {model.rowCount()} × {model.columnCount()} matrix')
            self.file_caption.setToolTip(str(self.table_path))
        elif current is self.plot_area and self.plot_request:
            self.file_caption.setText(f'{self.plot_request[1].name} · {self.plot_request[0]} plot')
            self.file_caption.setToolTip(str(self.plot_request[1]))
        elif self.current_path and self.scene:
            frame = self.scene.atom_frame(self.selection_panel)
            count = len(frame.numbers) if frame is not None else 0
            self.file_caption.setText(f'{self.current_path.name} · {count} atoms'+(
                f' · {self.scene.count} frames' if self.scene.count > 1 else ''))
            self.file_caption.setToolTip(str(self.current_path))

    def reset_camera(self):
        if self.scene:
            self.scene.renderers[0].GetActiveCamera().SetViewUp(0,1,0)
            self.scene.fit()
            self.scene.renderers[0].GetActiveCamera().Zoom(.85)
            self.scene.window.Render()

    def background_rgb(self):
        return {'soft':(.95,.96,.98),'white':(1,1,1),'legacy':(.9,.95,1)}[self.background.currentData()]

    def _build_camera_toolbar(self):
        toolbar = self.addToolBar('Camera')
        toolbar.setObjectName('cameraToolbar')
        for label, key, direction, up in [('Fit', 'Ctrl+R', None, None),
                ('Front', '1', (0,-1,0), (0,0,1)), ('Top', '2', (0,0,1), (0,1,0)),
                ('Right', '3', (1,0,0), (0,0,1)), ('Isometric', '4', (1,.7,2), (0,1,0))]:
            action = toolbar.addAction(label)
            # Numeric shortcuts apply only when the viewport has focus.
            if key == 'Ctrl+R':
                action.setShortcut(key)
            action.triggered.connect(lambda checked=False, direction=direction, up=up: self.camera_preset(direction, up))
        self.parallel = Q.QCheckBox('Orthographic')
        self.parallel.toggled.connect(self.set_projection)
        toolbar.addWidget(self.parallel)
        view_menu = self.menuBar().addMenu('View')
        view_menu.addAction(self.job_dock.toggleViewAction())
        view_menu.addAction(toolbar.toggleViewAction())

    def camera_preset(self, direction=None, up=None):
        if not self.scene:
            return
        if direction is None:
            self.reset_camera()
            return
        camera = self.scene.renderers[0].GetActiveCamera()
        target = np.array(camera.GetFocalPoint())
        vector = np.array(direction, dtype=float)
        camera.SetPosition(*(target+vector/np.linalg.norm(vector)*camera.GetDistance()))
        camera.SetViewUp(*up)
        camera.OrthogonalizeViewUp()
        for renderer in self.scene.renderers:
            renderer.ResetCameraClippingRange()
        self.scene.window.Render()

    def set_projection(self, orthographic):
        if self.scene:
            self.scene.renderers[0].GetActiveCamera().SetParallelProjection(orthographic)
            self.scene.window.Render()

    def _frame_changed(self, value):
        if self.scene:
            self.scene.select(value-1); self.scene.window.Render()
            self.frame_label.setText(f'Frame {value} / {self.scene.count}')
            self.atoms.set_frame(self.scene.atom_frame(self.selection_panel), self.atoms.selected)
            self.sync_dynamics(value)

    def _cube_legend(self):
        surfaces = getattr(self.scene, 'surface_actors', [])
        if not surfaces:
            self.legend.setText('Drag to rotate · scroll to zoom · click atoms to measure')
            return
        mapper = surfaces[0].GetMapper()
        table = mapper.GetLookupTable()
        colors = []
        for value in mapper.GetScalarRange():
            rgb = [0., 0., 0.]
            table.GetColor(value, rgb)
            colors.append('#'+''.join(f'{round(v*255):02x}' for v in rgb))
        self.legend.setText(f'<span style="color:{colors[0]}">■</span> Lower / negative values &nbsp; '
                            f'<span style="color:{colors[1]}">■</span> Higher / positive values &nbsp; '
                            f'Field {self.field.value()} · cube-file scalar units')

    def eventFilter(self, obj, event):
        if obj is self.vtk_widget:
            kind = event.type()
            if kind == QtCore.QEvent.Type.MouseButtonPress and event.button() == QtCore.Qt.MouseButton.LeftButton:
                self._press_position = event.position()
                self._pick_dragged = False
            elif kind == QtCore.QEvent.Type.MouseMove and self._press_position is not None:
                self._pick_dragged |= (event.position()-self._press_position).manhattanLength() > 4
            elif kind == QtCore.QEvent.Type.MouseButtonRelease and event.button() == QtCore.Qt.MouseButton.LeftButton:
                if self._press_position is not None and not self._pick_dragged:
                    ratio = self.vtk_widget.devicePixelRatioF()
                    height = self.vtk_widget.GetRenderWindow().GetSize()[1]
                    self.pick_atom(round(event.position().x()*ratio), height-1-round(event.position().y()*ratio))
                self._press_position = None
        return super().eventFilter(obj, event)

    def pick_atom(self, x, y):
        if not self.scene:
            return
        renderer = self.scene.interactor.FindPokedRenderer(x, y)
        if renderer not in self.scene.renderers:
            return
        panel = self.scene.renderers.index(renderer)
        frame = self.scene.atom_frame(panel)
        if frame is None:
            return
        selector = vtk.vtkHardwareSelector()
        selector.SetRenderer(renderer)
        # Molecule atoms are point glyphs; cell association aliases atom IDs.
        selector.SetFieldAssociation(vtk.vtkDataObject.FIELD_ASSOCIATION_POINTS)
        width, height = self.scene.window.GetSize()
        selector.SetArea(max(0,int(x)-1), max(0,int(y)-1), min(width-1,int(x)+1), min(height-1,int(y)+1))
        selection = selector.Select()
        picked = []
        if selection:
            for actor in renderer.GetActors():
                mapper = actor.GetMapper()
                if isinstance(mapper, vtk.vtkMoleculeMapper):
                    atom_ids, bond_ids = vtk.vtkIdTypeArray(), vtk.vtkIdTypeArray()
                    mapper.GetSelectedAtomsAndBonds(selection, atom_ids, bond_ids)
                    picked.extend(int(atom_ids.GetValue(i)) for i in range(atom_ids.GetNumberOfValues()))
        if picked:
            index = next((i for i in picked if 0 <= i < len(frame.numbers)), None)
            if index is not None:
                if panel != self.selection_panel:
                    self.selection_panel = panel
                    self.atoms.set_frame(frame)
                selected = self.atoms.selected
                self.atoms.select([i for i in selected if i != index] if index in selected else [*selected, index])
                self.statusBar().showMessage(self.atoms.summary.text().replace('\n', ' · '))
        else:
            self.statusBar().showMessage('Click an atom, or select its row in the Atoms panel.')
        self.scene.window.Render()

    def _selection_changed(self, selected):
        for renderer, actor in self.selection_actors:
            renderer.RemoveViewProp(actor)
        self.selection_actors.clear()
        if not self.scene:
            return
        frame = self.atoms.frame
        renderer = self.scene.renderers[self.selection_panel]
        offset = self.scene.atom_offsets[self.selection_panel] if self.scene.atom_offsets else np.zeros(3)
        points = [frame.xyz[i]+offset for i in selected] if frame is not None else []
        from .scene import poly_actor
        molecule_mapper = next((actor.GetMapper() for actor in renderer.GetActors()
                                if isinstance(actor.GetMapper(), vtk.vtkMoleculeMapper)), None)
        from .structures import ELEMENTS
        for index, point in zip(selected, points):
            sphere = vtk.vtkSphereSource()
            sphere.SetCenter(*point)
            radius = .35
            if molecule_mapper:
                radius = molecule_mapper.GetAtomicRadiusScaleFactor()
                if molecule_mapper.GetAtomicRadiusType() == molecule_mapper.VDWRadius:
                    radius *= ELEMENTS.GetVDWRadius(frame.numbers[index])
                elif molecule_mapper.GetAtomicRadiusType() == molecule_mapper.CovalentRadius:
                    radius *= ELEMENTS.GetCovalentRadius(frame.numbers[index])
            sphere.SetRadius(radius+.035)
            sphere.SetThetaResolution(16)
            sphere.SetPhiResolution(10)
            actor = poly_actor(renderer, sphere)
            actor.GetProperty().SetRepresentationToWireframe()
            actor.GetProperty().SetOpacity(.75)
            actor.GetProperty().SetLineWidth(1.5)
            self.selection_actors.append((renderer, actor))
        for left, right in zip(points, points[1:]):
            line = vtk.vtkLineSource()
            line.SetPoint1(*left)
            line.SetPoint2(*right)
            actor = poly_actor(renderer, line)
            actor.GetProperty().SetLineWidth(3)
            self.selection_actors.append((renderer, actor))
        for _, actor in self.selection_actors:
            actor.GetProperty().SetColor(.85,.48,.03)
            actor.SetUseBounds(False)
            actor.PickableOff()
        if self.scene:
            self.scene.window.Render()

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
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
            from matplotlib import pyplot as plt
            from . import plots
            kind, path = self.plot_request
            options = self.plot_controls.options(kind)
            if kind == 'matrix':
                figure = plots.matrix_plot(path, **options)
            elif kind == 'optimization':
                figure = plots.optimization_plot(path)
            else:
                figure = plots.spectrum_plot(path, spectrum=kind == 'spectrum', **options)
            if self.plot_canvas:
                self.plot_layout.removeWidget(self.plot_toolbar)
                self.plot_toolbar.deleteLater()
                self.plot_layout.removeWidget(self.plot_canvas)
                plt.close(self.plot_canvas.figure)
                self.plot_canvas.deleteLater()
            self.plot_canvas = FigureCanvasQTAgg(figure)
            self.plot_toolbar = NavigationToolbar2QT(self.plot_canvas, self.plot_area)
            self.plot_empty.hide()
            self.plot_layout.addWidget(self.plot_toolbar)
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
            options = self._analysis_options()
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
            self._validate_analysis()
            self.analysis_feedback.setText(str(exc))

    def start_plan(self, plan, outputs, label=None, source=None):
        if self.running:
            raise ValueError('Wait for the current calculation or cancel it first')
        if not plan:
            raise ValueError('No calculation stages were selected')
        self.queue = list(plan)
        self.plan_outputs = list(outputs)
        self.running = True; self.cancelled = False; self.last_analysis_ok = None
        self.started_at = time.perf_counter()
        self.stage_count, self.stage_number = len(plan), 0
        self.current_job = self.workspace.begin_job(
            label or self.analysis.currentText(), source or self.source.text(), outputs)
        self.analysis_body.setEnabled(False); self.analysis.setEnabled(False)
        self.run_button.setEnabled(False); self.cancel_button.setEnabled(True)
        self.log.clear()
        self.job_dock.show()
        self.job_progress.setRange(0, 0)
        self.job_cancel.setEnabled(True)
        self._next_stage()
        self.job_clock.start()

    def _next_stage(self):
        stage = self.queue.pop(0)
        self.stage_number += 1
        self.stage_title = dict((key, label) for label, key in ANALYSES).get(stage[0], stage[0])
        if stage[0] == 'desktop-task':
            self.stage_title = self.current_job['label']
        self._job_feedback()
        self.stage_stdout = ''
        title = self.stage_title if stage[0] == 'desktop-task' else stage[0]
        self.log.appendPlainText(f'Running {title}…')
        self.statusBar().showMessage(f'Running {title}…')
        if stage[0] == 'desktop-task':
            from .runtime import task_command
            command = task_command(stage[1])
        else:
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
        self.job_clock.stop()
        self.job_progress.setRange(0, 1)
        self.job_progress.setValue(int(success))
        self.job_cancel.setEnabled(False)
        self.analysis_body.setEnabled(True); self.analysis.setEnabled(True)
        self._validate_analysis()
        self.cancel_button.setEnabled(False)
        elapsed = time.perf_counter()-self.started_at
        message = f'{"Completed" if success else "Cancelled" if self.cancelled else "Analysis failed"} · {elapsed:.2f}s'
        self.statusBar().showMessage(message)
        self.job_status.setText(message)
        if not success and not self.cancelled:
            self.log_toggle.setChecked(True)
        if success:
            output_files = []
            for path in self.plan_outputs:
                files = sorted(p for p in path.iterdir() if p.is_file()) if path.is_dir() else [path]
                for file in files:
                    output_files.append(file)
            last = self.plan_outputs[-1]
            if last.is_file() and last.suffix.lower() in ('.cub','.cube','.txt'):
                try:
                    self.load_path(last, update_analysis=False)
                except (OSError, ValueError) as exc:
                    self.log.appendPlainText(f'Output saved; automatic preview unavailable: {exc}')
        else:
            output_files = [path for path in self.plan_outputs if path.is_file()]
        if self.current_job:
            self.workspace.finish_job(self.current_job, 'Completed' if success else 'Cancelled' if self.cancelled else 'Failed',
                                      elapsed, output_files, self.log.toPlainText())
            self.current_job = None
        self.task_directory = None
        self.analysis_finished.emit(success)

    def cancel_analysis(self):
        if self.running:
            self.cancelled = True; self.queue.clear()
            self.job_cancel.setEnabled(False)
            self.cancel_button.setEnabled(False)
            self.job_status.setText('Cancelling calculation…')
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
        self.settings.setValue('window/geometry', self.saveGeometry())
        self.settings.setValue('window/splitter', self.splitter.saveState())
        self.job_clock.stop()
        self.validation_timer.stop()
        self.play_timer.stop()
        self.clear_dynamics()
        if self.running:
            self.cancelled = True; self.queue.clear()
            self.process.kill(); self.process.waitForFinished(3000)
        if self.scene:
            for widget in self.scene.widgets:
                widget.SetEnabled(0)
        self.vtk_widget.Finalize()
        event.accept()
