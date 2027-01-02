"""The page area: shows pages and handles selecting, typing, moving and erasing."""
import math
from dataclasses import replace
from typing import NamedTuple

from PySide6.QtCore import QElapsedTimer, QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QImage, QKeySequence, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QGraphicsItem, QGraphicsObject, QGraphicsRectItem, QGraphicsScene, QGraphicsView

from .fieldeditor import FieldEditor
from .editor import ACCENT, LINE_EDGE, WORD_EDGE, CellEditor, Editor
from .forms import Kind as FieldKind
from .document import UnknownLetters
from .language import tr
from .messages import undo_hint
from .pagetools import PageTool, link_menu
from .placement import Placement, paint_frame
from .scans import is_scan
from .savedsignatures import picture_bytes
from .signatures import SIGNATURE
from .system import SYSTEM
from .tables import Cell
from .textitem import Unit
from .theme import DEEP, DESK, EDGE
from .writer import Run, measure, missing_glyphs

NEAR = 4   # how far beside a text a click still means it, in points
READING_ZOOM = 1.25  # a good size for reading
GAP = 18
READ, SELECT, TEXT, MARK, TOOL = "read", "select", "text", "highlight", "tool"
CHOSEN, FOUND, FOUND_NOW = QColor("#ffd699"), QColor("#ffe69a"), QColor("#ffb45c")


class PageItem(QGraphicsObject):
    def __init__(self, view, number, width, height, rotation):
        super().__init__()
        self.view, self.number, self.w, self.h, self.rotation_ = view, number, width, height, rotation
        self.pix, self.pix_scale, self.items, self.hover = None, 0, None, None
        t = QTransform()
        if rotation == 90:
            t.translate(height, 0)
        elif rotation == 180:
            t.translate(width, height)
        elif rotation == 270:
            t.translate(0, width)
        t.rotate(rotation)
        self.setTransform(t)
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemUsesExtendedStyleOption)

    def shown_size(self):
        return (self.h, self.w) if self.rotation_ in (90, 270) else (self.w, self.h)

    def boundingRect(self):
        return QRectF(-6, -6, self.w + 12, self.h + 12)

    def paint(self, painter, option, widget=None):
        page = QRectF(0, 0, self.w, self.h)
        for spread in (5, 3.5, 2, 1):  # a soft shadow, a little lower than the page
            painter.fillRect(page.adjusted(-spread * .6, 0, spread * .6, spread), QColor(60, 45, 20, 11))
        painter.fillRect(page, Qt.GlobalColor.white)
        scale = min(self.view.pixel_scale(), math.sqrt(40e6 / max(1, self.w * self.h)))
        if self.pix is None or abs(self.pix_scale - scale) > 1e-6:
            self.view.request_render(self, scale)
        if self.pix is not None:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(page, self.pix, QRectF(self.pix.rect()))
        self._paint_marks(painter)
        pen = QPen(QColor(EDGE), 0)
        painter.setPen(pen)
        painter.drawRect(page)
        editor = self.view.editor
        if editor:
            if editor.page is self and editor.item:  # hide the old text, also where the new is shorter
                painter.fillRect(QRectF(*_xywh(editor.item.bbox)).adjusted(-1, 0, 1, 0), editor.background)
            return
        if self.hover and self.view.mode == SELECT:
            painter.setPen(QPen(QColor(DEEP), 0))
            painter.setBrush(QColor(255, 196, 120, 40))
            is_cell = isinstance(self.hover, Cell)
            box = QRectF(*_xywh(self.hover if is_cell else self.hover.bbox))
            painter.drawRect(box if is_cell else box.adjusted(-2, -1, 2, 1))
        sel = self.view.selection
        if sel and sel[0] == self.number:
            self._paint_selection(painter, QRectF(*_xywh(sel[1].bbox)).adjusted(-2, -1, 2, 1))
        if self.view.tool:
            self.view.tool.paint(painter, self)

    def _paint_selection(self, painter, box):
        painter.fillRect(box, QColor(255, 178, 84, 45))
        side = 3 / self.view.transform().m11()
        corners = (box.topLeft(), box.topRight(), box.bottomRight(), box.bottomLeft())
        paint_frame(painter, box, [QRectF(p.x() - side, p.y() - side, 2 * side, 2 * side) for p in corners])

    def _paint_marks(self, painter):
        """Search results and selected text, tinted so that the letters stay readable."""
        view, marks = self.view, []
        for n, (page, a, b) in enumerate(view.hits):
            if page == self.number:
                marks.append((a, b, FOUND_NOW if n == view.hit else FOUND))
        chosen = view.chosen_on(self.number)
        if chosen:
            marks.append((*chosen, view.mark_color if view.mode == MARK and view.mark_color else CHOSEN))
        if not marks:
            return
        text = view.document.page_text(self.number)
        painter.save()
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        for a, b, color in marks:
            for r in text.rects(a, b):
                painter.fillRect(QRectF(*_xywh(r)), color)
        painter.restore()

    def link_at(self, pos):
        return next((ln for ln in self.view.document.links(self.number)
                     if QRectF(*_xywh(ln[0])).contains(pos)), None)

    def highlight_at(self, pos):
        return next((h for h in reversed(self.view.document.highlights(self.number)) if h.holds(pos.x(), pos.y())), None)

    def signature_at(self, pos):
        return next((s for s in reversed(self.view.document.signatures(self.number))
                     if QRectF(*_xywh(s.box)).contains(pos)), None)

    def remark_at(self, pos):
        remarks = self.view.document.additions.remarks(self.number)
        return next((remark for remark in reversed(remarks) if remark.holds(pos.x(), pos.y())), None)

    def text_at(self, pos):
        if self.items is None:
            self.items = self.view.document.text_items(self.number, self.view.unit)
        hits = [i for i in self.items if QRectF(*_xywh(i.bbox)).adjusted(-1, 0, 1, 0).contains(pos)]
        # A long text in a narrow table cell runs on unseen below the next cell.
        hits = [i for i in hits if i.seen and QRectF(*_xywh(i.seen)).adjusted(-1, 0, 1, 0).contains(pos)] or hits
        if not hits:  # some files give their letters less room than these are drawn in
            hits = [i for i in self.items if QRectF(*_xywh(i.bbox)).adjusted(-NEAR, -NEAR, NEAR, NEAR).contains(pos)]
        # Tight Thai lines overlap: take the one whose middle is nearest.
        best = min(hits, key=lambda i: _distance(i, pos), default=None)
        # Later text is drawn over earlier text, so it is the one that is seen.
        return next((i for i in reversed(hits) if _lies_on(i, best)), best)

    def text_near(self, x, y):
        return self.text_at(QPointF(x, y))

    def hoverMoveEvent(self, event):
        if self.view.can_lift() and self.signature_at(event.pos()):
            self.setCursor(Qt.CursorShape.SizeAllCursor)
            self.setToolTip(tr("คลิกเพื่อย้าย ปรับขนาด หรือลบ"))
            return
        remark = self.remark_at(event.pos())
        if remark:
            self.setToolTip(remark.text)
        if self.view.tool:
            self.setToolTip(remark.text if remark else "")
            self.setCursor(self.view.tool.cursor(self.view, self, event.pos()))
            return
        if self.view.mode == READ:
            p, link = event.pos(), self.link_at(event.pos())
            on_text = not link and self.view.document.page_text(self.number).on_text(p.x(), p.y())
            self.setCursor(Qt.CursorShape.PointingHandCursor if link else
                           Qt.CursorShape.IBeamCursor if on_text else Qt.CursorShape.ArrowCursor)
            self.setToolTip((link[2] or tr("ไปหน้า {}", link[1] + 1)) if link else remark.text if remark else "")
            return
        self.setToolTip(remark.text if remark else "")
        if self.view.mode == SELECT and not self.view.editor:
            cell = self.view.cell_under(self, event.pos())
            found = cell or self.text_at(event.pos())
            if found is not self.hover:
                self.hover = found
                self.update()
            self.setCursor(Qt.CursorShape.IBeamCursor if cell else
                           Qt.CursorShape.PointingHandCursor if found else Qt.CursorShape.ArrowCursor)
        else:
            on_highlight = self.view.mode == MARK and self.highlight_at(event.pos())
            self.setCursor(Qt.CursorShape.PointingHandCursor if on_highlight else
                           Qt.CursorShape.IBeamCursor if self.view.mode in (TEXT, MARK) else Qt.CursorShape.ArrowCursor)

    def hoverLeaveEvent(self, event):
        self.hover = None
        self.update()


