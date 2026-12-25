"""Printing: every page is fitted to the paper, turned the way it reads best."""
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPageLayout, QPainter, QTransform
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo
from PySide6.QtWidgets import (QComboBox, QFormLayout, QHBoxLayout, QMessageBox, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

from .fitting import FittingArea, FittingDialog
from .language import tr
from .pagescope import PageScope
from .system import SYSTEM

MAX_DPI = 300


def print_pages(document, printer, pages, progress=lambda done: True):
    """Print pages (numbers from 0). progress(done) returns False to stop."""
    def turn(pno):
        w, h, rotation = document.geometry(pno)
        wide = (w > h) != (rotation in (90, 270))
        printer.setPageOrientation(QPageLayout.Orientation.Landscape if wide else QPageLayout.Orientation.Portrait)

    turn(pages[0])  # the orientation has to be set before each page begins
    painter = QPainter()
    if not painter.begin(printer):
        raise OSError(tr("เครื่องพิมพ์ไม่พร้อมใช้งาน"))
    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for n, pno in enumerate(pages):
            if n:
                turn(pno)
                if not printer.newPage():
                    raise OSError(tr("เครื่องพิมพ์หยุดทำงานระหว่างพิมพ์"))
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


class PrintDialog(FittingDialog):
    """Choose the printer, pages and copies. The driver's own dialog is one button away."""

    def __init__(self, parent, count, current, chosen):
        super().__init__(parent)
        self.setWindowTitle(tr("พิมพ์"))
        self.count, self.current, self.chosen = count, current, chosen
        self.printer, self.pages = None, []
        self.device = QComboBox()
        self.device.addItems(printer_names())
        self.device.setCurrentText(QPrinterInfo.defaultPrinterName())
        self.device.setMinimumWidth(240)
        self.copies = QSpinBox()
        self.copies.setRange(1, 999)
        self.scope = PageScope(count, current, chosen)
        self.some, self.ranges = self.scope.some, self.scope.ranges
        self.sides = QComboBox()
        for text, value in ((tr("ตามที่เครื่องพิมพ์ตั้งไว้"), None), (tr("หน้าเดียว"), QPrinter.DuplexMode.DuplexNone),
                            (tr("สองหน้า พลิกตามด้านยาว"), QPrinter.DuplexMode.DuplexLongSide),
                            (tr("สองหน้า พลิกตามด้านสั้น"), QPrinter.DuplexMode.DuplexShortSide)):
            self.sides.addItem(text, value)
        self.tint = QComboBox()
        for text, value in ((tr("ตามที่เครื่องพิมพ์ตั้งไว้"), None), (tr("สี"), QPrinter.ColorMode.Color),
                            (tr("ขาวดำ"), QPrinter.ColorMode.GrayScale)):
            self.tint.addItem(text, value)
        for w in (self.device, self.copies, self.sides, self.tint):
            w.setMinimumHeight(30)
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(12)
        form.addRow(tr("เครื่องพิมพ์"), self.device)
        form.addRow(tr("หน้า"), self.scope)
        form.addRow(tr("จำนวนชุด"), self.copies)
        form.addRow(tr("ด้านที่พิมพ์"), self.sides)
        form.addRow(tr("สี"), self.tint)
        more, stop, go = QPushButton(tr("หน้าต่างพิมพ์ของ {}…", SYSTEM.name)), QPushButton(tr("ยกเลิก")), QPushButton(tr("พิมพ์"))
        more.setToolTip(tr("สำหรับตัวเลือกเฉพาะของเครื่องพิมพ์ เช่น ถาดกระดาษ"))
        go.setDefault(True)
        stop.setAutoDefault(False)
        more.setAutoDefault(False)
        more.clicked.connect(self._native)
        stop.clicked.connect(self.reject)
        go.clicked.connect(self._go)
        foot = QHBoxLayout()
        foot.addWidget(more)
        foot.addStretch()
        foot.addWidget(stop)
        foot.addWidget(go)
        options = QWidget()
        options.setLayout(form)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 18, 18, 18)
        box.addWidget(FittingArea(options), 1)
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
        if self.scope.problem():
            QMessageBox.warning(self, tr("พิมพ์"), self.scope.problem())
            return
        self.printer, self.pages = self._make(), self.scope.pages()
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
