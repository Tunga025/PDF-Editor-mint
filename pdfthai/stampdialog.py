"""Choosing the look of a new watermark, with the page as it will be."""
from abc import abstractmethod

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QBoxLayout, QComboBox, QFileDialog, QFormLayout, QLabel, QPushButton, QSlider, QSpinBox,
                               QTabWidget, QVBoxLayout, QWidget)

from .language import ENGLISH_CODE, THAI, current_language, tr
from .messages import PICTURE_FILTER
from .pagescope import PageScope
from .settings import last_folder, remember_folder
from .stamps import Once, PictureStamp, Repeated, Stamp, TextStamp, picture_bytes
from .tooldialog import ToolDialog

_THAI_WORDS, _ENGLISH_WORDS = ("สำเนา", "ร่าง", "ลับ", "ห้ามเผยแพร่"), ("COPY", "DRAFT", "CONFIDENTIAL")
WORDS = {THAI: _THAI_WORDS + _ENGLISH_WORDS, ENGLISH_CODE: _ENGLISH_WORDS + _THAI_WORDS}
COLORS = (("เทา", (0.45, 0.45, 0.45)), ("แดง", (0.8, 0.1, 0.1)), ("น้ำเงิน", (0.17, 0.25, 0.68)))
LAYOUTS = (("เล็ก ซ้ำทั่วทั้งหน้า", Repeated()), ("ใหญ่ อันเดียวกลางหน้า", Once()))
WIDTH, HEIGHT = 300, 420
SIDE_BY_SIDE = 720


class StampSource(QWidget):
    """One kind of watermark: it builds the stamp from its own fields and the common options."""
    changed = Signal()

    @abstractmethod
    def stamp(self, **options) -> Stamp:
        """The watermark to draw."""

    @abstractmethod
    def problem(self) -> str | None:
        """What is missing, in words for the person."""


class _WordsBox(QComboBox):
    """The common words to choose from, or words of one's own."""
    entered = Signal()

    def __init__(self):
        super().__init__()
        self.setEditable(True)
        self.setCompleter(None)  # it would add letters to the words that the person types

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.entered.emit()
            return
        super().keyPressEvent(event)


class WordsSource(StampSource):
    def __init__(self, catalogue):
        super().__init__()
        self._catalogue = catalogue
        self.words, self.color = _WordsBox(), QComboBox()
        self.words.addItems(WORDS[current_language()])
        self.words.lineEdit().setClearButtonEnabled(True)
        self.words.lineEdit().setPlaceholderText(tr("พิมพ์ข้อความของคุณ"))
        for title, rgb in COLORS:
            self.color.addItem(tr(title), rgb)
        for box in (self.words, self.color):
            box.setMinimumHeight(30)
        self.words.currentTextChanged.connect(self.changed)
        self.color.currentIndexChanged.connect(self.changed)
        form = QFormLayout(self)
        form.addRow(tr("พิมพ์ข้อความ"), self.words)
        hint = QLabel(tr("พิมพ์คำอะไรก็ได้ หรือกดลูกศรเลือกคำที่ใช้บ่อย"))
        hint.setObjectName("small")
        hint.setMinimumHeight(26)
        form.addRow("", hint)
        form.addRow(tr("สี"), self.color)

    def stamp(self, **options):
        return TextStamp(catalogue=self._catalogue, text=self.words.currentText().strip(), color=self.color.currentData(),
                         **options)

    def problem(self):
        stamp = self.stamp()
        if not stamp.text:
            return tr("พิมพ์ข้อความลายน้ำก่อน")
        lacking = stamp.lacking()
        return tr("ไม่มีฟอนต์ในเครื่องที่แสดง {} ได้ ลบตัวนี้ออกก่อน", ' '.join(lacking[:8])) if lacking else None


