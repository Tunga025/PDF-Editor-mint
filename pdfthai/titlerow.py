"""The first row of the window: which file is open, undo, redo and save."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

from .fitting import ShortenedLabel
from .icons import icon
from .messages import NAME
from .system import SYSTEM
from .theme import px

PROGRAM_ICON = Path(__file__).resolve().parent.parent / "data" / "icon.png"
NARROW = 700        # below this width the buttons show only their pictures
HEIGHT = 44


class TitleRow(QWidget):
    """A plain row of widgets. Where the system allows it, it takes the place of the title bar."""

    def __init__(self, undo, redo, save):
        super().__init__()
        self.setObjectName("titleRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._icon = QLabel()
        self._icon.setPixmap(QIcon(str(PROGRAM_ICON)).pixmap(QSize(px(22), px(22)), self.devicePixelRatioF()))
        self._icon.setVisible(SYSTEM.sets_window_icon)
        self.name = ShortenedLabel("", Qt.TextElideMode.ElideMiddle)
        self.name.setObjectName("fileName")
        self.undo, self.redo, self.save = self._button(undo), self._button(redo), self._button(save)
        self.save.setObjectName("save")
        self.save.setIcon(icon("save", "#ffffff"))
        save.changed.connect(lambda: self.save.setIcon(icon("save", "#ffffff")))
        self.buttons = (self.undo, self.redo, self.save)
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(px(8))
        self._row.addSpacing(px(14))
        self._row.addWidget(self._icon)
        self._row.addWidget(self.name, 3)
        self._row.addSpacing(px(10))
        for button in self.buttons:
            self._row.addWidget(button)
        self._row.addStretch(4)
        self.setFixedHeight(px(HEIGHT))

    @staticmethod
    def _button(action):
        button = QToolButton()
        button.setDefaultAction(action)
        button.setIconSize(QSize(px(17), px(17)))
        button.setFixedHeight(px(32))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        return button

    def show_file(self, name, open_file):
        """Name the file in front. Without one there is nothing to undo or save."""
        self.name.setText(f"{name}  ·  {NAME}" if open_file else NAME)
        for button in self.buttons:
            button.setVisible(open_file)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        style = Qt.ToolButtonStyle
        words = style.ToolButtonTextBesideIcon if self.width() >= px(NARROW) else style.ToolButtonIconOnly
        for button in (self.undo, self.redo):
            button.setToolButtonStyle(words)
