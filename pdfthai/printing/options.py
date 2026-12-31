"""The choices at the left of the print window, one class for each part."""
from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QPageSize
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QRadioButton,
                               QSizePolicy, QSpinBox, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ..fitting import EvenColumns
from ..icons import icon
from ..language import tr
from ..pagescope import PageScope
from ..system import SYSTEM
from .device import Device
from .layout import Booklet, Direction, Fit, Layout, OnePage, Poster, SeveralPages

HEIGHT = 32
LONG, SHORT = QPrinter.DuplexMode.DuplexLongSide, QPrinter.DuplexMode.DuplexShortSide
NONE = QPrinter.DuplexMode.DuplexNone


def _heading(text):
    label = QLabel(text)
    label.setObjectName("formSection")
    return label


def _choice(*rows):
    """A drop-down list of (text, value). It may become narrower than its longest text."""
    box = QComboBox()
    for text, value in rows:
        box.addItem(text, value)
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(8)
    box.setMinimumHeight(HEIGHT)
    return box


def _number(lowest, highest, value):
    box = QSpinBox()
    box.setRange(lowest, highest)
    box.setValue(value)
    box.setMinimumHeight(HEIGHT)
    return box


def _row(*widgets, stretch=None):
    line = QHBoxLayout()
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(10)
    for widget in widgets:
        line.addWidget(widget, 1 if widget is stretch else 0)
    if stretch is None:
        line.addStretch()
    return line


def _held(layout):
    widget = QWidget()
    widget.setLayout(layout)
    return widget


class Part(QWidget):
    """Tells with one signal that any of its choices changed."""
    changed = Signal()

    def _listen(self, *widgets):
        for widget in widgets:
            signal = widget.currentIndexChanged if isinstance(widget, QComboBox) else \
                widget.valueChanged if isinstance(widget, QSpinBox) else widget.toggled
            signal.connect(lambda *_: self.changed.emit())


class PrinterPart(Part):
    """The printer, the number of sets and the colours."""
    printer_changed = Signal()
    settings_wanted = Signal()

    def __init__(self, names, usual, has_settings):
        super().__init__()
        self.names = _choice(*((name, name) for name in names))
        self.names.setCurrentText(usual)
        self.names.setMaximumWidth(340)
        self.settings = QPushButton(tr("ตั้งค่าเครื่องพิมพ์…") if has_settings else tr("หน้าต่างพิมพ์ของ {}…", SYSTEM.name))
        self.settings.setToolTip(tr("สำหรับตัวเลือกเฉพาะของเครื่องพิมพ์ เช่น ถาดกระดาษ"))
        self.settings.setAutoDefault(False)
        self.sets = _number(1, 999, 1)
        self.set_by_set = QCheckBox(tr("พิมพ์ให้ครบทีละชุด"))
        self.set_by_set.setChecked(True)
        self.set_by_set.setEnabled(False)
        self.color = _choice((tr("ตามที่เครื่องพิมพ์ตั้งไว้"), None), (tr("พิมพ์สี"), QPrinter.ColorMode.Color),
                             (tr("พิมพ์ขาวดำ"), QPrinter.ColorMode.GrayScale))
        self.color.setMinimumContentsLength(9)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(10)
        form.setHorizontalSpacing(12)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow(tr("เครื่องพิมพ์"), EvenColumns([self.names, _held(_row(self.settings))], 2, 10))
        form.addRow(tr("จำนวนชุด"), EvenColumns([_held(_row(self.sets, self.set_by_set)),
                                                _held(_row(QLabel(tr("สี")), self.color, stretch=self.color))], 2, 10))
        self.names.currentIndexChanged.connect(lambda *_: self.printer_changed.emit())
        self.settings.clicked.connect(lambda: self.settings_wanted.emit())
        self.sets.valueChanged.connect(lambda sets: self.set_by_set.setEnabled(sets > 1))
        self._listen(self.sets, self.color)

    def use(self, device: Device):
        item = self.color.model().item(self.color.findData(QPrinter.ColorMode.Color))
        item.setEnabled(device.prints_color)
        item.setToolTip("" if device.prints_color else tr("เครื่องพิมพ์นี้พิมพ์สีไม่ได้"))
        if not item.isEnabled() and self.color.currentData() == QPrinter.ColorMode.Color:
            self.color.setCurrentIndex(0)

    @property
    def gray(self):
        return self.color.currentData() == QPrinter.ColorMode.GrayScale


