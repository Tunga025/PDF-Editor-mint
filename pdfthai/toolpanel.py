"""The tools beside the page, always in sight while a document is open."""
from itertools import groupby

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from .language import tr


class ToolPanel(QScrollArea):
    """One button for each tool, under the kind of work it is for. In a narrow window only the pictures stay."""

    def __init__(self, tools, action_of):
        """action_of gives the action that starts a tool."""
        super().__init__()
        self.setObjectName("toolPanel")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setWidgetResizable(True)
        self.buttons, self._headings, self._lines = [], [], []
        body = QWidget()
        body.setObjectName("toolPanelBody")
        self._column = QVBoxLayout(body)
        self._column.setContentsMargins(6, 8, 6, 8)
        self._column.setSpacing(1)
        shown = [tool for tool in tools if not tool.on_tool_bar]
        for kind, members in groupby(shown, key=lambda tool: tool.kind):
            self._add_group(tr(kind), [action_of(tool) for tool in members])
        self._column.addStretch()
        self.setWidget(body)
        self.show_words(True)

    def _add_group(self, title, actions):
        if self.buttons:
            line = QFrame()
            line.setObjectName("panelLine")
            line.setFixedHeight(1)
            self._lines.append(line)
            self._column.addWidget(line)
        heading = QLabel(title)
        heading.setObjectName("panelHeading")
        self._headings.append(heading)
        self._column.addWidget(heading)
        for action in actions:
            button = QToolButton()
            button.setDefaultAction(action)
            button.setIconSize(QSize(22, 22))
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.buttons.append(button)
            self._column.addWidget(button)

    def show_words(self, shown):
        style = Qt.ToolButtonStyle.ToolButtonTextBesideIcon if shown else Qt.ToolButtonStyle.ToolButtonIconOnly
        for button in self.buttons:
            button.setToolButtonStyle(style)
        for heading in self._headings:
            heading.setVisible(shown)
        for line in self._lines:
            line.setVisible(not shown)
        self._fit_width()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_width()  # the words have their style only now

    def _fit_width(self):
        """As wide as the longest name, with room for the bar that scrolls."""
        for part in self.buttons + self._headings:
            part.ensurePolished()
        self._column.invalidate()
        self.setFixedWidth(self._column.sizeHint().width() + self.verticalScrollBar().sizeHint().width())
