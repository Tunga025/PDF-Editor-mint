"""Asking for the password that a file gets."""
from PySide6.QtCore import QSize
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLineEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget

from .icons import icon
from .language import tr
from .parts import Glyph, label
from .protection import LONGEST_PASSWORD, Protection, strength
from .theme import DEEP, FAINT, GREEN, ORANGE, px
from .tooldialog import ToolDialog

WORDS = ((0.4, "รหัสนี้เดาง่าย ลองให้ยาวขึ้น"), (0.8, "รหัสนี้เดายากพอใช้"), (1.1, "รหัสนี้เดายากมาก"))


class SecretBox(QLineEdit):
    """A box for a password, with an eye that shows what was typed."""

    def __init__(self, name):
        super().__init__()
        self.setObjectName("secret")
        self.setAccessibleName(name)
        self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setMaxLength(LONGEST_PASSWORD)
        self.setMinimumHeight(px(48))
        self.eye = QAction(icon("eye", FAINT), tr("แสดงรหัสผ่าน"), self)
        self.eye.setCheckable(True)
        self.eye.toggled.connect(self._show_or_hide)
        self.addAction(self.eye, QLineEdit.ActionPosition.TrailingPosition)

    def _show_or_hide(self, shown):
        self.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)


class PasswordDialog(ToolDialog):
    def __init__(self, parent):
        super().__init__(parent, tr("ตั้งรหัสผ่าน"), tr("ตั้งรหัสผ่าน"), tr("ทุกคนต้องใส่รหัสนี้ก่อนเปิดไฟล์"), "lock")
        self.password, self.again = SecretBox(tr("รหัสผ่าน")), SecretBox(tr("พิมพ์รหัสอีกครั้ง"))
        self._bar = QProgressBar()
        self._bar.setObjectName("strength")
        self._bar.setRange(0, 100)
        self._bar.setTextVisible(False)
        self._strength, self._same = label("", "warm"), label("", "good")
        for box in (self.password, self.again):
            box.textChanged.connect(self._show_state)
        verdicts = QHBoxLayout()
        verdicts.addWidget(self._strength, 1)
        self._check = Glyph("check", GREEN, 18)
        verdicts.addWidget(self._check)
        verdicts.addWidget(self._same)
        self.column.setSpacing(px(7))
        for title, box in ((tr("รหัสผ่าน"), self.password), (tr("พิมพ์รหัสอีกครั้ง"), self.again)):
            self.column.addWidget(label(title, "cardText"))
            self.column.addWidget(box)
            self.column.addSpacing(px(6))
        self.column.addWidget(self._bar)
        self.column.addLayout(verdicts)
        self.column.addWidget(self._warning())
        self._add_limits()
        self.column.addWidget(label(tr("จะบันทึกเป็นไฟล์ใหม่ที่มีรหัส ไฟล์เดิมไม่เปลี่ยน"), "quiet", True))
        self._show_state()
        self.password.setFocus()

    @staticmethod
    def _warning():
        note = QFrame()
        note.setObjectName("cream")
        row = QHBoxLayout(note)
        row.setContentsMargins(px(16), px(11), px(12), px(11))
        row.setSpacing(px(10))
        row.addWidget(Glyph("lock", DEEP, 18))
        row.addWidget(label(tr("ถ้าลืมรหัสจะเปิดไฟล์นี้ไม่ได้ ควรจดเก็บไว้"), "", True), 1)
        return note

    def _add_limits(self):
        """What people who know the password may do. Few need this, so it opens on demand."""
        self.may_print, self.may_copy, self.may_edit = (QCheckBox(words) for words in (tr("พิมพ์"), tr("คัดลอกข้อความ"), tr("แก้ไข")))
        limits = QWidget()
        inside = QVBoxLayout(limits)
        inside.setContentsMargins(px(4), 0, 0, px(4))
        inside.addWidget(label(tr("ผู้ที่เปิดไฟล์ทำได้"), "cardText"))
        for box in (self.may_print, self.may_copy, self.may_edit):
            box.setChecked(True)
            inside.addWidget(box)
        limits.hide()
        self.more = QPushButton(icon("chevr", ORANGE, ORANGE), tr("เลือกว่าให้ทำอะไรกับไฟล์ได้บ้าง"))
        self.more.setObjectName("link")
        self.more.setIconSize(QSize(px(14), px(14)))
        self.more.setAutoDefault(False)
        self.more.setCheckable(True)
        self.more.toggled.connect(lambda shown: self._show_limits(limits, shown))
        row = QHBoxLayout()
        row.addWidget(self.more)
        row.addStretch()
        self.column.addLayout(row)
        self.column.addWidget(limits)

    def _show_limits(self, limits, shown):
        limits.setVisible(shown)
        self.more.setIcon(icon("chev" if shown else "chevr", ORANGE, ORANGE))
        self._fit()

    def _show_state(self, *_):
        typed, repeated = self.password.text(), self.again.text()
        share = strength(typed)
        self._bar.setValue(round(100 * share))
        self._strength.setText(tr(next(words for limit, words in WORDS if share < limit)) if typed else "")
        same = bool(typed) and typed == repeated
        self._same.setText(tr("รหัสตรงกัน") if same else "")
        self._check.setVisible(same)

    def protection(self) -> Protection:
        return Protection(self.password.text(), self.may_print.isChecked(), self.may_copy.isChecked(), self.may_edit.isChecked())

    def problem(self):
        if self.password.text() != self.again.text():
            return tr("รหัสผ่านสองช่องไม่ตรงกัน")
        return self.protection().problem()
