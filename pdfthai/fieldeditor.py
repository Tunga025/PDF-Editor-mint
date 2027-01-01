"""The box in which the person types the text of a form field, right on top of it."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QPlainTextEdit

from .forms import FAMILY, LARGEST
from .theme import CREAM, DEEP

LEAST_HEIGHT = 26   # dots; a field on a small page still has to be readable


class FieldEditor(QPlainTextEdit):
    """Enter and Tab keep the text, Esc drops it. A field for several lines takes Enter as a new line."""
    finished = Signal(bool, int)    # keep the text?, and how many fields to go on

    def __init__(self, view, page, field):
        super().__init__(view.viewport())
        self.page, self.field = page, field
        self._view = view
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(2)
        self.setAccessibleName(field.name)
        self.setPlainText(field.value)
        self.selectAll()
        self.textChanged.connect(self._keep_short)
        self.follow()
        self.show()
        self.setFocus()

    def text(self) -> str:
        return self.toPlainText()

    def is_changed(self) -> bool:
        return self.text() != self.field.value

    def take_back(self) -> bool:
        """Undo the last typing. False when nothing has been typed."""
        if not self.is_changed():
            return False
        if self.document().isUndoAvailable():
            self.undo()
        else:
            self.setPlainText(self.field.value)
        return True

    def follow(self):
        """Stay on the field while the page moves or changes its size."""
        x0, y0, x1, y1 = self.field.box
        place = self._view.mapFromScene(self.page.mapRectToScene(QRectF(x0, y0, x1 - x0, y1 - y0))).boundingRect()
        height = max(place.height(), LEAST_HEIGHT)
        size = min(LARGEST * self._view.transform().m11(), (height if not self.field.multiline else 1e4) * 0.6)
        font = QFont(FAMILY)
        font.setPixelSize(max(9, round(size)))
        self.setFont(font)
        self.setStyleSheet(f"QPlainTextEdit {{ background: {CREAM}; border: 1px solid {DEEP}; border-radius: 3px; padding: 0;"
                           f" font-family: '{FAMILY}'; font-size: {font.pixelSize()}px; }}")
        self.setGeometry(place.x(), place.y() - (height - place.height()) // 2, place.width(), height)

    def _keep_short(self):
        longest = self.field.longest
        if longest and len(self.text()) > longest:
            self.setPlainText(self.text()[:longest])
            self.moveCursor(self.textCursor().MoveOperation.End)

    def keyPressEvent(self, event):
        key, shift = event.key(), event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        enters = key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (self.field.multiline and not shift)
        steps = {Qt.Key.Key_Tab: 1, Qt.Key.Key_Backtab: -1, Qt.Key.Key_Escape: 0}
        if enters or key in steps:
            self.finished.emit(key != Qt.Key.Key_Escape, 0 if enters else steps[key])
        else:
            super().keyPressEvent(event)

    def focusNextPrevChild(self, _forward):
        return False   # so that the Tab key arrives in keyPressEvent