class PagesPart(Part):
    """Which pages of the document, and in which order."""

    def __init__(self, page_count, current, marked):
        super().__init__()
        self.scope = PageScope(page_count, current, marked)
        self.scope.ranges.setAccessibleName(tr("เลขหน้าที่จะพิมพ์"))
        self.subset = _choice((tr("พิมพ์ทั้งหน้าคี่และหน้าคู่"), None), (tr("พิมพ์เฉพาะหน้าคี่ (1, 3, 5)"), 1),
                              (tr("พิมพ์เฉพาะหน้าคู่ (2, 4, 6)"), 0))
        self.last_first = QCheckBox(tr("เริ่มพิมพ์จากหน้าสุดท้าย"))
        self.highlights = QCheckBox(tr("พิมพ์สีไฮไลต์ที่ทำไว้ด้วย"))
        self.highlights.setChecked(True)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(_heading(tr("หน้าที่จะพิมพ์")))
        column.addWidget(self.scope)
        column.addLayout(_row(QLabel(tr("ในช่วงนี้")), self.subset, stretch=self.subset))
        column.addWidget(self.last_first)
        column.addWidget(self.highlights)
        column.addStretch()
        self.scope.changed.connect(self.changed)
        self._listen(self.subset, self.last_first, self.highlights)

    def pages(self):
        """The chosen pages, from 0. Empty when there are none or the numbers are not right."""
        if self.scope.problem():
            return []
        odd = self.subset.currentData()
        return [page for page in self.scope.pages() if odd is None or (page + 1) % 2 == odd]

    def problem(self) -> str | None:
        if self.scope.problem():
            return self.scope.problem()
        if self.pages():
            return None
        return tr("ไม่มีหน้าคี่ในช่วงที่เลือก") if self.subset.currentData() else tr("ไม่มีหน้าคู่ในช่วงที่เลือก")


class PaperPart(Part):
    """The size of the paper, how it lies and whether both sides are used."""

    def __init__(self):
        super().__init__()
        self._can_use_both, self._kind = True, OnePage
        self._wanted = NONE, Direction.AUTO     # what the person chose, also while a layout decides itself
        self._edge = LONG
        self.sizes = _choice()
        self.direction = _choice((tr("อัตโนมัติตามเอกสาร"), Direction.AUTO), (tr("แนวตั้งทุกแผ่น"), Direction.TALL),
                                 (tr("แนวนอนทุกแผ่น"), Direction.WIDE))
        self.both = QCheckBox(tr("พิมพ์สองด้าน"))
        self.long, self.short = QRadioButton(tr("พลิกตามด้านยาวของกระดาษ")), QRadioButton(tr("พลิกตามด้านสั้นของกระดาษ"))
        self.long.setChecked(True)
        form = QFormLayout()
        form.setVerticalSpacing(8)
        form.setHorizontalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow(tr("ขนาด"), self.sizes)
        form.addRow(tr("แนวกระดาษ"), self.direction)
        edges = QVBoxLayout()
        edges.setContentsMargins(24, 0, 0, 0)
        edges.addWidget(self.long)
        edges.addWidget(self.short)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(_heading(tr("กระดาษ")))
        column.addLayout(form)
        column.addWidget(self.both)
        column.addLayout(edges)
        column.addStretch()
        self.sizes.currentIndexChanged.connect(lambda *_: self.changed.emit())
        self.direction.activated.connect(lambda *_: self._chosen())
        for button in (self.both, self.long, self.short):
            button.clicked.connect(lambda *_: self._chosen())

    @property
    def paper_size(self) -> QPageSize:
        return self.sizes.currentData()

    @property
    def duplex(self):
        """How the printer has to turn the sheets now."""
        if not self.both.isChecked():
            return NONE
        return SHORT if self.short.isChecked() else LONG

    def use(self, device: Device, size=None, sides=None):
        """Offer what a printer can do. Keep the size when it has it."""
        size = size or self.paper_size
        with QSignalBlocker(self.sizes):
            self.sizes.clear()
            for each in device.sizes:
                self.sizes.addItem(size_text(each), each)
            same = [n for n, each in enumerate(device.sizes) if size and each.isEquivalentTo(size)]
            self.sizes.setCurrentIndex(same[0] if same else device.sizes.index(device.usual_size))
        self._can_use_both = device.prints_both_sides
        self.both.setToolTip("" if self._can_use_both else tr("เครื่องพิมพ์นี้พิมพ์สองด้านเองไม่ได้"))
        if sides is not None:
            self._wanted = sides, self._wanted[1]
            self._edge = SHORT if sides == SHORT else LONG
        self._show()

    def follow(self, kind: type[Layout]):
        """Some layouts decide themselves how the paper lies and which sides are used. Then only show it."""
        self._kind = kind
        self._show()

    def _chosen(self):
        self._edge = SHORT if self.short.isChecked() else LONG
        self._wanted = self._edge if self.both.isChecked() else NONE, self.direction.currentData()
        self._show()
        self.changed.emit()

    def _show(self):
        free = not (self._kind.needs_both_sides or self._kind.one_sided)
        sides, direction = self._wanted if free else (SHORT if self._kind.needs_both_sides else NONE, Direction.AUTO)
        edge = self._edge if free else SHORT if self._kind.needs_both_sides else LONG
        self.both.setChecked(self._can_use_both and sides != NONE)
        self.both.setEnabled(self._can_use_both and free)
        (self.short if edge == SHORT else self.long).setChecked(True)
        for button in (self.long, self.short):
            button.setEnabled(self.both.isEnabled() and self.both.isChecked())
        self.direction.setCurrentIndex(self.direction.findData(direction))
        self.direction.setEnabled(free)


