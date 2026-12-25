"""Shows which watermarks were found, and the page with and without them, before anything is removed."""
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QRadioButton, QVBoxLayout, QWidget

import pymupdf

from .fitting import FittedPicture, FittingArea, FittingDialog
from .language import tr
from .watermark import Mark, remove_from_page

WIDTH, HEIGHT = 300, 400


class WatermarkDialog(FittingDialog):
    def __init__(self, parent, document, marks, current):
        super().__init__(parent)
        self.setWindowTitle(tr("ลบลายน้ำ"))
        self.document, self.marks, self.current = document, marks, current
        self.shown = current if any(current in m.places for m in marks) else min(min(m.places) for m in marks)
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        head = QLabel(tr("พบสิ่งที่น่าจะเป็นลายน้ำ เลือกรายการที่ต้องการลบ"))
        head.setObjectName("heading")
        box.addWidget(head)
        self.checks = []
        for m in marks:
            c = QCheckBox(tr("{} ({} หน้า){}", m.label.replace('&', '&&'), len(m.places), '' if m.sure else tr(" ไม่แน่ใจ ดูตัวอย่างก่อน")))
            c.setChecked(m.sure)
            c.toggled.connect(self._refresh)
            self.checks.append(c)
            box.addWidget(c)
        largest = QSize(WIDTH, HEIGHT)
        self.before, self.after = FittedPicture(largest), FittedPicture(largest)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        for column, (title, picture) in enumerate(((tr("หน้า {} ตอนนี้ ส่วนที่จะลบเป็นสีแดง", self.shown + 1), self.before),
                                                   (tr("หลังลบ"), self.after))):
            name = QLabel(title)
            name.setObjectName("quiet")
            name.setWordWrap(True)
            picture.setObjectName("sheet")
            grid.addWidget(name, 0, column)
            grid.addWidget(picture, 1, column)
        box.addLayout(grid)
        self.every = QRadioButton(tr("ทุกหน้า"))
        self.this = QRadioButton(tr("เฉพาะหน้าที่กำลังดู (หน้า {})", current + 1))
        self.every.setChecked(True)
        self.this.toggled.connect(self._refresh)
        self.go = QPushButton(tr("ลบลายน้ำ"))
        self.go.setDefault(True)
        self.go.clicked.connect(self.accept)
        stop = QPushButton(tr("ยกเลิก"))
        stop.setAutoDefault(False)
        stop.clicked.connect(self.reject)
        scope, foot = QHBoxLayout(), QHBoxLayout()
        scope.addWidget(self.every)
        scope.addWidget(self.this)
        scope.addStretch()
        foot.addStretch()
        foot.addWidget(stop)
        foot.addWidget(self.go)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(18, 18, 18, 18)
        whole.setSpacing(10)
        whole.addWidget(FittingArea(body), 1)
        whole.addLayout(scope)
        whole.addLayout(foot)
        self._refresh()

    def chosen(self) -> list[Mark]:
        return [m for m, c in zip(self.marks, self.checks) if c.isChecked()]

    def pages(self) -> list[int]:
        """The pages that will change."""
        found = {p for m in self.chosen() for p in m.places}
        return sorted(found & {self.current} if self.this.isChecked() else found)

    def _refresh(self, *_):
        self.go.setEnabled(bool(self.pages()))
        self.this.setEnabled(any(self.current in m.places for m in self.marks))
        ratio = self.devicePixelRatioF()
        with pymupdf.open() as copy:
            copy.insert_pdf(self.document.doc, from_page=self.shown, to_page=self.shown)
            page = copy[0]
            scale = min(WIDTH / page.rect.width, HEIGHT / page.rect.height) * ratio
            zoom = pymupdf.Matrix(scale, scale)
            old = page.get_pixmap(matrix=zoom, alpha=False)
            marks = [Mark(m.kind, m.label, {0: m.places[self.shown]}) for m in self.chosen() if self.shown in m.places]
            if marks:
                rotation = page.rotation
                page.set_rotation(0)
                remove_from_page(copy, page, marks, 0)
                page.set_rotation(rotation)
            new = copy[0].get_pixmap(matrix=zoom, alpha=False)
        self._show(self.before, _tinted(old.samples, new.samples), old, ratio)
        self._show(self.after, new.samples, new, ratio)

    @staticmethod
    def _show(label, data, pix, ratio):
        picture = QPixmap.fromImage(QImage(data, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888))
        picture.setDevicePixelRatio(ratio)
        label.setPixmap(picture)


def _tinted(old, new):
    """The old picture with every spot that differs from the new one in red."""
    if len(old) != len(new):
        return old
    out = bytearray(old)
    for i in range(0, len(old), 3):
        if old[i:i + 3] != new[i:i + 3] and sum(abs(old[i + k] - new[i + k]) for k in range(3)) > 24:
            out[i:i + 3] = b"\xe0\x3a\x3a"
    return bytes(out)
