"""A menu of colours, with a way to any other one."""
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QMenu

from .language import tr
from .parts import swatch

INKS = (("ดำ", "#000000"), ("เทา", "#6b6f76"), ("แดง", "#d02828"), ("ส้ม", "#f06e0a"), ("เขียว", "#1e8c46"),
        ("น้ำเงิน", "#1f3a93"), ("ม่วง", "#7a3fa0"), ("ขาว", "#ffffff"))


class ColorMenu(QMenu):
    colorChosen = Signal(QColor)

    def __init__(self, title, current=lambda: QColor("#000000")):
        """title names what gets the colour; current() gives the colour in use."""
        super().__init__(title)
        self._title, self._current = title, current
        for name, code in INKS:
            self.addAction(swatch(code, True), tr(name), lambda code=code: self.colorChosen.emit(QColor(code)))
        self.addSeparator()
        self.addAction(tr("สีอื่น…"), self._ask)

    def _ask(self):
        color = QColorDialog.getColor(self._current(), self.parentWidget(), self._title)
        if color.isValid():
            self.colorChosen.emit(color)
