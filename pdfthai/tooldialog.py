"""The frame that the windows of all tools share: a rounded card over the dimmed main window."""
from abc import abstractmethod

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QMessageBox, QPushButton, QVBoxLayout, QWidget

from .fitting import FittingArea, FittingDialog
from .language import tr
from .messages import NAME
from .parts import IconBox, label, picture_button
from .theme import EDGE, PAPER, px

CORNER = 24


class Shade(QWidget):
    """Dims a window while a question over it is open."""

    def __init__(self, window):
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(window.rect())
        self.show()
        self.raise_()

    def paintEvent(self, event):
        QPainter(self).fillRect(self.rect(), QColor(35, 30, 22, 102))


class _Mover(QObject):
    """Lets a card without a title bar be moved by its heading."""

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            handle = watched.window().windowHandle()
            return bool(handle and handle.startSystemMove())
        return False


class ToolDialog(FittingDialog):
    """A heading, what the tool will do, a form for the options, and the buttons to go on or stop."""

    def __init__(self, parent, title, go_text, intro, picture):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("cardDialog")
        self.setWindowTitle(title)
        self.setMinimumWidth(px(480))
        self.form = QFormLayout()
        self.form.setVerticalSpacing(px(12))
        self.form.setHorizontalSpacing(px(16))
        self.go, self.stop = QPushButton(go_text), QPushButton(tr("ยกเลิก"))
        self.go.setDefault(True)
        self.go.setObjectName("main")
        self.stop.setAutoDefault(False)  # Enter goes on, it never cancels
        self.go.clicked.connect(self.accept)
        self.stop.clicked.connect(self.reject)
        foot = QHBoxLayout()
        foot.setContentsMargins(px(32), 0, px(32), 0)
        foot.setSpacing(px(12))
        foot.addStretch()
        for button in (self.stop, self.go):
            button.setMinimumHeight(px(42))
            foot.addWidget(button)
        body = QWidget()
        self.column = QVBoxLayout(body)
        self.column.setContentsMargins(px(32), px(4), px(32), px(4))
        self.column.setSpacing(px(14))
        self.column.addLayout(self.form)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, px(26), 0, px(26))
        whole.setSpacing(px(16))
        whole.addWidget(self._head(title, intro, picture))
        whole.addWidget(FittingArea(body), 1)
        whole.addLayout(foot)

    def _head(self, title, intro, picture):
        head = QWidget()
        head.installEventFilter(_Mover(head))
        words = QVBoxLayout()
        words.setSpacing(px(2))
        words.addWidget(label(title, "title"))
        if intro:
            words.addWidget(label(intro, "cardText", True))
        close = picture_button("close", tr("ปิดหน้าต่างนี้"), 20)
        close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close.clicked.connect(self.reject)
        row = QHBoxLayout(head)
        row.setContentsMargins(px(32), 0, px(20), 0)
        row.setSpacing(px(18))
        row.addWidget(IconBox(picture, 56, 28), 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(words, 1)
        row.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        return head

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(EDGE))
        painter.setBrush(QColor(PAPER))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), CORNER, CORNER)

    def exec(self):
        """Ask, with the window behind dimmed meanwhile."""
        behind = self.parentWidget() and self.parentWidget().window()
        shade = Shade(behind) if behind and behind.isVisible() else None
        try:
            return super().exec()
        finally:
            if shade:
                shade.hide()
                shade.deleteLater()

    def showEvent(self, event):
        """Let the Tab key, and the window when it opens, start with the choices and end with the buttons."""
        last = self.previousInFocusChain()
        if last not in (self.go, self.stop):
            self.setTabOrder(last, self.go)
            self.setTabOrder(self.go, self.stop)
        super().showEvent(event)
        if self.focusWidget() in (None, self.go, self.stop):
            self.stop.setFocus()
            self.focusNextChild()

    @abstractmethod
    def problem(self) -> str | None:
        """What still has to be put right before going on, in words for the person."""

    def accept(self):
        trouble = self.problem()
        if trouble:
            QMessageBox.warning(self, NAME, trouble)
            return
        super().accept()

    def add_note(self, text):
        note = label(text, "quiet", wraps=True)
        note.setMinimumHeight(note.sizeHint().height())
        self.form.addRow(note)
        return note
