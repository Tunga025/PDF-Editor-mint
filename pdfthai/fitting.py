"""Parts of windows that adapt to the room they get, so that nothing is cut off on a small screen."""
from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QLabel, QLayout, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

FRAME = QSize(24, 60)  # room for the title bar and edges of a window


class ShortenedLabel(QLabel):
    """One line that ends in … when there is no room for all of it. The tip then tells the rest."""

    def __init__(self, text="", mode=Qt.TextElideMode.ElideRight):
        super().__init__()
        self._whole, self._mode = "", mode
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def text(self):
        return self._whole

    def setText(self, text):
        self._whole = text
        self._shorten()
        self.updateGeometry()

    def _margins(self):
        return self.width() - self.contentsRect().width() + 2 * self.margin()

    def _shorten(self):
        room = max(0, self.contentsRect().width())
        shown = self.fontMetrics().elidedText(self._whole, self._mode, room) if room else self._whole
        super().setText(shown)
        self.setToolTip(self._whole if shown != self._whole else "")

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self._whole) + self._margins() + 4, super().sizeHint().height())

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._shorten()


class FittedPicture(QLabel):
    """A picture that gets smaller where there is less room, and never larger than the given size."""

    def __init__(self, largest):
        super().__init__()
        self.setMaximumSize(largest)
        self.setMinimumSize(largest / 2)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._picture = QPixmap()

    def sizeHint(self):
        return self.maximumSize()

    def pixmap(self):
        return self._picture

    def setPixmap(self, picture):
        self._picture = picture
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._picture.isNull():
            return
        size = self._picture.deviceIndependentSize().toSize()
        if not self.rect().contains(QRect(QPoint(), size)):
            size.scale(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        place = QRect(QPoint(), size)
        place.moveCenter(self.rect().center())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(place, self._picture)


class FittingArea(QScrollArea):
    """Holds the contents of a window. It scrolls only when the screen is too small for all of them."""

    def __init__(self, body):
        super().__init__()
        self.setObjectName("fitting")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        holder = QWidget()
        holder.setObjectName("fittingBody")
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(body)
        column.addStretch(1)  # in a larger window the contents stay together at the top
        self.setWidget(holder)

    def sizeHint(self):
        body = self.widget()
        body.ensurePolished()
        size = body.sizeHint().expandedTo(body.minimumSizeHint())
        width = max(size.width(), self.minimumWidth())
        return QSize(width, body.heightForWidth(width) if body.hasHeightForWidth() else size.height())

    def minimumSizeHint(self):
        return QSize(min(self.widget().minimumSizeHint().width() + self.verticalScrollBar().sizeHint().width(), 520), 120)


def fit_to_screen(window):
    """Give a window the size it asks for, as far as the screen allows."""
    parts = [window, *window.findChildren(QWidget)]
    for part in parts:
        part.ensurePolished()
    for part in reversed(parts):  # what a part measured before it had its style and contents no longer counts
        part.updateGeometry()
        if part.layout():
            part.layout().invalidate()
    window.layout().activate()
    room = window.screen().availableGeometry().size() - FRAME
    window.resize(window.sizeHint().expandedTo(window.minimumSize()).boundedTo(room))


class FittingDialog(QDialog):
    """A window that opens large enough for all of its contents, as far as the screen allows."""

    def showEvent(self, event):
        opening = not event.spontaneous()
        if opening:
            fit_to_screen(self)
        super().showEvent(event)
        if opening:
            QTimer.singleShot(0, self._fit)  # some parts know their real size only now

    def _fit(self):
        fit_to_screen(self)


class EvenColumns(QLayout):
    """Puts widgets in columns of the same width, row by row, and in fewer columns where they would not fit."""

    def __init__(self, widgets, most, gap, line_gap=None):
        super().__init__()
        self._items, self._most = [], most
        self._gap, self._line_gap = gap, gap if line_gap is None else line_gap
        self.setContentsMargins(0, 0, 0, 0)
        for widget in widgets:
            self.addWidget(widget)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def _width(self, columns, one):
        return columns * one + (columns - 1) * self._gap

    def _columns(self, width):
        """The most columns that fit, going down by halves: 4, 2, 1."""
        widest = max(item.minimumSize().width() for item in self._items)
        columns = self._most
        while columns > 1 and self._width(columns, widest) > width:
            columns //= 2
        return columns

    def _rows(self, width):
        """[(height, items)] and the width of a column."""
        columns = self._columns(width)
        one = (width - (columns - 1) * self._gap) / columns
        rows = [self._items[n:n + columns] for n in range(0, len(self._items), columns)]
        return [(max(self._height(item, int(one)) for item in row), row) for row in rows], one

    @staticmethod
    def _height(item, width):
        return item.heightForWidth(width) if item.hasHeightForWidth() else item.sizeHint().height()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        rows, _ = self._rows(width)
        return sum(height for height, _ in rows) + (len(rows) - 1) * self._line_gap

    def sizeHint(self):
        width = self._width(self._most, max(item.sizeHint().width() for item in self._items))
        return QSize(width, self.heightForWidth(width))

    def minimumSize(self):
        return QSize(max(item.minimumSize().width() for item in self._items),
                     max(item.minimumSize().height() for item in self._items))

    def setGeometry(self, rect):
        super().setGeometry(rect)
        rows, one = self._rows(rect.width())
        top = rect.y()
        for height, row in rows:
            for column, item in enumerate(row):
                left, right = (round(rect.x() + column * (one + self._gap) + more) for more in (0, one))
                item.setGeometry(QRect(left, top, right - left, height))
            top += height + self._line_gap
