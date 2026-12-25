"""What a printer can do, and a QPrinter that is set up as the person wants it."""
from PySide6.QtGui import QPageLayout, QPageSize
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo

from .layout import Paper

USUAL_SIZES = [QPageSize.PageSizeId.A4, QPageSize.PageSizeId.A3, QPageSize.PageSizeId.A5, QPageSize.PageSizeId.Letter,
               QPageSize.PageSizeId.Legal]
WIDEST_EDGE = 1 / 6      # of the paper; a printer that claims more is not believed
_BOTH_SIDES = {QPrinter.DuplexMode.DuplexLongSide, QPrinter.DuplexMode.DuplexShortSide, QPrinter.DuplexMode.DuplexAuto}


def printer_names():
    return QPrinterInfo.availablePrinterNames()


def default_printer_name():
    return QPrinterInfo.defaultPrinterName()


class Device:
    """One printer. Where it does not tell what it can do, it is taken to be able to."""

    def __init__(self, name):
        self.name = name
        self.settings = None        # from the driver's own window
        self._papers = {}
        self._info = QPrinterInfo.printerInfo(name)
        colors, sides = self._info.supportedColorModes(), set(self._info.supportedDuplexModes())
        self.prints_color = not colors or QPrinter.ColorMode.Color in colors
        self.prints_both_sides = not sides or bool(sides & _BOTH_SIDES)
        self.usual_sides = self._info.defaultDuplexMode()
        self.sizes = self._sizes()
        self.usual_size = self._usual_size()

    def _sizes(self):
        """The usual sizes first, then the others in the order of the printer."""
        sizes = [size for size in self._info.supportedPageSizes() if size.isValid()]
        if not sizes:
            return [QPageSize(size) for size in USUAL_SIZES]
        rank = {size: n for n, size in enumerate(USUAL_SIZES)}
        return sorted(sizes, key=lambda size: rank.get(size.id(), len(rank)))

    def _usual_size(self):
        usual = self._info.defaultPageSize()
        return next((size for size in self.sizes if size.isEquivalentTo(usual)), self.sizes[0])

    def printer(self, size=None, driver=None) -> QPrinter:
        """A new QPrinter for this printer. driver: gives it the settings of the driver's window."""
        printer = QPrinter(self._info, QPrinter.PrinterMode.HighResolution)
        if driver and self.settings and printer.outputFormat() == QPrinter.OutputFormat.NativeFormat:
            driver.give(printer, self.settings)
        printer.setPageOrientation(QPageLayout.Orientation.Portrait)
        if size:
            printer.setPageSize(size)
        return printer

    def paper(self, size) -> Paper:
        """The paper with the edges that this printer cannot reach."""
        key = size.key()
        if key not in self._papers:
            self._papers[key] = self.paper_in(self.printer(size))
        return self._papers[key]

    @staticmethod
    def paper_in(printer) -> Paper:
        """The paper that a QPrinter is set up for."""
        layout = printer.pageLayout()
        layout.setUnits(QPageLayout.Unit.Point)
        layout.setOrientation(QPageLayout.Orientation.Portrait)
        edges, whole = layout.minimumMargins(), layout.pageSize().size(QPageSize.Unit.Point)
        return Paper(whole.width(), whole.height(),
                     min(max(edges.left(), edges.right()), whole.width() * WIDEST_EDGE),
                     min(max(edges.top(), edges.bottom()), whole.height() * WIDEST_EDGE))
