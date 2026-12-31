"""The buttons for highlighting: the colours, and taking a highlight off again."""
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor
from PySide6.QtWidgets import QColorDialog

from .icons import icon
from .language import tr
from .parts import swatch
from .ribbon import BigButton, Group
from .settings import remember_highlight, saved_highlight

COLORS = (("เหลือง", "#ffe94d"), ("เขียว", "#9fee8c"), ("ฟ้า", "#9adcff"), ("ชมพู", "#ffb3da"), ("ส้ม", "#ffcc80"))


class HighlightBar(QObject):
    colorWanted = Signal(object)  # a QColor to highlight with, or None to take highlights off

    def __init__(self):
        super().__init__()
        self._choices = QActionGroup(self)
        self._own_color = QColor("#d9b8ff")
        self.colors = {code: self._choice(swatch(code), tr(name), tr("ไฮไลต์สี{}", tr(name)), QColor(code))
                       for name, code in COLORS}
        self.other = self._choice(swatch(self._own_color), tr("สีอื่น…"), tr("เลือกสีไฮไลต์เอง"))
        self.other.triggered.connect(self._pick_color)
        self.remover = self._choice(icon("unmark"), tr("ยกเลิกไฮไลต์"), tr("คลิกไฮไลต์ที่ต้องการเอาออก หรือลากทับบางส่วน"))
        self.remover.triggered.connect(lambda *_: self.colorWanted.emit(None))
        self.groups = [Group(tr("สีไฮไลต์"), *(BigButton(action) for action in (*self.colors.values(), self.other))),
                       Group(tr("เอาออก"), BigButton(self.remover))]
        self._show_saved()

    def _choice(self, picture, name, tip, color=None):
        action = QAction(picture, name, self)
        action.setToolTip(tip)
        action.setCheckable(True)
        self._choices.addAction(action)
        if color:
            action.triggered.connect(lambda *_: self._use(color))
        return action

    def set_enabled(self, enabled):
        self._choices.setEnabled(enabled)

    def _show_saved(self):
        """Start with the colour of the last time."""
        color = saved_highlight(COLORS[0][1])
        if color.name() in self.colors:
            self.colors[color.name()].setChecked(True)
        else:
            self._show_own(color)
        self.color = color

    def _show_own(self, color):
        self._own_color = color
        self.other.setIcon(swatch(color))
        self.other.setChecked(True)

    def _use(self, color):
        self.color = color
        remember_highlight(color)
        self.colorWanted.emit(color)

    def _pick_color(self):
        color = QColorDialog.getColor(self._own_color, self.groups[0], tr("เลือกสีไฮไลต์"))
        self._show_own(color if color.isValid() else self._own_color)
        self._use(self._own_color)

    def wanted(self):
        """The colour in use, or None while taking highlights off."""
        return None if self.remover.isChecked() else self.color
