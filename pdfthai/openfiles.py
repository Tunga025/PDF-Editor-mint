"""The files that are open, and the row of tabs that shows them."""
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QSizePolicy, QTabBar, QToolButton

from .document import Document
from .icons import icon
from .language import tr
from .textitem import Unit
from .theme import px

BESIDE_NAME, WIDEST_TAB = 40, 220   # dots at the size of large text


@dataclass(frozen=True)
class Look:
    """How a file was shown, so that it looks the same when the person comes back to it."""
    mode: str
    unit: Unit
    zoom: float
    fit: str | None
    top: float
    tab: str


class OpenFile:
    """One open file. Its document holds its own changes and its own undo steps."""

    def __init__(self, document: Document):
        self.document = document
        self.look: Look | None = None   # while another file is in front
        self.note_saved()

    @property
    def path(self) -> Path | None:
        return self.document.path

    @property
    def name(self) -> str:
        return self.path.name if self.path else tr("เอกสารใหม่")

    def note_saved(self):
        """The file on the disk is now the one that is open here."""
        self._on_disk = self._stamp()

    def _stamp(self):
        try:
            found = self.path.stat() if self.path else None
        except OSError:
            return None
        return found and (found.st_mtime_ns, found.st_size)

    def is_out_of_date(self) -> bool:
        """Another program has written the file since, and nothing here would be lost by reading it again."""
        now = self._stamp()
        return now is not None and now != self._on_disk and not self.document.dirty


class OpenFiles:
    """All open files, in the order of their tabs. One of them is in front."""

    def __init__(self):
        self._files: list[OpenFile] = []
        self.front: OpenFile | None = None

    def __iter__(self):
        return iter(list(self._files))

    def __len__(self):
        return len(self._files)

    def __getitem__(self, place) -> OpenFile:
        return self._files[place]

    def add(self, document) -> OpenFile:
        self.front = OpenFile(document)
        self._files.append(self.front)
        return self.front

    def remove(self, file) -> OpenFile | None:
        """Forget file. Answers the one to show instead, if file was in front: its neighbour."""
        place = self._files.index(file)
        self._files.remove(file)
        if file is not self.front:
            return None
        self.front = None
        return self._files[min(place, len(self._files) - 1)] if self._files else None

    def move(self, old, new):
        self._files.insert(new, self._files.pop(old))

    def at(self, path) -> OpenFile | None:
        """The open file with this path."""
        wanted = Path(path).resolve()
        return next((file for file in self._files if file.path and file.path.resolve() == wanted), None)

    def beside(self, step) -> OpenFile | None:
        """The file some tabs further on. After the last comes the first."""
        if not self.front:
            return None
        return self._files[(self._files.index(self.front) + step) % len(self._files)]


class FileTabs(QTabBar):
    """A tab for every open file: a shortened name, the whole name as a tip, and a button that closes it."""
    fileWanted = Signal(object)
    closeWanted = Signal(object)

    def __init__(self, files: OpenFiles):
        super().__init__()
        self._files = files
        self.setObjectName("files")
        self.setAccessibleName(tr("ไฟล์ที่เปิดอยู่"))
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setElideMode(Qt.TextElideMode.ElideRight)
        self.setExpanding(False)
        self.setDrawBase(False)
        self.setUsesScrollButtons(True)
        self.setMovable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # typing always goes to the page
        self.currentChanged.connect(self._chosen)
        self.tabMoved.connect(files.move)

    def refresh(self):
        """Show the open files as they are now."""
        self.blockSignals(True)
        while self.count() > len(self._files):
            self.removeTab(self.count() - 1)
        while self.count() < len(self._files):
            self._add_tab()
        for place, file in enumerate(self._files):
            self._show_file(place, file)
            if file is self._files.front:
                self.setCurrentIndex(place)
        self.blockSignals(False)

    def tabSizeHint(self, place):
        """Wide enough for the bold name that a chosen tab has. Qt measures the style's font wrongly and cuts names short."""
        size = super().tabSizeHint(place)
        button = self.tabButton(place, QTabBar.ButtonPosition.RightSide)
        wanted = self.fontMetrics().horizontalAdvance(self.tabText(place).replace("&&", "&")) + (button.sizeHint().width() if button else 0)
        size.setWidth(min(max(size.width(), wanted + px(BESIDE_NAME)), px(WIDEST_TAB)))
        return size

    def _add_tab(self):
        place = self.addTab("")
        button = QToolButton(self)
        button.setIcon(icon("close"))
        button.setIconSize(QSize(14, 14))
        button.setToolTip(tr("ปิดไฟล์นี้"))
        button.clicked.connect(lambda: self.closeWanted.emit(self._files[self.tabAt(button.geometry().center())]))
        self.setTabButton(place, QTabBar.ButtonPosition.RightSide, button)

    def _show_file(self, place, file):
        words = ("* " if file.document.dirty else "") + file.name.replace("&", "&&")
        if self.tabText(place) != words:
            self.setTabText(place, words)
        tip = f"{file.name}\n{file.path.parent}" if file.path else file.name
        if self.tabToolTip(place) != tip:
            self.setTabToolTip(place, tip)
            self.tabButton(place, QTabBar.ButtonPosition.RightSide).setAccessibleName(tr("ปิด {}", file.name))

    def _chosen(self, place):
        if 0 <= place < len(self._files):
            self.fileWanted.emit(self._files[place])

    def mouseReleaseEvent(self, event):
        place = self.tabAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.MiddleButton and place >= 0:
            self.closeWanted.emit(self._files[place])
            return
        super().mouseReleaseEvent(event)