class PictureSource(StampSource):
    def __init__(self):
        super().__init__()
        self._picture = None
        choose = QPushButton(tr("เลือกรูป…"))
        choose.setAutoDefault(False)
        choose.clicked.connect(self._choose)
        self._name = QLabel(tr("ยังไม่ได้เลือกรูป"))
        self._name.setWordWrap(True)
        column = QVBoxLayout(self)
        column.addWidget(choose, 0, Qt.AlignmentFlag.AlignLeft)
        column.addWidget(self._name)
        column.addStretch()

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("เลือกรูปลายน้ำ"), last_folder(), tr(PICTURE_FILTER))
        if path:
            self.load(path)

    def load(self, path):
        try:
            self._picture = picture_bytes(path)
            self._name.setText(path)
            remember_folder(path)
        except Exception:  # MuPDF has many kinds of errors for broken pictures
            self._picture = None
            self._name.setText(tr("เปิดรูปนี้ไม่ได้ ลองใช้ไฟล์ PNG หรือ JPG"))
        self.changed.emit()

    def stamp(self, **options):
        return PictureStamp(picture=self._picture, **options)

    def problem(self):
        return None if self._picture else tr("เลือกรูปลายน้ำก่อน")


class StampDialog(ToolDialog):
    def __init__(self, parent, document, current, marked):
        super().__init__(parent, tr("ใส่ลายน้ำ"), tr("ใส่ลายน้ำ"),
                         tr("พิมพ์ข้อความหรือเลือกรูป ที่จะใส่จาง ๆ บนหน้าเอกสาร ภาพด้านขวาคือผลที่จะได้"), "stamp")
        self._document, self._current = document, current
        self.words, self.from_picture = WordsSource(document.cat), PictureSource()
        self.sources = QTabWidget()
        self.sources.addTab(self.words, tr("ใส่ข้อความ"))
        self.sources.addTab(self.from_picture, tr("ใส่รูปหรือโลโก้"))
        self.size_slider, self.opacity = self._slider(15, 100, 70), self._slider(5, 100, 25)
        self.angle = QSpinBox()
        self.angle.setRange(-90, 90)
        self.angle.setValue(45)
        self.angle.setSuffix("°")
        self.layout_box = QComboBox()
        for title, layout in LAYOUTS:
            self.layout_box.addItem(tr(title), layout)
        self.layer = QComboBox()
        self.layer.addItems([tr("ทับบนเนื้อหา"), tr("อยู่หลังเนื้อหา")])
        for box in (self.angle, self.layer, self.layout_box):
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
                       self.size_slider.valueChanged, self.opacity.valueChanged, self.layer.currentIndexChanged, self.layout_box.currentIndexChanged):
            signal.connect(lambda *_: self._wait.start())
        self.refresh()
        self.words.words.entered.connect(self.go.click)
        self.words.words.setFocus()
        self.words.words.lineEdit().selectAll()  # so that typing replaces the example

    @staticmethod
    def _slider(lowest, highest, value):
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(lowest, highest)
        slider.setValue(value)
        return slider

    def _arrange(self):
        self.form.addRow(self.sources)
        self.form.addRow(tr("รูปแบบ"), self.layout_box)
        self.form.addRow(tr("ขนาด"), self.size_slider)
        self.form.addRow(tr("ความเข้ม"), self.opacity)
        self.form.addRow(tr("มุมเอียง"), self.angle)
        self.form.addRow(tr("ตำแหน่ง"), self.layer)
        self.form.addRow(tr("หน้า"), self.scope)
        self.add_note(tr("ไฟล์สแกนให้เลือก ทับบนเนื้อหา\n"
                         "เพราะภาพสแกนจะบังลายน้ำที่อยู่ข้างหลัง"))
        self.column.removeItem(self.form)
        self._both = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._both.setSpacing(22)
        self._both.addLayout(self.form, 1)
        self._both.addWidget(self._preview, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.column.insertLayout(0, self._both)

    def resizeEvent(self, event):
        """In a narrow window the page goes below the options."""
        super().resizeEvent(event)
        wide = self.width() >= SIDE_BY_SIDE
        self._both.setDirection(QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom)

    def sizeHint(self):
        return super().sizeHint().expandedTo(QSize(780, 0))

    def _source(self) -> StampSource:
        return self.sources.currentWidget()

    def stamp(self) -> Stamp:
        return self._source().stamp(share=self.size_slider.value() / 100, angle=float(self.angle.value()),
                                    opacity=self.opacity.value() / 100, layout=LAYOUTS[self.layout_box.currentIndex()][1])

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
