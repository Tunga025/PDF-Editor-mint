"""Lets the person say which pages something applies to."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QRadioButton, QVBoxLayout, QWidget

from .document import parse_ranges


class PageScope(QWidget):
    """Every page, the page in view, the marked pages, or typed page numbers."""
    changed = Signal()

    def __init__(self, page_count, current, marked=(), every_page=True):
        super().__init__()
        self.page_count, self.current_page, self.marked_pages = page_count, current, list(marked)
        self.every = QRadioButton(f"ทุกหน้า ({page_count} หน้า)")
        self.this = QRadioButton(f"หน้าที่กำลังดู (หน้า {current + 1})")
        self.marked = QRadioButton(f"หน้าที่เลือกไว้ ({len(self.marked_pages)} หน้า)")
        self.some = QRadioButton("ระบุหน้า")
        self.ranges = QLineEdit()
        self.ranges.setPlaceholderText("เช่น 1-3, 5")
        self.ranges.setMinimumHeight(30)
        self.every.setVisible(every_page)
        self.marked.setVisible(len(self.marked_pages) > 1)
        self._default(every_page).setChecked(True)
        self.ranges.textEdited.connect(self._ranges_typed)
        self.some.toggled.connect(lambda on: on and self.ranges.setFocus())
        typed = QHBoxLayout()
        typed.addWidget(self.some)
        typed.addWidget(self.ranges, 1)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        for button in (self.every, self.this, self.marked):
            column.addWidget(button)
            button.toggled.connect(self.changed)
        column.addLayout(typed)

    def _default(self, every_page):
        if len(self.marked_pages) > 1:
            return self.marked
        return self.every if every_page else self.this

    def _ranges_typed(self):
        self.some.setChecked(True)
        self.changed.emit()

    def pages(self) -> list[int]:
        """The chosen page numbers, from 0. Raises ValueError when the typed ones make no sense."""
        if self.every.isChecked():
            return list(range(self.page_count))
        if self.this.isChecked():
            return [self.current_page]
        if self.marked.isChecked():
            return list(self.marked_pages)
        return parse_ranges(self.ranges.text() or "?", self.page_count)

    def problem(self) -> str | None:
        try:
            self.pages()
        except ValueError:
            return f"เลขหน้าไม่ถูกต้อง เอกสารนี้มี {self.page_count} หน้า พิมพ์ได้ เช่น 1-3, 5"
        return None
