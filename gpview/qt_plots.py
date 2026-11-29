"""Plot parameters exposed by the Qt desktop."""
from PySide6 import QtWidgets as Q
from .qt_widgets import Section


class PlotControls(Section):
    def __init__(self, owner):
        super().__init__('Plot settings', expanded=False)
        self.fields, self.rows = {}, {}
        defaults = {'sigma': .01, 'kind':'gaussian', 'normalize':False, 'legend':True,
                    'mode':'contour', 'levels':10, 'flat':False, 'colorbar':True, 'axes':True,
                    'outline':False, 'xlabel':'Electron', 'ylabel':'Hole', 'swap_labels':False,
                    'fontsize':12., 'ticksize':10., 'barsize':10.}
        labels = {'sigma':'Broadening width', 'kind':'Broadening kernel', 'normalize':'Normalize intensity',
                  'legend':'Show legend', 'mode':'Matrix display', 'levels':'Contour levels', 'flat':'Flat square input',
                  'colorbar':'Show color bar', 'axes':'Show axes', 'outline':'Show outline',
                  'xlabel':'X label', 'ylabel':'Y label', 'swap_labels':'Swap labels',
                  'fontsize':'Label size', 'ticksize':'Tick size', 'barsize':'Color bar text size'}
        for name, value in defaults.items():
            if isinstance(value, bool):
                widget = Q.QCheckBox(); widget.setChecked(value)
            elif name in ('kind','mode'):
                widget = owner.combo(['gaussian','lorentzian'] if name=='kind' else ['contour','map'])
            elif isinstance(value, int):
                widget = owner.number(value,1,1000)
            elif isinstance(value, float):
                widget = owner.decimal(value,.000001,1000)
            else:
                widget = Q.QLineEdit(value)
            row = Q.QWidget(); layout = Q.QHBoxLayout(row); layout.setContentsMargins(0,0,0,0)
            layout.addWidget(Q.QLabel(labels[name])); layout.addWidget(widget,1)
            self.fields[name] = widget; self.rows[name] = row; self.form.addRow(row)
        replot = Q.QPushButton('Apply plot settings'); replot.clicked.connect(owner.redraw_plot); self.form.addRow(replot)

    def options(self, kind):
        wanted = ({'sigma','kind','normalize','legend'} if kind in ('dos','spectrum') else
                  set(self.fields)-{'sigma','kind','normalize','legend'} if kind == 'matrix' else set())
        self.setVisible(bool(wanted))
        result = {}
        for name, widget in self.fields.items():
            self.rows[name].setVisible(name in wanted)
            if name not in wanted:
                continue
            result[name] = (widget.isChecked() if isinstance(widget,Q.QCheckBox) else
                            widget.currentData() if isinstance(widget,Q.QComboBox) else
                            widget.text() if isinstance(widget,Q.QLineEdit) else widget.value())
        return result
