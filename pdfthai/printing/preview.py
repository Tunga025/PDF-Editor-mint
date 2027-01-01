"""Shows the paper as it will leave the printer."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ..icons import icon
from ..language import tr
from ..parts import Paragraph
from ..thai import with_places_to_wrap
from ..theme import DEEP, SOFT
from .pictures import KEPT, PagePictures, SidePainter
from .plan import View

APART = 26          # points between the sheets of a poster
MARGIN = 6          # pixels around the paper, for its shadow
FOLD_NOTE = 28      # pixels below the paper for the words about folding
WAIT = 40           # milliseconds; choices that follow each other quickly are drawn once


class PaperView(QWidget):
    """Draws one view of the plan as large as there is room for."""

    def __init__(self, document):
        super().__init__()
        self._pictures = PagePictures(document, KEPT)
        self._view, self._look = None, (False, True)
        self._drawn = QPixmap()
        self.setMinimumSize(200, 150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._timer = QTimer(self, singleShot=True, interval=WAIT, timeout=self.draw_now)

    @property
    def sizes(self):
        return self._pictures.sizes

    def sizeHint(self):
        return QSize(380, 540)

    def show_view(self, view: View | None, gray=False, highlights=True):
        self._view, self._look = view, (gray, highlights)
        self._timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._timer.start()

    def draw_now(self):
        """Draw the view at the size and sharpness of the screen."""
        self._timer.stop()
        ratio = self.devicePixelRatioF()
        self._drawn = QPixmap(self.size() * ratio)
        self._drawn.setDevicePixelRatio(ratio)
        self._drawn.fill(Qt.GlobalColor.transparent)
        painter = QPainter(self._drawn)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._view is None:
            painter.setPen(QColor(SOFT))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, with_places_to_wrap(tr("ยังไม่มีหน้าให้แสดง")))
        else:
            self._draw_sheets(painter, ratio)
        painter.end()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(self.rect(), self._drawn)

    def _draw_sheets(self, painter, ratio):
        sides = self._view.sides
        across = round(len(sides) ** 0.5)
        paper, folded = sides[0].paper, sides[0].folded
        step_x, step_y = paper.width + APART, paper.height + APART
        whole_width, whole_height = step_x * across - APART, step_y * across - APART
        room_x, room_y = self.width() - 2 * MARGIN, self.height() - 2 * MARGIN - (FOLD_NOTE if folded else 0)
        scale = min(room_x / whole_width, room_y / whole_height)
        left, top = MARGIN + (room_x - whole_width * scale) / 2, MARGIN + (room_y - whole_height * scale) / 2
        artist = SidePainter(self._pictures, scale * ratio, *self._look)
        for number, side in enumerate(sides):
            painter.save()
            painter.translate(left + number % across * step_x * scale, top + number // across * step_y * scale)
            self._draw_sheet(painter, side, scale, artist)
            painter.restore()

    def _draw_sheet(self, painter, side, scale, artist):
        paper = QRectF(0, 0, side.paper.width * scale, side.paper.height * scale)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(31, 42, 51, 28))
        painter.drawRect(paper.adjusted(-1, 0, 1, 2))
        painter.setBrush(Qt.GlobalColor.white)
        painter.drawRect(paper)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.save()
        painter.scale(scale, scale)
        artist.draw(painter, side)
        painter.restore()
        if side.folded:
            self._draw_fold(painter, paper)

    @staticmethod
    def _draw_fold(painter, paper):
        painter.setPen(QPen(QColor(DEEP), 1.5, Qt.PenStyle.DashLine))
        middle = paper.width() / 2
        painter.drawLine(QPointF(middle, 0), QPointF(middle, paper.height()))
        note = QRectF(0, paper.height(), paper.width(), FOLD_NOTE)
        painter.drawText(note, Qt.AlignmentFlag.AlignCenter, tr("พับตามเส้นประ"))


class Preview(QWidget):
    """The paper, with buttons to look at every side."""

    def __init__(self, document):
        super().__init__()
        self.setObjectName("printPreview")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumWidth(260)
        self._views, self._at, self._sheets = [], 0, 0
        self._both_sides, self._look = False, (False, True)
        self.paper = PaperView(document)
        heading = QLabel(tr("ตัวอย่างก่อนพิมพ์"))
        heading.setObjectName("formSection")
        self.size_note, self.where = QLabel(), Paragraph(alignment=Qt.AlignmentFlag.AlignCenter)
        self.size_note.setObjectName("quiet")
        self.back = self._arrow("previous", tr("ดูแผ่นก่อนหน้า"), -1)
        self.next = self._arrow("next", tr("ดูแผ่นถัดไป"), 1)
        head, foot = QHBoxLayout(), QHBoxLayout()
        head.addWidget(heading)
        head.addStretch()
        head.addWidget(self.size_note)
        foot.addWidget(self.back)
        foot.addWidget(self.where, 1)
        foot.addWidget(self.next)
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 14, 12, 14)
        column.setSpacing(10)
        column.addLayout(head)
        column.addWidget(self.paper, 1)
        column.addLayout(foot)

    def sizeHint(self):
        return QSize(420, 600)

    def _arrow(self, picture, tip, step):
        button = QPushButton()
        button.setIcon(icon(picture))
        button.setObjectName("arrow")
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setAutoDefault(False)
        button.setFixedSize(36, 36)
        button.clicked.connect(lambda: self.go_to(self._at + step))
        return button

    def show_plan(self, plan, gray, highlights):
        """Start with the first side of a plan. None: there is nothing to print."""
        self._views = plan.views() if plan else []
        self._sheets = plan.sheet_count if plan else 0
        self._both_sides = bool(plan and plan.both_sides)
        self._look = gray, highlights
        self.go_to(0)

    def go_to(self, number):
        last = len(self._views) - 1
        self._at = max(0, min(number, last))
        view = self._views[self._at] if self._views else None
        self.paper.show_view(view, *self._look)
        self.back.setEnabled(self._at > 0)
        self.next.setEnabled(self._at < last)
        self.where.setText(self._place(view) if view else "")

    def _place(self, view):
        if len(view.sides) > 1:
            return tr("หน้า {} แบ่งพิมพ์ {} แผ่น", view.sides[0].places[0].page + 1, len(view.sides))
        if not self._both_sides:
            return tr("แผ่นที่ {} จาก {}", view.sheet, self._sheets)
        if view.back:
            return tr("แผ่นที่ {} จาก {} (ด้านหลัง)", view.sheet, self._sheets)
        return tr("แผ่นที่ {} จาก {} (ด้านหน้า)", view.sheet, self._sheets)
