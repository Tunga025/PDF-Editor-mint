"""The first screen: open a file, pick a tool, or go back to a recent file."""
import os
from itertools import groupby
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import LABEL
from .icons import icon
from .language import LANGUAGES, current_language, tr
from .messages import MAKER, NAME
from .settings import recent_files
from .signature import trimmed

LOGO = Path(__file__).resolve().parent.parent / "data" / "icon.png"
RECENT_ROWS = 5
COVER_WIDTH, BODY_WIDTH = 260, 940
BAND_BELOW = 800      # in a window below this width, the cover is a band on top
TILE_WIDTH, GAP = 200, 22
ROOMY = 1100          # from this width on, the margins are wide
MOST_COLUMNS = 3
PANEL_HEIGHT = 440    # what the cover needs beside the tools
WIDEST = 16777215     # Qt's word for no limit


def _label(text, name):
    label = QLabel(text)
    label.setObjectName(name)
    return label


def _rule():
    """The line under a heading."""
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


class ToolTile(QPushButton):
    """A button with a tool's name and, below it, what the tool does."""

    def __init__(self, tool):
        super().__init__()
        self.setObjectName("tile")
        self.setAccessibleName(tr(tool.title))
        self.setAccessibleDescription(tr(tool.description))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setAutoDefault(False)
        picture = QLabel()
        picture.setPixmap(icon(tool.icon).pixmap(QSize(24, 24), self.devicePixelRatioF()))
        self._about = about = _label(tr(tool.description), "about")
        about.setWordWrap(True)
        words = QVBoxLayout()
        words.setSpacing(2)
        self._title = _label(tr(tool.title), "tool")
        words.addWidget(self._title)
        words.addWidget(about)
        words.addStretch()
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 11, 4, 11)
        row.setSpacing(12)
        row.addWidget(picture, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(words, 1)
        for label in self.findChildren(QLabel):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def width_of_words(self):
        """The width at which no line has to be broken. Thai has no spaces, so a line may not break well."""
        lines = [(self._title, self._title.text()), *((self._about, line) for line in self._about.text().split("\n"))]
        for label in (self._title, self._about):
            label.ensurePolished()
        widest = max(label.fontMetrics().horizontalAdvance(line) for label, line in lines)
        return max(TILE_WIDTH, widest + 24 + 12 + 10 + 6)  # the picture, the gap, the margins and a little air

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.layout().totalHeightForWidth(width)

    def sizeHint(self):
        width = max(self.width(), TILE_WIDTH)
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self):
        return QSize(TILE_WIDTH, self.sizeHint().height())


