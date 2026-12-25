"""The frame that the windows of all tools share."""
from abc import abstractmethod

from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from .fitting import FittingArea, FittingDialog
from .language import tr
from .messages import NAME


class ToolDialog(FittingDialog):
    """A heading, what the tool will do, a form for the options, and the buttons to go on or stop."""

    def __init__(self, parent, title, go_text, intro):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        heading = QLabel(title)
        heading.setObjectName("heading")
        about = QLabel(intro)
        about.setWordWrap(True)
        self.form = QFormLayout()
        self.form.setVerticalSpacing(12)
        self.form.setHorizontalSpacing(16)
        self.go, self.stop = QPushButton(go_text), QPushButton(tr("ยกเลิก"))
        self.go.setDefault(True)
        self.stop.setAutoDefault(False)  # Enter goes on, it never cancels
        self.go.clicked.connect(self.accept)
        self.stop.clicked.connect(self.reject)
        foot = QHBoxLayout()
        foot.setContentsMargins(20, 0, 20, 0)
        foot.addStretch()
        foot.addWidget(self.stop)
        foot.addWidget(self.go)
        body = QWidget()
        self.column = QVBoxLayout(body)
        self.column.setContentsMargins(20, 18, 20, 4)
        self.column.setSpacing(14)
        self.column.addWidget(heading)
        self.column.addWidget(about)
        self.column.addLayout(self.form)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 18)
        whole.setSpacing(10)
        whole.addWidget(FittingArea(body), 1)
        whole.addLayout(foot)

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
        note = QLabel(text)
        note.setObjectName("quiet")
        note.setWordWrap(True)
        note.setMinimumHeight(note.sizeHint().height())
        self.form.addRow(note)
        return note
