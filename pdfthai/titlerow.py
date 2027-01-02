"""The first row of the window: which file is open, undo, redo and save, and at the far end the way to support the maker."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

from . import support
from .fitting import ShortenedLabel
from .icons import icon
from .language import tr
from .messages import NAME
from .system import SYSTEM
from .theme import px

PROGRAM_ICON = Path(__file__).resolve().parent.parent / "data" / "icon.png"
NARROW = 700        # below this width the buttons show only their pictures
ROOMY = 1000        # below this width the name of the file needs the room of the words for support
HEIGHT = 44


class TitleRow(QWidget):
    """A plain row of widgets. Where the system allows it, it takes the place of the title bar."""

    supportWanted = Signal()

    def __init__(self, undo, redo, save):
        super().__init__()
        self.setObjectName("titleRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._icon = QLabel()
        self._icon.setPixmap(QIcon(str(PROGRAM_ICON)).pixmap(QSize(px(22), px(22)), self.devicePixelRatioF()))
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
        if SYSTEM.sets_window_icon:
            self._row.addWidget(self._icon)
        self._row.addWidget(self.name, 3)
        self._row.addSpacing(px(10))
        for button in self.buttons:
            self._row.addWidget(button)
        self._row.addStretch(4)
        self.support = self._support_button()
        self._row.addWidget(self.support)
        self._row.addSpacing(px(14))
        self.setFixedHeight(px(HEIGHT))

    @staticmethod
    def _button(action):
        button = QToolButton()
        button.setDefaultAction(action)
        button.setIconSize(QSize(px(17), px(17)))
        button.setFixedHeight(px(32))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        return button

    def _support_button(self):
        """Quieter than the buttons for the work on the file."""
        button = QToolButton()
        button.setObjectName("support")
        button.setText(tr("สนับสนุนผู้พัฒนา"))
        button.setToolTip(tr("สนับสนุนผู้พัฒนา"))
        button.setIcon(icon("heart"))
        button.setIconSize(QSize(px(17), px(17)))
        button.setFixedHeight(px(32))
        button.clicked.connect(lambda *_: self.supportWanted.emit())
        return button

    def show_file(self, name, open_file):
        """Name the file in front. Without one there is nothing to undo or save."""
        self.name.setText(f"{name}  ·  {NAME}" if open_file else NAME)
        for button in self.buttons:
            button.setVisible(open_file)
        self.support.setVisible(open_file and support.is_ready())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for button in (self.undo, self.redo):
            self._show_words(button, self.width() >= px(NARROW))
        self._show_words(self.support, self.width() >= px(ROOMY))

    @staticmethod
    def _show_words(button, there_is_room):
        style = Qt.ToolButtonStyle
        button.setToolButtonStyle(style.ToolButtonTextBesideIcon if there_is_room else style.ToolButtonIconOnly)
