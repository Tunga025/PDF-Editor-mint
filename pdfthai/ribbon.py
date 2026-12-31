"""The tools below the tabs: one page of large buttons for each tab, in named groups."""
from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QScrollArea, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget

from .icons import icon
from .language import tr
from .parts import label
from .theme import px

STEP = 160   # how far one press of an arrow scrolls


class BigButton(QToolButton):
    """A picture with its word below. It follows an action."""

    def __init__(self, action, menu: QMenu | None = None):
        super().__init__()
        self.setObjectName("big")
        self.setDefaultAction(action)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if menu:
            self.setMenu(menu)
            self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.show_compact(False)

    def show_compact(self, compact):
        side = px(24 if compact else 32)
        self.setIconSize(QSize(side, side))
        bold = QFont("Anuphan")
        bold.setPixelSize(px(14.5))
        bold.setWeight(QFont.Weight.DemiBold)  # as while it is chosen, so that it never changes its width
        words = QFontMetrics(bold).horizontalAdvance(self.defaultAction().iconText().replace("&&", "&"))
        self.setFixedSize(max(px(72 if compact else 88), words + px(22)), px(62 if compact else 84))


class Group(QWidget):
    """Widgets that belong together, with their name below."""

    def __init__(self, name, *widgets):
        super().__init__()
        self._fitting = [widget for widget in widgets if hasattr(widget, "show_compact")]
        inside = QHBoxLayout()
        inside.setSpacing(px(8))
        for widget in widgets:
            inside.addWidget(widget, 0, Qt.AlignmentFlag.AlignTop)
        self._name = label(name, "groupName")
        self._name.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        column = QVBoxLayout(self)
        column.setContentsMargins(px(12), px(8), px(12), px(5))
        column.setSpacing(px(3))
        column.addLayout(inside)
        column.addStretch()
        column.addWidget(self._name)

    def show_compact(self, compact):
        self._name.setVisible(not compact)
        for widget in self._fitting:
            widget.show_compact(compact)


class Scroller(QWidget):
    """Shows a row of widgets. Where it is too long, arrows at the ends move it."""

    def __init__(self, row, arrow_height):
        super().__init__()
        self._row = row
        row.setObjectName(row.objectName() or "scrolled")
        self.area = QScrollArea()
        self.area.setObjectName("fitting")
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setWidget(row)
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self._back = self._arrow("previous", tr("เลื่อนดูปุ่มทางซ้าย"), -1, arrow_height)
        self._on = self._arrow("next", tr("เลื่อนดูปุ่มทางขวา"), 1, arrow_height)
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(2)
        line.addWidget(self._back)
        line.addWidget(self.area, 1)
        line.addWidget(self._on)
        self.area.horizontalScrollBar().valueChanged.connect(self._show_arrows)
        row.installEventFilter(self)
        self._show_arrows()

    def _arrow(self, name, tip, direction, height):
        button = QToolButton()
        button.setObjectName("scroller")
        button.setIcon(icon(name))
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setFixedSize(px(22), px(height))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the Tab key scrolls by itself
        button.setAutoRepeat(True)
        button.clicked.connect(lambda: self.scroll(direction * STEP))
        return button

    def scroll(self, step):
        bar = self.area.horizontalScrollBar()
        bar.setValue(bar.value() + step)

    def needed_width(self):
        return self._row.sizeHint().width()

    def show_whole(self, widget):
        """Scroll until a widget in the row is in sight."""
        self.area.ensureWidgetVisible(widget, px(16), 0)

    def _show_arrows(self, *_):
        too_long = self._row.minimumSizeHint().width() > self.width()
        bar = self.area.horizontalScrollBar()
        for arrow, usable in ((self._back, bar.value() > 0), (self._on, bar.value() < bar.maximum())):
            arrow.setVisible(too_long)
            arrow.setEnabled(usable)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.Resize):
            QTimer.singleShot(0, self, self._show_arrows)
        if event.type() == QEvent.Type.Wheel:
            self.scroll(-(event.angleDelta().y() or event.angleDelta().x()))
            return True
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._show_arrows()


class Ribbon(QWidget):
    """The pages of buttons. Each belongs to a tab, and one is shown."""
    LARGE, COMPACT = 128, 78

    def __init__(self):
        super().__init__()
        self.setObjectName("ribbon")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._pages, self._groups, self._compact = {}, [], None
        self._stack = QStackedWidget()
        column = QVBoxLayout(self)
        column.setContentsMargins(px(2), 0, px(2), 1)
        column.addWidget(self._stack)
        self.show_compact(False)

    def add_page(self, key, groups):
        row = QWidget()
        row.setObjectName("ribbonPage")
        inside = QHBoxLayout(row)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(0)
        for number, group in enumerate(groups):
            if number:
                inside.addLayout(self._divider())
            inside.addWidget(group)
        inside.addStretch()
        self._groups += groups
        self._pages[key] = Scroller(row, 56)
        self._stack.addWidget(self._pages[key])

    @staticmethod
    def _divider():
        rule = QFrame()
        rule.setObjectName("groupLine")
        rule.setFixedWidth(1)
        space = QVBoxLayout()
        space.setContentsMargins(0, px(10), 0, px(8))
        space.addWidget(rule)
        return space

    def show_page(self, key):
        self._stack.setCurrentWidget(self._pages[key])

    def show_compact(self, compact):
        """On a low screen the names of the groups give way to the page."""
        if compact == self._compact:
            return
        self._compact = compact
        self.setFixedHeight(px(self.COMPACT if compact else self.LARGE))
        for group in self._groups:
            group.show_compact(compact)
