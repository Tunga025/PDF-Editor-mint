"""The settings, each in a card of its own."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QMessageBox, QPushButton, QVBoxLayout, QWidget

from . import CONTACT_EMAIL, LABEL, savedsignatures, settings, support
from . import readinglanguages as languages
from .aboutwindow import PrivacyWindow
from .fontbox import FontBox
from .language import LANGUAGES, current_language, tr
from .messages import MAKER, NAME
from .parts import Choice, Toggle, label
from .theme import LARGE, LARGEST, NORMAL, px
from .writer import Run

NARROW = 620    # below this width a control stands under its words


class SettingRow(QWidget):
    """What a setting is for at the left, and its control at the right, or below where that is too narrow."""

    def __init__(self, title, about, control):
        super().__init__()
        words = QVBoxLayout()
        words.setSpacing(px(2))
        words.addWidget(label(title, "cardTitle", wraps=True))
        if about:
            words.addWidget(label(about, "rowText", wraps=True))
        self._line = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._line.setContentsMargins(0, 0, 0, 0)
        self._line.setSpacing(px(12))
        self._line.addLayout(words, 1)
        self._line.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        direction = QBoxLayout.Direction
        self._line.setDirection(direction.LeftToRight if self.width() >= px(NARROW) else direction.TopToBottom)


def _card(*parts, name="card") -> QFrame:
    card = QFrame()
    card.setObjectName(name)
    column = QVBoxLayout(card)
    column.setContentsMargins(px(26), px(18), px(26), px(18))
    column.setSpacing(px(14))
    for part in parts:
        column.addLayout(part) if isinstance(part, QHBoxLayout) else column.addWidget(part)
    return card


def _button(words, work, name="") -> QPushButton:
    button = QPushButton(words)
    button.setObjectName(name)
    button.clicked.connect(lambda *_: work())
    return button


class SettingsPage(QWidget):
    languageWanted, textSizeWanted = Signal(str), Signal(str)
    fontChanged, readingWanted, signaturesRemoved, newsWanted = Signal(), Signal(), Signal(), Signal()
    supportWanted = Signal()

    def __init__(self, families, sample):
        """families and sample are for the box to choose a font."""
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(px(14))
        column.addWidget(label(tr("การตั้งค่า"), "pageTitle"))
        for card in (self._language(), self._text_size(), self._font(families, sample), self._reading(), self._privacy(), self._about()):
            column.addWidget(card)
        if support.is_ready():
            column.addWidget(self._support())
        column.addStretch()

    def _language(self):
        title = tr("ภาษาของโปรแกรม")
        choice = Choice(tuple(LANGUAGES.items()), current_language(), title)
        choice.chosen.connect(self.languageWanted.emit)
        return _card(SettingRow(title, tr("ภาษาที่ใช้ในเมนูและปุ่มต่าง ๆ"), choice))

    def _text_size(self):
        title = tr("ขนาดตัวหนังสือ")
        sizes = ((NORMAL, tr("ปกติ")), (LARGE, tr("ใหญ่")), (LARGEST, tr("ใหญ่มาก")))
        choice = Choice(sizes, settings.saved_text_size(LARGE), title)
        choice.chosen.connect(self.textSizeWanted.emit)
        return _card(SettingRow(title, tr("ทำให้เมนูและปุ่มใหญ่ขึ้น อ่านง่ายขึ้น"), choice))

    def _font(self, families, sample):
        self.font_box = FontBox(families, sample)
        self.font_box.show_family(settings.default_font(Run("").family))
        self.font_box.setFixedSize(px(260), px(38))
        self.font_box.textActivated.connect(self._choose_font)
        return _card(SettingRow(tr("ฟอนต์ตั้งต้น"), tr("ฟอนต์ที่ใช้เมื่อพิมพ์ข้อความใหม่ลงในไฟล์"), self.font_box))

    def _choose_font(self, family):
        settings.remember_default_font(family)
        self.fontChanged.emit()

    def _reading(self):
        names = ", ".join(languages.name(code) for code in languages.chosen())
        button = _button(tr("เลือกภาษา"), self.readingWanted.emit)
        return _card(SettingRow(tr("ภาษาที่อ่านจากภาพ"), tr("ใช้กับไฟล์สแกน ตอนนี้อ่าน: {}", names), button))

    def _privacy(self):
        title = tr("จำรายการไฟล์ที่เปิดล่าสุด")
        toggle = Toggle(settings.remembers_files(), title)
        toggle.toggled.connect(settings.choose_to_remember_files)
        row = QHBoxLayout()
        row.setSpacing(px(12))
        row.addWidget(label(title, "rowTitle"), 1)
        row.addWidget(toggle)
        self.clear_files = _button(tr("ล้างรายการไฟล์ล่าสุด"), self._clear_files)
        self.clear_signatures = _button(tr("ลบลายเซ็นที่บันทึกไว้"), self._clear_signatures)
        self._done = label("", "good")
        self._done.hide()
        policy = _button(tr("อ่านนโยบายความเป็นส่วนตัว"), lambda: PrivacyWindow(self.window()).exec(), "link")
        buttons = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        holder = _Wrapping(buttons, (self.clear_files, self.clear_signatures, policy))
        about = label(tr("ไฟล์ ลายเซ็น และรายการไฟล์ล่าสุดเก็บไว้ในเครื่องนี้เท่านั้น"), "rowText", wraps=True)
        return _card(label(tr("ความเป็นส่วนตัว"), "cardTitle"), about, row, holder, self._done)

    def _tell(self, words):
        self._done.setText(words)
        self._done.show()

    def _clear_files(self):
        settings.forget_files()
        self._tell(tr("ล้างรายการแล้ว ไฟล์ของคุณยังอยู่ที่เดิม"))

    def _clear_signatures(self):
        saved = savedsignatures.every_one()
        if not saved:
            self._tell(tr("ไม่มีลายเซ็นที่บันทึกไว้"))
            return
        buttons = QMessageBox.StandardButton
        answer = QMessageBox.question(self, NAME, tr("ลบลายเซ็นที่บันทึกไว้ทั้งหมด {} แบบไหม ลบแล้วเอาคืนไม่ได้", len(saved)),
                                      buttons.Yes | buttons.No, buttons.No)
        if answer == buttons.Yes:
            for signature in saved:
                savedsignatures.forget(signature)
            self.signaturesRemoved.emit()
            self._tell(tr("ลบลายเซ็นที่บันทึกไว้แล้ว"))

    def _about(self):
        news = _button(tr("ดูว่ามีอะไรใหม่"), self.newsWanted.emit)
        words = tr("สำหรับ Windows และ Mac") + "\n" + tr("จัดทำโดย {}", MAKER)
        return _card(SettingRow(f"{NAME} {LABEL}", words, news), self._contact(), name="cream")

    @staticmethod
    def _contact() -> SettingRow:
        """Copying works for everyone; opening a mail program doesn't."""
        copy = QPushButton(tr("คัดลอกอีเมล"))

        def copy_address():
            QGuiApplication.clipboard().setText(CONTACT_EMAIL)
            copy.setText(tr("คัดลอกแล้ว"))

        copy.clicked.connect(copy_address)
        return SettingRow(tr("ติดต่อ"), CONTACT_EMAIL, copy)

    def _support(self):
        ways = _button(tr("ดูวิธีสนับสนุน"), self.supportWanted.emit)
        return _card(SettingRow(tr("สนับสนุนผู้พัฒนา"), tr("โปรแกรมใช้ฟรีทุกเครื่องมือ"), ways))


class _Wrapping(QWidget):
    """Buttons side by side, or below one another in a narrow window."""

    def __init__(self, row, buttons):
        super().__init__()
        self._row, self._buttons = row, buttons
        self.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(px(10))
        for button in buttons:
            row.addWidget(button)
        row.addStretch()

    def minimumSizeHint(self):
        return max((button.sizeHint() for button in self._buttons), key=lambda size: size.width())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        needed = sum(button.sizeHint().width() for button in self._buttons) + px(20)
        direction = QBoxLayout.Direction
        self._row.setDirection(direction.LeftToRight if self.width() >= needed else direction.TopToBottom)
