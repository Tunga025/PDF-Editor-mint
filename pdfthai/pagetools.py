"""What the mouse does on a page while one of the smaller tools is chosen: links, shapes, notes, fields, stamps.

The page area knows only PageTool. Each tool says what pressing, dragging and releasing mean for it.
"""
from PySide6.QtCore import QDate, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QMenu

from .dates import long_date
from .forms import Kind as FieldKind
from .icons import icon
from .language import tr
from .messages import undo_hint
from .shapes import Kind, Shape
from .signatures import PICTURE
from .theme import DEEP

SMALLEST = 4            # points; a shorter drag counts as a click
FIELD_WASH, FIELD_EDGE = QColor(255, 196, 120, 70), QColor(240, 110, 10, 130)
MARK_INK, MARK_SIDE = "#1f3a93", 14.0   # the colour and size in points of a check mark


def _box(start, end) -> tuple:
    return min(start.x(), end.x()), min(start.y(), end.y()), max(start.x(), end.x()), max(start.y(), end.y())


def _rect(box) -> QRectF:
    x0, y0, x1, y1 = box
    return QRectF(x0, y0, x1 - x0, y1 - y0)


def _on_page(page, pos):
    """The place on the paper that is nearest to pos."""
    return type(pos)(min(max(pos.x(), 0), page.w), min(max(pos.y(), 0), page.h))


class PageTool:
    """A tool that does nothing. The others change what differs."""
    lifts_pictures = False      # whether a click on a signature or picture takes it up to move it
    types_text = False          # whether a click starts a new text

    def __init__(self, hint=""):
        self.hint = hint        # what to do now, in words for the person

    def press(self, view, page, pos):
        """The left button went down at a place of a page."""

    def drag(self, view, page, pos):
        """The mouse moved with the button down. The page is the one where it was pressed."""

    def release(self, view, page, pos):
        """The button went up."""

    def key(self, view, key) -> bool:
        """A key was pressed. True when the tool has used it."""
        return False

    def let_go(self):
        """The document has changed, so what the tool holds may be gone."""

    def cursor(self, view, page, pos):
        return Qt.CursorShape.CrossCursor

    def paint(self, painter, page):
        """Draw over a page what belongs to the tool."""


class LinkTool(PageTool):
    """Draw a frame around the place to click on; a click on a link offers to remove it."""

    def __init__(self, ask):
        """ask() gives a web address, the number of a page, or None."""
        super().__init__(tr("ลากกรอบรอบตรงที่จะให้คลิก คลิกลิงก์เดิมเพื่อลบ"))
        self._ask, self._start, self._end, self._number = ask, None, None, None

    def press(self, view, page, pos):
        self._number, self._start, self._end = page.number, pos, pos

    def drag(self, view, page, pos):
        self._end = _on_page(page, pos)
        page.update()

    def release(self, view, page, pos):
        box, self._number = _box(self._start, self._end), None
        page.update()
        if box[2] - box[0] >= SMALLEST and box[3] - box[1] >= SMALLEST:
            view.add_link(page.number, box, self._ask())
        elif page.link_at(pos):
            view.offer_to_remove_link(page, page.link_at(pos))

    def cursor(self, view, page, pos):
        return Qt.CursorShape.PointingHandCursor if page.link_at(pos) else Qt.CursorShape.CrossCursor

    def paint(self, painter, page):
        painter.setPen(QPen(FIELD_EDGE, 0))
        painter.setBrush(FIELD_WASH)
        for link in page.view.document.links(page.number):
            painter.drawRect(_rect(link[0]))
        if self._number == page.number:
            painter.setPen(QPen(QColor(DEEP), 0, Qt.PenStyle.DashLine))
            painter.drawRect(_rect(_box(self._start, self._end)))


