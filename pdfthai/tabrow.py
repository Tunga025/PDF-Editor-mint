"""The second row of the window: the file menu, a tab for each kind of work, search and language."""
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QMenu, QPushButton, QToolButton, QWidget

from .icons import icon
from .language import LANGUAGES, current_language, tr
from .ribbon import Scroller
from .theme import DEEP, FAINT, px

HEIGHT = 50
SEARCH_WIDTH = 220


class Tab(QToolButton):
    """The name of one kind of work, underlined while its tools are shown."""

    def __init__(self, title):
        super().__init__()
        self.setObjectName("tab")
        self.setText(title)
        self.setCheckable(True)
        self.setAccessibleName(title)
        bold = QFont("Anuphan")
        bold.setPixelSize(px(15.5))
        bold.setWeight(QFont.Weight.DemiBold)
        self.setFixedSize(QFontMetrics(bold).horizontalAdvance(title) + px(30), px(HEIGHT - 6))

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.isChecked():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(DEEP))
        painter.drawRoundedRect(QRectF(px(12), self.height() - px(8), self.width() - px(24), px(4)), 2, 2)


class TabRow(QWidget):
    tabWanted = Signal(str)
    searchWanted = Signal()

    def __init__(self, tabs, file_menu: QMenu, language_menu: QMenu):
        """tabs is {key: title}."""
        super().__init__()
        self.setObjectName("tabRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedHeight(px(HEIGHT))
        self.file_button = self._menu_button(tr("ไฟล์"), "list", file_menu)
        self.file_button.setObjectName("fileMenu")
        self.language_button = self._menu_button(LANGUAGES[current_language()], "language", language_menu)
        self.language_button.setToolTip(tr("ภาษาของโปรแกรม"))
        self.language_button.setAccessibleName(tr("ภาษาของโปรแกรม"))
        self.search = QPushButton(icon("find", FAINT), tr("ค้นหาคำในไฟล์"))
        self.search.setObjectName("search")
        self.search.setToolTip(tr("ค้นหาคำในไฟล์") + " (Ctrl+F)")
        self.search.setAccessibleName(tr("ค้นหาคำในไฟล์"))
        self.search.setIconSize(QSize(px(18), px(18)))
        self.search.setFixedHeight(px(32))
        self.search.clicked.connect(lambda *_: self.searchWanted.emit())
        self.tabs, self._group = {}, QButtonGroup(self)
        self._scroller = Scroller(self._make_tabs(tabs), 32)
        row = QHBoxLayout(self)
        row.setContentsMargins(px(12), 0, px(12), 0)
        row.setSpacing(px(6))
        row.addWidget(self.file_button)
        row.addWidget(self._scroller, 1)
        row.addWidget(self.search)
        row.addWidget(self.language_button)

    @staticmethod
    def _menu_button(text, picture, menu):
        button = QToolButton()
        button.setText(text)
        button.setIcon(icon(picture))
        button.setIconSize(QSize(px(20), px(20)))
        button.setFixedHeight(px(34))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setMenu(menu)
        return button

    def _make_tabs(self, titles):
        holder = QWidget()
        holder.setObjectName("tabRow")
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, px(6), 0, 0)
        row.setSpacing(px(3))
        for key, title in titles.items():
            tab = Tab(title)
            tab.clicked.connect(lambda _, key=key: self.tabWanted.emit(key))
            self._group.addButton(tab)
            self.tabs[key] = tab
            row.addWidget(tab)
        row.addStretch()
        return holder

    def show_tab(self, key):
        self.tabs[key].setChecked(True)
        self._scroller.show_whole(self.tabs[key])

    def resizeEvent(self, event):
        """Search and language give up their words before a tab goes out of sight."""
        super().resizeEvent(event)
        spare = self.width() - self._scroller.needed_width() - self.file_button.sizeHint().width() - px(60)
        roomy = spare > px(SEARCH_WIDTH + 90)
        self.search.setText(tr("ค้นหาคำในไฟล์") if roomy else "")
        self.search.setFixedWidth(px(SEARCH_WIDTH if roomy else 46))
        style = Qt.ToolButtonStyle
        self.language_button.setToolButtonStyle(style.ToolButtonTextBesideIcon if roomy else style.ToolButtonIconOnly)
