"""Files in a list on the first screens: name, when it was open, how large it is, and what can be done with it."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QPushButton, QSizePolicy, QVBoxLayout

from . import settings
from .dates import how_long_ago
from .fitting import ShortenedLabel
from .icons import icon
from .language import tr
from .parts import label, let_clicks_through, line, picture_button
from .theme import px

ROOMY, WIDE = 520, 700    # narrower rows leave out the size, then the time
MEGABYTE, KILOBYTE = 1_000_000, 1_000


def _size(path) -> str:
    size = Path(path).stat().st_size
    return f"{size / MEGABYTE:.1f} MB" if size >= MEGABYTE else f"{max(1, round(size / KILOBYTE))} KB"


def _details(path) -> str:
    pages = settings.page_count(path)
    if not pages:
        return _size(path)
    return tr("1 หน้า · {}", _size(path)) if pages == 1 else tr("{} หน้า · {}", pages, _size(path))


class FileRow(QPushButton):
    """One file. A click opens it, and the button at its right has the rest."""
    changed = Signal()

    def __init__(self, path):
        super().__init__()
        self._path = path
        self.setObjectName("row")
        self.setFixedHeight(px(64))
        self.setToolTip(path)
        self.setAccessibleName(Path(path).name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAutoDefault(False)
        mark = label("PDF", "pdfMark")
        mark.setFixedSize(px(40), px(40))
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name = ShortenedLabel(Path(path).name, Qt.TextElideMode.ElideMiddle)
        name.setObjectName("rowTitle")
        moment = settings.when_opened(path)
        self._moment = label(how_long_ago(moment) if moment else "", "rowText")
        self._details = label(_details(path), "rowDetail")
        self._moment.setFixedWidth(px(170))
        self._details.setFixedWidth(px(160))
        row = QHBoxLayout(self)
        row.setContentsMargins(px(16), 0, px(10), 0)
        row.setSpacing(px(16))
        for widget in (mark, name, self._moment, self._details):
            row.addWidget(widget, int(widget is name))
        name.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        let_clicks_through(self)
        more = picture_button("more", tr("ตัวเลือกของไฟล์นี้"), 20)
        more.clicked.connect(lambda *_: self._show_menu(more))
        row.addWidget(more)

    def minimumSizeHint(self):
        return QSize(px(200), px(64))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._details.setVisible(self.width() >= px(ROOMY))
        self._moment.setVisible(self.width() >= px(WIDE))

    def contextMenuEvent(self, event):
        self._show_menu(self, event.globalPos())

    def _show_menu(self, button, place=None):
        menu = QMenu(self)
        menu.addAction(icon("open"), tr("เปิดไฟล์"), self.click)
        favorite = settings.is_favorite(self._path)
        words = tr("เอาออกจากไฟล์โปรด") if favorite else tr("เพิ่มในไฟล์โปรด")
        menu.addAction(icon("star"), words, lambda: self._change(lambda: settings.set_favorite(self._path, not favorite)))
        menu.addAction(icon("close"), tr("เอาออกจากรายการล่าสุด"), lambda: self._change(lambda: settings.forget_file(self._path)))
        menu.exec(place or button.mapToGlobal(button.rect().bottomLeft()))

    def _change(self, work):
        work()
        self.changed.emit()


class FileList(QFrame):
    """The rows in one card."""
    fileWanted = Signal(str)
    changed = Signal()

    def __init__(self, paths):
        super().__init__()
        self.setObjectName("card")
        column = QVBoxLayout(self)
        column.setContentsMargins(px(4), px(4), px(4), px(4))
        column.setSpacing(0)
        self.rows = []
        for path in paths:
            if self.rows:
                column.addWidget(line())
            row = FileRow(path)
            row.clicked.connect(lambda _, path=path: self.fileWanted.emit(path))
            row.changed.connect(self.changed, Qt.ConnectionType.QueuedConnection)
            self.rows.append(row)
            column.addWidget(row)
