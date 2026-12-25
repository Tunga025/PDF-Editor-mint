"""The bar for the look of the text: font, size, bold, italic and colour."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QColorDialog, QComboBox, QDoubleSpinBox, QPushButton, QToolBar, QToolButton

from .messages import MAC


class FormatBar(QToolBar):
    styleWanted = Signal(dict)      # the parts of the style that the person changed
    unitWanted = Signal(bool)       # True to choose whole paragraphs, False to choose lines

    def __init__(self, families, delete_action):
        super().__init__("รูปแบบ")
        self.setObjectName("format")
        self.setMovable(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self._rgb = (0, 0, 0)
        self._build_unit()
        self._build_font(families)
        self.bold = self._toggle("B", "ตัวหนา", "bold")
        self.italic = self._toggle("I", "ตัวเอียง", "italic")
        self.color = QToolButton()
        self.color.setText("สีตัวอักษร")
        self.color.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.color.clicked.connect(self._pick_color)
        self.done, self.drop = QPushButton("เสร็จ"), QPushButton("ยกเลิก")
        self.done.setObjectName("main")
        self.done.setToolTip(f"{'⌘↩' if MAC else 'Ctrl+Enter'} หรือคลิกนอกกรอบ")
        self.drop.setToolTip("Esc")
        self._lay_out(delete_action)
        self._show_color(self._rgb)

    def _build_unit(self):
        self.unit = QComboBox()
        self.unit.addItems(["เลือกทีละบรรทัด", "เลือกทั้งย่อหน้า"])
        self.unit.setToolTip("ทั้งย่อหน้า: ข้อความจะตัดบรรทัดใหม่ให้เองเมื่อแก้")
        self.unit.currentIndexChanged.connect(lambda index: self.unitWanted.emit(index == 1))

    def _build_font(self, families):
        self.family = QComboBox()
        self.family.setMinimumWidth(210)
        self.family.setMaxVisibleItems(20)
        self.family.setAccessibleName("แบบอักษร")
        self.family.addItems(families)
        self.family.setCurrentText("Sarabun")
        self.family.textActivated.connect(lambda name: self.styleWanted.emit({"family": name}))
        self.size_box = QDoubleSpinBox()
        self.size_box.setRange(2, 400)
        self.size_box.setDecimals(1)
        self.size_box.setValue(16)
        self.size_box.setKeyboardTracking(False)
        self.size_box.setAccessibleName("ขนาดตัวอักษร")
        self.size_box.valueChanged.connect(lambda size: self.styleWanted.emit({"size": size}))

    def _toggle(self, letter, tip, part):
        button = QToolButton()
        button.setText(letter)
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setCheckable(True)
        font = QFont(button.font())
        font.setBold(part == "bold")
        font.setItalic(part == "italic")
        button.setFont(font)
        button.clicked.connect(lambda on: self.styleWanted.emit({part: on}))
        return button

    def _lay_out(self, delete_action):
        for box in (self.unit, self.family, self.size_box):
            box.setMinimumHeight(30)
        for widget in (self.unit, self.family, self.size_box, self.bold, self.italic, self.color):
            self.addWidget(widget)
        self.addAction(delete_action)
        self.widgetForAction(delete_action).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._done_action, self._drop_action = self.addWidget(self.done), self.addWidget(self.drop)
        for button in (self.bold, self.italic, self.color, self.done, self.drop):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def set_families(self, families):
        now = self.family.currentText()
        self.family.clear()
        self.family.addItems(families)
        self.family.setCurrentText(now)

    def show_state(self, style, typing, choosing):
        """style is the look of the text in hand, or None; typing and choosing say what the person is doing."""
        self._done_action.setVisible(typing)
        self._drop_action.setVisible(typing)
        self.unit.setEnabled(choosing)
        for widget in (self.family, self.size_box, self.bold, self.italic, self.color):
            widget.setEnabled(style is not None)
        if style:
            self._show_style(style)

    def _show_style(self, style):
        boxes = (self.family, self.size_box)
        for box in boxes:
            box.blockSignals(True)
        self.family.setCurrentText(style.family)
        if not self.size_box.hasFocus():
            self.size_box.setValue(style.size)
        for box in boxes:
            box.blockSignals(False)
        self.bold.setChecked(style.bold)
        self.italic.setChecked(style.italic)
        self._show_color(style.color)

    def _show_color(self, rgb):
        pix = QPixmap(32, 32)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor("#c3c8da"))
        painter.setBrush(QColor.fromRgbF(*rgb))
        painter.drawEllipse(3, 3, 26, 26)
        painter.end()
        self.color.setIcon(QIcon(pix))
        self._rgb = rgb

    def _pick_color(self):
        color = QColorDialog.getColor(QColor.fromRgbF(*self._rgb), self, "เลือกสีตัวอักษร")
        if color.isValid():
            self.styleWanted.emit({"color": (color.redF(), color.greenF(), color.blueF())})
