"""The page area: shows pages and handles selecting, typing, moving and erasing."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QImage, QPainter, QPen, QPixmap,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTransform)
from PySide6.QtWidgets import (QGraphicsItem, QGraphicsObject, QGraphicsRectItem, QGraphicsScene,
                               QGraphicsTextItem, QGraphicsView)

from .writer import Run, measure

GAP = 18
SELECT, TEXT, ERASE = "select", "text", "erase"
ACCENT = QColor("#c8452f")
FINE = 20       # text is laid out this much larger and scaled down, for exact sizes
FAMILY, BOLD, ITALIC, SIZE = (QTextCharFormat.Property.UserProperty + i for i in range(1, 5))

_registered = {}


def screen_font(cat, family, bold, italic, size) -> QFont:
    face = cat.face(family, bold, italic)
    if face.path not in _registered:
        fid = QFontDatabase.addApplicationFont(face.path)
        names = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        _registered[face.path] = names[min(face.index, len(names) - 1)] if names else family
    font = QFont([_registered[face.path], "Sarabun", "Tahoma"])
    font.setPixelSize(max(1, round(size * FINE)))
    font.setBold(bold)
    font.setItalic(italic)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def char_format(cat, run: Run) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setFont(screen_font(cat, run.family, run.bold, run.italic, run.size))
    f.setForeground(QBrush(QColor.fromRgbF(*run.color)))
    f.setProperty(FAMILY, run.family)
    f.setProperty(BOLD, run.bold)
    f.setProperty(ITALIC, run.italic)
    f.setProperty(SIZE, float(run.size))
    return f


def format_run(f: QTextCharFormat, text: str) -> Run:
    c = f.foreground().color()
    return Run(text, f.property(FAMILY) or "Sarabun", float(f.property(SIZE) or 16),
               (c.redF(), c.greenF(), c.blueF()), bool(f.property(BOLD)), bool(f.property(ITALIC)))


class Editor(QGraphicsTextItem):
    """The box the person types in. It sits on the page exactly over the text."""
    finished = Signal(bool)
    moved = Signal()

    def __init__(self, cat, paragraphs, style, origin, direction, width, leading, indent, background):
        super().__init__()
        self.cat, self.origin, self.direction, self.wrap = cat, origin, direction, width
        self.leading, self.indent, self.background = leading, indent, background
        self._done = False
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
        doc = self.document()
        doc.setDocumentMargin(0)
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        block = QTextBlockFormat()
        if leading:
            block.setLineHeight(leading * FINE, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        for i, runs in enumerate(paragraphs or [[]]):
            first = QTextBlockFormat(block)
            first.setTextIndent(indent * FINE if i == 0 else 0)
            if i:
                cursor.insertBlock(first)
            else:
                cursor.setBlockFormat(first)
            cursor.setBlockCharFormat(char_format(cat, runs[0] if runs else style))
            for r in runs:
                cursor.insertText(r.text, char_format(cat, r))
        cursor.endEditBlock()
        doc.clearUndoRedoStacks()
        self.setTextWidth(width * FINE if width else -1)
        cursor = QTextCursor(doc)
        if not any(runs for runs in paragraphs or []):
            cursor.setCharFormat(char_format(cat, style))
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.setTextCursor(cursor)
        self._place()
        doc.contentsChanged.connect(self._place)
        self.initial = self.content()

    def _place(self):
        """Keep the first baseline at origin whatever the font size is."""
        layout = self.document().firstBlock().layout()
        base = layout.position().y() + (layout.lineAt(0).y() + layout.lineAt(0).ascent() if layout.lineCount() else 0)
        dx, dy = self.direction
        t = QTransform(dx, dy, -dy, dx, self.origin[0], self.origin[1])
        t.scale(1 / FINE, 1 / FINE)
        t.translate(0, -base)
        self.setTransform(t)

    def content(self) -> list:
        out = []
        block = self.document().begin()
        while block.isValid():
            runs = []
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid():
                    runs.append(format_run(frag.charFormat(), frag.text().replace("\u2028", " ")))
                it += 1
            out.append(runs)
            block = block.next()
        while len(out) > 1 and not any(r.text.strip() for r in out[-1]):
            out.pop()
        return out

    def style(self) -> Run:
        cursor = self.textCursor()
        return format_run(cursor.charFormat(), "")

    def apply(self, **change):
        """Restyle the selected text, or everything when nothing is selected."""
        cursor = self.textCursor()
        whole = not cursor.hasSelection()
        spot = QTextCursor(cursor)
        work = QTextCursor(self.document())
        a, b = (0, self.document().characterCount() - 1) if whole else (cursor.selectionStart(), cursor.selectionEnd())
        work.beginEditBlock()
        from dataclasses import replace
        for pos in range(a, b):
            work.setPosition(pos)
            work.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
            work.setCharFormat(char_format(self.cat, replace(format_run(work.charFormat(), ""), **change)))
        work.endEditBlock()
        new = char_format(self.cat, replace(format_run(spot.charFormat(), ""), **change))
        spot.setCharFormat(new)
        self.setTextCursor(spot)
        self._place()
        self.setFocus()

    def boundingRect(self):
        return super().boundingRect().adjusted(-4 * FINE, -2 * FINE, 4 * FINE, 2 * FINE)

    def paint(self, painter, option, widget=None):
        r = self.boundingRect()
        painter.fillRect(r, self.background)
        pen = QPen(ACCENT, 0)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawRect(r)
        option.state &= ~option.state.State_HasFocus
        super().paint(painter, option, widget)

    def finish(self, keep):
        if not self._done:
            self._done = True
            self.finished.emit(keep)

    def insert_plain(self, text):
        cursor = self.textCursor()
        cursor.insertText(text.replace("\r\n", "\n"), cursor.charFormat())

    def keyPressEvent(self, event):
        from PySide6.QtGui import QGuiApplication, QKeySequence
        if event.key() == Qt.Key.Key_Escape:
            self.finish(False)
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.finish(True)
        elif event.matches(QKeySequence.StandardKey.Paste):
            # Plain text only: text copied from the web would bring foreign fonts along.
            self.insert_plain(QGuiApplication.clipboard().text())
        else:
            super().keyPressEvent(event)

    def dropEvent(self, event):
        event.ignore()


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
        return QRectF(-3, -3, self.w + 6, self.h + 6)

    def paint(self, painter, option, widget=None):
        page = QRectF(0, 0, self.w, self.h)
        painter.fillRect(page, Qt.GlobalColor.white)
        scale = min(self.view.pixel_scale(), math.sqrt(40e6 / max(1, self.w * self.h)))
        if self.pix is None or abs(self.pix_scale - scale) > 1e-6:
            self.view.request_render(self, scale)
        if self.pix is not None:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(page, self.pix, QRectF(self.pix.rect()))
        pen = QPen(QColor("#b9c1cb"), 0)
        painter.setPen(pen)
        painter.drawRect(page)
        if self.view.editor:
            return
        if self.hover and self.view.mode == SELECT:
            painter.setPen(QPen(QColor("#5b7fa6"), 0))
            painter.setBrush(QColor(91, 127, 166, 28))
            painter.drawRect(QRectF(*_xywh(self.hover.bbox)).adjusted(-2, -1, 2, 1))
        sel = self.view.selection
        if sel and sel[0] == self.number:
            painter.setPen(QPen(ACCENT, 0))
            painter.setBrush(QColor(200, 69, 47, 24))
            painter.drawRect(QRectF(*_xywh(sel[1].bbox)).adjusted(-2, -1, 2, 1))

    def text_at(self, pos):
        if self.items is None:
            self.items = self.view.document.text_items(self.number, self.view.paragraphs)
        hits = [i for i in self.items if QRectF(*_xywh(i.bbox)).adjusted(-1, 0, 1, 0).contains(pos)]
        # Tight Thai lines overlap: take the one whose middle is nearest.
        return min(hits, key=lambda i: _distance(i, pos), default=None)

    def hoverMoveEvent(self, event):
        if self.view.mode == SELECT and not self.view.editor:
            found = self.text_at(event.pos())
            if found is not self.hover:
                self.hover = found
                self.update()
            self.setCursor(Qt.CursorShape.PointingHandCursor if found else Qt.CursorShape.ArrowCursor)
        else:
            self.setCursor(Qt.CursorShape.IBeamCursor if self.view.mode == TEXT else
                           Qt.CursorShape.CrossCursor if self.view.mode == ERASE else Qt.CursorShape.ArrowCursor)

    def hoverLeaveEvent(self, event):
        self.hover = None
        self.update()


def _xywh(b):
    return b[0], b[1], b[2] - b[0], b[3] - b[1]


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

    def __init__(self, catalogue):
        super().__init__()
        self.cat, self.document, self.pages = catalogue, None, []
        self.mode, self.paragraphs, self.selection, self.editor = SELECT, False, None, None
        self.new_style = Run("")
        self.zoom, self._current = 1.0, 0
        self._queue, self._drag = [], None
        self._timer = QTimer(self, singleShot=True, interval=0)
        self._timer.timeout.connect(self._render_next)
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QColor("#dfe4ea"))
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setAcceptDrops(True)
        self.verticalScrollBar().valueChanged.connect(self._find_current)

    # -- showing pages ---------------------------------------------------

    def show_document(self, document, keep_place=False):
        place = self.verticalScrollBar().value()
        self.editor = self.selection = self._drag = None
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
        self.setSceneRect(-widest / 2 - GAP, 0, widest + 2 * GAP, y)
        self.set_zoom(self.zoom)
        self.verticalScrollBar().setValue(place if keep_place else 0)
        self.selectionChanged.emit()
        self._find_current()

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
            w, h, stride, data = self.document.render(page.number, page.wanted)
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
        self.zoom = min(6.0, max(0.1, zoom))
        s = self.zoom * 96 / 72
        self.setTransform(QTransform.fromScale(s, s))
        self.zoomChanged.emit(self.zoom)
        self._find_current()

    def fit_width(self):
        if self.pages:
            self.set_zoom((self.viewport().width() - 4) / self.sceneRect().width() * 72 / 96)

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

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.set_zoom(self.zoom * (1.1 if event.angleDelta().y() > 0 else 1 / 1.1))
        else:
            super().wheelEvent(event)

    # -- modes and selection ---------------------------------------------

    def set_mode(self, mode):
        self.commit()
        self.mode = mode
        self.select(None)

    def set_paragraphs(self, on):
        self.commit()
        self.paragraphs = on
        for p in self.pages:
            p.items = p.hover = None
        self.select(None)

    def select(self, selection):
        self.selection = selection
        for p in self.pages:
            p.update()
        self.selectionChanged.emit()

    def _page_at(self, scene_pos):
        return next((p for p in self.pages if QRectF(0, 0, p.w, p.h).contains(p.mapFromScene(scene_pos))), None)

    def mousePressEvent(self, event):
        pos = self.mapToScene(event.position().toPoint())
        if self.editor:
            if self.editor.contains(self.editor.mapFromScene(pos)):
                return super().mousePressEvent(event)
            typing_new = self.mode == TEXT
            self.commit()
            if typing_new:
                return
        page = self._page_at(pos)
        if event.button() != Qt.MouseButton.LeftButton or not page:
            self.select(None)
            return super().mousePressEvent(event)
        here = page.mapFromScene(pos)
        if self.mode == TEXT:
            self.start_new(page, here)
        elif self.mode == ERASE:
            band = QGraphicsRectItem(page)
            band.setPen(QPen(ACCENT, 0, Qt.PenStyle.DashLine))
            band.setBrush(QColor(255, 255, 255, 190))
            self._drag = (page, here, band)
        else:
            found = page.text_at(here)
            self.select((page.number, found) if found else None)
            if found:
                self._drag = (page, here, None)

    def mouseMoveEvent(self, event):
        if not self._drag:
            return super().mouseMoveEvent(event)
        page, start, ghost = self._drag
        here = page.mapFromScene(self.mapToScene(event.position().toPoint()))
        if self.mode == ERASE:
            ghost.setRect(QRectF(start, here).normalized().intersected(QRectF(0, 0, page.w, page.h)))
            return
        step = here - start
        if ghost is None and (step.manhattanLength() * self.transform().m11() < 6):
            return
        if ghost is None:
            box = QRectF(*_xywh(self.selection[1].bbox)).adjusted(-2, -1, 2, 1)
            ghost = QGraphicsRectItem(box, page)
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
        if not self._drag:
            return super().mouseReleaseEvent(event)
        page, _, ghost = self._drag
        self._drag = None
        if ghost is None:
            return
        rect, step = ghost.rect(), ghost.pos()
        self.scene().removeItem(ghost)
        if self.mode == ERASE:
            if rect.width() > 2 and rect.height() > 2:
                color = self._background(page, (rect.left(), rect.top(), rect.right(), rect.bottom()))
                self._run(lambda: self.document.erase_area(
                    page.number, (rect.left(), rect.top(), rect.right(), rect.bottom()),
                    (color.redF(), color.greenF(), color.blueF())), "ลบพื้นที่แล้ว")
        else:
            item = self.selection[1]
            o = (item.origin[0] + step.x(), item.origin[1] + step.y())
            self._run(lambda: self._rewrite(page.number, item, item.paragraphs, o), "ย้ายข้อความแล้ว")

    def mouseDoubleClickEvent(self, event):
        if self.editor:
            return super().mouseDoubleClickEvent(event)
        if self.mode == SELECT and self.selection:
            self._drag = None
            self.edit_selection()

    def keyPressEvent(self, event):
        if self.editor:
            return super().keyPressEvent(event)
        if self.selection and event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selection()
        elif self.selection and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2):
            self.edit_selection()
        elif event.key() == Qt.Key.Key_Escape:
            self.select(None)
        else:
            super().keyPressEvent(event)

    # -- editing ---------------------------------------------------------

    def _run(self, action, message):
        try:
            action()
        except Exception as error:
            self.show_document(self.document, True)
            self.failed.emit(str(error))
            return False
        self.show_document(self.document, True)
        self.edited.emit(message)
        return True

    def _rewrite(self, number, item, paragraphs, origin):
        self.document.set_text(number, item, paragraphs, origin, item.direction, item.width, item.leading, item.indent)

    def delete_selection(self):
        if self.selection and not self.editor:
            number, item = self.selection
            self._run(lambda: self.document.delete_text(number, item), "ลบข้อความแล้ว")

    def restyle_selection(self, **change):
        from dataclasses import replace
        number, item = self.selection
        paras = [[replace(r, **change) for r in p] for p in item.paragraphs]
        if self._run(lambda: self._rewrite(number, item, paras, item.origin), "เปลี่ยนรูปแบบแล้ว"):
            page = self.pages[number]
            items = self.document.text_items(number, self.paragraphs)
            page.items = items
            near = min(items, default=None, key=lambda i: math.dist(i.origin, item.origin))
            self.select((number, near) if near else None)

    def _background(self, page, box):
        """The page colour around box, so that covering it does not leave a patch."""
        x0, y0, x1, y1 = box
        clip = (max(0, x0 - 3), max(0, y0 - 3), min(page.w, x1 + 3), min(page.h, y1 + 3))
        w, h, stride, data = self.document.render(page.number, 1.0, clip)
        if w < 1 or h < 1:
            return QColor("white")
        count = {}
        for x, y in [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for x in (0, w - 1) for y in range(h)]:
            c = data[y * stride + x * 3:y * stride + x * 3 + 3]
            count[c] = count.get(c, 0) + 1
        return QColor(*max(count, key=count.get))

    def edit_selection(self):
        number, item = self.selection
        page = self.pages[number]
        self._open_editor(page, item, item.paragraphs, item.lines[0][0], item.origin, item.direction,
                          item.width, item.leading if len(item.lines) > 1 else 0, item.indent,
                          self._background(page, item.bbox))

    def start_new(self, page, pos):
        a = math.radians(-page.rotation_)
        direction = (round(math.cos(a)) + 0.0, round(math.sin(a)) + 0.0)
        self._open_editor(page, None, [], self.new_style, (pos.x(), pos.y()), direction, 0, 0, 0,
                          QColor(255, 255, 255, 215))

    def _open_editor(self, page, item, paragraphs, style, origin, direction, width, leading, indent, background):
        self.editor = Editor(self.cat, paragraphs, style, origin, direction, width, leading, indent, background)
        self.editor.page, self.editor.item = page, item
        self.editor.setParentItem(page)
        self.editor.finished.connect(self._editor_done)
        self.setFocus()
        self.editor.setFocus()
        page.update()
        self.editor.document().cursorPositionChanged.connect(self.selectionChanged)
        self.editingChanged.emit(True)
        self.selectionChanged.emit()

    def commit(self):
        """Put what has been typed into the PDF."""
        if self.editor:
            self.editor.finish(True)

    def cancel(self):
        if self.editor:
            self.editor.finish(False)

    def _editor_done(self, keep):
        ed, self.editor = self.editor, None
        content, page, item = ed.content(), ed.page, ed.item
        self.scene().removeItem(ed)
        ed.deleteLater()
        self.editingChanged.emit(False)
        blank = not any(r.text.strip() for p in content for r in p)
        if not keep or (blank and item is None) or (item is not None and content == ed.initial):
            self.select(self.selection if keep else None)
        elif blank:
            self._run(lambda: self.document.delete_text(page.number, item), "ลบข้อความแล้ว")
        else:
            width, message = ed.wrap, "แก้ไขข้อความแล้ว" if item else "เพิ่มข้อความแล้ว"
            room = self._room(page, ed.origin, ed.direction)
            if not width and max(measure(self.cat, p) for p in content) > room:
                if item is None and room > 60:
                    width = room - 20
                else:
                    message = "ข้อความยาวเกินขอบหน้า ลองเลือกแบบทั้งย่อหน้า หรือกด Enter เพื่อขึ้นบรรทัดใหม่"
            self._run(lambda: self.document.set_text(page.number, item, content, ed.origin, ed.direction,
                                                     width, ed.leading or None, ed.indent), message)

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