def size_text(size: QPageSize):
    """A4 (21 × 29.7 cm). Some printers put measures in the name, which is then enough."""
    centimetres = size.size(QPageSize.Unit.Millimeter) / 10
    name = short_name(size)
    if any(sign in name for sign in "(×"):
        return name
    return tr("{} ({} × {} ซม.)", name, f"{centimetres.width():.3g}", f"{centimetres.height():.3g}")


def short_name(size: QPageSize):
    return size.name().split(" (")[0].split(" / ")[0].strip()


class Way(QWidget):
    """The choices of one way to put pages on paper."""
    changed = Signal()
    kind: type[Layout]
    picture: str
    tells_size = False      # one percentage says how large the pages get

    def __init__(self):
        super().__init__()
        self.about = QLabel(self.explanation(True))
        self.about.setObjectName("quiet")
        self.about.setWordWrap(True)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        column.addWidget(self.about)
        column.addLayout(self.choices())
        column.addStretch()

    @staticmethod
    def title() -> str:
        raise NotImplementedError

    def explanation(self, both_sides_possible) -> str:
        raise NotImplementedError

    def choices(self):
        """The layout with the choices."""
        raise NotImplementedError

    def layout_for(self, paper, direction) -> Layout:
        raise NotImplementedError

    def _tell(self, *_):
        self.changed.emit()


class OnePageWay(Way):
    kind, picture, tells_size = OnePage, "one page", True

    @staticmethod
    def title():
        return tr("ทีละหน้า")

    def explanation(self, both_sides_possible):
        return tr("หนึ่งหน้าของเอกสารพิมพ์ลงกระดาษหนึ่งด้าน")

    def choices(self):
        self.percent = _number(10, 400, 100)
        self.percent.setAccessibleName(tr("ขนาดเป็นเปอร์เซ็นต์"))
        self.fits = {Fit.FILL: QRadioButton(tr("ปรับให้พอดีกับกระดาษ")),
                     Fit.SHRINK: QRadioButton(tr("ย่อเฉพาะหน้าที่ใหญ่กว่ากระดาษ")),
                     Fit.ACTUAL: QRadioButton(tr("ขนาดจริง ไม่ย่อไม่ขยาย")), Fit.OWN: QRadioButton(tr("กำหนดขนาดเอง"))}
        self.fits[Fit.FILL].setChecked(True)
        self._group = QButtonGroup(self)
        for button in self.fits.values():
            self._group.addButton(button)
        self._group.buttonToggled.connect(lambda _, on: on and self._tell())
        self.percent.valueChanged.connect(self._own_size)
        *others, own = self.fits.values()
        return EvenColumns([*others, _held(_row(own, self.percent, QLabel("%")))], 2, 16, 4)

    def _own_size(self):
        self.fits[Fit.OWN].setChecked(True)
        self._tell()

    def layout_for(self, paper, direction):
        fit = next(fit for fit, button in self.fits.items() if button.isChecked())
        return OnePage(paper, direction, fit, self.percent.value())


