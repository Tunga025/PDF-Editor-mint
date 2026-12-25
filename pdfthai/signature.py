"""Making a signature: drawn with the mouse or a pen, typed, or taken from a picture."""
from abc import abstractmethod

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QImageReader, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from .language import tr
from .messages import PICTURE_FILTER
from .settings import last_folder, remember_folder
from .tooldialog import ToolDialog

INKS = (("น้ำเงิน", "#1f3a93"), ("ดำ", "#111111"))
SHARPNESS = 4           # picture dots for each dot on the screen
LARGEST_PICTURE = 1600  # dots along the longer side
PAPER_MAP = 240         # dots along the longer side of the small picture that shows only the paper
THICKEST_LINE = 9       # dots in that small picture; half the width of ink that is told from a shadow


def png_bytes(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def trimmed(image: QImage) -> QImage | None:
    """The image without its empty edges, or None when nothing is drawn on it."""
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    stride, data = image.bytesPerLine(), bytes(image.constBits())
    rows = [data[y * stride + 3:(y + 1) * stride:4] for y in range(image.height())]  # how solid each dot is
    used = [y for y, row in enumerate(rows) if any(row)]
    if not used:
        return None
    left = min(len(rows[y]) - len(rows[y].lstrip(b"\0")) for y in used)
    right = max(len(rows[y].rstrip(b"\0")) for y in used)
    return image.copy(QRect(left, used[0], right - left, used[-1] - used[0] + 1))


def _spread(gray: bytes, width: int, height: int, reach: int, pick) -> bytes:
    """Give every dot the lightest (pick is max) or darkest (min) shade within reach of it."""
    def along(data, length):
        lines = (data[at:at + length] for at in range(0, len(data), length))
        return b"".join(bytes(pick(line[max(0, x - reach):x + reach + 1]) for x in range(length)) for line in lines)

    def turned(data, length):
        return b"".join(data[x::length] for x in range(length))

    across = along(gray, width)
    return turned(along(turned(across, width), height), height)


def _bare_paper(gray: QImage) -> QImage:
    """The paper as it would look without the ink, shadows included.

    Lines of ink are thin: when the light dots grow they cover the ink, and when the dark
    ones grow back by as much, the shadows stand where they were and the ink is gone.
    """
    small = gray.scaled(PAPER_MAP, PAPER_MAP, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    small = small.convertToFormat(QImage.Format.Format_Grayscale8)
    width, height, stride = small.width(), small.height(), small.bytesPerLine()
    data = bytes(small.constBits())
    shades = b"".join(data[y * stride:y * stride + width] for y in range(height))
    lightest = sorted(shades)[len(shades) * 7 // 10]
    paper = _spread(_spread(shades, width, height, THICKEST_LINE, max), width, height, THICKEST_LINE, min)
    paper = bytes(max(shade, lightest * 2 // 5) for shade in paper)  # a large blot of ink is not a shadow
    picture = QImage(paper, width, height, width, QImage.Format.Format_Grayscale8)
    return picture.scaled(gray.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _evenly_lit(image: QImage) -> QImage:
    """The picture in grey with the light of the paper divided out, so that all of the paper is white."""
    even = QImage(image.size(), QImage.Format.Format_RGB32)
    even.fill(Qt.GlobalColor.white)
    painter = QPainter(even)
    painter.drawImage(0, 0, image)
    painter.end()
    gray = even.convertToFormat(QImage.Format.Format_Grayscale8)
    light = _bare_paper(gray).convertToFormat(QImage.Format.Format_RGB32)
    light.invertPixels()
    even = gray.convertToFormat(QImage.Format.Format_RGB32)
    painter = QPainter(even)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_ColorDodge)  # divides by the inverse
    painter.drawImage(0, 0, light)
    painter.end()
    return even.convertToFormat(QImage.Format.Format_Grayscale8)


# How solid to draw each shade: from ink to nothing well below white, so that edges stay smooth.
_SOLID = bytes(min(255, max(0, (200 - shade) * 255 // 90)) for shade in range(256))


def without_paper(image: QImage) -> QImage:
    """Turn the light paper of a photographed or scanned signature see-through."""
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    even = _evenly_lit(image)
    solid, solid_stride = bytes(even.constBits()).translate(_SOLID), even.bytesPerLine()
    data, stride, width = bytearray(image.constBits()), image.bytesPerLine(), image.width()
    for y in range(image.height()):
        dots = slice(y * stride + 3, y * stride + 4 * width, 4)
        data[dots] = bytes(map(min, data[dots], solid[y * solid_stride:y * solid_stride + width]))
    return QImage(bytes(data), width, image.height(), stride, QImage.Format.Format_ARGB32).copy()


class SignatureSource(QWidget):
    """One way to make a signature. Each way answers picture() in its own manner."""
    changed = Signal()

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
        painter.setPen(QPen(QColor("#b5c0bc"), 1))
        painter.setBrush(QColor("white"))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        line = round(self.height() * 0.72)
        painter.drawLine(24, line, self.width() - 24, line)
        if not self._strokes:
            painter.setPen(QColor("#55636b"))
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
        from PySide6.QtGui import QPixmap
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
        path, _ = QFileDialog.getOpenFileName(self, tr("เลือกรูปลายเซ็น"), last_folder(), tr(PICTURE_FILTER))
        if path:
            self.load(path)

    def load(self, path):
        reader = QImageReader(path)
        reader.setAutoTransform(True)  # photos from a phone say which way is up
        image = reader.read()
        if image.isNull():
            self._original = None
            self._sample.setText(tr("เปิดรูปนี้ไม่ได้ ลองใช้ไฟล์ PNG หรือ JPG"))
            self.changed.emit()
            return
        remember_folder(path)
        if max(image.width(), image.height()) > LARGEST_PICTURE:
            image = image.scaled(LARGEST_PICTURE, LARGEST_PICTURE, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        self._original = image
        self._show()

    def _show(self, *_):
        picture = self.picture()
        if picture is not None:
            from PySide6.QtGui import QPixmap
            self._sample.setPixmap(QPixmap.fromImage(picture.scaled(
                330, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)))
        self.changed.emit()

    def picture(self):
        if self._original is None:
            return None
        return trimmed(without_paper(self._original) if self.clear_paper.isChecked() else self._original)


class SignatureDialog(ToolDialog):
    def __init__(self, parent):
        super().__init__(parent, tr("ใส่ลายเซ็น"), tr("เลือกตำแหน่ง"),
                         tr("วาด พิมพ์ชื่อ หรือใช้รูปลายเซ็นที่มีอยู่\n"
                            "แล้วกด เลือกตำแหน่ง เพื่อวางบนหน้าเอกสาร"))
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
        self.sources.currentChanged.connect(lambda _: self.ink.setEnabled(self.current() is not self.from_picture))
        self.form.addRow(self.sources)
        self.form.addRow(tr("สีหมึก"), self.ink)
        self.add_note(tr("เป็นรูปลายเซ็นบนหน้าเอกสาร ไม่ใช่ลายเซ็นดิจิทัลแบบมีใบรับรอง"))

    def _ink_changed(self):
        for source in (self.drawn, self.typed):
            source.set_ink(self.ink.currentData())

    def current(self) -> SignatureSource:
        return self.sources.currentWidget()

    def picture(self) -> QImage:
        return self.current().picture()

    def problem(self):
        return None if self.picture() is not None else tr("ยังไม่มีลายเซ็น วาด พิมพ์ชื่อ หรือเลือกรูปก่อน")
