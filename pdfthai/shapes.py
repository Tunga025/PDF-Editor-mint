"""Simple shapes that the person draws on a page. They are PDF annotations, so they can be moved and removed again."""
from dataclasses import dataclass, replace
from enum import Enum
from uuid import uuid4

import pymupdf

MARK = "mint-shape-"    # the names of our shapes begin with this; those of other programs are left alone
_TYPES = (pymupdf.PDF_ANNOT_SQUARE, pymupdf.PDF_ANNOT_CIRCLE, pymupdf.PDF_ANNOT_LINE)
NEAR = 4                # points from an outline that still count as on it


class Kind(Enum):
    BOX = "box"
    OVAL = "oval"
    LINE = "line"
    ARROW = "arrow"

    @property
    def is_line(self) -> bool:
        return self in (Kind.LINE, Kind.ARROW)


@dataclass(frozen=True)
class Shape:
    kind: Kind
    start: tuple      # two corners, or the ends of a line, on the page before it is rotated
    end: tuple
    color: tuple      # red, green, blue
    width: float
    xref: int = 0

    @property
    def box(self) -> tuple:
        (x, y), (u, v) = self.start, self.end
        return min(x, u), min(y, v), max(x, u), max(y, v)

    def moved(self, dx, dy):
        return replace(self, start=(self.start[0] + dx, self.start[1] + dy), end=(self.end[0] + dx, self.end[1] + dy))

    def holds(self, x, y) -> bool:
        """Whether a click here means this shape."""
        if self.kind.is_line:
            return _distance((x, y), self.start, self.end) <= NEAR + self.width / 2
        x0, y0, x1, y1 = self.box
        return x0 - NEAR <= x <= x1 + NEAR and y0 - NEAR <= y <= y1 + NEAR


def _distance(point, start, end) -> float:
    """From a point to the nearest place of a line."""
    p, a, b = (pymupdf.Point(place) for place in (point, start, end))
    way = b - a
    length = way.x ** 2 + way.y ** 2
    part = min(1, max(0, ((p.x - a.x) * way.x + (p.y - a.y) * way.y) / length)) if length else 0
    return abs(p - (a + way * part))


FRAMED = (Kind.BOX, Kind.OVAL)


def add(page, shape):
    _DRAWERS[shape.kind](page, shape)


def _finish(note, shape):
    note.set_border(width=shape.width)
    note.set_colors(stroke=shape.color)
    if shape.kind in FRAMED:   # otherwise MuPDF makes the shape smaller by half its line
        half = shape.width / 2
        note.parent.parent.xref_set_key(note.xref, "RD", "null")
        note.set_rect(pymupdf.Rect(shape.box) + (-half, -half, half, half))
    note.update()
    note.parent.parent.xref_set_key(note.xref, "NM", f"({MARK}{uuid4().hex})")


def _draw_box(page, shape):
    _finish(page.add_rect_annot(pymupdf.Rect(shape.box)), shape)


def _draw_oval(page, shape):
    _finish(page.add_circle_annot(pymupdf.Rect(shape.box)), shape)


def _draw_line(page, shape):
    _finish(page.add_line_annot(shape.start, shape.end), shape)


def _draw_arrow(page, shape):
    note = page.add_line_annot(shape.start, shape.end)
    note.set_line_ends(pymupdf.PDF_ANNOT_LE_NONE, pymupdf.PDF_ANNOT_LE_OPEN_ARROW)
    _finish(note, shape)


_DRAWERS = {Kind.BOX: _draw_box, Kind.OVAL: _draw_oval, Kind.LINE: _draw_line, Kind.ARROW: _draw_arrow}


def _notes(page) -> list:
    return [note for note in page.annots(types=_TYPES) if note.info["id"].startswith(MARK)]


def read(page) -> list[Shape]:
    """The shapes of this program on a page, the one on top last."""
    return [_shape(note) for note in _notes(page)]


def _shape(note) -> Shape:
    width = max(0.1, note.border.get("width", 1))
    color = tuple(note.colors.get("stroke") or (0, 0, 0))
    if note.type[0] == pymupdf.PDF_ANNOT_LINE:
        kind = Kind.ARROW if note.line_ends and note.line_ends[1] else Kind.LINE
        start, end = note.vertices[:2]
        return Shape(kind, tuple(start), tuple(end), color, width, note.xref)
    kind = Kind.BOX if note.type[0] == pymupdf.PDF_ANNOT_SQUARE else Kind.OVAL
    outside = _margin(note)
    box = note.rect + (outside, outside, -outside, -outside)
    return Shape(kind, tuple(box.tl), tuple(box.br), color, width, note.xref)


def _margin(note) -> float:
    """How far the frame of an annotation lies outside the shape itself."""
    kind, value = note.parent.parent.xref_get_key(note.xref, "RD")
    return float(value.strip("[] ").split()[0]) if kind == "array" else 0.0


def remove(page, xref):
    for note in [note for note in _notes(page) if note.xref == xref]:
        page.delete_annot(note)
