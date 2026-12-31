"""Making a signature: drawn with the mouse or a pen, typed, or taken from a picture."""
from abc import abstractmethod

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)

from . import savedsignatures
from .language import tr
from .messages import show_error
from .paper import trimmed, without_paper
from .pictures import ask_picture, read_picture
from .tooldialog import ToolDialog

INKS = (("น้ำเงิน", "#1f3a93"), ("ดำ", "#111111"))
SHARPNESS = 4           # picture dots for each dot on the screen
LARGEST_PICTURE = 1600  # dots along the longer side


class SignatureSource(QWidget):
    """One way to make a signature. Each way answers picture() in its own manner."""
    changed = Signal()
    has_ink = True          # whether the colour of the ink can be chosen

    def __init__(self):
        super().__init__()
        self.ink = QColor(INKS[0][1])

    @abstractmethod
    def picture(self) -> QImage | None:
        """The signature on a see-through background, or None when there is none yet."""

    def set_ink(self, color):
        self.ink = QColor(color)
        self.update()
        self.changed.emit()


class DrawnSignature(SignatureSource):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(440, 190)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setAccessibleName(tr("พื้นที่เซ็นชื่อ"))
        self._strokes = []
        clear = QPushButton(tr("ล้าง"), self)
        clear.clicked.connect(self.clear)
        clear.setAutoDefault(False)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(clear)
        column = QVBoxLayout(self)
        column.addStretch()
        column.addLayout(row)

    def clear(self):
        self._strokes.clear()
        self.update()
        self.changed.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._strokes.append([event.position()])
            self.update()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton and self._strokes:
            self._strokes[-1].append(event.position())
            self.update()

    def mouseReleaseEvent(self, event):
        self.changed.emit()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#d6d1c7"), 1))
        painter.setBrush(QColor("white"))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        line = round(self.height() * 0.72)
        painter.drawLine(24, line, self.width() - 24, line)
        if not self._strokes:
            painter.setPen(QColor("#464a52"))
            painter.drawText(self.rect().adjusted(0, 0, 0, -40), Qt.AlignmentFlag.AlignCenter, tr("เซ็นชื่อที่นี่ด้วยเมาส์ ปากกา หรือนิ้ว"))
        self._draw_strokes(painter)

    def _draw_strokes(self, painter):
        painter.setPen(QPen(self.ink, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for stroke in self._strokes:
            painter.drawPath(self._smooth(stroke))

    @staticmethod
    def _smooth(points):
        path = QPainterPath(points[0])
        if len(points) == 1:
            path.lineTo(points[0] + QPointF(0.1, 0.1))
        for here, after in zip(points[1:], points[2:]):
            path.quadTo(here, (here + after) / 2)
        if len(points) > 1:
            path.lineTo(points[-1])
        return path

    def picture(self):
        if not self._strokes:
            return None
        image = QImage(self.size() * SHARPNESS, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(SHARPNESS, SHARPNESS)
        self._draw_strokes(painter)
        painter.end()
        return trimmed(image)


class TypedSignature(SignatureSource):
    STYLES = (("ลายมือ (อักษรอังกฤษ)", "Allura", False), ("ตัวเอียง", "Sarabun", True), ("ตัวมน", "Mitr", False),
              ("ตัวเรียบ", "Krub", False))

    def __init__(self):
        super().__init__()
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("พิมพ์ชื่อ"))
        self.name.setMinimumHeight(34)
        self.style_box = QComboBox()
        self.style_box.addItems([tr(title) for title, _, _ in self.STYLES])
        self.style_box.setCurrentIndex(1)
        self.style_box.setMinimumHeight(34)
        self._sample = QLabel()
        self._sample.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._sample.setMinimumHeight(110)
        self.name.textChanged.connect(self.changed)
        self.style_box.currentIndexChanged.connect(self.changed)
        self.changed.connect(self._show_sample)
        row = QHBoxLayout()
        row.addWidget(self.name, 1)
        row.addWidget(self.style_box)
        column = QVBoxLayout(self)
        column.addLayout(row)
        column.addWidget(self._sample, 1)

    def _font(self, size):
        _, family, slanted = self.STYLES[self.style_box.currentIndex()]
        font = QFont(family)
        font.setPixelSize(size)
        font.setItalic(slanted)
        return font

    def _show_sample(self):
        self._sample.setStyleSheet("")
        picture = self.picture()
        if picture is None:
            self._sample.clear()
            return
        ratio = self.devicePixelRatioF()
        room = self._sample.size() * ratio
        shown = QPixmap.fromImage(picture.scaled(room.boundedTo(picture.size() * (0.4 * ratio)), Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation))
        shown.setDevicePixelRatio(ratio)
        self._sample.setPixmap(shown)

    def picture(self):
        text = self.name.text().strip()
        if not text:
            return None
        font = self._font(160)
        measures = QFontMetricsF(font)
        margin = 80
        image = QImage(round(measures.horizontalAdvance(text)) + 2 * margin, round(measures.height()) + 2 * margin,
                       QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(font)
        painter.setPen(self.ink)
        painter.drawText(QPointF(margin, margin + measures.ascent()), text)
        painter.end()
        return trimmed(image)


class PictureSignature(SignatureSource):
    has_ink = False

    def __init__(self):
        super().__init__()
        self._original = None
        self.setAcceptDrops(True)
        choose = QPushButton(tr("เลือกรูปลายเซ็นจากเครื่อง…"))
        choose.setAutoDefault(False)
        choose.clicked.connect(self._choose)
        self.clear_paper = QCheckBox(tr("ลบพื้นกระดาษสีขาวออก ให้เหลือแต่ลายเซ็น"))
        self.clear_paper.setChecked(True)
        self.clear_paper.toggled.connect(self._show)
        self._sample = QLabel(tr("หรือลากรูปมาวางที่นี่\n"
                                 "\n"
                                 "เซ็นบนกระดาษขาว แล้วถ่ายรูปหรือสแกน\n"
                                 "ใช้ไฟล์ PNG หรือ JPG"))
        self._sample.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._sample.setMinimumHeight(120)
        area = QFrame()
        area.setObjectName("drop")
        inside = QVBoxLayout(area)
        inside.setContentsMargins(16, 16, 16, 12)
        inside.addWidget(choose, 0, Qt.AlignmentFlag.AlignHCenter)
        inside.addWidget(self._sample, 1)
        column = QVBoxLayout(self)
        column.addWidget(area, 1)
        column.addWidget(self.clear_paper)

    def dragEnterEvent(self, event):
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.load(next(url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()))
        event.acceptProposedAction()

    def _choose(self):
        path = ask_picture(self, tr("เลือกรูปลายเซ็น"))
        if path:
            self.load(path)

    def load(self, path):
        self._original = read_picture(path, LARGEST_PICTURE)
        if self._original is None:
            self._sample.setText(tr("เปิดรูปนี้ไม่ได้ ลองใช้ไฟล์ PNG หรือ JPG"))
            self.changed.emit()
            return
        self._show()

    def _show(self, *_):
        picture = self.picture()
        if picture is not None:
            self._sample.setPixmap(QPixmap.fromImage(picture.scaled(
                330, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)))
        elif self._original is not None:
            self._sample.setText(tr("ไม่พบลายเซ็นในรูปนี้\nลองเซ็นด้วยปากกาสีเข้มขึ้น แล้วถ่ายใหม่"))
        self.changed.emit()

    def picture(self):
        if self._original is None:
            return None
        return trimmed(without_paper(self._original) if self.clear_paper.isChecked() else self._original)


class SignatureDialog(ToolDialog):
    DRAWN, TYPED, FROM_PICTURE = range(3)

    def __init__(self, parent, way=FROM_PICTURE):
        super().__init__(parent, tr("เพิ่มลายเซ็น"), tr("ใช้ลายเซ็นนี้"),
                         tr("วาด พิมพ์ชื่อ หรือใช้รูปลายเซ็นที่มีอยู่ แล้วคลิกบนหน้าตรงที่จะวาง"), "sign")
        self.sources = QTabWidget()
        self.drawn, self.typed, self.from_picture = DrawnSignature(), TypedSignature(), PictureSignature()
        self.sources.addTab(self.drawn, tr("วาด"))
        self.sources.addTab(self.typed, tr("พิมพ์ชื่อ"))
        self.sources.addTab(self.from_picture, tr("ใช้รูปลายเซ็นของฉัน"))
        self.ink = QComboBox()
        self.ink.setMinimumHeight(30)
        for title, color in INKS:
            self.ink.addItem(tr(title), color)
        self.ink.currentIndexChanged.connect(self._ink_changed)
        self.remember = QCheckBox(tr("จำลายเซ็นนี้ไว้ใช้ครั้งต่อไป (เก็บในเครื่องนี้เท่านั้น)"))
        self.remember.setChecked(True)
        self.sources.currentChanged.connect(self._source_changed)
        self.form.addRow(self.sources)
        self.form.addRow(tr("สีหมึก"), self.ink)
        self.form.addRow(self.remember)
        self.add_note(tr("เป็นรูปลายเซ็นบนหน้าเอกสาร ไม่ใช่ลายเซ็นดิจิทัลแบบมีใบรับรอง"))
        self.sources.setCurrentIndex(way)
        self._source_changed()

    def _source_changed(self):
        """Show the colour of the ink only where it counts."""
        self.form.setRowVisible(self.ink, self.current().has_ink)

    def keep(self) -> bool:
        """Remember the signature for the next time if the person wants that. False when it is only for now."""
        if not self.remember.isChecked():
            return False
        try:
            savedsignatures.remember(self.picture())
        except OSError as error:
            show_error(self.parent(), tr("จำลายเซ็นไว้ไม่ได้ แต่ยังวางในเอกสารได้"), error)
            return False
        return True

    def _ink_changed(self):
        for source in (self.drawn, self.typed):
            source.set_ink(self.ink.currentData())

    def current(self) -> SignatureSource:
        return self.sources.currentWidget()

    def picture(self) -> QImage:
        return self.current().picture()

    def problem(self):
        return None if self.picture() is not None else tr("ยังไม่มีลายเซ็น วาด พิมพ์ชื่อ หรือเลือกรูปก่อน")
