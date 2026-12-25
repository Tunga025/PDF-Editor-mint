"""Sends sides of paper to a printer."""
from dataclasses import dataclass

from PySide6.QtGui import QPageLayout, QPainter
from PySide6.QtPrintSupport import QPrinter

from ..language import tr
from ..system import SYSTEM
from .pictures import PagePictures, SidePainter
from .plan import Plan

MAX_DPI = 300


@dataclass
class PrintJob:
    """What to print, and the printer that is set up for it."""
    printer: QPrinter
    pictures: PagePictures
    plan: Plan
    sets: int = 1
    set_by_set: bool = True
    gray: bool = False
    highlights: bool = True

    def __post_init__(self):
        """Printers make the sets themselves where they can, so that each page is sent only once."""
        if self.printer.supportsMultipleCopies():
            self.printer.setCopyCount(self.sets)
            self.printer.setCollateCopies(self.set_by_set)
            self._sides = self.plan.sides()
        else:
            self._sides = self.plan.sides(self.sets, self.set_by_set)

    @property
    def page_count(self):
        return len(self.plan.pages)

    @property
    def side_count(self):
        return len(self._sides)

    def run(self, progress=lambda done: True):
        """Print. progress(done) returns False to stop."""
        printer = self.printer
        printer.setFullPage(True)
        self._turn_paper(self._sides[0])  # the direction has to be set before each page begins
        painter = QPainter()
        if not painter.begin(printer):
            raise OSError(tr("เครื่องพิมพ์ไม่พร้อมใช้งาน"))
        try:
            for number, side in enumerate(self._sides):
                if number and not self._next(side):
                    raise OSError(tr("เครื่องพิมพ์หยุดทำงานระหว่างพิมพ์"))
                self._draw(painter, side)
                if not progress(number + 1):
                    printer.abort()
                    break
        finally:
            painter.end()

    def _next(self, side):
        """Both sides of a sheet have to lie the same way, so the paper then keeps the direction of the first side."""
        if not self.plan.both_sides and SYSTEM.turns_paper_while_printing:
            self._turn_paper(side)
        return self.printer.newPage()

    def _turn_paper(self, side):
        way = QPageLayout.Orientation.Landscape if side.paper.turned else QPageLayout.Orientation.Portrait
        self.printer.setPageOrientation(way)

    def _draw(self, painter, side):
        resolution = self.printer.resolution()
        paper = self.printer.pageLayout().fullRect(QPageLayout.Unit.Point)
        painter.save()
        painter.scale(resolution / 72, resolution / 72)
        if (paper.width() > paper.height()) != side.paper.wide:  # the paper stayed as it was, so the picture turns
            painter.translate(paper.width(), 0)
            painter.rotate(90)
        dots = min(resolution, MAX_DPI) / 72
        SidePainter(self.pictures, dots, self.gray, self.highlights).draw(painter, side)
        painter.restore()
