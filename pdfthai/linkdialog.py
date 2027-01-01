"""Asking where a link leads: to a web address or to a page."""
from PySide6.QtWidgets import QLineEdit, QRadioButton, QSpinBox

from .language import tr
from .tooldialog import ToolDialog

KNOWN_STARTS = ("http://", "https://", "mailto:", "tel:")


class LinkDialog(ToolDialog):
    def __init__(self, parent, page_count):
        super().__init__(parent, tr("เพิ่มลิงก์"), tr("เพิ่มลิงก์"), tr("เมื่อคลิกในกรอบนี้ จะเปิดเว็บไซต์หรือไปที่หน้าที่เลือก"), "link")
        self.to_web, self.to_page = QRadioButton(tr("เว็บไซต์หรืออีเมล")), QRadioButton(tr("ไปหน้า"))
        self.address, self.page = QLineEdit(), QSpinBox()
        self.address.setPlaceholderText(tr("เช่น www.example.com"))
        self.page.setRange(1, page_count)
        self.to_web.setChecked(True)
        self.address.textEdited.connect(lambda *_: self.to_web.setChecked(True))
        self.page.valueChanged.connect(lambda *_: self.to_page.setChecked(True))
        for box in (self.address, self.page, self.to_web, self.to_page):
            box.setMinimumHeight(34)
        self.form.addRow(self.to_web, self.address)
        self.form.addRow(self.to_page, self.page)
        self.address.setFocus()

    def target(self) -> str | int:
        """A whole address, or the number of a page from 0."""
        if self.to_page.isChecked():
            return self.page.value() - 1
        words = self.address.text().strip()
        if words.lower().startswith(KNOWN_STARTS):
            return words
        return f"mailto:{words}" if "@" in words and "/" not in words else f"https://{words}"

    def problem(self):
        words = self.address.text().strip()
        if self.to_web.isChecked() and (" " in words or "." not in words and not words.lower().startswith(KNOWN_STARTS)):
            return tr("พิมพ์ที่อยู่เว็บไซต์หรืออีเมลก่อน เช่น www.example.com")
        return None
