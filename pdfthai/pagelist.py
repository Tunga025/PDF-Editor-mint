"""The strip of small page pictures, where pages are chosen and dragged into order."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QImage, QPixmap, QTransform
from PySide6.QtWidgets import QAbstractItemView, QListView, QListWidget, QListWidgetItem

from .language import tr

DRAWN = Qt.ItemDataRole.UserRole


class PageList(QListWidget):
    reordered = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("pages")
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.TopToBottom)
        self.setWrapping(False)
        self.setMovement(QListView.Movement.Snap)
        self.setIconSize(QSize(120, 150))
        self.setGridSize(QSize(158, 196))
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setAccessibleName(tr("รายการหน้า"))
        self._document = None
        self.verticalScrollBar().valueChanged.connect(self._draw_visible)

    def show_document(self, document, current=0):
        """List the pages of document and mark the current one."""
        self._document = document
        self.blockSignals(True)
        self.clear()
        for number in range(document.page_count):
            item = QListWidgetItem(str(number + 1))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.setSizeHint(QSize(150, 188))
            self.addItem(item)
        self.setCurrentRow(min(current, document.page_count - 1))
        self.blockSignals(False)
        self._draw_visible()

    def show_nothing(self):
        self._document = None
        self.clear()

    def refresh(self):
        """Draw the pictures again, because the pages have changed."""
        for row in range(self.count()):
            self.item(row).setData(DRAWN, None)
        self._draw_visible()

    def _draw_visible(self, *_):
        """Draw only the pictures in sight."""
        if not self._document:
            return
        height = self.gridSize().height()
        first = max(0, self.verticalScrollBar().value() // height)
        last = min(self.count(), self._document.page_count, first + self.viewport().height() // height + 2)
        waiting = (row for row in range(first, last) if not self.item(row).data(DRAWN))
        for row in waiting:
            self.item(row).setIcon(self._picture(row))
            self.item(row).setData(DRAWN, True)

    def _picture(self, number):
        width, height, rotation = self._document.geometry(number)
        shown = (height, width) if rotation in (90, 270) else (width, height)
        ratio = self.devicePixelRatioF()
        scale = min(120 / shown[0], 150 / shown[1]) * ratio
        w, h, stride, data = self._document.render(number, scale)
        image = QImage(data, w, h, stride, QImage.Format.Format_RGB888).transformed(QTransform().rotate(rotation))
        pix = QPixmap.fromImage(image)
        pix.setDevicePixelRatio(ratio)
        picture = QIcon(pix)
        picture.addPixmap(pix, QIcon.Mode.Selected)  # no blue tint when selected
        return picture

    def selected(self):
        return sorted(self.row(i) for i in self.selectedItems())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setViewportMargins(max(0, (self.width() - 172) // 2), 0, 0, 0)
        self._draw_visible()

    def dropEvent(self, event):
        # Work out the new order here; the list is rebuilt from the document afterwards.
        y = event.position().toPoint().y() + self.verticalScrollBar().value()
        at = max(0, min(self.count(), round(y / self.gridSize().height())))
        moving = self.selected()
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        rest = [i for i in range(self.count()) if i not in moving]
        at -= sum(1 for i in moving if i < at)
        order = rest[:at] + moving + rest[at:]
        if moving and order != list(range(self.count())):
            self.reordered.emit(order)
