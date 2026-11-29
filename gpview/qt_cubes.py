"""Advanced cube display controls and legacy parameter-file exchange."""
from pathlib import Path
from PySide6 import QtWidgets as Q
from .cubes import CubeSettings
from .qt_widgets import Section


class CubeControls(Section):
    def __init__(self, owner):
        super().__init__('Advanced cube settings', expanded=False)
        self.owner = owner
        self.scalar_low, self.scalar_high = owner.decimal(-.05), owner.decimal(.05)
        self.bond_scale, self.hydrogen_scale = owner.decimal(30, 0), owner.decimal(30, 0)
        self.plane_enabled = Q.QCheckBox('Show cut-plane intersections')
        self.plane = [owner.decimal(value) for value in (0,0,0,1,-1,0)]
        for label, widget in [('Scalar low', self.scalar_low), ('Scalar high', self.scalar_high),
                              ('Bond scale', self.bond_scale), ('Hydrogen bond scale', self.hydrogen_scale)]:
            self.form.addRow(label, widget)
        self.form.addRow(self.plane_enabled)
        for label, widget in zip(('Origin X (Å)', 'Origin Y (Å)', 'Origin Z (Å)', 'Normal X', 'Normal Y', 'Normal Z'), self.plane):
            self.form.addRow(label, widget)
        row = Q.QWidget(); layout = Q.QHBoxLayout(row); layout.setContentsMargins(0,0,0,0)
        for label, callback in [('Load .par…', self.choose_load), ('Save .par…', self.choose_save)]:
            button = Q.QPushButton(label); button.clicked.connect(callback); layout.addWidget(button)
        self.form.addRow(row)
        defaults = Q.QPushButton('Use C++ cube display defaults')
        defaults.clicked.connect(self.cpp_defaults)
        self.form.addRow(defaults)
        note = Q.QLabel('Scalar limits set the colors. Cut-plane coordinates are in angstrom. Paired .par files require integer bond scales and cannot store a cut plane.')
        note.setWordWrap(True); self.form.addRow(note)

    def values(self):
        w = self.owner
        result = CubeSettings(count=w.contours.value(), iso=(w.iso_low.value(), w.iso_high.value()),
                              scalar=(self.scalar_low.value(), self.scalar_high.value()), opacity=w.opacity.value(),
                              wireframe=w.wireframe.isChecked(), box=w.bounds.isChecked(),
                              bond_scale=self.bond_scale.value(), hydrogen_scale=self.hydrogen_scale.value(),
                              plane=tuple(v.value() for v in self.plane) if self.plane_enabled.isChecked() else None)
        result.validate()
        return result

    def load(self, path):
        self.set_values(CubeSettings.load(path))

    def set_values(self, settings):
        w = self.owner
        for widget, value in [(w.contours, settings.count), (w.iso_low, settings.iso[0]), (w.iso_high, settings.iso[1]),
                              (self.scalar_low, settings.scalar[0]), (self.scalar_high, settings.scalar[1]),
                              (w.opacity, settings.opacity), (w.wireframe, settings.wireframe), (w.bounds, settings.box),
                              (self.bond_scale, settings.bond_scale), (self.hydrogen_scale, settings.hydrogen_scale),
                              (self.plane_enabled, settings.plane is not None)]:
            widget.setChecked(value) if isinstance(widget, Q.QCheckBox) else widget.setValue(value)
        if settings.plane:
            for widget, value in zip(self.plane, settings.plane):
                widget.setValue(value)
        self.set_expanded(True)

    def cpp_defaults(self):
        self.set_values(CubeSettings())
        self.owner.background.setCurrentIndex(self.owner.background.findData('legacy'))
        self.owner.apply_view_settings()

    def save(self, path):
        self.values().save(path, paired=bool(self.owner.other_cube.text().strip()))

    def choose_load(self):
        path, _ = Q.QFileDialog.getOpenFileName(self, 'Load cube parameters', '', 'Cube parameters (*.par)')
        if path:
            try:
                self.load(path)
                self.owner.apply_view_settings()
            except (OSError, ValueError) as exc:
                self.owner.show_error(str(exc))

    def choose_save(self):
        path, _ = Q.QFileDialog.getSaveFileName(self, 'Save cube parameters', 'cube.par', 'Cube parameters (*.par)')
        if path:
            try:
                self.save(path)
            except (OSError, ValueError) as exc:
                self.owner.show_error(str(exc))