class RecentRow(QPushButton):
    """A recent file: its name, and the folder it is in."""

    def __init__(self, path):
        super().__init__(icon("file"), "")
        self.setObjectName("row")
        self.setIconSize(QSize(20, 20))
        self.setToolTip(path)
        self.setAccessibleName(Path(path).name)
        self._name, self._folder = Path(path).name, str(Path(path).parent)
        self._folder_label = _label("", "small")
        self._folder_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 10, 0)
        row.addStretch()
        row.addWidget(self._folder_label)

    def minimumSizeHint(self):
        return QSize(TILE_WIDTH, super().sizeHint().height())

    def resizeEvent(self, event):
        """Share the row between the name and the folder, and shorten what is too long."""
        super().resizeEvent(event)
        room = self.width() - 60
        middle = Qt.TextElideMode.ElideMiddle
        self.setText(self.fontMetrics().elidedText(self._name, middle, room * 6 // 10).replace("&", "&&"))
        self._folder_label.setText(self._folder_label.fontMetrics().elidedText(self._folder, middle, room * 35 // 100))


class ToolGroup(QWidget):
    """The tools for one kind of work, under a heading."""

    def __init__(self, title, tiles):
        super().__init__()
        self._tiles = tiles
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(GAP)
        self._grid.setVerticalSpacing(0)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(_label(title, "heading"))
        column.addSpacing(6)
        column.addWidget(_rule())
        column.addLayout(self._grid)
        column.addStretch()

    def tile_width(self):
        return max(tile.width_of_words() for tile in self._tiles)

    def arrange(self, columns):
        for number, tile in enumerate(self._tiles):
            self._grid.addWidget(tile, number // columns, number % columns)
        for column in range(MOST_COLUMNS):
            self._grid.setColumnStretch(column, int(column < columns))


class ToolGroups(QWidget):
    """The groups side by side where there is room, or else below one another."""

    def __init__(self, groups):
        super().__init__()
        self._groups, self._columns = groups, 0
        self._line = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._line.setContentsMargins(0, 0, 0, 0)
        self._line.setSpacing(GAP)
        for group in groups:
            self._line.addWidget(group, 1)
        self.fit(BODY_WIDTH)

    def fit(self, width):
        needed = max(group.tile_width() for group in self._groups)
        columns = min(MOST_COLUMNS, max(1, (width + GAP) // (needed + GAP)))
        if columns == self._columns:
            return
        self._columns = columns
        side_by_side = columns == len(self._groups)
        self._line.setDirection(QBoxLayout.Direction.LeftToRight if side_by_side else QBoxLayout.Direction.TopToBottom)
        for group in self._groups:
            group.arrange(1 if side_by_side else columns)


class LanguageSwitch(QWidget):
    """The languages by their own names. The one in use is marked."""
    wanted = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("languages")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        for code, name in LANGUAGES.items():
            button = QPushButton(name)
            button.setObjectName("language")
            button.setCheckable(True)
            button.setChecked(code == current_language())
            button.clicked.connect(lambda _, code=code: self.wanted.emit(code))
            row.addWidget(button)
        row.addStretch()


class Cover(QWidget):
    """What the program is, and the button to open a file: a panel at the side, or a band on top."""

    def __init__(self):
        super().__init__()
        self.setObjectName("cover")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.opener = QPushButton(tr("เปิดไฟล์ PDF"))
        self.opener.setObjectName("main")
        self.opener.setMinimumHeight(42)
        self.languages = LanguageSwitch()
        self.update_check = QPushButton(tr("ตรวจหาเวอร์ชันใหม่"))
        self.update_check.setObjectName("quiet")
        self.update_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self._logo = QLabel()
        self._logo.setPixmap(self._logo_picture())
        self._logo.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        names = self._stack(_label(NAME, "title"), _label(tr("เวอร์ชัน {}", LABEL), "small"), self.update_check, self.languages)
        opening = self._stack(self.opener, _label(tr("หรือลากไฟล์มาวางในหน้าต่างนี้"), "small"))
        self._line = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self._line.addWidget(self._logo)
        for words in (names, opening):
            self._line.addLayout(words)
            self._line.setAlignment(words, Qt.AlignmentFlag.AlignTop)
        self._line.addStretch()
        self._line.addLayout(self._sign_off())
        self.as_band(False)

    @staticmethod
    def _stack(*widgets):
        column = QVBoxLayout()
        column.setSpacing(6)
        for widget in widgets:
            column.addWidget(widget)
        return column

    def _logo_picture(self):
        ratio = self.devicePixelRatioF()
        logo = trimmed(QImage(str(LOGO))).scaledToHeight(round(64 * ratio), Qt.TransformationMode.SmoothTransformation)
        picture = QPixmap.fromImage(logo)
        picture.setDevicePixelRatio(ratio)
        return picture

    def as_band(self, band):
        self._line.setDirection(QBoxLayout.Direction.LeftToRight if band else QBoxLayout.Direction.TopToBottom)
        self._line.setContentsMargins(*((20, 14, 20, 12) if band else (26, 32, 26, 24)))
        self._line.setSpacing(18 if band else 12)
        self.setMinimumWidth(0 if band else COVER_WIDTH)
        self.setMaximumWidth(WIDEST if band else COVER_WIDTH)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum if band else QSizePolicy.Policy.Preferred)

    @staticmethod
    def _sign_off():
        """The maker's name, set like the signature at the end of a Thai letter."""
        dots = QFrame()
        dots.setObjectName("dots")
        dots.setFixedSize(150, 3)
        signature = _label(MAKER.replace(" ", "  "), "signature")  # the script letters need a wider gap
        signature.setAccessibleName(tr("จัดทำโดย {}", MAKER))
        lines = QVBoxLayout()
        lines.setSpacing(1)
        lines.addStretch()
        for part in (signature, dots, _label(f"({MAKER})", "signedName"), _label(tr("ผู้จัดทำ"), "signedName")):
            lines.addWidget(part, 0, Qt.AlignmentFlag.AlignHCenter)
        return lines


class StartPage(QWidget):
    openWanted = Signal()
    fileWanted = Signal(str)
    toolWanted = Signal(object)
    languageWanted = Signal(str)
    updateWanted = Signal()

    def __init__(self, tools):
        super().__init__()
        self._cover = Cover()
        self._cover.opener.clicked.connect(self.openWanted)
        self._cover.languages.wanted.connect(self.languageWanted)
        self._cover.update_check.clicked.connect(lambda *_: self.updateWanted.emit())
        self._groups = ToolGroups([ToolGroup(tr(kind), [self._tile(tool) for tool in members])
                                   for kind, members in groupby(tools, key=lambda tool: tool.kind)])
        self._line = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._line.setContentsMargins(0, 0, 0, 0)
        self._line.setSpacing(0)
        self._line.addWidget(self._cover)
        self._line.addWidget(self._work_area(), 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def _fit(self):
        """Put the cover and the tools where they fit best."""
        band = self.width() < BAND_BELOW or self.height() < PANEL_HEIGHT
        margin = 20 if self.width() < BAND_BELOW else 24 if self.width() < ROOMY else 36
        self._cover.as_band(band)
        self._line.setDirection(QBoxLayout.Direction.TopToBottom if band else QBoxLayout.Direction.LeftToRight)
        self._margins.setContentsMargins(margin, margin - 4, margin, 24)
        scroll_bar = self._area.verticalScrollBar().sizeHint().width()
        room = self.width() - (0 if band else COVER_WIDTH) - 2 * margin - scroll_bar
        self._groups.fit(min(room, BODY_WIDTH))

    def _work_area(self):
        body = QWidget()
        body.setMaximumWidth(BODY_WIDTH)
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        recent = [path for path, _ in recent_files() if os.path.exists(path)][:RECENT_ROWS]
        if recent:
            column.addWidget(_label(tr("เปิดล่าสุด"), "heading"))
            column.addSpacing(6)
            column.addWidget(_rule())
            column.addLayout(self._recent_rows(recent))
            column.addSpacing(28)
        column.addWidget(self._groups)
        column.addStretch()

        start = QWidget()
        start.setObjectName("start")
        start.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._margins = QHBoxLayout(start)
        self._margins.addWidget(body)
        self._area = QScrollArea()  # so that everything can be reached on a low screen
        self._area.setObjectName("startarea")
        self._area.setFrameShape(QFrame.Shape.NoFrame)
        self._area.setWidgetResizable(True)
        self._area.setWidget(start)
        return self._area

    def _tile(self, tool):
        tile = ToolTile(tool)
        tile.clicked.connect(lambda: self.toolWanted.emit(tool))
        return tile

    def _recent_rows(self, paths):
        rows = QVBoxLayout()
        rows.setSpacing(0)
        for path in paths:
            row = RecentRow(path)
            row.clicked.connect(lambda _, p=path: self.fileWanted.emit(p))
            rows.addWidget(row)
        return rows