class ShapeTool(PageTool):
    """Drag to draw. A shape that is there already can be dragged elsewhere, or removed with Delete."""

    def __init__(self, kind, color, width):
        super().__init__(tr("ลากบนหน้าเพื่อวาด คลิกรูปทรงเดิมเพื่อย้ายหรือกด Delete เพื่อลบ"))
        self.kind, self.color, self.width = kind, color, width
        self._start, self._draft, self._number = None, None, None
        self.held = None        # (page number, shape) that has been clicked

    def press(self, view, page, pos):
        found = view.shape_at(page, pos)
        self.held = (page.number, found) if found else None
        self._start, self._number, self._draft = pos, page.number, found
        view.redraw_pages()

    def drag(self, view, page, pos):
        pos = _on_page(page, pos)
        if self.held:
            step = pos - self._start
            self._draft = self.held[1].moved(step.x(), step.y())
        else:
            self._draft = Shape(self.kind, (self._start.x(), self._start.y()), (pos.x(), pos.y()), self.color, self.width)
        page.update()

    def release(self, view, page, pos):
        draft, self._draft = self._draft, None
        page.update()
        if draft is None or self.held and draft == self.held[1]:
            return
        if self.held:
            step = pos - self._start
            old, self.held = self.held[1], None
            view.change_page(lambda additions: additions.move_shape(page.number, old, (step.x(), step.y())), tr("ย้ายรูปทรงแล้ว"))
        elif max(draft.box[2] - draft.box[0], draft.box[3] - draft.box[1]) >= SMALLEST:
            view.change_page(lambda additions: additions.add_shape(page.number, draft), tr("วาดรูปทรงแล้ว {}", undo_hint()))

    def key(self, view, key):
        if not self.held or key not in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace, Qt.Key.Key_Escape):
            return False
        (number, shape), self.held = self.held, None
        if key == Qt.Key.Key_Escape:
            view.redraw_pages()
        else:
            view.remove_shape(number, shape)
        return True

    def let_go(self):
        self.held = self._draft = None

    def cursor(self, view, page, pos):
        return Qt.CursorShape.SizeAllCursor if view.shape_at(page, pos) else Qt.CursorShape.CrossCursor

    def paint(self, painter, page):
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.held and self.held[0] == page.number:
            painter.setPen(QPen(QColor(DEEP), 0, Qt.PenStyle.DashLine))
            painter.drawRect(_rect(self.held[1].box).adjusted(-4, -4, 4, 4))
        if self._draft and self._number == page.number:
            painter.setPen(QPen(QColor.fromRgbF(*self._draft.color), self._draft.width))
            _DRAWERS[self._draft.kind](painter, self._draft)


def _draw_line(painter, shape):
    (x, y), (u, v) = shape.start, shape.end
    painter.drawPolyline([_point(x, y), _point(u, v)])


def _draw_arrow(painter, shape):
    _draw_line(painter, shape)
    (x, y), (u, v) = shape.start, shape.end
    length = max(1.0, ((u - x) ** 2 + (v - y) ** 2) ** 0.5)
    back, side = 5 * shape.width / length, 3 * shape.width / length
    middle = u - (u - x) * back, v - (v - y) * back
    ends = [_point(middle[0] + sign * (v - y) * side, middle[1] - sign * (u - x) * side) for sign in (1, -1)]
    painter.drawPolyline([ends[0], _point(u, v), ends[1]])


def _point(x, y):
    return QRectF(x, y, 0, 0).topLeft()


_DRAWERS = {Kind.BOX: lambda painter, shape: painter.drawRect(_rect(shape.box)),
            Kind.OVAL: lambda painter, shape: painter.drawEllipse(_rect(shape.box)),
            Kind.LINE: _draw_line, Kind.ARROW: _draw_arrow}


class NoteTool(PageTool):
    """A click puts a note there, or opens the one that is there."""

    def __init__(self):
        super().__init__(tr("คลิกตรงที่จะแปะโน้ต คลิกโน้ตเดิมเพื่อแก้"))

    def release(self, view, page, pos):
        remark = page.remark_at(pos)
        if remark:
            view.remarkWanted.emit(page.number, remark)
        else:
            view.newRemarkWanted.emit(page.number, pos.x(), pos.y())

    def cursor(self, view, page, pos):
        return Qt.CursorShape.PointingHandCursor if page.remark_at(pos) else Qt.CursorShape.CrossCursor


