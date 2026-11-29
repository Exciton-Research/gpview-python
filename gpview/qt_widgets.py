"""Small reusable Qt widgets for the scientific desktop."""
from PySide6 import QtCore, QtWidgets as Q


class Section(Q.QWidget):
    """A keyboard-accessible section that retains its contents when collapsed."""
    def __init__(self, title, expanded=True, parent=None):
        super().__init__(parent)
        layout = Q.QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(6)
        self.heading = Q.QToolButton()
        self.heading.setText(title)
        self.heading.setCheckable(True)
        self.heading.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.heading.setSizePolicy(Q.QSizePolicy.Policy.Expanding, Q.QSizePolicy.Policy.Fixed)
        self.heading.setProperty('sectionHeading', True)
        self.body = Q.QWidget()
        self.form = Q.QFormLayout(self.body)
        self.form.setContentsMargins(4, 0, 4, 0)
        self.form.setSpacing(8)
        self.form.setFieldGrowthPolicy(Q.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.addWidget(self.heading)
        layout.addWidget(self.body)
        self.heading.toggled.connect(self.set_expanded)
        self.heading.setChecked(expanded)
        self.set_expanded(expanded)

    def set_expanded(self, expanded):
        self.body.setVisible(expanded)
        self.heading.setArrowType(QtCore.Qt.ArrowType.DownArrow if expanded else QtCore.Qt.ArrowType.RightArrow)
        self.heading.setAccessibleDescription('Expanded' if expanded else 'Collapsed')


class CompactDoubleSpinBox(Q.QDoubleSpinBox):
    """Retain scientific precision without displaying redundant trailing zeroes."""
    def textFromValue(self, value):
        locale = self.locale()
        locale.setNumberOptions(locale.numberOptions() | QtCore.QLocale.NumberOption.OmitGroupSeparator)
        text = locale.toString(value, 'f', self.decimals())
        return text.rstrip(locale.zeroDigit()).rstrip(locale.decimalPoint()) if self.decimals() else text
