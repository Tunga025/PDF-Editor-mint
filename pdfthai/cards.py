"""The cards of the first screens: the welcome, and one card for each tool."""
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .icons import icon
from .language import tr
from .parts import IconBox, label, let_clicks_through
from .theme import ART, ORANGE, px

ART_PICTURE: Path = ART / "hero.png"
HERO_HEIGHT, ART_HEIGHT, CORNER = 296, 272, 26
ROOM_FOR_ART = 640     # a narrower welcome shows only its words
TILE_WIDTH, TILE_HEIGHT = 196, 100


class ToolTile(QPushButton):
    """A button with a tool's picture and name and, below that, what the tool does."""

    def __init__(self, tool):
        super().__init__()
        self.setObjectName("tile")
        self.setAccessibleName(tr(tool.title))
        self.setAccessibleDescription(tr(tool.description))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        words = QVBoxLayout()
        words.setSpacing(px(2))
        words.addStretch()
        words.addWidget(label(tr(tool.title), "cardTitle", wraps=True))
        words.addWidget(label(tr(tool.description), "cardText", wraps=True))
        words.addStretch()
        row = QHBoxLayout(self)
        row.setContentsMargins(px(16), px(20), px(10), px(20))
        row.setSpacing(px(13))
        row.addWidget(IconBox(tool.icon))
        row.addLayout(words, 1)
        let_clicks_through(self)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return max(px(TILE_HEIGHT), self.layout().totalHeightForWidth(width))

    def sizeHint(self):
        return QSize(px(TILE_WIDTH), self.heightForWidth(px(TILE_WIDTH)))

    def minimumSizeHint(self):
        return QSize(px(TILE_WIDTH), px(TILE_HEIGHT))


class Welcome(QWidget):
    """The orange card at the top of the first screen, with the button to open a file."""
    openWanted = Signal()

    def __init__(self):
        super().__init__()
        self._art = QPixmap(str(ART_PICTURE))
        self.setMinimumHeight(px(HERO_HEIGHT))
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.opener = QPushButton(icon("open", ORANGE), "  " + tr("เปิดไฟล์ PDF"))
        self.opener.setObjectName("onHero")
        self.opener.setIconSize(QSize(px(24), px(24)))
        self.opener.setFixedHeight(px(54))
        self.opener.setCursor(Qt.CursorShape.PointingHandCursor)
        self.opener.clicked.connect(lambda *_: self.openWanted.emit())
        self._hint = QPushButton(icon("upload", "#ffffff"), "  " + tr("หรือลากไฟล์มาวางตรงนี้"))
        self._hint.setObjectName("dropHint")
        self._hint.setIconSize(QSize(px(24), px(24)))
        self._hint.setFixedHeight(px(54))
        self._hint.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # it does the same as the button beside it
        self._hint.clicked.connect(lambda *_: self.openWanted.emit())
        buttons = QHBoxLayout()
        buttons.setSpacing(px(14))
        buttons.addWidget(self.opener)
        buttons.addWidget(self._hint)
        buttons.addStretch()
        self._words = QVBoxLayout(self)
        self._words.setSpacing(px(8))
        self._words.addStretch()
        self._words.addWidget(label(tr("สวัสดี วันนี้จะแก้ไฟล์อะไรดี"), "welcome", wraps=True))
        self._words.addWidget(label(tr("เลือกไฟล์ PDF ที่ต้องการ แล้วเลือกสิ่งที่อยากทำได้เลย"), "welcomeText", wraps=True))
        self._words.addSpacing(px(20))
        self._words.addLayout(buttons)
        self._words.addStretch()
        self._leave_room_for_art()

    def _art_size(self) -> QSize:
        size = self._art.size()
        return size.scaled(size.width(), px(ART_HEIGHT), Qt.AspectRatioMode.KeepAspectRatio)

    def _shows_art(self) -> bool:
        return self.width() >= px(ROOM_FOR_ART)

    def _leave_room_for_art(self):
        """The left edge of the picture fades out, so the words may reach a little into it."""
        right = self._art_size().width() * 2 // 3 if self._shows_art() else px(24)
        self._words.setContentsMargins(px(40 if self._shows_art() else 24), px(20), right, px(20))
        self._hint.setVisible(self.width() - px(40) - right - px(64) > self.opener.sizeHint().width() + self._hint.sizeHint().width())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._leave_room_for_art()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), px(CORNER), px(CORNER))
        painter.setClipPath(shape)
        warm = QLinearGradient(0, 0, self.width(), self.height())
        warm.setColorAt(0, QColor("#ffc846"))
        warm.setColorAt(1, QColor("#f58018"))
        painter.fillRect(self.rect(), warm)
        if not self._shows_art():
            return
        size = self._art_size()
        left, top = self.width() - size.width() - px(16), self.height() - size.height()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 46))
        side = self.height() * 1.15
        painter.drawEllipse(QRectF(left + size.width() / 2 - side / 2, self.height() * 0.05, side, side))
        painter.drawPixmap(QRectF(left, top, size.width(), size.height()), self._art, QRectF(self._art.rect()))
