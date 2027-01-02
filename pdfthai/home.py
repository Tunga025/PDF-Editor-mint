"""The first screens: open a file, pick a tool, go back to a file, or change the settings."""
from html import escape
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import NAME, settings, support
from .aboutwindow import NewsWindow
from .cards import ToolTile, Welcome
from .filerows import FileList
from .fitting import EvenColumns
from .icons import icon
from .language import LANGUAGES, current_language, tr
from .messages import MAKER
from .parts import label
from .settingspage import SettingsPage
from .supportwindow import SupportWindow
from .theme import ORANGE, px
from .tools import EVERY_TOOL, FAVORED

LOGO = Path(__file__).resolve().parent.parent / "data" / "icon.png"


def _colored_name() -> str:
    """The program's name with its last word in orange."""
    start, _, last = NAME.rpartition(" ")
    return f"{escape(start)} <span style='color:{ORANGE}'>{escape(last)}</span>"
START, RECENT, TOOLS, FAVORITES, SETTINGS = "start", "recent", "tools", "favorites", "settings"
PLACES = ((START, "home", "หน้าแรก"), (RECENT, "clock", "เปิดล่าสุด"), (TOOLS, "pages", "เครื่องมือทั้งหมด"), (FAVORITES, "star", "ไฟล์โปรด"))
SIDEBAR, SLIM_SIDEBAR = 264, 72
SLIM_BELOW = 1060         # a window below this width shows only the pictures in the sidebar
LOW_BELOW = 560           # a window below this height leaves out the maker's name
MARGIN, SMALL_MARGIN = 36, 20
WIDEST = 1240             # wider than this, rows are hard to follow with the eyes
RECENT_ROWS = 5


class Sidebar(QWidget):
    placeWanted = Signal(str)
    languageWanted = Signal(str)
    supportWanted = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        logo = QLabel()
        logo.setPixmap(QIcon(str(LOGO)).pixmap(QSize(px(46), px(46)), self.devicePixelRatioF()))
        self._brand = label(_colored_name(), "brand")
        top = QHBoxLayout()
        top.setSpacing(px(12))
        top.addWidget(logo)
        top.addWidget(self._brand, 1)
        self._words, self._group = {}, QButtonGroup(self)
        self.places = {key: self._place(key, picture, tr(words)) for key, picture, words in (*PLACES, (SETTINGS, "gear", "การตั้งค่า"))}
        self.language = self._language_button()
        self._credit = label(MAKER, "credit")
        self._credit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._credit.setToolTip(tr("จัดทำโดย {}", MAKER))
        self._column = QVBoxLayout(self)
        self._column.setSpacing(px(8))
        self._column.addLayout(top)
        self._column.addSpacing(px(20))
        for key, _, _ in PLACES:
            self._column.addWidget(self.places[key])
        if support.is_ready():
            self._column.addWidget(self._support())
        self._column.addStretch()
        for part in (self.places[SETTINGS], self.language, self._credit):
            self._column.addWidget(part)
        self.show_slim(False, False)

    def _place(self, key, picture, words):
        button = self._entry(picture, words)
        button.setCheckable(True)
        button.clicked.connect(lambda *_: self.placeWanted.emit(key))
        self._group.addButton(button)
        return button

    def _support(self):
        """Opens a window of its own, so it never looks chosen."""
        button = self._entry("heart", tr("สนับสนุนผู้พัฒนา"))
        button.clicked.connect(lambda *_: self.supportWanted.emit())
        return button

    def _entry(self, picture, words):
        button = QPushButton(icon(picture), "")
        button.setObjectName("place")
        button.setIconSize(QSize(px(24), px(24)))
        button.setFixedHeight(px(50))
        button.setToolTip(words)
        button.setAccessibleName(words)
        self._words[button] = f"  {words}"
        return button

    def _language_button(self):
        button = QPushButton(icon("language"), "")
        button.setObjectName("language")
        button.setIconSize(QSize(px(22), px(22)))
        button.setToolTip(tr("ภาษาของโปรแกรม"))
        button.setAccessibleName(tr("ภาษาของโปรแกรม"))
        menu = QMenu(button)
        for code, name in LANGUAGES.items():
            choice = menu.addAction(name, lambda code=code: self.languageWanted.emit(code))
            choice.setCheckable(True)
            choice.setChecked(code == current_language())
        button.clicked.connect(lambda *_: menu.popup(button.mapToGlobal(QPoint(0, -menu.sizeHint().height()))))
        self._words[button] = " " + tr("ภาษา: {}", LANGUAGES[current_language()])
        return button

    def show_slim(self, slim, low):
        """Without words the sidebar leaves more room for the page."""
        self.setFixedWidth(px(SLIM_SIDEBAR if slim else SIDEBAR))
        side = px(8 if slim else 16)
        self._column.setContentsMargins(side + (px(5) if slim else 0), px(14), side, px(12))
        self._brand.setVisible(not slim)
        self._credit.setVisible(not slim and not low)
        for button, words in self._words.items():
            button.setText("" if slim else words)
            button.setProperty("slim", slim)
            button.style().unpolish(button)
            button.style().polish(button)

    def show_place(self, key):
        self.places[key].setChecked(True)


