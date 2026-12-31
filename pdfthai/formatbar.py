"""The look of the text, as groups of the ribbon: font, size, bold, italic, underline, colour, and the paragraph."""
from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QHBoxLayout, QToolButton, QVBoxLayout, QWidget

from .colormenu import ColorMenu
from .fontbox import FontBox
from .fonts import DEFAULT_FAMILY
from .icons import icon
from .language import tr
from .paragraphs import LEAST, MOST, Align
from .parts import label
from .ribbon import BigButton, Group
from .textitem import Unit
from .theme import px

TALL, LOW = 36, 28      # the height of a row of controls
ALIGNMENTS = ((Align.LEFT, "ชิดซ้าย", "alignl"), (Align.CENTER, "กึ่งกลาง", "alignc"), (Align.RIGHT, "ชิดขวา", "alignr"))
UNITS = ((Unit.WORD, "เลือกทีละคำ"), (Unit.LINE, "เลือกทีละบรรทัด"), (Unit.PARAGRAPH, "เลือกทั้งย่อหน้า"))


class TwoRows(QWidget):
    """Two rows of small controls, as high together as a large button."""

    def __init__(self, above, below):
        super().__init__()
        self._controls = [*above, *below]
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        for widgets in (above, below):
            row = QHBoxLayout()
            row.setSpacing(px(8))
            for widget in widgets:
                row.addWidget(widget)
            row.addStretch()
            self._column.addLayout(row)
        self.show_compact(False)

    def show_compact(self, compact):
        self._column.setSpacing(px(4 if compact else 8))
        for widget in self._controls:
            widget.setFixedHeight(px(LOW if compact else TALL))


