"""Making a signature: drawn with the mouse or a pen, typed, or taken from a picture."""
from abc import abstractmethod
from functools import lru_cache

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QImageReader, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from .messages import PICTURE_FILTER
from .settings import last_folder, remember_folder
from .tooldialog import ToolDialog

INKS = (("น้ำเงิน", "#1f3a93"), ("ดำ", "#111111"))
SHARPNESS = 4           # picture dots for each dot on the screen
LARGEST_PICTURE = 1600  # dots along the longer side
DARKEST_PAPER = 120     # a shade below this is not paper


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


def _paper_shade(gray: bytes) -> int:
    """How light the paper is, from 0 to 255. Photos taken indoors have grey paper."""
    left = len(gray) * 3 // 10
    for shade in range(255, DARKEST_PAPER, -1):
        left -= gray.count(shade)
        if left <= 0:
            return shade
    return 255


def _local_papers(gray: bytes, stride: int, width: int, height: int, side: int) -> list[list[int]]:
    """The shade of the paper in each square of the picture, because a shadow makes one side darker."""
    step = max(1, side // 24)
    lightest = []
    for top in range(0, height, side):
        rows = [gray[y * stride:y * stride + width] for y in range(top, min(top + side, height), step)]
        dots = [sorted(b"".join(row[x:x + side:step] for row in rows)) for x in range(0, width, side)]
        lightest.append([square[len(square) * 9 // 10] for square in dots])
    # A square that is full of ink borrows from the ones around it, and never goes far below the whole picture.
    lowest = _paper_shade(gray) // 2
    return [[max(lowest, *(shade for row in lightest[max(0, r - 1):r + 2] for shade in row[max(0, c - 1):c + 2]))
             for c in range(len(lightest[r]))] for r in range(len(lightest))]


@lru_cache(maxsize=256)
def _solidity(paper: int) -> bytes:
    """How solid to draw each shade: from ink to nothing well below the shade of the paper, so that edges stay smooth."""
    ink, clear = paper * 110 // 255, paper * 200 // 255
    return bytes(min(255, max(0, (clear - shade) * 255 // (clear - ink))) for shade in range(256))


def without_paper(image: QImage) -> QImage:
    """Turn the light paper of a photographed or scanned signature see-through."""
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    width, height = image.width(), image.height()
    on_white = QImage(image.size(), QImage.Format.Format_RGB32)
    on_white.fill(Qt.GlobalColor.white)
    painter = QPainter(on_white)
    painter.drawImage(0, 0, image)
    painter.end()
    shades = on_white.convertToFormat(QImage.Format.Format_Grayscale8)
    gray, gray_stride = bytes(shades.constBits()), shades.bytesPerLine()
    side = max(24, width // 24, height // 24)
    papers = _local_papers(gray, gray_stride, width, height, side)
    data, stride = bytearray(image.constBits()), image.bytesPerLine()
    for y in range(height):
        line = b"".join(gray[y * gray_stride + x:y * gray_stride + min(x + side, width)].translate(_solidity(paper))
                        for x, paper in zip(range(0, width, side), papers[y // side]))
        old = data[y * stride + 3:y * stride + width * 4:4]
        data[y * stride + 3:y * stride + width * 4:4] = bytes(map(min, line, old))
    return QImage(bytes(data), width, height, stride, QImage.Format.Format_ARGB32).copy()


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
        self.setAccessibleName("พื้นที่เซ็นชื่อ")
        self._strokes = []
        clear = QPushButton("ล้าง", self)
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
            painter.drawText(self.rect().adjusted(0, 0, 0, -40), Qt.AlignmentFlag.AlignCenter, "เซ็นชื่อที่นี่ด้วยเมาส์ ปากกา หรือนิ้ว")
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
        self.name.setPlaceholderText("พิมพ์ชื่อ")
        self.name.setMinimumHeight(34)
        self.style_box = QComboBox()
        self.style_box.addItems([title for title, _, _ in self.STYLES])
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
        choose = QPushButton("เลือกรูปลายเซ็นจากเครื่อง…")
        choose.setAutoDefault(False)
        choose.clicked.connect(self._choose)
        self.clear_paper = QCheckBox("ลบพื้นกระดาษสีขาวออก ให้เหลือแต่ลายเซ็น")
        self.clear_paper.setChecked(True)
        self.clear_paper.toggled.connect(self._show)
        self._sample = QLabel("หรือลากรูปมาวางที่นี่\n\nเซ็นบนกระดาษขาว แล้วถ่ายรูปหรือสแกน\nใช้ไฟล์ PNG หรือ JPG")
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
        path, _ = QFileDialog.getOpenFileName(self, "เลือกรูปลายเซ็น", last_folder(), PICTURE_FILTER)
        if path:
            self.load(path)

    def load(self, path):
        reader = QImageReader(path)
        reader.setAutoTransform(True)  # photos from a phone say which way is up
        image = reader.read()
        if image.isNull():
            self._original = None
            self._sample.setText("เปิดรูปนี้ไม่ได้ ลองใช้ไฟล์ PNG หรือ JPG")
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
        super().__init__(parent, "ใส่ลายเซ็น", "เลือกตำแหน่ง",
                         "วาด พิมพ์ชื่อ หรือใช้รูปลายเซ็นที่มีอยู่\nแล้วกด เลือกตำแหน่ง เพื่อวางบนหน้าเอกสาร")
        self.sources = QTabWidget()
        self.drawn, self.typed, self.from_picture = DrawnSignature(), TypedSignature(), PictureSignature()
        self.sources.addTab(self.drawn, "วาด")
        self.sources.addTab(self.typed, "พิมพ์ชื่อ")
        self.sources.addTab(self.from_picture, "ใช้รูปลายเซ็นของฉัน")
        self.ink = QComboBox()
        self.ink.setMinimumHeight(30)
        for title, color in INKS:
            self.ink.addItem(title, color)
        self.ink.currentIndexChanged.connect(self._ink_changed)
        self.sources.currentChanged.connect(lambda _: self.ink.setEnabled(self.current() is not self.from_picture))
        self.form.addRow(self.sources)
        self.form.addRow("สีหมึก", self.ink)
        self.add_note("เป็นรูปลายเซ็นบนหน้าเอกสาร ไม่ใช่ลายเซ็นดิจิทัลแบบมีใบรับรอง")

    def _ink_changed(self):
        for source in (self.drawn, self.typed):
            source.set_ink(self.ink.currentData())

    def current(self) -> SignatureSource:
        return self.sources.currentWidget()

    def picture(self) -> QImage:
        return self.current().picture()

    def problem(self):
        return None if self.picture() is not None else "ยังไม่มีลายเซ็น วาด พิมพ์ชื่อ หรือเลือกรูปก่อน"
