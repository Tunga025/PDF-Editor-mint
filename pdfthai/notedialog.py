"""Writing a note."""
from PySide6.QtWidgets import QPlainTextEdit

from .language import tr
from .tooldialog import ToolDialog


class NoteDialog(ToolDialog):
    def __init__(self, parent, text=""):
        super().__init__(parent, tr("แก้โน้ต") if text else tr("เพิ่มโน้ต"), tr("เก็บโน้ต"),
                         tr("คนที่เปิดไฟล์จะเห็นโน้ตนี้เมื่อชี้ที่รูปโน้ตบนหน้า"), "note")
        self.box = QPlainTextEdit(text)
        self.box.setAccessibleName(tr("ข้อความในโน้ต"))
        self.box.setPlaceholderText(tr("พิมพ์โน้ตที่นี่"))
        self.box.setTabChangesFocus(True)
        self.box.setMinimumSize(380, 130)
        self.form.addRow(self.box)

    def text(self) -> str:
        return self.box.toPlainText().strip()

    def problem(self):
        return None if self.text() else tr("พิมพ์โน้ตก่อน")