class _Words(NamedTuple):
    moved: str
    removed: str


def _words_for(stamp) -> _Words:
    """What to tell after a signature, or another picture, has been changed."""
    if stamp.kind == SIGNATURE:
        return _Words(tr("ย้ายลายเซ็นแล้ว"), tr("ลบลายเซ็นแล้ว"))
    return _Words(tr("ย้ายรูปแล้ว"), tr("ลบรูปแล้ว"))


def _is_typing(event) -> bool:
    """Whether a key writes something. AltGr counts as Ctrl and Alt together."""
    modifiers, keys = event.modifiers(), Qt.KeyboardModifier
    held = [bool(modifiers & key) for key in (keys.ControlModifier, keys.AltModifier)]
    text = event.text()
    return held[0] == held[1] and not modifiers & keys.MetaModifier and text.isprintable() and bool(text.strip())


def _xywh(b):
    return b[0], b[1], b[2] - b[0], b[3] - b[1]


def _lies_on(item, other) -> bool:
    """Whether two texts of about the same size take the same place."""
    across = 1 if abs(item.direction[0]) > 0.5 else 0
    a, b = ((text.bbox[across], text.bbox[across + 2]) for text in (item, other))
    small, large = sorted((a[1] - a[0], b[1] - b[0]))
    return item.direction == other.direction and small > 0.6 * large and min(a[1], b[1]) - max(a[0], b[0]) > 0.6 * small


def _distance(item, pos):
    b = item.bbox
    down = abs(pos.y() - (b[1] + b[3]) / 2) if abs(item.direction[0]) > 0.5 else abs(pos.x() - (b[0] + b[2]) / 2)
    return down if len(item.lines) == 1 else 0


