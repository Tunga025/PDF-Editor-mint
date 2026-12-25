"""Choosing the look of a new watermark, with the page as it will be."""
from abc import abstractmethod

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QSpinBox,
                               QTabWidget, QVBoxLayout, QWidget)

from .messages import PICTURE_FILTER
from .pagescope import PageScope
from .settings import last_folder, remember_folder
from .stamps import PictureStamp, Stamp, TextStamp, picture_bytes
from .tooldialog import ToolDialog

WORDS = ("สำเนา", "ร่าง", "ลับ", "ห้ามเผยแพร่", "COPY", "DRAFT", "CONFIDENTIAL")
COLORS = (("เทา", (0.45, 0.45, 0.45)), ("แดง", (0.8, 0.1, 0.1)), ("น้ำเงิน", (0.17, 0.25, 0.68)))
WIDTH, HEIGHT = 300, 420


class StampSource(QWidget):
    """One kind of watermark: it builds the stamp from its own fields and the common options."""
    changed = Signal()

    @abstractmethod
    def stamp(self, **options) -> Stamp:
        """The watermark to draw."""

    @abstractmethod
    def problem(self) -> str | None:
        """What is missing, in words for the person."""


class WordsSource(StampSource):
    def __init__(self, catalogue):
        super().__init__()
        self._catalogue = catalogue
        self.words, self.color = QComboBox(), QComboBox()
        self.words.setEditable(True)
        self.words.addItems(WORDS)
        for title, rgb in COLORS:
            self.color.addItem(title, rgb)
        for box in (self.words, self.color):
            box.setMinimumHeight(30)
        self.words.currentTextChanged.connect(self.changed)
        self.color.currentIndexChanged.connect(self.changed)
        form = QFormLayout(self)
        form.addRow("ข้อความ", self.words)
        form.addRow("สี", self.color)

    def stamp(self, **options):
        return TextStamp(catalogue=self._catalogue, text=self.words.currentText().strip(), color=self.color.currentData(),
                         **options)

    def problem(self):
        return None if self.words.currentText().strip() else "พิมพ์ข้อความลายน้ำก่อน"


class PictureSource(StampSource):
    def __init__(self):
        super().__init__()
        self._picture = None
        choose = QPushButton("เลือกรูป…")
        choose.setAutoDefault(False)
        choose.clicked.connect(self._choose)
        self._name = QLabel("ยังไม่ได้เลือกรูป")
        self._name.setWordWrap(True)
        column = QVBoxLayout(self)
        column.addWidget(choose, 0, Qt.AlignmentFlag.AlignLeft)
        column.addWidget(self._name)
        column.addStretch()

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "เลือกรูปลายน้ำ", last_folder(), PICTURE_FILTER)
        if path:
            self.load(path)

    def load(self, path):
        try:
            self._picture = picture_bytes(path)
            self._name.setText(path)
            remember_folder(path)
        except Exception:  # MuPDF has many kinds of errors for broken pictures
            self._picture = None
            self._name.setText("เปิดรูปนี้ไม่ได้ ลองใช้ไฟล์ PNG หรือ JPG")
        self.changed.emit()

    def stamp(self, **options):
        return PictureStamp(picture=self._picture, **options)

    def problem(self):
        return None if self._picture else "เลือกรูปลายน้ำก่อน"


class StampDialog(ToolDialog):
    def __init__(self, parent, document, current, marked):
        super().__init__(parent, "ใส่ลายน้ำ", "ใส่ลายน้ำ")
        self.setMinimumWidth(780)
        self._document, self._current = document, current
        self.words, self.from_picture = WordsSource(document.cat), PictureSource()
        self.sources = QTabWidget()
        self.sources.addTab(self.words, "ข้อความ")
        self.sources.addTab(self.from_picture, "รูปภาพ")
        self.size_slider, self.opacity = self._slider(15, 100, 70), self._slider(5, 100, 25)
        self.angle = QSpinBox()
        self.angle.setRange(-90, 90)
        self.angle.setValue(45)
        self.angle.setSuffix("°")
        self.layer = QComboBox()
        self.layer.addItems(["ทับบนเนื้อหา", "อยู่หลังเนื้อหา"])
        for box in (self.angle, self.layer):
            box.setMinimumHeight(30)
        self.scope = PageScope(document.page_count, current, marked)
        self._preview = QLabel()
        self._preview.setObjectName("sheet")
        self._preview.setFixedSize(WIDTH, HEIGHT)
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._arrange()
        self._wait = QTimer(self, singleShot=True, interval=120)
        self._wait.timeout.connect(self.refresh)
        for signal in (self.words.changed, self.from_picture.changed, self.sources.currentChanged, self.angle.valueChanged,
                       self.size_slider.valueChanged, self.opacity.valueChanged, self.layer.currentIndexChanged):
            signal.connect(lambda *_: self._wait.start())
        self.refresh()

    @staticmethod
    def _slider(lowest, highest, value):
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(lowest, highest)
        slider.setValue(value)
        return slider

    def _arrange(self):
        self.form.addRow(self.sources)
        self.form.addRow("ขนาด", self.size_slider)
        self.form.addRow("ความเข้ม", self.opacity)
        self.form.addRow("มุมเอียง", self.angle)
        self.form.addRow("ตำแหน่ง", self.layer)
        self.form.addRow("หน้า", self.scope)
        self.add_note("ไฟล์สแกนให้เลือก ทับบนเนื้อหา เพราะภาพสแกนจะบังลายน้ำที่อยู่ข้างหลัง")
        self.column.removeItem(self.form)
        both = QHBoxLayout()
        both.setSpacing(22)
        both.addLayout(self.form, 1)
        both.addWidget(self._preview, 0, Qt.AlignmentFlag.AlignTop)
        self.column.insertLayout(1, both)

    def _source(self) -> StampSource:
        return self.sources.currentWidget()

    def stamp(self) -> Stamp:
        return self._source().stamp(share=self.size_slider.value() / 100, angle=float(self.angle.value()),
                                    opacity=self.opacity.value() / 100)

    def is_behind(self) -> bool:
        return self.layer.currentIndex() == 1

    def problem(self):
        return self._source().problem() or self.scope.problem()

    def refresh(self):
        """Draw the page in view with the watermark on a copy of it."""
        with self._document.single_page(self._current) as sheet:
            if not self._source().problem():
                sheet.add_watermark(self.stamp(), [0], self.is_behind())
            page, ratio = sheet.doc[0], self.devicePixelRatioF()
            dpi = 72 * ratio * min(WIDTH / page.rect.width, HEIGHT / page.rect.height)
            pix = page.get_pixmap(dpi=max(1, int(dpi)), alpha=False)
            image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
        shown = QPixmap.fromImage(image)
        shown.setDevicePixelRatio(ratio)
        self._preview.setPixmap(shown)
