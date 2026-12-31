"""Choosing the languages in which letters are read from pictures."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit, QListWidget, QListWidgetItem

from . import readinglanguages as languages
from .language import tr
from .messages import show_error
from .settings import remember_reading_languages
from .tooldialog import ToolDialog
from .waiting import wait_with_progress

MEGABYTE = 1_000_000
MANY = 4


class LanguagesDialog(ToolDialog):
    def __init__(self, parent):
        super().__init__(parent, tr("ภาษาที่อ่านจากภาพ"), tr("ใช้ภาษาที่เลือก"),
                         tr("เลือกภาษาที่มีในไฟล์สแกนหรือรูปภาพ เพื่อให้คลิกแก้ไขตัวอักษรในภาพได้\n"
                            "ภาษาไทยและอังกฤษมีในโปรแกรมแล้ว ภาษาอื่นจะดาวน์โหลดเมื่อเลือกใช้ครั้งแรก"), "language")
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("ค้นหาภาษา"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._show_matching)
        self.list = QListWidget()
        self.list.setMinimumHeight(240)
        self.list.itemChanged.connect(self._show_need)
        chosen = languages.chosen()
        for code in sorted(languages.every_code(), key=lambda code: code not in chosen):
            self.list.addItem(self._row(code, code in chosen))
        self.form.addRow(self.search)
        self.form.addRow(self.list)
        self.need = self.add_note(" ")
        self._show_need()

    @staticmethod
    def _row(code, chosen) -> QListWidgetItem:
        words = languages.name(code)
        if not languages.file_of(code):
            words += "  " + tr("ดาวน์โหลด {} MB", _megabytes(languages.size(code)))
        row = QListWidgetItem(words)
        row.setData(Qt.ItemDataRole.UserRole, code)
        row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
        row.setCheckState(Qt.CheckState.Checked if chosen else Qt.CheckState.Unchecked)
        return row

    def _rows(self):
        return [self.list.item(n) for n in range(self.list.count())]

    def codes(self) -> list[str]:
        """The languages with a mark."""
        return [row.data(Qt.ItemDataRole.UserRole) for row in self._rows() if row.checkState() == Qt.CheckState.Checked]

    def _show_matching(self, text):
        for row in self._rows():
            row.setHidden(not languages.is_meant(row.data(Qt.ItemDataRole.UserRole), text.strip()))

    def _show_need(self, *_):
        missing = [code for code in self.codes() if not languages.file_of(code)]
        words = tr("เลือกน้อยภาษาจะอ่านเร็วและแม่นกว่า") if len(self.codes()) >= MANY else ""
        if missing:
            words = tr("ต้องดาวน์โหลดเพิ่ม {} MB {}", _megabytes(sum(map(languages.size, missing))), words)
        self.need.setText(words.strip())

    def problem(self):
        return None if self.codes() else tr("เลือกอย่างน้อย 1 ภาษา")


def _megabytes(size) -> str:
    return f"{max(0.1, size / MEGABYTE):.1f}"


def choose_languages(window) -> bool:
    """Ask for the languages and fetch what is missing. True when the choice changed."""
    dialog = LanguagesDialog(window)
    if not dialog.exec():
        return False
    before, codes = languages.chosen(), dialog.codes()
    try:
        ready = all(_fetch(window, code) for code in codes if not languages.file_of(code))
    except Exception as error:  # whatever the network or the disk say
        show_error(window, tr("ดาวน์โหลดภาษาไม่สำเร็จ ตรวจดูว่าต่ออินเทอร์เน็ตอยู่ แล้วลองอีกครั้ง"), error)
        return False
    if ready:
        remember_reading_languages(codes)
    return languages.chosen() != before


def _fetch(window, code) -> bool:
    words = tr("กำลังดาวน์โหลดภาษา {}", languages.name(code))
    return bool(wait_with_progress(window, words, languages.size(code), lambda note: languages.fetch(code, note)))
