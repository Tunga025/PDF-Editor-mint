"""Printing: every page is fitted to the paper, turned the way it reads best."""
import sys

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPageLayout, QPainter, QTransform
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QPushButton,
                               QRadioButton, QSpinBox, QVBoxLayout)

from .document import parse_ranges

MAX_DPI = 300
SYSTEM = "macOS" if sys.platform == "darwin" else "Windows"


def print_pages(document, printer, pages, progress=lambda done: True):
    """Print pages (numbers from 0). progress(done) returns False to stop."""
    def turn(pno):
        w, h, rotation = document.geometry(pno)
        wide = (w > h) != (rotation in (90, 270))
        printer.setPageOrientation(QPageLayout.Orientation.Landscape if wide else QPageLayout.Orientation.Portrait)

    turn(pages[0])  # the orientation has to be set before each page begins
    painter = QPainter()
    if not painter.begin(printer):
        raise OSError("เครื่องพิมพ์ไม่พร้อมใช้งาน")
    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for n, pno in enumerate(pages):
            if n:
                turn(pno)
                if not printer.newPage():
                    raise OSError("เครื่องพิมพ์หยุดทำงานระหว่างพิมพ์")
            w, h, rotation = document.geometry(pno)
            if rotation in (90, 270):
                w, h = h, w
            area = printer.pageLayout().paintRectPixels(printer.resolution())
            fit = min(area.width() / w, area.height() / h)
            scale = min(fit, MAX_DPI / 72)
            pw, ph, stride, data = document.render(pno, scale)
            image = QImage(data, pw, ph, stride, QImage.Format.Format_RGB888)
            if rotation:
                image = image.transformed(QTransform().rotate(rotation))
            painter.drawImage(QRectF((area.width() - w * fit) / 2, (area.height() - h * fit) / 2, w * fit, h * fit), image)
            if not progress(n + 1):
                printer.abort()
                break
    finally:
        painter.end()


def printer_names():
    return QPrinterInfo.availablePrinterNames()


class PrintDialog(QDialog):
    """Choose the printer, pages and copies. The driver's own dialog is one button away."""

    def __init__(self, parent, count, current, chosen):
        super().__init__(parent)
        self.setWindowTitle("พิมพ์")
        self.count, self.current, self.chosen = count, current, chosen
        self.printer, self.pages = None, []
        self.device = QComboBox()
        self.device.addItems(printer_names())
        self.device.setCurrentText(QPrinterInfo.defaultPrinterName())
        self.device.setMinimumWidth(320)
        self.copies = QSpinBox()
        self.copies.setRange(1, 999)
        self.every = QRadioButton(f"ทุกหน้า ({count} หน้า)")
        self.this = QRadioButton(f"หน้าที่กำลังดู (หน้า {current + 1})")
        self.marked = QRadioButton(f"หน้าที่เลือกไว้ ({len(chosen)} หน้า)")
        self.marked.setVisible(len(chosen) > 1)
        self.some = QRadioButton("ระบุหน้า")
        self.ranges = QLineEdit()
        self.ranges.setPlaceholderText("เช่น 1-3, 5")
        self.ranges.textEdited.connect(lambda: self.some.setChecked(True))
        self.some.toggled.connect(lambda on: on and self.ranges.setFocus())
        (self.marked if len(chosen) > 1 else self.every).setChecked(True)
        self.sides = QComboBox()
        for text, value in (("ตามที่เครื่องพิมพ์ตั้งไว้", None), ("หน้าเดียว", QPrinter.DuplexMode.DuplexNone),
                            ("สองหน้า พลิกด้านยาว", QPrinter.DuplexMode.DuplexLongSide),
                            ("สองหน้า พลิกด้านสั้น", QPrinter.DuplexMode.DuplexShortSide)):
            self.sides.addItem(text, value)
        self.tint = QComboBox()
        for text, value in (("ตามที่เครื่องพิมพ์ตั้งไว้", None), ("สี", QPrinter.ColorMode.Color),
                            ("ขาวดำ", QPrinter.ColorMode.GrayScale)):
            self.tint.addItem(text, value)
        for w in (self.device, self.copies, self.ranges, self.sides, self.tint):
            w.setMinimumHeight(30)
        some = QHBoxLayout()
        some.addWidget(self.some)
        some.addWidget(self.ranges, 1)
        pages = QVBoxLayout()
        for w in (self.every, self.this, self.marked):
            pages.addWidget(w)
        pages.addLayout(some)
        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.addRow("เครื่องพิมพ์", self.device)
        form.addRow("หน้า", pages)
        form.addRow("จำนวนชุด", self.copies)
        form.addRow("พิมพ์ด้าน", self.sides)
        form.addRow("สี", self.tint)
        more, stop, go = QPushButton(f"หน้าต่างพิมพ์ของ {SYSTEM}…"), QPushButton("ยกเลิก"), QPushButton("พิมพ์")
        more.setToolTip("สำหรับตัวเลือกเฉพาะของเครื่องพิมพ์ เช่น ถาดกระดาษ")
        go.setDefault(True)
        more.clicked.connect(self._native)
        stop.clicked.connect(self.reject)
        go.clicked.connect(self._go)
        foot = QHBoxLayout()
        foot.addWidget(more)
        foot.addStretch()
        foot.addWidget(stop)
        foot.addWidget(go)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 18, 18, 18)
        box.addLayout(form)
        box.addSpacing(10)
        box.addLayout(foot)

    def _make(self):
        printer = QPrinter(QPrinterInfo.printerInfo(self.device.currentText()), QPrinter.PrinterMode.HighResolution)
        printer.setCopyCount(self.copies.value())
        if self.sides.currentData() is not None:
            printer.setDuplex(self.sides.currentData())
        if self.tint.currentData() is not None:
            printer.setColorMode(self.tint.currentData())
        return printer

    def _go(self):
        if self.every.isChecked():
            pages = list(range(self.count))
        elif self.this.isChecked():
            pages = [self.current]
        elif self.marked.isChecked():
            pages = list(self.chosen)
        else:
            try:
                pages = parse_ranges(self.ranges.text() or "?", self.count)
            except ValueError:
                QMessageBox.warning(self, "พิมพ์", f"เลขหน้าไม่ถูกต้อง เอกสารนี้มี {self.count} หน้า พิมพ์ได้ เช่น 1-3, 5")
                return
        self.printer, self.pages = self._make(), pages
        self.accept()

    def _native(self):
        printer = self._make()
        dialog = QPrintDialog(printer, self)
        dialog.setOption(QPrintDialog.PrintDialogOption.PrintPageRange, True)
        dialog.setMinMax(1, self.count)
        if dialog.exec():
            first, last = 1, self.count
            if dialog.printRange() == QPrintDialog.PrintRange.PageRange:
                first, last = max(1, dialog.fromPage()), min(self.count, dialog.toPage() or self.count)
            self.printer, self.pages = printer, list(range(first - 1, last))
            self.accept()
