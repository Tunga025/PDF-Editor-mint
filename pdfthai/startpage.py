"""The first screen: open a file, pick a tool, or go back to a recent file."""
import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import LABEL
from .icons import icon
from .messages import MAKER, NAME
from .settings import recent_files

COLUMNS = 3
RECENT_ROWS = 4


def _label(text, name):
    label = QLabel(text)
    label.setObjectName(name)
    return label


class ToolTile(QPushButton):
    """A button with a tool's name and, below it, what the tool does."""

    def __init__(self, tool):
        super().__init__()
        self.setObjectName("tile")
        self.setAccessibleName(tool.title)
        self.setAccessibleDescription(tool.description)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setAutoDefault(False)
        picture = QLabel()
        picture.setPixmap(icon(tool.icon).pixmap(QSize(28, 28), self.devicePixelRatioF()))
        about = _label(tool.description, "about")
        about.setWordWrap(True)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(_label(tool.title, "tool"))
        words.addWidget(about)
        words.addStretch()
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 11, 10, 11)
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
        cover.setFixedWidth(330)
        column = QVBoxLayout(cover)
        column.setContentsMargins(36, 44, 24, 30)
        name = _label(NAME, "title")
        name.setWordWrap(True)
        column.addWidget(name)
        column.addWidget(_label("อ่าน แก้ไข และจัดการ\nไฟล์ PDF ในโปรแกรมเดียว", "lead"))
        column.addStretch()
        column.addWidget(_label("จัดทำโดย", "small"))
        signature = _label(MAKER.replace(" ", "  "), "signature")  # the script letters need a wider gap
        signature.setAccessibleName(f"จัดทำโดย {MAKER}")
        column.addWidget(signature)
        column.addSpacing(12)
        column.addWidget(_label(f"เวอร์ชัน {LABEL}", "small"))
        return cover

    def _work_area(self, tools):
        body = QWidget()
        body.setMaximumWidth(860)
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        column.addStretch(2)
        column.addWidget(self._drop_area())
        column.addSpacing(8)
        column.addWidget(_label("เครื่องมือ", "heading"))
        column.addLayout(self._tool_grid(tools))
        recent = [path for path, _ in recent_files() if os.path.exists(path)][:RECENT_ROWS]
        if recent:
            column.addSpacing(8)
            column.addWidget(_label("ไฟล์ล่าสุด", "heading"))
            column.addLayout(self._recent_rows(recent))
        column.addStretch(3)

        start = QWidget()
        start.setObjectName("start")
        start.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(start)
        row.setContentsMargins(40, 24, 40, 24)
        row.addStretch(1)
        row.addWidget(body, 20)
        row.addStretch(1)
        area = QScrollArea()  # so that everything can be reached on a low screen
        area.setObjectName("startarea")
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setWidget(start)
        return area

    def _drop_area(self):
        area = QFrame()
        area.setObjectName("drop")
        opener = QPushButton("เปิดไฟล์ PDF")
        opener.setObjectName("main")
        opener.setMinimumSize(190, 42)
        opener.clicked.connect(self.openWanted)
        row = QHBoxLayout(area)
        row.setContentsMargins(24, 24, 24, 24)
        row.setSpacing(18)
        row.addStretch()
        row.addWidget(opener)
        row.addWidget(_label("หรือลากไฟล์มาวางที่นี่", "quiet"))
        row.addStretch()
        return area

    def _tool_grid(self, tools):
        grid = QGridLayout()
        grid.setSpacing(8)
        for place, tool in enumerate(tools):
            grid.addWidget(self._tile(tool), *divmod(place, COLUMNS))
        for column in range(COLUMNS):
            grid.setColumnStretch(column, 1)
        return grid

    def _tile(self, tool):
        tile = ToolTile(tool)
        tile.clicked.connect(lambda: self.toolWanted.emit(tool))
        return tile

    def _recent_rows(self, paths):
        rows = QVBoxLayout()
        rows.setSpacing(0)
        for path in paths:
            button = QPushButton(icon("file"), "")
            button.setObjectName("row")
            button.setIconSize(QSize(20, 20))
            button.setToolTip(path)
            name = button.fontMetrics().elidedText(Path(path).name, Qt.TextElideMode.ElideMiddle, 520)
            button.setText(name.replace("&", "&&"))
            button.clicked.connect(lambda _, p=path: self.fileWanted.emit(p))
            rows.addWidget(button)
        return rows
