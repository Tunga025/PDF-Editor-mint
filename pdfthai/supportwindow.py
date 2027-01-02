"""The window for supporting the maker. It opens only when the person asks for it."""
import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from . import support
from .language import tr
from .messages import show_error
from .parts import label
from .settings import last_folder
from .theme import px
from .tooldialog import ToolDialog

QR_SIDE, WORDS_WIDTH = 220, 290
INVITATION = ("หากคุณชอบแอปนี้ และอยากเป็นกำลังใจให้เราพัฒนาต่อ "
              "สามารถสแกน QR Code ผ่านแอปธนาคารได้ตามสะดวกเลยครับ")
THANKS = "ไม่ว่าจะสนับสนุนมากหรือน้อย ทุกกำลังใจมีความหมาย ขอบคุณมากนะครับ"


class SupportWindow(ToolDialog):
    def __init__(self, parent):
        super().__init__(parent, tr("สนับสนุนผู้พัฒนา"), tr("ปิด"), "", "heart")
        self.stop.hide()
        row = QHBoxLayout()
        row.setSpacing(px(28))
        row.addWidget(self._qr_card(), 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(self._words())
        self.column.addLayout(row)

    def problem(self):
        return None

    @staticmethod
    def _qr_card() -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        column = QVBoxLayout(card)
        column.setContentsMargins(px(18), px(12), px(18), px(12))
        picture = QLabel()
        ratio = picture.devicePixelRatioF()
        side = round(px(QR_SIDE) * ratio)
        code = QPixmap(str(support.QR_PICTURE)).scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                                                       Qt.TransformationMode.SmoothTransformation)
        code.setDevicePixelRatio(ratio)
        picture.setPixmap(code)
        picture.setAccessibleName(tr("QR พร้อมเพย์"))
        for part in (label(tr("พร้อมเพย์"), "cardTitle"), picture, label(tr(support.ACCOUNT_NAME), "rowTitle")):
            column.addWidget(part, 0, Qt.AlignmentFlag.AlignHCenter)
        return card

    def _words(self) -> QVBoxLayout:
        words = QVBoxLayout()
        words.setSpacing(px(14))
        for paragraph in (INVITATION, THANKS):
            words.addWidget(self._line(tr(paragraph)))
        words.addWidget(self._button(tr("บันทึกรูป QR"), self._save_code), 0, Qt.AlignmentFlag.AlignLeft)
        words.addStretch()
        return words

    @staticmethod
    def _line(text) -> QLabel:
        line = label(text, wraps=True)
        line.setMinimumWidth(px(WORDS_WIDTH))
        return line

    @staticmethod
    def _button(words, work) -> QPushButton:
        button = QPushButton(words)
        button.setAutoDefault(False)
        button.clicked.connect(lambda *_: work())
        return button

    def _save_code(self):
        start = Path(last_folder()) / support.QR_PICTURE.name
        path, _ = QFileDialog.getSaveFileName(self, tr("บันทึกรูป QR"), str(start), "PNG (*.png)")
        if not path:
            return
        try:
            shutil.copyfile(support.QR_PICTURE, path)
        except OSError as error:
            show_error(self, tr("บันทึกรูป QR ไม่สำเร็จ"), error)