class FillTool(PageTool):
    """A click opens the field of a form, or changes its check mark."""
    lifts_pictures = True

    def __init__(self):
        super().__init__(tr("คลิกช่องที่มีสีส้มแล้วพิมพ์ กด Tab เพื่อไปช่องถัดไป"))

    @staticmethod
    def _field_at(view, page, pos):
        return next((field for field in view.document.additions.fields(page.number) if field.holds(pos.x(), pos.y())), None)

    def release(self, view, page, pos):
        field = self._field_at(view, page, pos)
        if not field:
            view.edited.emit(tr("ตรงนี้ไม่มีช่องให้กรอก ใช้ พิมพ์ตรงไหนก็ได้ แทนได้"))
        else:
            _OPENERS[field.kind](view, page, field)

    def cursor(self, view, page, pos):
        return Qt.CursorShape.PointingHandCursor if self._field_at(view, page, pos) else Qt.CursorShape.ArrowCursor

    def paint(self, painter, page):
        painter.setPen(QPen(FIELD_EDGE, 0))
        painter.setBrush(FIELD_WASH)
        for field in page.view.document.additions.fields(page.number):
            painter.drawRect(_rect(field.box))


def _choose_from(view, page, field):
    menu = QMenu(view)
    for words in field.options:
        entry = menu.addAction(words.replace("&", "&&"), lambda words=words: view.fill_field(page.number, field, words))
        entry.setCheckable(True)
        entry.setChecked(words == field.value)
    corner = view.mapFromScene(page.mapRectToScene(_rect(field.box))).boundingRect().bottomLeft()
    menu.exec(view.viewport().mapToGlobal(corner))


_OPENERS = {FieldKind.TEXT: lambda view, page, field: view.open_field(page, field),
            FieldKind.CHECK: lambda view, page, field: view.fill_field(page.number, field, not field.checked),
            FieldKind.CHOICE: _choose_from}


class TypeTool(PageTool):
    """A click starts a new text there, which can have its first words already."""
    lifts_pictures = types_text = True

    def __init__(self, hint, first_words=lambda: ""):
        super().__init__(hint)
        self._first_words = first_words

    def press(self, view, page, pos):
        view.start_new(page, pos)
        words = self._first_words()
        if words:
            view.editor.insert_plain(words)

    def cursor(self, view, page, pos):
        return Qt.CursorShape.IBeamCursor


def date_tool() -> TypeTool:
    return TypeTool(tr("คลิกตรงที่จะใส่วันที่ของวันนี้ แล้วแก้ตัวเลขได้"), lambda: long_date(QDate.currentDate()))


class MarkTool(PageTool):
    """Every click puts a small check mark or cross."""
    lifts_pictures = True

    def __init__(self, name):
        super().__init__(tr("คลิกตรงที่จะใส่เครื่องหมาย คลิกเครื่องหมายเดิมเพื่อย้ายหรือลบ"))
        self._image = mark_picture(name)

    def release(self, view, page, pos):
        view.put_picture(page, pos, self._image, MARK_SIDE, PICTURE, tr("ใส่เครื่องหมายแล้ว {}", undo_hint()))


def mark_picture(name) -> QImage:
    """A check mark or a cross on a see-through square."""
    image = QImage(240, 240, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    path = QPainterPath()
    if name == "check":
        path.moveTo(38, 130)
        path.lineTo(96, 192)
        path.lineTo(204, 48)
    else:
        for start, end in (((52, 52), (188, 188)), ((188, 52), (52, 188))):
            path.moveTo(*start)
            path.lineTo(*end)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(MARK_INK), 30, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(path)
    painter.end()
    return image


class StampTool(PageTool):
    """A click puts the chosen signature there and leaves it in hand, to be moved or made larger."""
    lifts_pictures = True

    def __init__(self, chosen, kind, message):
        """chosen() gives the picture to put, or None."""
        super().__init__(tr("เลือกลายเซ็น แล้วคลิกตรงที่จะวาง"))
        self._chosen, self._kind, self._message = chosen, kind, message

    def release(self, view, page, pos):
        image = self._chosen()
        if image is None:
            view.edited.emit(tr("ยังไม่มีลายเซ็น กด เพิ่มรูปลายเซ็น ก่อน"))
        else:
            view.put_picture(page, pos, image, 0, self._kind, self._message, lift=True)


def link_menu(view, remove) -> QMenu:
    menu = QMenu(view)
    menu.addAction(icon("delete"), tr("ลบลิงก์"), remove)
    return menu
