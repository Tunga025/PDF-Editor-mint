"""Small widgets that several windows share."""
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton, QWidget

from .icons import icon, tinted
from .thai import with_places_to_wrap
from .theme import FAINT, ORANGE, PALE, SOFT, px


class Paragraph(QLabel):
    """Words that go on in the next line where a word ends, in Thai too."""

    def __init__(self, text="", **options):
        super().__init__(**options)
        self._words = ""
        self.setWordWrap(True)
        self.setText(text)

    def setText(self, text):
        self._words = text
        super().setText(with_places_to_wrap(text))

    def text(self):
        return self._words


def label(text, name="", wraps=False) -> QLabel:
    words = Paragraph(text) if wraps else QLabel(text)
    words.setObjectName(name)
    return words


def line(name="rowLine") -> QFrame:
    """A thin line across."""
    rule = QFrame()
    rule.setObjectName(name)
    rule.setFixedHeight(1)
    return rule


def let_clicks_through(button):
    """The labels on a button belong to it: a click on them presses the button."""
    for part in button.findChildren(QLabel):
        part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def picture_button(name, tip, size=18) -> QToolButton:
    """A button with only a picture. The tip says what it does."""
    button = QToolButton()
    button.setIcon(icon(name))
    button.setIconSize(QSize(px(size), px(size)))
    button.setToolTip(tip)
    button.setAccessibleName(tip)
    return button


def swatch(color, round_one=False) -> QIcon:
    """A patch of a colour, for buttons and menus."""
    picture = QPixmap(44, 44)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QColor(FAINT))
    painter.setBrush(QColor(color))
    painter.drawEllipse(4, 4, 36, 36) if round_one else painter.drawRoundedRect(3, 7, 38, 30, 6, 6)
    painter.end()
    return QIcon(picture)


class Glyph(QLabel):
    """An icon that is not a button."""

    def __init__(self, name, color=SOFT, size=20):
        super().__init__()
        ratio, side = self.devicePixelRatioF(), px(size)
        picture = tinted(name, color, round(side * ratio))
        picture.setDevicePixelRatio(ratio)
        self.setPixmap(picture)
        self.setFixedSize(side, side)


class IconBox(QWidget):
    """An orange icon on a warm square."""

    def __init__(self, name, side=60, picture=32):
        super().__init__()
        self._name, self._picture = name, px(picture)
        self.setFixedSize(px(side), px(side))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        warm = QLinearGradient(0, 0, 0, self.height())
        warm.setColorAt(0, QColor("#ffe9c2"))
        warm.setColorAt(1, QColor("#ffd08c"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(warm)
        corner = self.width() * 0.27
        painter.drawRoundedRect(self.rect(), corner, corner)
        side = self._picture
        dots = tinted(self._name, ORANGE, round(side * self.devicePixelRatioF()))
        painter.drawPixmap(QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side), dots, QRectF(dots.rect()))


class Choice(QFrame):
    """A few words side by side in a pill, one of which is chosen."""
    chosen = Signal(object)

    def __init__(self, choices, current, name):
        """choices is ((value, words), ...); name says what is being chosen."""
        super().__init__()
        self.setObjectName("switch")
        self.setAccessibleName(name)
        self._group = QButtonGroup(self)
        self.buttons = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(2)
        for value, words in choices:
            button = QPushButton(words)
            button.setCheckable(True)
            button.setChecked(value == current)
            button.setAutoDefault(False)
            button.setAccessibleName(f"{name}: {words}")
            button.clicked.connect(lambda _, value=value: self.chosen.emit(value))
            self._group.addButton(button)
            self.buttons[value] = button
            row.addWidget(button)


class Toggle(QAbstractButton):
    """A switch that is on or off."""

    def __init__(self, on, name):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setAccessibleName(name)
        self.setFixedSize(px(60), px(28))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QColor(SOFT) if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ORANGE if self.isChecked() else PALE))
        painter.drawRoundedRect(body, body.height() / 2, body.height() / 2)
        side = body.height() - 6
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(body.right() - side - 3 if self.isChecked() else body.left() + 3, body.top() + 3, side, side))
