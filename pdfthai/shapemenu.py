"""The menu of the button that draws shapes: which shape, its colour and the thickness of its line."""
from PySide6.QtCore import Signal
from PySide6.QtGui import QActionGroup, QColor
from PySide6.QtWidgets import QMenu

from .colormenu import ColorMenu
from .icons import icon
from .language import tr
from .pagetools import ShapeTool
from .parts import swatch
from .shapes import Kind

SHAPES = ((Kind.BOX, "กรอบสี่เหลี่ยม", "square"), (Kind.OVAL, "วงรี", "circle"), (Kind.LINE, "เส้นตรง", "line"),
          (Kind.ARROW, "ลูกศร", "arrow"))
WIDTHS = ((1, "บาง"), (2, "ปานกลาง"), (4, "หนา"))


class ShapeMenu(QMenu):
    wanted = Signal()   # something was chosen: draw with it

    def __init__(self):
        super().__init__()
        self.kind, self.color, self.width = Kind.BOX, QColor("#d02828"), 2
        self._add_choices(self, [(kind, tr(name), icon(picture)) for kind, name, picture in SHAPES], "kind")
        self.addSeparator()
        self._colors = ColorMenu(tr("สีเส้น"), lambda: self.color)
        self._colors.colorChosen.connect(lambda color: self._choose("color", color))
        self.addMenu(self._colors)
        self._widths = QMenu(tr("ความหนาเส้น"))
        self._add_choices(self._widths, [(width, tr(name), None) for width, name in WIDTHS], "width")
        self.addMenu(self._widths)
        self._show_color()

    def _add_choices(self, menu, choices, part):
        group = QActionGroup(self)
        for value, words, picture in choices:
            entry = menu.addAction(words, lambda value=value: self._choose(part, value))
            if picture:
                entry.setIcon(picture)
            entry.setCheckable(True)
            entry.setChecked(value == getattr(self, part))
            group.addAction(entry)

    def _choose(self, part, value):
        setattr(self, part, value)
        self._show_color()
        self.wanted.emit()

    def _show_color(self):
        self._colors.menuAction().setIcon(swatch(self.color, True))

    def tool(self) -> ShapeTool:
        return ShapeTool(self.kind, (self.color.redF(), self.color.greenF(), self.color.blueF()), self.width)
