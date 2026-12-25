"""Parts of windows that adapt to the room they get, so that nothing is cut off on a small screen."""
from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QDialog, QFrame, QLabel, QScrollArea, QSizePolicy, QToolBar, QToolButton, QVBoxLayout, QWidget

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


class FittingToolBar(QToolBar):
    """Shows only the pictures of its buttons when there is no room for their words."""

    def __init__(self, title):
        super().__init__(title)
        self.setMovable(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self._styles = {}   # the buttons that have a picture and words, with how they show both
        self._words_width = None
        self.has_words = True

    def _show_words(self, shown):
        only_picture = Qt.ToolButtonStyle.ToolButtonIconOnly
        for button, style in self._styles.items():
            button.setToolButtonStyle(style if shown else only_picture)
        self.has_words = shown
        self.layout().invalidate()

    def _measure(self):
        """Find out how much room the words take."""
        with_words = (Qt.ToolButtonStyle.ToolButtonTextUnderIcon, Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._styles = {button: button.toolButtonStyle() for button in self.findChildren(QToolButton)
                        if button.toolButtonStyle() in with_words and button.objectName() != "qt_toolbar_ext_button"}
        whole = self.sizeHint().width()
        self._show_words(False)
        self._words_width = whole - self.sizeHint().width()
        self._show_words(True)

    def fit(self):
        if not self.isVisible():
            return
        if self._words_width is None:
            self._measure()
        needed = self.sizeHint().width() + (0 if self.has_words else self._words_width)
        if (needed <= self.width()) != self.has_words:
            self._show_words(not self.has_words)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def showEvent(self, event):
        super().showEvent(event)
        self.fit()
