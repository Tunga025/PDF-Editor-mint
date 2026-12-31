"""A picture that floats over a page until the person has put it where it belongs."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QGraphicsObject

from .theme import DEEP

HANDLE = 5          # dots on the screen, half the side of the square at a corner
GRIP = 10           # dots around a corner that still take hold of it
SMALLEST = 12.0     # points



def paint_frame(painter, box, squares):
    """A dashed frame with small squares at its corners: this can be moved."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(DEEP), 1.5, Qt.PenStyle.DashLine)
    pen.setCosmetic(True)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(box)
    pen.setStyle(Qt.PenStyle.SolidLine)
    painter.setPen(pen)
    painter.setBrush(QColor("#ffffff"))
    for square in squares:
        painter.drawRect(square)


class Placement(QGraphicsObject):
    """Drag it to move it, drag a corner to change its size."""

    def __init__(self, page, image: QImage, width):
        super().__init__(page)
        self.page, self.image = page, image
        self._width, self._shape = width, image.height() / image.width()
        self._corner, self.changed = None, False   # the corner that is being dragged
        self._hold = QPointF()  # from the place where it was taken to its own position
        self.setRotation(-page.rotation_)
        self.setZValue(5)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setAcceptHoverEvents(True)

    def size_rect(self):
        return QRectF(0, 0, self._width, self._width * self._shape)

    def _corners(self):
        box = self.size_rect()
        return box.topLeft(), box.topRight(), box.bottomRight(), box.bottomLeft()

    def corner_at(self, scene_pos) -> int | None:
        """Which corner, clockwise from the top left, is at a place."""
        pos, near = self.mapFromScene(scene_pos), GRIP / self.page.view.transform().m11()
        away = [(corner - pos).manhattanLength() for corner in self._corners()]
        nearest = min(range(4), key=away.__getitem__)
        return nearest if away[nearest] <= 1.5 * near else None

    def _square(self, corner):
        side = HANDLE / self.page.view.transform().m11()
        return QRectF(corner.x() - side, corner.y() - side, 2 * side, 2 * side)

    def boundingRect(self):
        side = GRIP / self.page.view.transform().m11() + 2
        return self.size_rect().adjusted(-side, -side, side, side)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(self.size_rect(), self.image)
        paint_frame(painter, self.size_rect(), [self._square(corner) for corner in self._corners()])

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
        self._corner = self.corner_at(scene_pos)
        self._hold = self.pos() - self.page.mapFromScene(scene_pos)

    def hoverMoveEvent(self, event):
        corner = self.corner_at(event.scenePos())
        leaning = corner is not None and (corner % 2 == 0) == (self.page.rotation_ % 180 == 0)
        self.setCursor(Qt.CursorShape.SizeAllCursor if corner is None else
                       Qt.CursorShape.SizeFDiagCursor if leaning else Qt.CursorShape.SizeBDiagCursor)

    def mousePressEvent(self, event):
        self.take(event.scenePos())
        event.accept()

    def mouseMoveEvent(self, event):
        self.changed = True
        if self._corner is not None:
            self._resize_to(self.mapFromScene(event.scenePos()))
        else:
            self.setPos(self.page.mapFromScene(event.scenePos()) + self._hold)
            self._keep_on_page()
        self.page.view.shifted.emit()

    def _resize_to(self, pos):
        """Bring the corner in hand to pos. The corner across from it stays where it is."""
        across = (self._corner + 2) % 4
        fixed = self._corners()[across]
        rests_at = self.mapToParent(fixed)
        right, down = 1 if self._corner in (1, 2) else -1, 1 if self._corner in (2, 3) else -1
        self.prepareGeometryChange()
        self._width = max(SMALLEST, (pos.x() - fixed.x()) * right, (pos.y() - fixed.y()) * down / self._shape)
        self.setPos(self.pos() + rests_at - self.mapToParent(self._corners()[across]))
        self.update()

    def _keep_on_page(self):
        """Never let the middle leave the paper, or the picture could be lost."""
        middle = self.mapToParent(self.size_rect().center())
        inside = QPointF(min(max(middle.x(), 0), self.page.w), min(max(middle.y(), 0), self.page.h))
        self.setPos(self.pos() + inside - middle)

    def mouseReleaseEvent(self, event):
        self._corner = None
        if self.scene() and self.scene().mouseGrabberItem() is self:
            self.ungrabMouse()
