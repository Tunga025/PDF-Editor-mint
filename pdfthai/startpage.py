"""The first screen: open a file, pick a tool, or go back to a recent file."""
import os
from itertools import groupby
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import LABEL
from .icons import icon
from .language import tr
from .messages import MAKER, NAME
from .settings import recent_files
from .signature import trimmed

LOGO = Path(__file__).resolve().parent.parent / "data" / "icon.png"
RECENT_ROWS = 5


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
        about = _label(tr(tool.description), "about")
        about.setWordWrap(True)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(_label(tr(tool.title), "tool"))
        words.addWidget(about)
        words.addStretch()
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 11, 4, 11)
        row.setSpacing(12)
        row.addWidget(picture, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(words, 1)
        for label in self.findChildren(QLabel):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.layout().totalHeightForWidth(width)

    def sizeHint(self):
        width = max(self.width(), 200)
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self):
        return QSize(200, self.sizeHint().height())


class RecentRow(QPushButton):
    """A recent file: its name, and the folder it is in."""

    def __init__(self, path):
        super().__init__(icon("file"), "")
        self.setObjectName("row")
        self.setIconSize(QSize(20, 20))
        self.setToolTip(path)
        name = self.fontMetrics().elidedText(Path(path).name, Qt.TextElideMode.ElideMiddle, 400)
        self.setText(name.replace("&", "&&"))
        folder = _label("", "small")
        folder.setText(folder.fontMetrics().elidedText(str(Path(path).parent), Qt.TextElideMode.ElideMiddle, 300))
        folder.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 10, 0)
        row.addStretch()
        row.addWidget(folder)


class StartPage(QWidget):
    openWanted = Signal()
    fileWanted = Signal(str)
    toolWanted = Signal(object)

    def __init__(self, tools):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._cover())
        row.addWidget(self._work_area(tools), 1)

    def _cover(self):
        cover = QWidget()
        cover.setObjectName("cover")
        cover.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        cover.setFixedWidth(280)
        logo = QLabel()
        ratio = self.devicePixelRatioF()
        page = QPixmap.fromImage(trimmed(QImage(str(LOGO))).scaledToHeight(round(64 * ratio), Qt.TransformationMode.SmoothTransformation))
        page.setDevicePixelRatio(ratio)
        logo.setPixmap(page)
        name = _label(NAME, "title")
        name.setWordWrap(True)
        opener = QPushButton(tr("เปิดไฟล์ PDF"))
        opener.setObjectName("main")
        opener.setMinimumHeight(42)
        opener.clicked.connect(self.openWanted)
        column = QVBoxLayout(cover)
        column.setContentsMargins(28, 32, 28, 24)
        column.setSpacing(6)
        column.addWidget(logo)
        column.addSpacing(6)
        column.addWidget(name)
        column.addWidget(_label(tr("เวอร์ชัน {}", LABEL), "small"))
        column.addSpacing(18)
        column.addWidget(opener)
        column.addWidget(_label(tr("หรือลากไฟล์มาวางในหน้าต่างนี้"), "small"))
        column.addStretch()
        column.addLayout(self._sign_off())
        return cover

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
        lines.addWidget(signature, 0, Qt.AlignmentFlag.AlignHCenter)
        lines.addWidget(dots, 0, Qt.AlignmentFlag.AlignHCenter)
        lines.addWidget(_label(f"({MAKER})", "signedName"), 0, Qt.AlignmentFlag.AlignHCenter)
        lines.addWidget(_label(tr("ผู้จัดทำ"), "signedName"), 0, Qt.AlignmentFlag.AlignHCenter)
        return lines

    def _work_area(self, tools):
        body = QWidget()
        body.setMaximumWidth(940)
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
        column.addLayout(self._tool_columns(tools))
        column.addStretch()

        start = QWidget()
        start.setObjectName("start")
        start.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(start)
        row.setContentsMargins(36, 34, 36, 24)
        row.addWidget(body)
        area = QScrollArea()  # so that everything can be reached on a low screen
        area.setObjectName("startarea")
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setWidget(start)
        return area

    def _tool_columns(self, tools):
        """One column for each kind of work."""
        columns = QHBoxLayout()
        columns.setSpacing(28)
        for kind, members in groupby(tools, key=lambda tool: tool.kind):
            column = QVBoxLayout()
            column.setSpacing(0)
            column.addWidget(_label(tr(kind), "heading"))
            column.addSpacing(6)
            column.addWidget(_rule())
            for tool in members:
                column.addWidget(self._tile(tool))
            column.addStretch()
            columns.addLayout(column, 1)
        return columns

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
