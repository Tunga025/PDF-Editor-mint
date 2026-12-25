"""Making a signature: drawn with the mouse or a pen, typed, or taken from a picture."""
from abc import abstractmethod

from PySide6.QtCore import QPointF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QIcon, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from . import savedsignatures
from .language import tr
from .messages import NAME, PICTURE_FILTER, show_error
from .paper import trimmed, without_paper
from .savedsignatures import png_bytes  # noqa: F401 (others take it from here)
from .settings import last_folder, remember_folder
from .tooldialog import ToolDialog

INKS = (("น้ำเงิน", "#1f3a93"), ("ดำ", "#111111"))
SHARPNESS = 4           # picture dots for each dot on the screen
LARGEST_PICTURE = 1600  # dots along the longer side


class SignatureSource(QWidget):
    """One way to make a signature. Each way answers picture() in its own manner."""
    changed = Signal()
    has_ink = True          # whether the colour of the ink can be chosen
    is_new = True           # whether it can still be remembered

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


def _pictures_to_open() -> str:
    """The filter for choosing a file. Photos of an iPhone are HEIC, which only some systems can open."""
    pictures = tr(PICTURE_FILTER)
    return pictures.replace(")", " *.heic)") if b"heic" in QImageReader.supportedImageFormats() else pictures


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
        path, _ = QFileDialog.getOpenFileName(self, tr("เลือกรูปลายเซ็น"), last_folder(), _pictures_to_open())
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
            self._sample.setPixmap(QPixmap.fromImage(picture.scaled(
                330, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)))
        elif self._original is not None:
            self._sample.setText(tr("ไม่พบลายเซ็นในรูปนี้\nลองเซ็นด้วยปากกาสีเข้มขึ้น แล้วถ่ายใหม่"))
        self.changed.emit()

    def picture(self):
        if self._original is None:
            return None
        return trimmed(without_paper(self._original) if self.clear_paper.isChecked() else self._original)


class RememberedSignature(SignatureSource):
    """One of the signatures from earlier times."""
    has_ink, is_new = False, False
    SHOWN = QSize(164, 70)

    def __init__(self):
        super().__init__()
        self.list = QListWidget()
        self.list.setObjectName("signatures")
        self.list.setAccessibleName(tr("ลายเซ็นที่จำไว้"))
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setIconSize(self.SHOWN)
        self.list.setGridSize(self.SHOWN + QSize(18, 18))
        self.list.setMinimumHeight(120)
        remove = QPushButton(tr("ลบลายเซ็นนี้"))
        remove.setAutoDefault(False)
        remove.clicked.connect(self._remove)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(remove)
        column = QVBoxLayout(self)
        column.addWidget(self.list, 1)
        column.addLayout(row)
        self._signatures = savedsignatures.every_one()
        for number, signature in enumerate(self._signatures, 1):
            item = QListWidgetItem(QIcon(self._shown(signature.image)), "")
            item.setData(Qt.ItemDataRole.AccessibleTextRole, tr("ลายเซ็นที่ {}", number))
            self.list.addItem(item)
        self.list.setCurrentRow(0)
        self.list.currentRowChanged.connect(lambda _: self.changed.emit())

    def _shown(self, image) -> QPixmap:
        """The signature in the middle of a picture that is as large for all of them."""
        ratio = self.devicePixelRatioF()
        ink = image.scaled(self.SHOWN * ratio, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        picture = QPixmap(self.SHOWN * ratio)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.drawImage((picture.width() - ink.width()) // 2, (picture.height() - ink.height()) // 2, ink)
        painter.end()
        picture.setDevicePixelRatio(ratio)
        return picture

    def is_empty(self) -> bool:
        return not self._signatures

    def picture(self):
        row = self.list.currentRow()
        return self._signatures[row].image if row >= 0 else None

    def _remove(self):
        row = self.list.currentRow()
        question = tr("ลบลายเซ็นนี้ออกจากที่จำไว้ไหม\nลายเซ็นที่วางในเอกสารแล้วยังอยู่เหมือนเดิม")
        if row < 0 or QMessageBox.question(self, NAME, question) != QMessageBox.StandardButton.Yes:
            return
        try:
            savedsignatures.forget(self._signatures[row])
        except OSError as error:
            show_error(self, tr("ลบลายเซ็นที่จำไว้ไม่ได้"), error)
            return
        del self._signatures[row]
        self.list.takeItem(row)
        self.changed.emit()


class SignatureDialog(ToolDialog):
    def __init__(self, parent):
        super().__init__(parent, tr("ใส่ลายเซ็น"), tr("เลือกตำแหน่ง"),
                         tr("วาด พิมพ์ชื่อ หรือใช้รูปลายเซ็นที่มีอยู่\n"
                            "แล้วกด เลือกตำแหน่ง เพื่อวางบนหน้าเอกสาร"))
        self.sources = QTabWidget()
        self.drawn, self.typed, self.from_picture = DrawnSignature(), TypedSignature(), PictureSignature()
        self.remembered = RememberedSignature()
        self.sources.addTab(self.drawn, tr("วาด"))
        self.sources.addTab(self.typed, tr("พิมพ์ชื่อ"))
        self.sources.addTab(self.from_picture, tr("ใช้รูปลายเซ็นของฉัน"))
        if not self.remembered.is_empty():
            self.sources.addTab(self.remembered, tr("ลายเซ็นที่จำไว้"))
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
        if not self.remembered.is_empty():
            self.sources.setCurrentWidget(self.remembered)

    def _source_changed(self):
        """Show only the choices that count for this way."""
        for choice, counts in ((self.ink, self.current().has_ink), (self.remember, self.current().is_new)):
            choice.setEnabled(counts)
            self.form.setRowVisible(choice, counts)

    def accept(self):
        super().accept()
        if self.result() and (self.remember.isChecked() or not self.current().is_new):
            self._keep(self.picture())

    def _keep(self, picture):
        """Remember a signature, and put one that was remembered already first."""
        try:
            savedsignatures.remember(picture)
        except OSError as error:
            show_error(self.parent(), tr("จำลายเซ็นไว้ไม่ได้ แต่ยังวางในเอกสารได้"), error)

    def _ink_changed(self):
        for source in (self.drawn, self.typed):
            source.set_ink(self.ink.currentData())

    def current(self) -> SignatureSource:
        return self.sources.currentWidget()

    def picture(self) -> QImage:
        return self.current().picture()

    def problem(self):
        return None if self.picture() is not None else tr("ยังไม่มีลายเซ็น วาด พิมพ์ชื่อ หรือเลือกรูปก่อน")