class HomePage(QWidget):
    openWanted = Signal()
    fileWanted = Signal(str)
    toolWanted = Signal(object)
    languageWanted, textSizeWanted = Signal(str), Signal(str)
    fontChanged, readingWanted, signaturesRemoved = Signal(), Signal(), Signal()
    updateWanted, backWanted = Signal(), Signal()

    def __init__(self, families, sample):
        """families() names the fonts there are; sample(family) shows one."""
        super().__init__()
        self._families, self._sample = families, sample
        self.place = START
        self.sidebar = Sidebar()
        self.sidebar.placeWanted.connect(self.show_place)
        self.sidebar.languageWanted.connect(self.languageWanted)
        self.sidebar.supportWanted.connect(self.show_support)
        self.back = QPushButton(icon("previous"), "")
        self.back.setObjectName("link")
        self.back.clicked.connect(lambda *_: self.backWanted.emit())
        self.back.hide()
        self._makers = {START: self._start, RECENT: self._recent, TOOLS: self._tools, FAVORITES: self._favorites, SETTINGS: self._settings}
        self._area = QScrollArea()
        self._area.setObjectName("startarea")
        self._area.setFrameShape(QFrame.Shape.NoFrame)
        self._area.setWidgetResizable(True)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.sidebar)
        row.addWidget(self._area, 1)
        self._margins = None
        self.show_place(START)

    def back_to(self, name):
        """Offer the way back to the file that is still open behind these screens."""
        self.back.setVisible(name is not None)
        self.back.setText(tr("กลับไปที่ไฟล์ {}", name) if name else "")

    def show_place(self, place):
        self.place = place
        self.sidebar.show_place(place)
        self.refresh()

    def refresh(self):
        """Make the screen again: the files in it may have changed."""
        self.back.setParent(self)  # it moves to the new screen
        body = QWidget()
        body.setMaximumWidth(px(WIDEST))
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(px(14))
        column.addWidget(self.back, 0, Qt.AlignmentFlag.AlignLeft)
        for part in self._makers[self.place]():
            column.addLayout(part) if isinstance(part, QHBoxLayout | EvenColumns) else column.addWidget(part)
        column.addStretch()
        whole = QWidget()
        whole.setObjectName("start")
        whole.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._margins = QHBoxLayout(whole)
        self._margins.addWidget(body)
        old = self._area.takeWidget()
        if old:
            old.hide()
            old.deleteLater()
        self._area.setWidget(whole)
        self._fit()

    # -- the screens -------------------------------------------------------

    def _start(self):
        welcome = Welcome()
        welcome.openWanted.connect(self.openWanted)
        yield welcome
        yield self._heading(tr("อยากทำอะไรกับไฟล์"), tr("ดูทั้งหมด"), lambda: self.show_place(TOOLS))
        yield self._tiles(FAVORED)
        recent = _existing(path for path, _ in settings.recent_files())
        if recent:
            yield self._heading(tr("ไฟล์ที่เปิดล่าสุด"), tr("ล้างรายการ"), self._clear_recent)
            yield self._files(recent[:RECENT_ROWS])

    def _recent(self):
        yield self._title(tr("เปิดล่าสุด"))
        recent = _existing(path for path, _ in settings.recent_files())
        if recent:
            yield self._heading("", tr("ล้างรายการ"), self._clear_recent)
            yield self._files(recent)
        else:
            yield from self._nothing(tr("ยังไม่มีไฟล์ในรายการ ไฟล์ที่เปิดจะมาอยู่ที่นี่")
                                     if settings.remembers_files() else tr("ปิดการจำไฟล์ล่าสุดไว้ เปิดได้ในหน้าการตั้งค่า"))

    def _favorites(self):
        yield self._title(tr("ไฟล์โปรด"))
        files = _existing(settings.favorite_files())
        if files:
            yield self._files(files)
        else:
            yield from self._nothing(tr("ยังไม่มีไฟล์โปรด กดปุ่มจุดสามจุดท้ายชื่อไฟล์ในรายการ เปิดล่าสุด แล้วเลือก เพิ่มในไฟล์โปรด"))

    def _tools(self):
        yield self._title(tr("เครื่องมือทั้งหมด"))
        kinds = dict.fromkeys(tool.kind for tool in EVERY_TOOL)
        for kind in kinds:
            yield label(tr(kind), "section")
            yield self._tiles([tool for tool in EVERY_TOOL if tool.kind == kind])

    def _settings(self):
        page = SettingsPage(self._families(), self._sample)
        page.languageWanted.connect(self.languageWanted)
        page.textSizeWanted.connect(self.textSizeWanted)
        page.fontChanged.connect(self.fontChanged)
        page.readingWanted.connect(self.readingWanted)
        page.signaturesRemoved.connect(self.signaturesRemoved)
        page.newsWanted.connect(self.show_news)
        yield page

    # -- their parts -------------------------------------------------------

    @staticmethod
    def _title(words):
        return label(words, "pageTitle")

    @staticmethod
    def _heading(words, link, work):
        """The name of a part, with a link at the right."""
        row = QHBoxLayout()
        row.setContentsMargins(0, px(8), 0, 0)
        row.addWidget(label(words, "section"), 1)
        button = QPushButton(link)
        button.setObjectName("link")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda *_: work())
        row.addWidget(button)
        return row

    def _tiles(self, tools):
        tiles = [ToolTile(tool) for tool in tools]
        for tile, tool in zip(tiles, tools):
            tile.clicked.connect(lambda _, tool=tool: self.toolWanted.emit(tool))
        return EvenColumns(tiles, 4, px(16))

    def _files(self, paths):
        files = FileList(paths)
        files.fileWanted.connect(self.fileWanted)
        files.changed.connect(self.refresh)
        return files

    def _nothing(self, words):
        """An empty list says how files get there."""
        yield label(words, "rowText", wraps=True)
        opener = QPushButton(tr("เปิดไฟล์ PDF"))
        opener.setObjectName("main")
        opener.clicked.connect(lambda *_: self.openWanted.emit())
        row = QHBoxLayout()
        row.addWidget(opener)
        row.addStretch()
        yield row

    def _clear_recent(self):
        settings.forget_files()
        self.refresh()

    def show_news(self):
        window = NewsWindow(self.window())
        window.updateWanted.connect(self.updateWanted)
        window.exec()

    def show_support(self):
        SupportWindow(self.window()).exec()

    # -- the room there is -------------------------------------------------

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        slim = self.width() < px(SLIM_BELOW)
        self.sidebar.show_slim(slim, self.height() < px(LOW_BELOW))
        margin = px(SMALL_MARGIN if slim else MARGIN)
        self._margins.setContentsMargins(margin, margin * 3 // 4, margin, margin)


def _existing(paths) -> list[str]:
    return [path for path in paths if Path(path).exists()]
