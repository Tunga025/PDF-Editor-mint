"""The last row of the window: the page in view, unsaved work, messages and the zoom."""
import math

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSlider, QSpinBox, QStatusBar, QWidget

from .fitting import ShortenedLabel
from .language import tr
from .parts import label
from .theme import px

LEAST_ZOOM, MOST_ZOOM = 0.25, 4.0
STEPS = 100     # on each side of 100 %


class ZoomSlider(QSlider):
    """100 % is in the middle, and equal steps make the page larger by equal factors."""
    zoomWanted = Signal(float)

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(-STEPS, STEPS)
        self.setFixedWidth(px(170))
        self.setPageStep(10)
        self.setAccessibleName(tr("ขนาดของหน้า"))
        self.setToolTip(tr("เลื่อนเพื่อย่อหรือขยายหน้า"))
        self.valueChanged.connect(lambda place: self.zoomWanted.emit(MOST_ZOOM ** (place / STEPS)))

    def show_zoom(self, zoom):
        self.blockSignals(True)
        self.setValue(round(STEPS * math.log(max(zoom, LEAST_ZOOM), MOST_ZOOM)))
        self.blockSignals(False)


class BottomBar(QStatusBar):
    """A status bar in which a message leaves everything else in its place."""

    def __init__(self, reminder):
        super().__init__()
        self.setSizeGripEnabled(False)
        self.page_box = QSpinBox()
        self.page_box.setMinimum(1)
        self.page_box.setKeyboardTracking(False)
        self.page_box.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.page_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_box.setMinimumWidth(px(46))
        self.page_box.setAccessibleName(tr("ไปหน้า"))
        self.page_box.setToolTip(tr("พิมพ์เลขหน้าแล้วกด Enter"))
        self.page_word, self.page_label = QLabel(tr("หน้า {}", "").strip()), QLabel()
        self.unsaved = label(tr("ยังไม่ได้บันทึกการแก้ไข"), "unsaved")
        self.note, self._message = ShortenedLabel(), ShortenedLabel()
        self.note.setObjectName("note")
        self.slider, self.zoom_label = ZoomSlider(), QLabel("100%")
        self.zoom_label.setMinimumWidth(px(46))
        body = QWidget()
        row = QHBoxLayout(body)
        row.setContentsMargins(px(14), 0, px(14), 0)
        row.setSpacing(px(8))
        for widget in (self.page_word, self.page_box, self.page_label):
            row.addWidget(widget)
        row.addSpacing(px(14))
        row.addWidget(self.unsaved)
        row.addSpacing(px(14))
        row.addWidget(self.note, 10)
        row.addWidget(self._message, 10)
        row.addStretch(1)
        for widget in (reminder, self.slider, self.zoom_label):
            row.addWidget(widget)
        self.addPermanentWidget(body, 1)
        self.setFixedHeight(px(36))
        self._over = QTimer(self, singleShot=True)
        self._over.timeout.connect(self.clearMessage)
        self.show_note("")

    # A message of a QStatusBar would hide the page number. This one has a place of its own.

    def showMessage(self, message, milliseconds=0):
        self._over.stop()
        self._message.setText(message)
        self._show_words()
        if message and milliseconds:
            self._over.start(milliseconds)
        self.messageChanged.emit(message)

    def currentMessage(self):
        return self._message.text()

    def clearMessage(self):
        self.showMessage("")

    def show_note(self, words):
        self.note.setText(words)
        self._show_words()

    def _show_words(self):
        """The message comes before the note."""
        self._message.setVisible(bool(self._message.text()))
        self.note.setVisible(bool(self.note.text()) and not self._message.text())

    def show_page(self, number, count):
        self.page_box.blockSignals(True)
        self.page_box.setMaximum(count)
        if not self.page_box.hasFocus() or self.page_box.value() != number + 1:
            self.page_box.setValue(number + 1)
        self.page_box.blockSignals(False)
        self.page_label.setText(tr("จาก {}", count))

    def show_zoom(self, zoom):
        self.zoom_label.setText(f"{round(zoom * 100)}%")
        self.slider.show_zoom(zoom)

    def show_zoom_controls(self, shown):
        for widget in (self.slider, self.zoom_label):
            widget.setVisible(shown)