class SeveralPagesWay(Way):
    kind, picture = SeveralPages, "several pages"

    @staticmethod
    def title():
        return tr("หลายหน้าในแผ่นเดียว")

    def explanation(self, both_sides_possible):
        return tr("ย่อหลายหน้าลงกระดาษด้านเดียวกัน ใช้กระดาษน้อยลง")

    def choices(self):
        self.count = _choice(*((tr("{} หน้า", n), n) for n in SeveralPages.CHOICES))
        self.count.setCurrentIndex(self.count.findData(4))
        self.framed = QCheckBox(tr("ตีกรอบรอบแต่ละหน้า"))
        self.framed.setChecked(True)
        self.count.currentIndexChanged.connect(self._tell)
        self.framed.toggled.connect(self._tell)
        return EvenColumns([_held(_row(QLabel(tr("จำนวนหน้าต่อหนึ่งด้าน")), self.count)), self.framed], 2, 16, 8)

    def layout_for(self, paper, direction):
        return SeveralPages(paper, direction, self.count.currentData(), self.framed.isChecked())


class BookletWay(Way):
    kind, picture = Booklet, "booklet"

    @staticmethod
    def title():
        return tr("พับเป็นเล่ม")

    def explanation(self, both_sides_possible):
        if both_sides_possible:
            return tr("พิมพ์สองด้าน ด้านละ 2 หน้า โปรแกรมเรียงหน้าให้ พิมพ์เสร็จแล้วพับครึ่งและเย็บตรงกลาง")
        return tr("เครื่องพิมพ์นี้พิมพ์สองด้านเองไม่ได้ ด้านหน้าและด้านหลังจะออกมาคนละแผ่น")

    def choices(self):
        self.left, self.right = QRadioButton(tr("ด้านซ้าย")), QRadioButton(tr("ด้านขวา"))
        self.left.setChecked(True)
        self.right.toggled.connect(self._tell)
        return _row(QLabel(tr("เข้าเล่มทาง")), self.left, self.right)

    def layout_for(self, paper, direction):
        return Booklet(paper, direction, self.right.isChecked())


class PosterWay(Way):
    kind, picture = Poster, "poster"

    @staticmethod
    def title():
        return tr("โปสเตอร์หลายแผ่น")

    def explanation(self, both_sides_possible):
        return tr("ขยายหนึ่งหน้าให้ใหญ่ขึ้น แล้วแบ่งพิมพ์หลายแผ่นเพื่อนำมาต่อกัน")

    def choices(self):
        self.across = _choice(*((tr("{} แผ่น", n * n), n) for n in Poster.CHOICES))
        self.glue = QCheckBox(tr("เผื่อขอบ 1 ซม. ไว้ทากาวต่อกัน"))
        self.glue.setChecked(True)
        self.across.currentIndexChanged.connect(self._tell)
        self.glue.toggled.connect(self._tell)
        return EvenColumns([_held(_row(QLabel(tr("หนึ่งหน้าแบ่งเป็น")), self.across)), self.glue], 2, 16, 8)

    def layout_for(self, paper, direction):
        return Poster(paper, direction, self.across.currentData(), self.glue.isChecked())


class LayoutPart(Part):
    """How the pages go on the paper: four large buttons, and below them the choices of the one in use."""

    def __init__(self):
        super().__init__()
        self.ways = [OnePageWay(), SeveralPagesWay(), BookletWay(), PosterWay()]
        self._stack, self._group = QStackedWidget(), QButtonGroup(self)
        self.buttons = [self._button(number, way) for number, way in enumerate(self.ways)]
        self.buttons[0].setChecked(True)
        self._group.idToggled.connect(self._changed_way)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        column.addWidget(_heading(tr("วางหน้าลงบนกระดาษ")))
        column.addLayout(EvenColumns(self.buttons, 4, 6, 8))
        column.addWidget(self._stack)

    def _button(self, number, way):
        button = QToolButton()
        button.setObjectName("way")
        button.setText(way.title())
        button.setIcon(icon(way.picture))
        button.setIconSize(QSize(32, 32))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        button.setCheckable(True)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._group.addButton(button, number)
        self._stack.addWidget(way)
        way.changed.connect(self.changed)
        return button

    @property
    def way(self) -> Way:
        return self.ways[self._group.checkedId()]

    def _changed_way(self, number, on):
        if on:
            self._stack.setCurrentIndex(number)
            self.changed.emit()

    def use(self, device: Device):
        for way in self.ways:
            way.about.setText(way.explanation(device.prints_both_sides))
