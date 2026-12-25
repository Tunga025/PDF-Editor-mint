"""The frame that the windows of all tools share."""
from abc import abstractmethod

from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout

from .messages import NAME


class ToolDialog(QDialog):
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
        self.go, stop = QPushButton(go_text), QPushButton("ยกเลิก")
        self.go.setDefault(True)
        self.go.clicked.connect(self.accept)
        stop.clicked.connect(self.reject)
        foot = QHBoxLayout()
        foot.addStretch()
        foot.addWidget(stop)
        foot.addWidget(self.go)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(20, 18, 20, 18)
        self.column.setSpacing(14)
        self.column.addWidget(heading)
        self.column.addWidget(about)
        self.column.addLayout(self.form)
        self.column.addLayout(foot)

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
