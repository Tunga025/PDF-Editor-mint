"""Small bars that float over the pages: for a picture in hand, for typing, and for chosen pages."""
from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QPushButton, QToolButton, QWidget

from .icons import icon
from .language import tr
from .parts import Glyph, label
from .system import SYSTEM
from .theme import px

GAP = 12


class Floating(QFrame):
    """Lies over a widget, always inside of it: at the bottom, or wherever place() is changed to."""

    def __init__(self, below: QWidget, name="floating"):
        super().__init__(below)
        self.setObjectName(name)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(40, 30, 10, 60))
        self.setGraphicsEffect(shadow)
        self._below = below
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(px(8), px(5), px(8), px(5))
        self.row.setSpacing(px(4))
        below.installEventFilter(self)
        self.hide()

    def place(self) -> QPoint:
        """Where the left top corner goes."""
        room = self._below.size() - self.size()
        return QPoint(room.width() // 2, room.height() - 2 * GAP)

    def follow(self):
        if self.isHidden():
            return
        self.resize(self.sizeHint().boundedTo(self._below.size() - QSize(2 * GAP, 2 * GAP)))
        corner, room = self.place(), self._below.size() - self.size()
        self.move(max(GAP, min(corner.x(), room.width() - GAP)), max(GAP, min(corner.y(), room.height() - GAP)))
        self.raise_()

    def show_if(self, wanted):
        self.setVisible(wanted)
        self.follow()
        if wanted:
            QTimer.singleShot(0, self, self.follow)  # its words have their style only now

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and watched is self._below:
            self.follow()
        return False

    def button(self, picture, words, clicked, tip="", color=None) -> QToolButton:
        """Add a button. Typing goes on in the page when it is clicked."""
        button = QToolButton()
        button.setIcon(icon(picture, color) if color else icon(picture))
        button.setIconSize(QSize(px(19), px(19)))
        button.setText(words)
        button.setToolTip(tip)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        button.clicked.connect(lambda *_: clicked())
        self.row.addWidget(button)
        return button

    def main_button(self, words, clicked, tip="") -> QPushButton:
        button = QPushButton(words)
        button.setObjectName("main")
        button.setToolTip(tip)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        button.clicked.connect(lambda *_: clicked())
        self.row.addWidget(button)
        return button


class PlacementBar(Floating):
    """Below a picture that is in hand: it can be dragged, removed, or left where it is."""
    placed, cancelled, removed = Signal(), Signal(), Signal()

    def __init__(self, view):
        super().__init__(view)
        self._view = view
        self.setToolTip(tr("ลากเพื่อย้าย ลากมุมเพื่อปรับขนาด คลิกหน้าอื่นเพื่อย้ายไปหน้านั้น"))
        self.row.addSpacing(px(6))
        self.row.addWidget(Glyph("hand"))
        self.row.addWidget(label(tr("ลากย้าย")))
        self.row.addSpacing(px(6))
        self.remove = self.button("delete", tr("ลบ"), self.removed.emit, "Del", color="#c83c28")
        self.remove.setObjectName("remove")
        self.stop = self.button("close", tr("ยกเลิก"), self.cancelled.emit, "Esc")
        self.place_button = self.main_button(tr("วางตรงนี้"), self.placed.emit, "Enter")
        view.shifted.connect(self.follow)

    def show_for(self, placing, on_page_already):
        """Show or hide the bar. A picture that is on the page already can be removed; a new one can be given up."""
        self.remove.setVisible(on_page_already)
        self.stop.setVisible(not on_page_already)
        self.show_if(placing)

    def place(self):
        placement = self._view.placement
        if not placement:
            return super().place()
        box = self._view.mapFromScene(placement.mapRectToScene(placement.size_rect())).boundingRect()
        below = box.bottom() + GAP
        fits = below + self.height() + GAP <= self._view.height()
        return QPoint(box.center().x() - self.width() // 2, below if fits else box.top() - GAP - self.height())


class TypingBar(Floating):
    """While text is being typed: keep it or drop it."""

    def __init__(self, view):
        super().__init__(view)
        self.drop = self.button("close", tr("ยกเลิก"), view.cancel, "Esc")
        self.done = self.main_button(tr("เสร็จ"), view.commit, tr("{} หรือคลิกนอกกรอบ", SYSTEM.finish_key))


class SelectionBar(Floating):
    """What can be done with the pages that are chosen."""

    def __init__(self, grid, rotate, delete, extract):
        super().__init__(grid, "dark")
        self.row.setContentsMargins(px(26), px(9), px(11), px(9))
        self._count = label("")
        self.row.addWidget(self._count)
        self.row.addSpacing(px(24))
        self.button("rotate", tr("หมุน"), rotate, color="#ffd699")
        self.button("delete", tr("ลบ"), delete, color="#ffd699")
        self.row.addSpacing(px(24))
        self.extract = self.main_button(tr("แยกออกเป็นไฟล์ใหม่"), extract)
        self.extract.setIcon(icon("split", "#ffffff"))
        self.extract.setIconSize(QSize(px(18), px(18)))

    def show_count(self, count):
        self._count.setText(tr("เลือกไว้ {} หน้า", count))
        self.show_if(count > 0)
