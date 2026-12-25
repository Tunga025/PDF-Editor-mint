"""A picture that floats over a page until the person has put it where it belongs."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QGraphicsObject, QHBoxLayout, QLabel, QPushButton, QWidget

from .language import tr

BLUE = QColor("#2b3fae")
HANDLE = 9          # dots on the screen
SMALLEST = 12.0     # points


class Placement(QGraphicsObject):
    """Drag it to move it, drag its corner to change its size."""

    def __init__(self, page, image: QImage, width):
        super().__init__(page)
        self.page, self.image = page, image
        self._width, self._shape = width, image.height() / image.width()
        self._resizing, self.changed = False, False
        self._hold = QPointF()  # from the place where it was taken to its own position
        self.setRotation(-page.rotation_)
        self.setZValue(5)
        self.setCursor(Qt.CursorShape.SizeAllCursor)

    def size_rect(self):
        return QRectF(0, 0, self._width, self._width * self._shape)

    def _handle(self):
        side = HANDLE / self.page.view.transform().m11()
        corner = self.size_rect().bottomRight()
        return QRectF(corner.x() - side, corner.y() - side, 2 * side, 2 * side)

    def boundingRect(self):
        return self.size_rect().united(self._handle()).adjusted(-2, -2, 2, 2)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(self.size_rect(), self.image)
        painter.setPen(QPen(BLUE, 0, Qt.PenStyle.DashLine))
        painter.drawRect(self.size_rect())
        painter.setPen(QPen(QColor("white"), 0))
        painter.setBrush(BLUE)
        painter.drawEllipse(self._handle())

    def center_on(self, point):
        """Put the middle at a point of the page."""
        middle = self.mapToParent(self.size_rect().center()) - self.pos()
        self.setPos(point - middle)

    def move_to_page(self, page, point):
        self.setParentItem(page)
        self.changed = True
        self.page = page
        self.setRotation(-page.rotation_)
        self.center_on(point)

    def page_rect(self) -> tuple:
        """Where it lies on the page, before the page is rotated."""
        r = self.mapRectToParent(self.size_rect())
        return r.left(), r.top(), r.right(), r.bottom()

    def take(self, scene_pos):
        """The mouse went down here: a drag now moves or resizes the picture."""
        self._resizing = self._handle().contains(self.mapFromScene(scene_pos))
        self._hold = self.pos() - self.page.mapFromScene(scene_pos)

    def mousePressEvent(self, event):
        self.take(event.scenePos())
        event.accept()

    def mouseMoveEvent(self, event):
        self.changed = True
        if self._resizing:
            corner = self.mapFromScene(event.scenePos())
            self.prepareGeometryChange()
            self._width = max(SMALLEST, corner.x(), corner.y() / self._shape)
            self.update()
            return
        self.setPos(self.page.mapFromScene(event.scenePos()) + self._hold)
        self._keep_on_page()

    def _keep_on_page(self):
        """Never let the middle leave the paper, or the picture could be lost."""
        middle = self.mapToParent(self.size_rect().center())
        inside = QPointF(min(max(middle.x(), 0), self.page.w), min(max(middle.y(), 0), self.page.h))
        self.setPos(self.pos() + inside - middle)

    def mouseReleaseEvent(self, event):
        self._resizing = False
        if self.scene() and self.scene().mouseGrabberItem() is self:
            self.ungrabMouse()


class PlacementBar(QWidget):
    """Tells how to place the picture and holds the buttons to finish."""
    placed, cancelled, removed = Signal(), Signal(), Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("findbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        hint = QLabel(tr("ลากเพื่อย้าย ลากมุมล่างขวาเพื่อปรับขนาด คลิกหน้าอื่นเพื่อย้ายไปหน้านั้น"))
        hint.setWordWrap(True)
        self.place, stop = QPushButton(tr("วางตรงนี้")), QPushButton(tr("ยกเลิก"))
        self.remove = QPushButton(tr("ลบลายเซ็น"))
        self.remove.setToolTip("Del")
        self.remove.clicked.connect(self.removed)
        self.place.setObjectName("main")
        self.place.setToolTip("Enter")
        stop.setToolTip("Esc")
        self.place.clicked.connect(self.placed)
        stop.clicked.connect(self.cancelled)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 6, 10, 6)
        row.addWidget(hint, 1)
        row.addWidget(self.remove)
        row.addWidget(stop)
        row.addWidget(self.place)
        self.hide()

    def show_for(self, placing, on_page_already):
        """Show or hide the bar. A signature that is on the page already can also be removed."""
        self.remove.setVisible(on_page_already)
        self.setVisible(placing)