class PdfView(QGraphicsView):
    selectionChanged = Signal()
    editingChanged = Signal(bool)
    edited = Signal(str)
    failed = Signal(str)
    currentPage = Signal(int)
    zoomChanged = Signal(float)
    filesDropped = Signal(list)
    linkClicked = Signal(str)
    modeWanted = Signal(str)
    copyWanted = Signal()
    searchChanged = Signal(bool)
    placingChanged = Signal(bool)
    shifted = Signal()              # the pages, or the picture in hand, are at another place of the window
    remarkWanted = Signal(int, object)              # page number and the note that was clicked
    newRemarkWanted = Signal(int, float, float)     # page number and place
    unknownClicked = Signal(int, float, float)  # page number and place of something drawn that the file does not call text

    def __init__(self, catalogue):
        super().__init__()
        self.cat, self.document, self.pages = catalogue, None, []
        self.mode, self.unit, self.selection, self.editor = READ, Unit.WORD, None, None
        self.chosen = None              # selected text: ((page, position), (page, position))
        self.hits, self.hit = [], -1    # search results: (page, from, to)
        self._query, self._todo, self._reading = "", [], None
        self.new_style = Run("")
        self.mark_color = None          # the colour to highlight with, or None to take highlights off
        self.placement = None           # a picture that is waiting to be put on a page
        self.tool: PageTool | None = None   # what the mouse does in the mode TOOL
        self._tool_page = None          # the page where the mouse went down for the tool
        self.field: FieldEditor | None = None   # the form field that is being filled in
        self.lifted = None              # (page number, signature) while a signature is moved; the page is drawn without it
        self.zoom, self._current = 1.0, 0
        self.fit, self._fitted_size = None, None  # the name of the method that chose the zoom, if one did
        self._queue, self._drag = [], None
        self._cell_click = None         # (page, place) while the mouse is down in a cell of a table
        self._again = False  # the text just clicked was chosen before
        self._timer = QTimer(self, singleShot=True, interval=0)
        self._timer.timeout.connect(self._render_next)
        self._search_timer = QTimer(self, singleShot=True, interval=0)
        self._search_timer.timeout.connect(self._search_next)
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QColor(DESK))
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setAcceptDrops(True)
        self.verticalScrollBar().valueChanged.connect(self._find_current)
        self.shifted.connect(lambda: self.field and self.field.follow())

    # -- showing pages ---------------------------------------------------

    def show_document(self, document, keep_place=False):
        place = self.verticalScrollBar().value()
        self._close_field()
        self._tool_page = None
        if self.tool:
            self.tool.let_go()
        self.editor = self.selection = self._drag = self.chosen = self._reading = None
        self._end_placing()
        self._queue.clear()
        old = {p.number: p for p in self.pages} if keep_place else {}
        self.scene().clear() if not old else None
        self.document, self.pages = document, []
        y = GAP
        widest = 0
        for n in range(document.page_count):
            w, h, r = document.geometry(n)
            item = PageItem(self, n, w, h, r)
            before = old.get(n)
            if before is not None and (before.w, before.h, before.rotation_) == (w, h, r):
                item.pix = before.pix  # shown until the fresh picture is ready, so nothing flashes
            sw, sh = item.shown_size()
            item.setPos(-sw / 2, y)
            y += sh + GAP
            widest = max(widest, sw)
            self.pages.append(item)
        for p in old.values():
            self.scene().removeItem(p)
        for p in self.pages:
            self.scene().addItem(p)
        self._current = min(self._current, len(self.pages) - 1)  # a page of this document, whoever asks from now on
        self.setSceneRect(-widest / 2 - GAP, 0, widest + 2 * GAP, y)
        self._scale(self.zoom)
        self.verticalScrollBar().setValue(place if keep_place else 0)
        self.selectionChanged.emit()
        self._find_current()
        if self._query:  # the text may have changed
            self.search(self._query, move=False)

    def show_nothing(self):
        """Let go of the document, when its file is closed."""
        self._close_field()
        self._tool_page = None
        self.editor = self.selection = self._drag = self.chosen = self._reading = None
        self._end_placing()
        self._queue.clear()
        self.document, self.pages, self._current = None, [], 0
        self.scene().clear()

    def pixel_scale(self):
        return self.transform().m11() * self.devicePixelRatioF()

    def request_render(self, page, scale):
        if page not in self._queue:
            self._queue.append(page)
        page.wanted = scale
        self._timer.start()

    def _render_next(self):
        if not self._queue:
            return
        page = self._queue.pop(0)
        if page in self.pages:
            w, h, stride, data = self.document.render(page.number, page.wanted, without=self._lifted_from(page))
            page.pix = QPixmap.fromImage(QImage(data, w, h, stride, QImage.Format.Format_RGB888))
            page.pix_scale = page.wanted
            page.update()
            near = [p for p in self.pages if abs(p.number - self._current) <= 4]
            for p in self.pages:
                if p.pix is not None and p not in near:
                    p.pix = None
        if self._queue:
            self._timer.start()

    def set_zoom(self, zoom):
        """Zoom to a size of the person's choice, which stays when the window changes."""
        self.fit = None
        self._scale(zoom)

    def _scale(self, zoom):
        self.zoom = min(6.0, max(0.1, zoom))
        s = self.zoom * 96 / 72
        self.setTransform(QTransform.fromScale(s, s))
        self.zoomChanged.emit(self.zoom)
        self._find_current()
        self.shifted.emit()

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        self.shifted.emit()

    def redraw_pages(self):
        for page in self.pages:
            page.update()

    def fit_width(self):
        self.fit = self.fit_width.__name__
        if self.pages:
            self._scale(self._whole_width())

    def fit_readable(self):
        """A good size for reading, or smaller where the window is narrow."""
        self.fit = self.fit_readable.__name__
        if self.pages:
            self._scale(min(READING_ZOOM, self._whole_width()))

    def _whole_width(self):
        return (self.viewport().width() - 4) / self.sceneRect().width() * 72 / 96

    def fit_page(self):
        self.fit = self.fit_page.__name__
        if self.pages:
            w, h = self.pages[self._current].shown_size()
            page = self._current
            self._scale(min((self.viewport().width() - 24) / w, (self.viewport().height() - 24) / h) * 72 / 96)
            self.go_to(page)

    def resizeEvent(self, event):
        """Keep the pages fitted, with the same lines in view."""
        super().resizeEvent(event)
        self.shifted.emit()
        if not self.fit or not self.pages or self.size() == self._fitted_size:
            return  # the same size means that only a scroll bar came or went
        self._fitted_size = self.size()
        self.fit_again()

    def fit_again(self):
        """Fit the pages to the view as it is now, if they were fitted before."""
        if not self.fit or not self.pages:
            return
        top = self.top()
        getattr(self, self.fit)()
        if self.fit != self.fit_page.__name__:
            self.scroll_to(top)

    def top(self):
        """How far down the document the upper edge of the view is."""
        return self.mapToScene(0, 0).y()

    def scroll_to(self, top):
        """Show the place that top() told."""
        bar = self.verticalScrollBar()
        bar.setValue(bar.value() + self.mapFromScene(QPointF(0, top)).y())

    def go_to(self, number):
        if 0 <= number < len(self.pages):
            page = self.pages[number]
            y = self.mapFromScene(QPointF(0, page.pos().y() - GAP / 2)).y()
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() + y)

    def current(self):
        return self._current

    def _find_current(self):
        if not self.pages:
            return
        y = self.mapToScene(0, self.viewport().height() // 3).y()
        n = next((p.number for p in self.pages if p.pos().y() + p.shown_size()[1] + GAP > y), len(self.pages) - 1)
        if n != self._current:
            self._current = n
            self.currentPage.emit(n)

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.NativeGesture and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
            self.set_zoom(self.zoom * (1 + event.value()))  # pinching on a Mac trackpad
            return True
        return super().viewportEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.set_zoom(self.zoom * (1.1 if event.angleDelta().y() > 0 else 1 / 1.1))
        else:
            super().wheelEvent(event)

    # -- modes and selection ---------------------------------------------

    def set_mode(self, mode, tool=None):
        """Choose what the mouse does on the pages. The mode TOOL needs a tool."""
        self.commit()
        self.mode, self.tool, self.chosen = mode, tool, None
        for p in self.pages:
            p.hover = None
        self.select(None)

    def set_unit(self, unit):
        """Choose words, lines or paragraphs from now on."""
        self.commit()
        self.unit = unit
        self.forget_text()

    def forget_text(self):
        """Look for the texts of every page again."""
        for p in self.pages:
            p.items = p.hover = None
        self.select(None)

    def select(self, selection):
        if selection:
            self.document.note_ink(*selection)
        self.selection = selection
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, bool(selection or self.editor))
        for p in self.pages:
            p.update()
        self.selectionChanged.emit()

    def _page_at(self, scene_pos):
        return next((p for p in self.pages if QRectF(0, 0, p.w, p.h).contains(p.mapFromScene(scene_pos))), None)

    def mousePressEvent(self, event):
        pos = self.mapToScene(event.position().toPoint())
        if self.field:
            self.commit()
        if self.editor:
            if self.editor.contains(self.editor.mapFromScene(pos)):
                return super().mousePressEvent(event)
            typing_new = self.mode == TEXT or bool(self.tool and self.tool.types_text)
            self.commit()
            if typing_new:
                return
        page = self._page_at(pos)
        if self.placement:
            if page and page is not self.placement.page:
                self.placement.move_to_page(page, page.mapFromScene(pos))
                return
            if self.lifted and not self.placement.contains(self.placement.mapFromScene(pos)):
                self.commit()
                return
            return super().mousePressEvent(event)
        if event.button() != Qt.MouseButton.LeftButton or not page:
            self.select(None)
            return super().mousePressEvent(event)
        here = page.mapFromScene(pos)
        signature = self.can_lift() and page.signature_at(here)
        if signature:
            self._float(page.number, signature)
            self.placement.take(pos)
            self.placement.grabMouse()  # so that it can be dragged at once
            return
        if self.mode == TOOL:
            self._tool_page = page
            self.tool.press(self, page, here)
        elif self.mode == READ:
            link = page.link_at(here)
            spot = (page.number, self.document.page_text(page.number).position(here.x(), here.y()))
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier and self.chosen:
                self.choose(self.chosen[0], spot)
                self._reading = (self.chosen[0], None, event.position())
            else:
                self.choose(None)
                self._reading = (spot, link, event.position())
        elif self.mode == MARK and self._can_choose(page, here):
            self.choose(None)
            spot = (page.number, self.document.page_text(page.number).position(here.x(), here.y()))
            self._reading = (spot, None, event.position())
        elif self.mode == TEXT:
            self.start_new(page, here)
        elif self.mode == MARK:
            band = QGraphicsRectItem(page)
            band.setPen(QPen(ACCENT, 0, Qt.PenStyle.DashLine))
            band.setBrush(QColor(255, 255, 255, 90))
            self._drag = (page, here, band)
        else:
            found = page.text_at(here)
            self._again = bool(found and self.selection and self.selection[0] == page.number and found.is_same(self.selection[1]))
            self.select((page.number, found) if found else None)
            self._cell_click = self.cell_under(page, here) and (page, here)
            if found:
                self._drag = (page, here, None)
            if not self._cell_click:
                self._ask_about(page, found, here)

    def _ask_about(self, page, found, here):
        """After a click on something that is not text for the file, find out what it is."""
        point = here.x(), here.y()
        if found and not found.is_unreadable:
            return
        if not found and self.document.is_digital_signature(page.number, point):
            self.edited.emit(tr("ตรงนี้เป็นลายเซ็นดิจิทัล จึงแก้ไขข้อความไม่ได้"))
        elif found or self.document.has_ink(page.number, point):
            self.unknownClicked.emit(page.number, *point)

    def mouseMoveEvent(self, event):
        if self.placement:
            return super().mouseMoveEvent(event)
        if self._reading:
            start, link, pressed = self._reading
            if (event.position() - pressed).manhattanLength() < 4:
                return
            self._reading = (start, None, pressed)
            y, bar = event.position().y(), self.verticalScrollBar()
            if y < 0 or y > self.viewport().height():
                bar.setValue(bar.value() + int(y if y < 0 else y - self.viewport().height()))
            pos = self.mapToScene(event.position().toPoint())
            page = min(self.pages, key=lambda p: max(p.pos().y() - pos.y(), 0, pos.y() - p.pos().y() - p.shown_size()[1]))
            here = page.mapFromScene(pos)
            self.choose(start, (page.number, self.document.page_text(page.number).position(here.x(), here.y())))
            return
        if self._tool_page:
            self.tool.drag(self, self._tool_page, self._tool_page.mapFromScene(self.mapToScene(event.position().toPoint())))
            return
        if not self._drag:
            return super().mouseMoveEvent(event)
        page, start, ghost = self._drag
        here = page.mapFromScene(self.mapToScene(event.position().toPoint()))
        if self.mode == MARK:
            ghost.setRect(QRectF(start, here).normalized().intersected(QRectF(0, 0, page.w, page.h)))
            return
        step = here - start
        if ghost is None and (step.manhattanLength() * self.transform().m11() < 6):
            return
        if ghost is None:
            box = QRectF(*_xywh(self.selection[1].bbox)).adjusted(-2, -1, 2, 1)
            ghost = QGraphicsRectItem(box, page)
            page.setZValue(1)  # above the other pages, where the text may be dropped
            ghost.setPen(QPen(ACCENT, 0, Qt.PenStyle.DashLine))
            if page.pix is not None:
                k = page.pix.width() / page.w
                part = page.pix.copy(QRectF(box.x() * k, box.y() * k, box.width() * k, box.height() * k).toRect())
                brush = QBrush(part)
                brush.setTransform(QTransform.fromTranslate(box.x(), box.y()).scale(1 / k, 1 / k))
                ghost.setBrush(brush)
                ghost.setOpacity(0.75)
            self._drag = (page, start, ghost)
        ghost.setPos(step)

    def mouseReleaseEvent(self, event):
        if self.placement:
            super().mouseReleaseEvent(event)
            self.placingChanged.emit(True)  # only now: the bar moves the page, which would disturb a drag
            return
        if self._tool_page:
            page, self._tool_page = self._tool_page, None
            if not self.editor:
                self.tool.release(self, page, page.mapFromScene(self.mapToScene(event.position().toPoint())))
            return
        if self._reading:
            link, self._reading = self._reading[1], None
            if self.mode == MARK:
                self._mark_chosen() if self.chosen else self._mark_at(self.mapToScene(event.position().toPoint()))
            elif link and link[2]:
                self.linkClicked.emit(link[2])
            elif link:
                self.go_to(link[1])
            return
        clicked, self._cell_click = self._cell_click, None
        if clicked and not (self._drag and self._drag[2]):
            self._drag = None
            self.edit_cell(*clicked)
            return
        if not self._drag:
            return super().mouseReleaseEvent(event)
        page, _, ghost = self._drag
        self._drag = None
        if ghost is None:
            if self.mode == SELECT and self._again:  # a click on text that is chosen already
                self.edit_selection()
            return
        rect, step = ghost.rect(), ghost.pos()
        self.scene().removeItem(ghost)
        if self.mode == MARK:
            if rect.width() > 2 and rect.height() > 2:
                self._mark({page.number: [rect.getCoords()]}, self.mark_color)
            else:
                self._mark_at(self.mapToScene(event.position().toPoint()))
        else:
            item = self.selection[1]
            page.setZValue(0)
            onto = self._page_at(self.mapToScene(event.position().toPoint()))
            if onto is None:
                self.edited.emit(tr("ย้ายออกนอกหน้ากระดาษไม่ได้ ข้อความอยู่ที่เดิม"))
                return
            o = (item.origin[0] + step.x(), item.origin[1] + step.y())
            if onto is not page:
                p = onto.mapFromItem(page, QPointF(*o))
                d = onto.mapFromItem(page, QPointF(o[0] + item.direction[0], o[1] + item.direction[1])) - p
                self._run(lambda: self.document.move_text(page.number, item, onto.number, (p.x(), p.y()), (d.x(), d.y())),
                          tr("ย้ายข้อความไปหน้า {} แล้ว", onto.number + 1))
                return
            self._run(lambda: self._rewrite(page.number, item, item.paragraphs, o), tr("ย้ายข้อความแล้ว"))

    def mouseDoubleClickEvent(self, event):
        if self.editor or self.placement:
            return super().mouseDoubleClickEvent(event)
        if self.mode == READ:
            page = self._page_at(self.mapToScene(event.position().toPoint()))
            if page:
                p = page.mapFromScene(self.mapToScene(event.position().toPoint()))
                word = self.document.page_text(page.number).word_at(p.x(), p.y())
                if word:
                    self.choose((page.number, word[0]), (page.number, word[1]))
            return
        if self.mode == SELECT and self.selection:
            self._drag = None
            self.edit_selection()
        if self.mode == MARK:
            self._mark_word(self.mapToScene(event.position().toPoint()))

    def keyPressEvent(self, event):
        if self.editor:
            return super().keyPressEvent(event)
        if self.tool and not self.placement and self.tool.key(self, event.key()):
            return
        if self.placement and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.commit()
        elif self.lifted and event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.remove_lifted()
        elif self.placement and event.key() == Qt.Key.Key_Escape:
            self.cancel()
        elif self.mode == READ and event.matches(QKeySequence.StandardKey.Copy):
            self.copyWanted.emit()
        elif self.mode == READ and event.matches(QKeySequence.StandardKey.SelectAll):
            self.choose_all()
        elif self.selection and event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selection()
        elif self.selection and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2):
            self.edit_selection()
        elif self.selection and event.matches(QKeySequence.StandardKey.Paste):
            self.replace_selection(QGuiApplication.clipboard().text())
        elif self.selection and _is_typing(event):
            self.replace_selection(event.text())
        elif event.key() == Qt.Key.Key_Escape:
            if not self.chosen and not self.selection:
                event.ignore()  # the window leaves full screen
            self.choose(None)
            self.select(None)
        elif event.key() == Qt.Key.Key_Home:
            self.go_to(0)
        elif event.key() == Qt.Key.Key_End:
            self.go_to(len(self.pages) - 1)
        elif event.key() == Qt.Key.Key_Right and not self.horizontalScrollBar().maximum():
            self.go_to(self._current + 1)
        elif event.key() == Qt.Key.Key_Left and not self.horizontalScrollBar().maximum():
            self.go_to(self._current - 1)
        elif event.key() == Qt.Key.Key_Space:
            back = event.modifiers() & Qt.KeyboardModifier.ShiftModifier
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() + (-1 if back else 1) * int(self.viewport().height() * 0.9))
        else:
            super().keyPressEvent(event)

    def inputMethodEvent(self, event):
        """Languages such as Chinese are typed through a window of the system, which sends the text this way."""
        if self.selection and not self.editor and (event.commitString() or event.preeditString()):
            self.replace_selection("")
        super().inputMethodEvent(event)

    # -- reading: selecting and copying ----------------------------------

    def choose(self, start, end=None):
        self.chosen = (start, end) if start and end and start != end else None
        for p in self.pages:
            p.update()
        self.selectionChanged.emit()

    def choose_all(self):
        if self.document and self.pages:
            last = len(self.pages) - 1
            self.choose((0, 0), (last, len(self.document.page_text(last))))

    def chosen_on(self, number):
        """The selected span of characters on one page."""
        if not self.chosen:
            return None
        (p, a), (q, b) = sorted(self.chosen)
        if not p <= number <= q:
            return None
        return a if number == p else 0, b if number == q else len(self.document.page_text(number))

    def chosen_text(self):
        if not self.chosen:
            return ""
        first, last = sorted(self.chosen)
        parts = [self.document.page_text(n).text(*self.chosen_on(n)) for n in range(first[0], last[0] + 1)]
        return "\n".join(p for p in parts if p)

    def edit_at(self, point):
        """Switch from reading to editing the line under a point of the window."""
        pos = self.mapToScene(point)
        page = self._page_at(pos)
        found = page and page.text_at(page.mapFromScene(pos))
        if found:
            self.modeWanted.emit(SELECT)
            self.select((page.number, found))
            self.edit_selection()

    def text_under(self, point):
        pos = self.mapToScene(point)
        page = self._page_at(pos)
        return bool(page and page.text_at(page.mapFromScene(pos)))

    # -- highlighting ----------------------------------------------------

    def _can_choose(self, page, here):
        """Whether dragging from here chooses text. On a picture of a page it draws a box instead."""
        text = self.document.page_text(page.number)
        return text.on_text(here.x(), here.y()) or len(text) > 0 and not is_scan(self.document, page.number)

    def highlight_under(self, point):
        """(page number, highlight) under a point of the window, or None."""
        pos = self.mapToScene(point)
        page = self._page_at(pos)
        found = page and page.highlight_at(page.mapFromScene(pos))
        return (page.number, found) if found else None

    def remove_highlight(self, number, highlight):
        self._run(lambda: self.document.remove_highlight(number, highlight), tr("ยกเลิกไฮไลต์แล้ว"))

    def highlight_chosen(self, color):
        """Highlight the selected text."""
        self._mark(self._chosen_places(), color)

    def _chosen_places(self):
        first, last = sorted(self.chosen)
        places = {n: self.document.page_text(n).rects(*self.chosen_on(n)) for n in range(first[0], last[0] + 1)}
        return {n: boxes for n, boxes in places.items() if boxes}

    def _mark_chosen(self):
        places = self._chosen_places()
        self.choose(None)
        if places:
            self._mark(places, self.mark_color)

    def _mark_word(self, pos):
        page = self._page_at(pos)
        here = page and page.mapFromScene(pos)
        word = page and self.document.page_text(page.number).word_at(here.x(), here.y())
        if word:
            self._mark({page.number: self.document.page_text(page.number).rects(*word)}, self.mark_color)

    def _mark(self, places, color):
        """Highlight places, {page number: boxes}, or take their highlight off when there is no color."""
        if color:
            rgb = color.redF(), color.greenF(), color.blueF()
            self._run(lambda: self.document.add_highlight(places, rgb), tr("ไฮไลต์แล้ว"))
        elif any(self._touches(number, boxes) for number, boxes in places.items()):
            self._run(lambda: self.document.clear_highlight(places), tr("ยกเลิกไฮไลต์แล้ว"))
        else:
            self.edited.emit(tr("ไม่มีไฮไลต์ตรงนี้"))

    def _touches(self, number, boxes):
        return any(QRectF(*_xywh(a)).intersects(QRectF(*_xywh(b)))
                   for h in self.document.highlights(number) for a in h.boxes for b in boxes)

    def _mark_at(self, pos):
        """A click: give the highlight there the chosen colour, or take it off."""
        page = self._page_at(pos)
        found = page and page.highlight_at(page.mapFromScene(pos))
        if not found:
            if not self.mark_color:
                self.edited.emit(tr("ไม่มีไฮไลต์ตรงนี้"))
            return
        if not self.mark_color:
            self.remove_highlight(page.number, found)
            return
        rgb = self.mark_color.redF(), self.mark_color.greenF(), self.mark_color.blueF()
        if max(abs(a - b) for a, b in zip(rgb, found.color)) > 0.01:
            self._run(lambda: self.document.recolor_highlight(page.number, found, rgb), tr("เปลี่ยนสีไฮไลต์แล้ว"))

    # -- searching -------------------------------------------------------

    def search(self, query, move=True):
        """Look through the whole document, starting at the page in view."""
        self._query, self.hits, self.hit = query, [], -1
        n, here = len(self.pages), self._current
        self._todo = [(here + i) % n for i in range(n)] if query.strip() else []
        self._move_to_hit = move
        for p in self.pages:
            p.update()
        self.searchChanged.emit(bool(self._todo))
        self._search_timer.start()

    def _search_next(self):
        clock = QElapsedTimer()
        clock.start()
        while self._todo and clock.elapsed() < 30:  # short turns keep the window responsive
            number = self._todo.pop(0)
            found = [(number, a, b) for a, b in self.document.find(number, self._query)]
            if found:
                now = self.hits[self.hit] if self.hit >= 0 else None
                self.hits = sorted(self.hits + found)
                self.pages[number].update()
                if now:
                    self.hit = self.hits.index(now)
                elif self._move_to_hit:
                    self.show_hit(self.hits.index(found[0]))
        self.searchChanged.emit(bool(self._todo))
        if self._todo:
            self._search_timer.start()

    def step_hit(self, step):
        if self.hits:
            self.show_hit((self.hit + step) % len(self.hits) if self.hit >= 0 else 0)

    def show_hit(self, index):
        self.hit = index
        number, a, b = self.hits[index]
        page = self.pages[number]
        r = self.document.page_text(number).rects(a, b)[0]
        box = page.mapRectToScene(QRectF(*_xywh(r)))
        seen = self.mapToScene(self.viewport().rect()).boundingRect()
        if not seen.adjusted(0, 20, 0, -20).contains(box):
            self.centerOn(box.center())
        for p in self.pages:
            p.update()
        self.searchChanged.emit(bool(self._todo))

    # -- editing ---------------------------------------------------------

    def _run(self, action, message):
        try:
            action()
        except Exception as error:
            self.show_document(self.document, True)
            self.failed.emit(str(error))
            return False
        self.show_document(self.document, True)
        warning = self.document.take_warning()
        self.edited.emit(f"{warning} {undo_hint()}" if warning else message)
        return True

    def _rewrite(self, number, item, paragraphs, origin):
        self.document.set_text(number, item, paragraphs, origin, item.direction, item.width, item.leading, item.indent)

    def delete_selection(self):
        if self.selection and not self.editor:
            number, item = self.selection
            self._run(lambda: self.document.delete_text(number, item), tr("ลบข้อความแล้ว"))

    def restyle_selection(self, **change):
        def restyle(number, item):
            paragraphs = [[replace(run, **change) for run in paragraph] for paragraph in item.paragraphs]
            self._rewrite(number, item, paragraphs, item.origin)
        self.change_selection(restyle, tr("เปลี่ยนรูปแบบแล้ว"))

    def change_selection(self, change, message):
        """change(page number, item) changes the look or place of the selected text, which stays selected."""
        number, item = self.selection
        if not self._run(lambda: change(number, item), message):
            return
        items = self.document.text_items(number, self.unit)
        self.pages[number].items = items
        near = min(items, default=None, key=lambda other: math.dist(other.origin, item.origin))
        self.select((number, near) if near else None)

    def _background(self, page, box):
        return QColor(*self.document.background(page.number, box))

    def edit_selection(self):
        number, item = self.selection
        if item.is_unreadable:  # its letters would be lost
            self.edited.emit(str(UnknownLetters()))
            return
        page = self.pages[number]
        self._open_editor(page, item, item.paragraphs, item.lines[0][0], item.origin, item.direction,
                          item.width, item.leading if len(item.lines) > 1 else 0, item.indent,
                          self._background(page, item.bbox))

    def replace_selection(self, text):
        """Start typing in the place of the selected text, in its style."""
        if not text.strip() and text:
            return
        number, item = self.selection
        page, style = self.pages[number], item.lines[0][0]
        self._open_editor(page, item, [], style, item.origin, item.direction, item.width,
                          item.leading if len(item.lines) > 1 else 0, item.indent, self._background(page, item.bbox))
        self.editor.initial = None  # whatever is typed now is a change
        self.editor.insert_plain(text)

    def start_new(self, page, pos):
        a = math.radians(-page.rotation_)
        direction = (round(math.cos(a)) + 0.0, round(math.sin(a)) + 0.0)
        self._open_editor(page, None, [], self.new_style, (pos.x(), pos.y()), direction, 0, 0, 0,
                          QColor(255, 255, 255, 215))

    # -- typing in the cells of a table ----------------------------------

    def cell_under(self, page, pos):
        """The cell of a table to type in at a place of a page. None where a click chooses words."""
        found = self.document.cell_at(page.number, (pos.x(), pos.y()))
        return found[1] if found and self._text_of(page, *found) else None

    def _text_of(self, page, table, cell):
        return self.document.cell_text(page.number, table, cell, self.new_style)

    def edit_cell(self, page, pos):
        """Start typing in a cell, with the cursor where the person clicked."""
        table, cell = self.document.cell_at(page.number, (pos.x(), pos.y()))
        self._type_in(page, table, cell)
        self.editor.put_cursor_at(pos)

    def _type_in(self, page, table, cell):
        text = self._text_of(page, table, cell)
        self.select(None)
        editor = CellEditor(self.cat, text, QColor(*self.document.background(page.number, cell.inside(), away=0)))
        editor.table, editor.page, editor.item = table, page, None
        editor.stepped.connect(lambda step: getattr(self, step)())
        self._show_editor(editor)
        self.ensureVisible(page.mapRectToScene(QRectF(*_xywh(cell))), 20, 20)

    def to_next_cell(self):
        self._step(self.editor.table.beside(self.editor.text.cell, 1), tr("นี่คือเซลล์สุดท้ายของตาราง"))

    def to_cell_before(self):
        self._step(self.editor.table.beside(self.editor.text.cell, -1), tr("นี่คือเซลล์แรกของตาราง"))

    def to_cell_below(self):
        self._step(self.editor.table.below(self.editor.text.cell), tr("นี่คือแถวสุดท้ายของตาราง"))

    def _step(self, cell, at_the_end):
        """Keep what was typed and go to another cell. Without one the table ends here, and at_the_end is shown."""
        number = self.editor.page.number
        self.commit()
        if cell is None:
            self.edited.emit(at_the_end)
            return
        found = self.document.cell_at(number, ((cell.x0 + cell.x1) / 2, (cell.y0 + cell.y1) / 2))
        if found and self._text_of(self.pages[number], *found):
            self._type_in(self.pages[number], *found)

    def _keep_cell(self, editor, content):
        """Write what was typed in a cell into the PDF."""
        page, text = editor.page, editor.text
        lacking = missing_glyphs(self.cat, [run for runs in content for run in runs])
        message = tr("แก้ไขเซลล์แล้ว")
        if lacking:
            message = self._lacking_message(lacking)
        elif text.becomes_tiny(self.cat, content):
            message = tr("ข้อความยาวเกินช่อง ตัวอักษรจึงเล็กลงมาก ลองใช้ข้อความที่สั้นกว่านี้")
        self._run(lambda: self.document.set_cell(page.number, text, content), message)

    def _open_editor(self, page, item, paragraphs, style, origin, direction, width, leading, indent, background):
        editor = Editor(self.cat, paragraphs, style, origin, direction, width, leading, indent, background,
                        WORD_EDGE if item and item.unit == Unit.WORD else LINE_EDGE)
        editor.page, editor.item = page, item
        self._show_editor(editor)

    def _show_editor(self, editor):
        self.editor, page = editor, editor.page
        self.editor.setParentItem(page)
        self.editor.finished.connect(self._editor_done)
        self.setFocus()
        self.editor.setFocus()
        page.update()
        self.editor.document().cursorPositionChanged.connect(self.selectionChanged)
        self.editingChanged.emit(True)
        self.selectionChanged.emit()

    def commit(self):
        """Put what has been typed, or the picture that is being placed, into the PDF."""
        if self.field:
            self._field_done(True, 0)
        elif self.editor:
            self.editor.finish(True)
        elif self.placement:
            self._drop_picture()

    def cancel(self):
        if self.field:
            self._field_done(False, 0)
        if self.editor:
            self.editor.finish(False)
        self._end_placing()

    # -- links, shapes, notes and fields ---------------------------------

    def change_page(self, change, message) -> bool:
        """change(additions) does one step with the additions of the document."""
        return self._run(lambda: change(self.document.additions), message)

    def add_link(self, number, box, target):
        if target is not None:
            self.change_page(lambda additions: additions.add_link(number, box, target), tr("เพิ่มลิงก์แล้ว {}", undo_hint()))

    def remove_link(self, number, box):
        self.change_page(lambda additions: additions.remove_link(number, box), tr("ลบลิงก์แล้ว"))

    def offer_to_remove_link(self, page, link):
        corner = self.mapFromScene(page.mapRectToScene(QRectF(*_xywh(link[0])))).boundingRect().bottomLeft()
        link_menu(self, lambda: self.remove_link(page.number, link[0])).exec(self.viewport().mapToGlobal(corner))

    def remove_shape(self, number, shape):
        self.change_page(lambda additions: additions.remove_shape(number, shape), tr("ลบรูปทรงแล้ว"))

    def shape_at(self, page, pos):
        """The shape on top at a place of a page."""
        shapes = self.document.additions.shapes(page.number)
        return next((shape for shape in reversed(shapes) if shape.holds(pos.x(), pos.y())), None)

    def thing_under(self, point, look):
        """(page number, what is there) for a point of the window. look(page, place) answers None for nothing."""
        pos = self.mapToScene(point)
        page = self._page_at(pos)
        found = page and look(page, page.mapFromScene(pos))
        return (page.number, found) if found else None

    def fill_field(self, number, field, value):
        self.change_page(lambda additions: additions.fill(number, field, value), tr("กรอกแล้ว"))

    def open_field(self, page, field):
        """Let the person type in a field of a form."""
        self.commit()
        self.field = FieldEditor(self, page, field)
        self.field.finished.connect(self._field_done)
        self.editingChanged.emit(True)

    def _close_field(self) -> FieldEditor | None:
        field, self.field = self.field, None
        if field:
            field.hide()
            field.deleteLater()
        return field

    def _field_done(self, keep, step):
        done = self._close_field()
        self.setFocus()
        self.editingChanged.emit(False)
        number, field = done.page.number, done.field
        if keep and done.is_changed():
            self.fill_field(number, field, done.text())
        if step:
            self._open_field_beside(number, field, step)

    def _open_field_beside(self, number, field, step):
        """Go to the next field to type in on the page, or to the one before."""
        fields = sorted((other for other in self.document.additions.fields(number) if other.kind == FieldKind.TEXT),
                        key=lambda other: (round(other.box[1] / 6), other.box[0]))
        place = next((n for n, other in enumerate(fields) if other.xref == field.xref), None)
        if place is None or not 0 <= place + step < len(fields):
            return
        page, onto = self.pages[number], fields[place + step]
        self.ensureVisible(page.mapRectToScene(QRectF(*_xywh(onto.box))), 20, 40)
        self.open_field(page, onto)

    # -- placing a picture -----------------------------------------------

    def start_placing(self, image, done_message, kind=SIGNATURE):
        """Let image float over the page in view until the person puts it down."""
        self.commit()
        page = self.pages[self._current]
        width = min(0.3 * page.shown_size()[0], 0.3 * page.shown_size()[1] * image.width() / image.height())
        self.placement = Placement(page, image, width)
        self._placed_message, self._placed_kind = done_message, kind
        seen = self.mapToScene(self.viewport().rect()).boundingRect() & page.mapRectToScene(QRectF(0, 0, page.w, page.h))
        self.placement.center_on(page.mapFromScene(seen.center()))
        self.setFocus()
        self.placingChanged.emit(True)

    def put_picture(self, page, pos, image, width, kind, message, lift=False):
        """Put a picture with its middle at a place of a page. Without a width it gets a good size for a signature."""
        shown = page.shown_size()
        width = width or min(0.25 * shown[0], 0.12 * shown[1] * image.width() / image.height())
        height = width * image.height() / image.width()
        if page.rotation_ in (90, 270):
            width, height = height, width
        x, y = pos.x() - width / 2, pos.y() - height / 2
        done = self._run(lambda: self.document.add_signature(page.number, (x, y, x + width, y + height), picture_bytes(image),
                                                             page.rotation_, kind), message)
        added = self.document.signatures(page.number) if done and lift else []
        if added:
            self.lift(page.number, added[-1])

    def _end_placing(self):
        if self.placement:
            placement, self.placement = self.placement, None
            self.scene().removeItem(placement)
            lifted, self.lifted = self.lifted, None
            if lifted:
                self._draw_again(lifted[0])
            self.placingChanged.emit(False)

    def _drop_picture(self):
        page, box, image = self.placement.page, self.placement.page_rect(), self.placement.image
        untouched, lifted = not self.placement.changed, self.lifted
        self._end_placing()
        if not lifted:
            self._run(lambda: self.document.add_signature(page.number, box, picture_bytes(image), page.rotation_, self._placed_kind),
                      self._placed_message)
        elif page.number != lifted[0]:
            self._run(lambda: self.document.move_signature_to_page(*lifted, page.number, box, picture_bytes(image), page.rotation_),
                      _words_for(lifted[1]).moved)
        elif not untouched:
            self._run(lambda: self.document.move_signature(*lifted, box), _words_for(lifted[1]).moved)

    # -- moving a signature that is on a page --------------------------------

    def can_lift(self):
        usual = self.mode in (READ, SELECT) or bool(self.tool and self.tool.lifts_pictures)
        return usual and self.document.can_edit and not self.editor and not self.placement

    def lift(self, number, signature):
        """Take a signature off the page, so that it floats and can be moved, resized or removed."""
        self._float(number, signature)
        self.placingChanged.emit(True)

    def _float(self, number, signature):
        self.commit()
        self.choose(None)
        self.select(None)
        page = self.pages[number]
        picture, turned = self.document.signature_picture(signature)
        image = QImage.fromData(picture).transformed(QTransform().rotate(page.rotation_ - turned))
        x, y, w, h = _xywh(signature.box)
        self.placement = Placement(page, image, h if page.rotation_ in (90, 270) else w)
        self.placement.center_on(QPointF(x + w / 2, y + h / 2))
        self.lifted = number, signature
        self._draw_again(number)
        self.setFocus()

    def remove_lifted(self):
        lifted = self.lifted
        if lifted:
            self._end_placing()
            self.remove_signature(*lifted)

    def remove_signature(self, number, signature):
        self._run(lambda: self.document.remove_signature(number, signature), _words_for(signature).removed)

    def signature_under(self, point):
        """(page number, signature) under a point of the window, or None."""
        pos = self.mapToScene(point)
        page = self._page_at(pos)
        found = page and page.signature_at(page.mapFromScene(pos))
        return (page.number, found) if found else None

    def _lifted_from(self, page):
        return self.lifted[1] if self.lifted and self.lifted[0] == page.number else None

    def _draw_again(self, number):
        if number < len(self.pages) and self.pages[number].pix is not None:
            self.request_render(self.pages[number], self.pages[number].pix_scale)

    def _editor_done(self, keep):
        ed, self.editor = self.editor, None
        content, page, item = ed.content(), ed.page, ed.item
        self.scene().removeItem(ed)
        ed.deleteLater()
        self.editingChanged.emit(False)
        blank = not any(r.text.strip() for p in content for r in p)
        if isinstance(ed, CellEditor):
            if keep and content != ed.initial:
                self._keep_cell(ed, content)
        elif not keep or (blank and item is None) or (item is not None and content == ed.initial):
            self.select(self.selection if keep else None)
        elif blank:
            self._run(lambda: self.document.delete_text(page.number, item), tr("ลบข้อความแล้ว"))
        else:
            width, message = ed.wrap, tr("แก้ไขข้อความแล้ว") if item else tr("เพิ่มข้อความแล้ว")
            room = self._room(page, ed.origin, ed.direction)
            if not width and max(measure(self.cat, p) for p in content) > room:
                if item is None and room > 60:
                    width = room - 20
                else:
                    message = tr("ข้อความยาวเกินขอบหน้า ลองเลือกแบบทั้งย่อหน้า หรือกด Enter เพื่อขึ้นบรรทัดใหม่")
            lacking = missing_glyphs(self.cat, [r for p in content for r in p])
            if lacking:
                message = self._lacking_message(lacking)
            self._run(lambda: self.document.set_text(page.number, item, content, ed.origin, ed.direction,
                                                     width, ed.leading or None, ed.indent), message)

    @staticmethod
    def _lacking_message(lacking) -> str:
        return tr("ไม่มีฟอนต์ในเครื่องที่แสดง {} ได้ จะเห็นเป็นช่องสี่เหลี่ยม กด {} เพื่อเอาคืน", ' '.join(lacking[:8]), SYSTEM.undo_key)

    @staticmethod
    def _room(page, origin, direction):
        """Distance from origin to the edge of the page along the writing direction."""
        (x, y), (dx, dy) = origin, direction
        reach = [(page.w - x if dx > 0 else x) / abs(dx)] if abs(dx) > 0.01 else []
        reach += [(page.h - y if dy > 0 else y) / abs(dy)] if abs(dy) > 0.01 else []
        return min(reach)

    # -- files dropped on the window -------------------------------------

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.filesDropped.emit(paths)
