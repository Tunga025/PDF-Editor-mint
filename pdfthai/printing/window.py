"""The print window: choices at the left, the paper as it will come out at the right."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtPrintSupport import QPrintDialog
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..fitting import EvenColumns, FittingArea, FittingDialog, ShortenedLabel
from ..icons import icon
from ..language import tr
from ..messages import show_error
from ..system import SYSTEM
from .device import Device, default_printer_name, printer_names
from .job import PrintJob
from .options import NONE, LayoutPart, PagesPart, PaperPart, PrinterPart, short_name
from .pictures import PagePictures
from .plan import Plan
from .preview import Preview

LARGE = QSize(1120, 780)
OPTIONS = 700         # pixels for the choices, before the preview gets more than its least


def _line():
    line = QFrame()
    line.setObjectName("panelLine")
    line.setFixedHeight(1)
    return line


class PrintDialog(FittingDialog):
    """After it was accepted, job is ready to run."""

    def __init__(self, parent, document, current, marked, name=""):
        super().__init__(parent)
        self.setWindowTitle(tr("พิมพ์เอกสาร"))
        self.job, self._document, self._name = None, document, name
        self._driver, self._devices = SYSTEM.printer_settings(), {}
        self.printing = PrinterPart(printer_names(), default_printer_name(), self._driver is not None)
        self.pages = PagesPart(document.page_count, current, marked)
        self.paper, self.ways, self.preview = PaperPart(), LayoutPart(), Preview(document)
        self.summary = QLabel()
        self.summary.setObjectName("summary")
        self.summary.setWordWrap(True)
        self.go, self.stop = QPushButton(tr("พิมพ์")), QPushButton(tr("ยกเลิก"))
        self._build()
        self._connect()
        self._use_printer(usual_sides=True)

    def sizeHint(self):
        return super().sizeHint().expandedTo(LARGE)

    def resizeEvent(self, event):
        self.preview.setMaximumWidth(max(self.preview.minimumWidth(), self.width() - OPTIONS))
        super().resizeEvent(event)

    # -- the look of the window -------------------------------------------

    def _build(self):
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        whole.addLayout(self._head())
        whole.addWidget(_line())
        middle = QHBoxLayout()
        middle.addWidget(FittingArea(self._options()), 1)
        middle.addWidget(self.preview, 3)
        whole.addLayout(middle, 1)
        whole.addWidget(_line())
        whole.addLayout(self._foot())

    def _head(self):
        picture = QLabel()
        picture.setPixmap(icon("print").pixmap(20, 20))
        heading = QLabel(tr("พิมพ์เอกสาร"))
        heading.setObjectName("formSection")
        about = ShortenedLabel(tr("{} ({} หน้า)", self._name, self._document.page_count), Qt.TextElideMode.ElideMiddle)
        about.setObjectName("quiet")
        head = QHBoxLayout()
        head.setContentsMargins(20, 8, 20, 8)
        head.setSpacing(10)
        for widget in (picture, heading, about):
            head.addWidget(widget)
        head.addStretch()
        return head

    def _options(self):
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(20, 14, 20, 12)
        column.setSpacing(12)
        column.addWidget(self.printing)
        column.addWidget(_line())
        column.addLayout(EvenColumns([self.pages, self.paper], 2, 28))
        column.addWidget(_line())
        column.addWidget(self.ways)
        return body

    def _foot(self):
        self.go.setDefault(True)
        self.go.setMinimumWidth(104)
        self.stop.setAutoDefault(False)
        foot = QHBoxLayout()
        foot.setContentsMargins(20, 12, 20, 12)
        foot.setSpacing(12)
        foot.addWidget(self.summary, 1)
        foot.addWidget(self.stop)
        foot.addWidget(self.go)
        return foot

    def _connect(self):
        self.go.clicked.connect(self._print)
        self.stop.clicked.connect(self.reject)
        self.printing.printer_changed.connect(self._use_printer)
        self.printing.settings_wanted.connect(self._open_settings)
        for part in (self.printing, self.pages, self.paper, self.ways):
            part.changed.connect(self._refresh)

    # -- the printer -------------------------------------------------------

    @property
    def device(self) -> Device:
        """What is known about the chosen printer. Asking a printer can take long, so it is done once."""
        name = self.printing.names.currentText()
        if name not in self._devices:
            QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                self._devices[name] = Device(name)
            finally:
                QGuiApplication.restoreOverrideCursor()
        return self._devices[name]

    def _use_printer(self, usual_sides=False):
        device = self.device
        self.printing.use(device)
        self.paper.use(device, sides=device.usual_sides if usual_sides else None)
        self.ways.use(device)
        self._refresh()

    def _open_settings(self):
        if self._driver is None:
            self._print_from_system_window()
            return
        try:
            settings = self._driver.ask(self, self.device.name, self.device.settings)
        except OSError as error:
            show_error(self, tr("เปิดหน้าต่างของเครื่องพิมพ์ไม่สำเร็จ"), error)
            return
        if settings:
            self._take_settings(settings)

    def _take_settings(self, settings):
        """Show what was chosen in the driver's window here as well."""
        self.device.settings = settings
        printer = self.device.printer(driver=self._driver)
        self.printing.sets.setValue(max(1, printer.copyCount()))
        self.printing.color.setCurrentIndex(0)
        self.paper.use(self.device, printer.pageLayout().pageSize(), printer.duplex())
        self._refresh()

    # -- what will be printed ----------------------------------------------

    def _plan(self, paper) -> Plan:
        layout = self.ways.way.layout_for(paper, self.paper.direction.currentData())
        return Plan(layout, self.pages.pages(), self.preview.paper.sizes, self.paper.duplex != NONE, self.pages.last_first.isChecked())

    def _refresh(self):
        self.paper.follow(self.ways.way.kind)
        problem = self.pages.problem()
        plan = None if problem else self._plan(self.device.paper(self.paper.paper_size))
        self.go.setEnabled(plan is not None)
        self.printing.settings.setEnabled(self._driver is not None or plan is not None)
        self.preview.size_note.setText(self._size_note(plan))
        self.preview.show_plan(plan, self.printing.gray, self.pages.highlights.isChecked())
        self.summary.setText(problem or self._summary(plan))
        self.summary.setProperty("wrong", bool(problem))
        self.summary.style().polish(self.summary)

    def _size_note(self, plan):
        if plan is None or not self.ways.way.tells_size:
            return ""
        return tr("พิมพ์ขนาด {}%", round(plan.sides()[0].places[0].scale * 100))

    def _summary(self, plan):
        sets = self.printing.sets.value()
        return tr("พิมพ์ {} หน้า {} ชุด ใช้กระดาษ {} จำนวน {} แผ่น", len(plan.pages), sets, short_name(self.paper.paper_size), plan.sheet_count * sets)

    # -- printing ------------------------------------------------------------

    def _printer(self):
        printer = self.device.printer(self.paper.paper_size, self._driver)
        printer.setDuplex(self.paper.duplex)
        if self.printing.color.currentData() is not None:
            printer.setColorMode(self.printing.color.currentData())
        printer.setDocName(self._name)
        return printer

    def _print(self):
        printer = self._printer()
        self._finish(printer, self.printing.sets.value(), self.printing.set_by_set.isChecked())

    def _print_from_system_window(self):
        """The print window of the system has the settings of the printer, and prints from there."""
        printer = self._printer()
        printer.setCopyCount(self.printing.sets.value())
        dialog = QPrintDialog(printer, self)
        dialog.setOption(QPrintDialog.PrintDialogOption.PrintPageRange, False)
        if dialog.exec():
            self._finish(printer, printer.copyCount(), printer.collateCopies())

    def _finish(self, printer, sets, set_by_set):
        self.job = PrintJob(printer, PagePictures(self._document), self._plan(Device.paper_in(printer)), sets, set_by_set,
                            self.printing.gray, self.pages.highlights.isChecked())
        self.accept()
