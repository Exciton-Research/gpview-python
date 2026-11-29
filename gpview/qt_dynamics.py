"""Qt dynamics inputs with VTK geometry and synchronized Matplotlib charts."""
from pathlib import Path
from PySide6 import QtCore, QtWidgets as Q
from .qt_widgets import Section


class DynamicsControls(Q.QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        layout = Q.QVBoxLayout(self)
        scroll = Q.QScrollArea(); scroll.setWidgetResizable(True)
        body = Q.QWidget(); form = Q.QFormLayout(body)
        self.directory, self.geometry = Q.QLineEdit(), Q.QLineEdit()
        self.dt, self.coupling, self.state = owner.decimal(1, .000001), owner.number(0,0), owner.number(0,0)
        self.pair = [owner.number(1,1), owner.number(2,1)]
        form.addRow('Run directory', owner.path_row(self.directory, directory=True))
        form.addRow('Time step (fs)', self.dt)
        form.addRow('NACT entry (0-based)', self.coupling)
        form.addRow('Probability state (0-based)', self.state)
        for label, widget in zip(('Bond atom 1', 'Bond atom 2'), self.pair):
            form.addRow(label, widget)
        section = Section('Optional file overrides', expanded=False)
        section.form.addRow('Geometry', owner.path_row(self.geometry))
        from .dynamics import FILES
        self.paths = {}
        for kind in FILES:
            widget = self.paths[kind] = Q.QLineEdit()
            section.form.addRow(kind.title(), owner.path_row(widget))
        form.addRow(section)
        scroll.setWidget(body); layout.addWidget(scroll)
        load = Q.QPushButton('Open dynamics'); load.clicked.connect(self.open_dataset); layout.addWidget(load)
        self.frame = owner.number(1,1,1)
        self.frame.valueChanged.connect(lambda value: owner.frame.setValue(value))
        self.time = Q.QLabel('No dynamics loaded')
        layout.addWidget(self.frame); layout.addWidget(self.time)
        play = Q.QPushButton('Play / pause'); play.clicked.connect(lambda: owner.play.click()); layout.addWidget(play)
        charts = Q.QPushButton('Show synchronized charts'); charts.clicked.connect(owner.show_dynamics_charts); layout.addWidget(charts)
        self.feedback = Q.QLabel('Default geometry: gpv_geom_ang.xyz. Tables are detected in the run directory.')
        self.feedback.setWordWrap(True); layout.addWidget(self.feedback)

    def open_dataset(self):
        try:
            self.owner.load_dynamics(self.directory.text(), geometry=self.geometry.text() or None,
                                     paths={kind:w.text() for kind,w in self.paths.items() if w.text().strip()},
                                     dt=self.dt.value(), nact=self.coupling.value(), state=self.state.value(),
                                     pair=tuple(w.value() for w in self.pair))
            self.feedback.setText('Geometry and chart cursors follow the same frame. Time is frame index × time step.')
        except (OSError, ValueError) as exc:
            self.feedback.setText(str(exc))


class DynamicsMixin:
    def build_dynamics(self):
        self.dynamics_data = None
        self.dynamics_geometry = None
        self.dynamics_canvas = None
        self.dynamics_dock = Q.QDockWidget('Dynamics charts', self)
        self.dynamics_dock.setObjectName('dynamicsCharts')
        self.addDockWidget(QtCore.Qt.DockWidgetArea.BottomDockWidgetArea, self.dynamics_dock)
        self.tabifyDockWidget(self.job_dock, self.dynamics_dock)
        self.dynamics_dock.hide()
        self.dynamics_controls = DynamicsControls(self)
        self.dynamics_tab = self.dynamics_controls
        self.controls.addTab(self.dynamics_tab, 'Dynamics')

    def show_dynamics_charts(self):
        if self.dynamics_data:
            self.dynamics_dock.show(); self.dynamics_dock.raise_()

    def choose_dynamics(self):
        self.controls.setCurrentWidget(self.dynamics_tab)
        directory = Q.QFileDialog.getExistingDirectory(self, 'Open GPV-ESMD run directory')
        if directory:
            self.dynamics_controls.directory.setText(directory)
            self.dynamics_controls.open_dataset()

    def load_dynamics(self, directory, **options):
        from .dynamics import Dynamics
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
        from matplotlib import pyplot as plt
        if not str(directory).strip() or not Path(directory).is_dir():
            raise ValueError('Choose an existing dynamics run directory')
        geometry = Path(options.get('geometry') or Path(directory)/'gpv_geom_ang.xyz').resolve()
        dataset = Dynamics(directory, molecule=False, **options)
        try:
            self.load_path(geometry)
        except Exception:
            plt.close(dataset.fig)
            raise
        self.clear_dynamics()
        self.dynamics_data, self.dynamics_geometry = dataset, geometry
        controls = self.dynamics_controls
        controls.directory.setText(str(Path(directory).resolve()))
        controls.dt.setValue(dataset.dt)
        controls.coupling.setValue(options.get('nact',0))
        controls.state.setValue(options.get('state',0))
        for widget,value in zip(controls.pair,options.get('pair',(1,2))):
            widget.setValue(value)
        body = Q.QWidget(); layout = Q.QVBoxLayout(body)
        self.dynamics_canvas = FigureCanvasQTAgg(dataset.fig)
        layout.addWidget(NavigationToolbar2QT(self.dynamics_canvas, body)); layout.addWidget(self.dynamics_canvas)
        old = self.dynamics_dock.widget()
        self.dynamics_dock.setWidget(body)
        if old:
            old.deleteLater()
        self.dynamics_controls.frame.setRange(1,dataset.count)
        self.dynamics_controls.frame.setValue(1)
        self.sync_dynamics(1)
        if not self.running:
            self.job_dock.hide()
        self.show_dynamics_charts()
        self.resizeDocks([self.dynamics_dock],[260],QtCore.Qt.Orientation.Vertical)
        self.controls.setCurrentWidget(self.dynamics_tab)

    def sync_dynamics(self, value):
        if self.dynamics_data is None:
            return
        self.dynamics_data.select(value-1)
        self.dynamics_controls.frame.blockSignals(True)
        self.dynamics_controls.frame.setValue(value)
        self.dynamics_controls.frame.blockSignals(False)
        self.dynamics_controls.time.setText(f'Frame {value} / {self.dynamics_data.count} · {(value-1)*self.dynamics_data.dt:g} fs')
        self.dynamics_canvas.draw_idle()

    def clear_dynamics(self):
        if self.dynamics_data:
            from matplotlib import pyplot as plt
            plt.close(self.dynamics_data.fig)
        self.dynamics_data = self.dynamics_geometry = None
        self.dynamics_dock.hide()