class FormatBar(QObject):
    """Holds the controls; the ribbon shows them in its groups."""
    styleWanted = Signal(dict)      # the parts of the style that the person changed
    unitWanted = Signal(object)     # the Unit that a click chooses
    alignWanted = Signal(object)    # an Align
    spacingWanted = Signal(float)

    def __init__(self, families, sample, delete_action):
        super().__init__()
        self._rgb = (0, 0, 0)
        self._build_font(families, sample)
        self.bold = self._toggle("B", tr("ตัวหนา"), "bold")
        self.italic = self._toggle("I", tr("ตัวเอียง"), "italic")
        self.underline = self._toggle("U", tr("ขีดเส้นใต้"), "underline")
        self._build_color()
        self._build_paragraph()
        self._build_unit()
        self.styles = (self.family, self.size_box, self.bold, self.italic, self.underline, self.color)
        letters = TwoRows((self.family, self.size_box), (self.bold, self.italic, self.underline, self.color))
        lines = TwoRows((self.alignment,), (label(tr("ระยะห่าง"), "groupWord"), self.spacing))
        self.font_group = Group(tr("ตัวอักษร"), letters)
        self.paragraph_group = Group(tr("ย่อหน้า"), lines)
        self.choice_group = Group(tr("ที่เลือก"), BigButton(delete_action), TwoRows((self.unit,), ()))

    # -- building ----------------------------------------------------------

    def _build_font(self, families, sample):
        self.family = FontBox(families, sample)
        self.family.setFixedWidth(px(186))
        self.family.show_family(DEFAULT_FAMILY)
        self.family.textActivated.connect(lambda name: self.styleWanted.emit({"family": name}))
        self.size_box = self._number_box(tr("ขนาดตัวอักษร"), 2, 400, 16, 84)
        self.size_box.valueChanged.connect(lambda size: self.styleWanted.emit({"size": size}))

    @staticmethod
    def _number_box(name, least, most, value, width):
        box = QDoubleSpinBox()
        box.setRange(least, most)
        box.setDecimals(1)
        box.setValue(value)
        box.setKeyboardTracking(False)
        box.setAccessibleName(name)
        box.setToolTip(name)
        box.setFixedWidth(px(width))
        return box

    def _toggle(self, letter, tip, part):
        button = QToolButton()
        button.setObjectName("small")
        button.setText(letter)
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setCheckable(True)
        button.setFixedWidth(px(36))
        button.setStyleSheet({"bold": "font-weight: 700;", "italic": "font-style: italic;",
                              "underline": "text-decoration: underline;"}[part] + " padding: 0;")
        button.clicked.connect(lambda on: self.styleWanted.emit({part: on}))
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        return button

    def _build_color(self):
        self.color = QToolButton()
        self.color.setObjectName("small")
        self.color.setToolTip(tr("สีตัวอักษร"))
        self.color.setAccessibleName(tr("สีตัวอักษร"))
        self.color.setIconSize(QSize(px(40), px(26)))
        self.color.setFixedWidth(px(56))
        self.color.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.color.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.color_menu = ColorMenu(tr("สีตัวอักษร"), lambda: QColor.fromRgbF(*self._rgb))
        self.color_menu.colorChosen.connect(
            lambda color: self.styleWanted.emit({"color": (color.redF(), color.greenF(), color.blueF())}))
        self.color.setMenu(self.color_menu)
        self._show_color(self._rgb)

    def _build_paragraph(self):
        self.alignment = QComboBox()
        self.alignment.setFixedWidth(px(162))
        self.alignment.setIconSize(QSize(px(20), px(20)))
        self.alignment.setAccessibleName(tr("การจัดบรรทัด"))
        self.alignment.setToolTip(tr("คลิกข้อความก่อน แล้วเลือกว่าจะจัดบรรทัดไปทางไหน"))
        for align, words, picture in ALIGNMENTS:
            self.alignment.addItem(icon(picture), tr(words), align)
        self.alignment.activated.connect(lambda index: self.alignWanted.emit(ALIGNMENTS[index][0]))
        self.spacing = self._number_box(tr("ระยะห่างระหว่างบรรทัด"), LEAST, MOST, 1, 84)
        self.spacing.setSingleStep(0.1)
        self.spacing.valueChanged.connect(self.spacingWanted)

    def _build_unit(self):
        self.unit = QComboBox()
        self.unit.setFixedWidth(px(166))
        self.unit.setAccessibleName(tr("คลิกแล้วเลือกแค่ไหน"))
        for unit, words in UNITS:
            self.unit.addItem(tr(words), unit)
        self.unit.setToolTip(tr("ทั้งย่อหน้า: ข้อความจะขึ้นบรรทัดใหม่ให้เองเมื่อแก้ไข"))
        self.unit.currentIndexChanged.connect(lambda index: self.unitWanted.emit(UNITS[index][0]))

    # -- showing -----------------------------------------------------------

    def show_unit(self, unit):
        self.unit.setCurrentIndex([known for known, _ in UNITS].index(unit))

    def set_families(self, families):
        self.family.set_families(families)

    def show_state(self, style, choosing):
        """style is the look of the text in hand, or None; choosing says whether a click chooses text."""
        self.unit.setEnabled(choosing)
        for widget in self.styles:
            widget.setEnabled(style is not None)
        if style:
            self._show_style(style)

    def show_paragraph(self, alignment, spacing):
        """How the lines of the chosen text lie. None for what can't be changed."""
        self.alignment.setEnabled(alignment is not None)
        self.spacing.setEnabled(spacing is not None)
        if alignment is not None:
            self.alignment.setCurrentIndex([known for known, *_ in ALIGNMENTS].index(alignment))
        self.spacing.blockSignals(True)
        if spacing is not None and not self.spacing.hasFocus():
            self.spacing.setValue(spacing)
        self.spacing.blockSignals(False)

    def _show_style(self, style):
        boxes = (self.family, self.size_box)
        for box in boxes:
            box.blockSignals(True)
        self.family.show_family(style.family)
        if not self.size_box.hasFocus():
            self.size_box.setValue(style.size)
        for box in boxes:
            box.blockSignals(False)
        for button, on in ((self.bold, style.bold), (self.italic, style.italic), (self.underline, style.underline)):
            button.setChecked(on)
        self._show_color(style.color)

    def _show_color(self, rgb):
        """An A above a stripe of the colour, and the arrow of a menu."""
        self._rgb = rgb
        picture = QPixmap(120, 78)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        letter = QFont("Anuphan")
        letter.setPixelSize(56)
        letter.setBold(True)
        painter.setFont(letter)
        painter.setPen(QColor("#23272e"))
        painter.drawText(0, 0, 70, 58, Qt.AlignmentFlag.AlignCenter, "A")
        painter.setPen(QColor("#d6d1c7"))
        painter.setBrush(QColor.fromRgbF(*rgb))
        painter.drawRect(8, 60, 54, 13)
        painter.drawPixmap(86, 24, 30, 30, icon("chev").pixmap(30, 30))
        painter.end()
        self.color.setIcon(QIcon(picture))
