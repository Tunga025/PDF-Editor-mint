"""Draws sides of paper, for the preview and for the printer alike."""
from collections import OrderedDict
from math import ceil, floor

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QTransform

from .layout import Box, Side

FRAME_COLOR = QColor("#55636b")
KEPT = 24           # pictures of pages kept for the preview


def _unturned(box, size, rotation):
    """A box on the upright page, as the same box on the page before its rotation. size: before its rotation."""
    width, height = size
    x0, y0, x1, y1 = box
    if rotation == 90:
        return y0, height - x1, y1, height - x0
    if rotation == 180:
        return width - x1, height - y1, width - x0, height - y0
    if rotation == 270:
        return width - y1, x0, width - y0, x1
    return box


class PagePictures:
    """Pictures of the pages of a document, upright, with or without its highlights."""

    def __init__(self, document, keep=0):
        self._document = document
        self._geometry = [document.geometry(page) for page in range(document.page_count)]
        self._kept, self._keep = OrderedDict(), keep
        self.sizes = [(h, w) if rotation in (90, 270) else (w, h) for w, h, rotation in self._geometry]

    def picture(self, page, box, pixels_per_point, highlights) -> QImage:
        key = page, box, pixels_per_point, highlights
        if key in self._kept:
            self._kept.move_to_end(key)
            return self._kept[key]
        image = self._draw(*key)
        if self._keep:
            self._kept[key] = image
            while len(self._kept) > self._keep:
                self._kept.popitem(last=False)
        return image

    def _draw(self, page, box, pixels_per_point, highlights):
        width, height, rotation = self._geometry[page]
        clip = _unturned(box, (width, height), rotation)
        w, h, stride, data = self._document.render(page, pixels_per_point, clip=clip, highlights=highlights)
        image = QImage(data, w, h, stride, QImage.Format.Format_RGB888)
        return image.transformed(QTransform().rotate(rotation)) if rotation else image.copy()


class SidePainter:
    """Draws a side with a painter that measures in points. dots_per_point: how sharp the pictures are."""

    def __init__(self, pictures: PagePictures, dots_per_point, gray=False, highlights=True):
        self._pictures, self._dots = pictures, dots_per_point
        self._gray, self._highlights = gray, highlights

    def draw(self, painter: QPainter, side: Side):
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for place in side.places:
            self._draw_page(painter, place)
            if place.framed:
                self._draw_frame(painter, place.area)

    def _draw_page(self, painter, place):
        box = self._seen(place)
        if box is None:
            return
        image = self._pictures.picture(place.page, box, self._dots * place.scale, self._highlights)
        if self._gray:
            image = image.convertToFormat(QImage.Format.Format_Grayscale8)
        x0, y0, x1, y1 = (edge * place.scale for edge in box)
        painter.save()
        painter.setClipRect(_rect(place.area))
        painter.drawImage(QRectF(place.x + x0, place.y + y0, x1 - x0, y1 - y0), image)
        painter.restore()

    def _seen(self, place):
        """The part of the page that falls inside the area, in points of the page and on whole pixels of its picture."""
        width, height = self._pictures.sizes[place.page]
        area, scale, dots = place.area, place.scale, self._dots * place.scale
        x0, y0 = max(0, (area.x - place.x) / scale), max(0, (area.y - place.y) / scale)
        x1, y1 = (area.x + area.width - place.x) / scale, (area.y + area.height - place.y) / scale
        x0, y0 = floor(x0 * dots) / dots, floor(y0 * dots) / dots
        x1, y1 = min(width, ceil(x1 * dots) / dots), min(height, ceil(y1 * dots) / dots)
        return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None

    @staticmethod
    def _draw_frame(painter, area: Box):
        painter.setPen(QPen(FRAME_COLOR, 0.75))
        painter.drawRect(_rect(area))


def _rect(box: Box):
    return QRectF(box.x, box.y, box.width, box.height)
