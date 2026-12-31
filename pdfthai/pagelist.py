"""Small pictures of the pages, which can be chosen and dragged into order: a strip beside the page, and a grid."""
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QAbstractItemView, QListView, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate

from .icons import tinted
from .language import tr
from .theme import DEEP, EDGE, FAINT, ORANGE, SOFT, px

PICTURE = Qt.ItemDataRole.UserRole


class _PageDrawer(QStyledItemDelegate):
    """Draws a page with its number below. A chosen one has an orange frame, and in the grid a check mark."""

    def __init__(self, pages):
        super().__init__(pages)
        self._pages = pages

    def paint(self, painter, option, index):
        chosen = bool(option.state & QStyle.StateFlag.State_Selected)
        room = self._pages.picture_place(option.rect)
        picture = index.data(PICTURE)
        page = room
        if picture:
            size = picture.deviceIndependentSize().toSize()
            page = QRect(QPoint(), size)
            page.moveCenter(room.center())
            page.moveBottom(room.bottom())
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(EDGE), 1))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRect(QRectF(page).adjusted(-0.5, -0.5, 0.5, 0.5))
        if picture:
            painter.drawPixmap(page, picture)
        if chosen:
            self._paint_frame(painter, page)
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.setPen(QPen(QColor("#ffc478"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(page).adjusted(-3, -3, 3, 3), 4, 4)
        self._paint_caption(painter, option.rect, room, index, chosen)
        painter.restore()

    def _paint_frame(self, painter, page):
        painter.setPen(QPen(QColor(DEEP), 2.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(page).adjusted(-3.5, -3.5, 3.5, 3.5), 5, 5)
        if self._pages.has_marks:
            side = px(30)
            badge = QRectF(page.right() - side / 2, page.top() - side / 2, side, side)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(DEEP))
            painter.drawEllipse(badge)
            check = badge.adjusted(side * 0.2, side * 0.2, -side * 0.2, -side * 0.2)
            dots = tinted("check", "#ffffff", round(check.width() * self._pages.devicePixelRatioF()))
            painter.drawPixmap(check, dots, QRectF(dots.rect()))

    def _paint_caption(self, painter, whole, room, index, chosen):
        font = QFont("Anuphan")
        font.setPixelSize(px(self._pages.caption_size))
        font.setWeight(QFont.Weight.DemiBold if chosen else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(ORANGE if chosen else SOFT if self._pages.has_marks else FAINT))
        below = QRect(whole.left(), room.bottom() + px(8), whole.width(), px(24))
        painter.drawText(below, Qt.AlignmentFlag.AlignCenter, index.data(Qt.ItemDataRole.DisplayRole))


class PagePictures(QListWidget):
    """What the strip and the grid share."""
    reordered = Signal(list, list)      # the new order, and the pages that were moved
    has_marks = False       # whether a chosen page has a check mark
    caption_size = 13.5
    PICTURE_SIZE = STEP = QSize()       # of a picture, and from one page to the next

    def __init__(self, name):
        super().__init__()
        self.setObjectName(name)
        self.setAccessibleName(tr("รายการหน้า"))
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Snap)
        self.setGridSize(self._step())
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setItemDelegate(_PageDrawer(self))
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._document, self._target = None, None   # where dragged pages would go
        self.verticalScrollBar().valueChanged.connect(self._draw_visible)

    @classmethod
    def _step(cls):
        return QSize(px(cls.STEP.width()), px(cls.STEP.height()))

    @classmethod
    def _picture_size(cls):
        return QSize(px(cls.PICTURE_SIZE.width()), px(cls.PICTURE_SIZE.height()))

    def picture_place(self, item_rect) -> QRect:
        """Where the picture of an item goes."""
        size = self._picture_size()
        return QRect(item_rect.x() + (item_rect.width() - size.width()) // 2, item_rect.y() + px(18), size.width(), size.height())

    def caption(self, number) -> str:
        return str(number + 1)

    def columns(self) -> int:
        return 1

    # -- filling -----------------------------------------------------------

    def show_document(self, document, chosen=()):
        """List the pages of document and choose some of them."""
        self._document = document
        self.blockSignals(True)
        self.clear()
        for number in range(document.page_count):
            item = QListWidgetItem(self.caption(number))
            item.setSizeHint(self._step())
            self.addItem(item)
        self.choose(chosen)
        self.blockSignals(False)
        self._draw_visible()

    def choose(self, numbers):
        """Mark exactly these pages."""
        wanted = [number for number in numbers if number < self.count()]
        self.clearSelection()
        if wanted:
            self.setCurrentRow(wanted[0])
        for item in (self.item(number) for number in wanted):
            if not item.isSelected():
                item.setSelected(True)

    def show_nothing(self):
        self._document = None
        self.clear()

    def refresh(self):
        """Draw the pictures again, because the pages have changed."""
        for row in range(self.count()):
            self.item(row).setData(PICTURE, None)
        self._draw_visible()

    def _draw_visible(self, *_):
        """Draw only the pictures in sight."""
        if not self._document:
            return
        height, columns = self.gridSize().height(), self.columns()
        first = max(0, self.verticalScrollBar().value() // height) * columns
        shown = (self.viewport().height() // height + 2) * columns
        last = min(self.count(), self._document.page_count, first + shown)
        waiting = (row for row in range(first, last) if not self.item(row).data(PICTURE))
        for row in waiting:
            self.item(row).setData(PICTURE, self._picture(row))

    def _picture(self, number) -> QPixmap:
        width, height, rotation = self._document.geometry(number)
        shown = (height, width) if rotation in (90, 270) else (width, height)
        ratio, size = self.devicePixelRatioF(), self._picture_size()
        scale = min(size.width() / shown[0], size.height() / shown[1]) * ratio
        w, h, stride, data = self._document.render(number, scale)
        image = QImage(data, w, h, stride, QImage.Format.Format_RGB888).transformed(QTransform().rotate(rotation))
        picture = QPixmap.fromImage(image)
        picture.setDevicePixelRatio(ratio)
        return picture

    def selected(self) -> list[int]:
        return sorted(self.row(item) for item in self.selectedItems())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        bar = self.verticalScrollBar().sizeHint().width()
        spare = self.width() - bar - self.columns() * self._step().width()
        self.setViewportMargins(max(0, spare // 2 + bar // 2), 0, 0, 0)
        self._draw_visible()

    # -- dragging ----------------------------------------------------------

    def _gap_at(self, pos) -> int:
        """Between which pages a place lies: before the page with the answered number."""
        raise NotImplementedError

    def _gap_line(self, gap) -> tuple[QPointF, QPointF]:
        """Where the line goes that shows a gap."""
        raise NotImplementedError

    def dragMoveEvent(self, event):
        super().dragMoveEvent(event)
        if event.source() is self:
            event.accept()
            self._target = self._gap_at(event.position().toPoint())
            self.viewport().update()

    def dragLeaveEvent(self, event):
        super().dragLeaveEvent(event)
        self._target = None
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._target is None:
            return
        start, end = self._gap_line(self._target)
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(DEEP), px(5), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(start, end)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(DEEP))
        painter.drawEllipse(start, px(6), px(6))

    def dropEvent(self, event):
        """Work out the new order here; the list is made anew from the document afterwards."""
        gap, self._target = self._gap_at(event.position().toPoint()), None
        moving = self.selected()
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        rest = [number for number in range(self.count()) if number not in moving]
        at = gap - sum(1 for number in moving if number < gap)
        order = rest[:at] + moving + rest[at:]
        self.viewport().update()
        if moving and order != list(range(self.count())):
            self.reordered.emit(order, list(range(at, at + len(moving))))


class PageList(PagePictures):
    """The strip beside the page."""
    PICTURE_SIZE, STEP = QSize(96, 134), QSize(150, 176)

    def __init__(self):
        super().__init__("pages")
        self.setFlow(QListView.Flow.TopToBottom)
        self.setWrapping(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

    def _gap_at(self, pos):
        y = pos.y() + self.verticalScrollBar().value()
        return max(0, min(self.count(), round(y / self.gridSize().height())))

    def _gap_line(self, gap):
        y = gap * self.gridSize().height() - self.verticalScrollBar().value() + px(5)
        middle, half = self._step().width() / 2, self._picture_size().width() / 2
        return QPointF(middle - half, y), QPointF(middle + half, y)


class PageGrid(PagePictures):
    """All pages next to each other. A click chooses a page, another click lets go of it."""
    PICTURE_SIZE, STEP = QSize(124, 176), QSize(220, 232)
    has_marks, caption_size = True, 15

    def __init__(self):
        super().__init__("grid")
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)

    def caption(self, number):
        return tr("หน้า {}", number + 1)

    def columns(self):
        room = self.width() - self.verticalScrollBar().sizeHint().width() - 2 * self.frameWidth()
        return max(1, room // self._step().width())

    def _gap_at(self, pos):
        step, columns = self._step(), self.columns()
        row = max(0, (pos.y() + self.verticalScrollBar().value()) // step.height())
        column = max(0, min(columns, round(pos.x() / step.width())))
        return min(self.count(), row * columns + column)

    def _gap_line(self, gap):
        step, columns = self._step(), self.columns()
        row, column = divmod(gap, columns)
        if gap == self.count() and gap and not column:
            row, column = row - 1, columns  # after the last page of a full row
        x = max(px(6), column * step.width())
        y = row * step.height() - self.verticalScrollBar().value()
        return QPointF(x, y + px(10)), QPointF(x, y + self._picture_size().height() + px(26))
