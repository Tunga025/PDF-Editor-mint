"""Highlights on a page: PDF annotations, so other programs show them and can remove them too."""
from dataclasses import dataclass

import pymupdf

COVERED = 0.5     # a line counts as touched when this much of its height is
SMALLEST = 0.5    # points; what is left of a highlight below this size is dropped


@dataclass(frozen=True)
class Highlight:
    xref: int
    boxes: tuple     # one (x0, y0, x1, y1) for each line
    color: tuple

    def holds(self, x, y):
        return any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in self.boxes)


def read(page) -> list[Highlight]:
    """The highlights of a page, the one on top last."""
    return [Highlight(note.xref, _boxes(note), _color(note)) for note in _notes(page)]


def add(page, boxes, color):
    """Highlight the boxes. Older highlights give way, so that colours never mix."""
    clear(page, boxes)
    _draw(page, boxes, color)


def recolor(page, xref, color):
    for note in _notes(page, xref):
        note.set_colors(stroke=color)
        note.update()


def remove(page, xref):
    for note in _notes(page, xref):
        page.delete_annot(note)


def clear(page, boxes) -> bool:
    """Take the highlight off the lines in the boxes, and keep the rest of it. False when there was none."""
    return _take_off(page, boxes, _cut)


def erase(page, area):
    """Take off exactly what lies inside area, also when that is only a part of a line's height."""
    _take_off(page, [tuple(area)], _cut_exactly)


def _take_off(page, holes, cut) -> bool:
    found = False
    for old in read(page):
        left = _without(old.boxes, holes, cut)
        if left == list(old.boxes):
            continue
        found = True
        note = _notes(page, old.xref)[0]
        words, opacity = note.info, note.opacity
        page.delete_annot(note)
        if left:
            _draw(page, left, old.color, words, opacity)
    return found


def _notes(page, xref=None):
    return [note for note in page.annots(types=[pymupdf.PDF_ANNOT_HIGHLIGHT]) if xref in (None, note.xref)]


def _draw(page, boxes, color, words=None, opacity=-1):
    note = page.add_highlight_annot(quads=[pymupdf.Rect(box).quad for box in boxes])
    note.set_colors(stroke=color)
    if words:
        note.set_info(content=words["content"], title=words["title"], subject=words["subject"])
    note.update(opacity=opacity if 0 <= opacity < 1 else None)


def _color(note):
    """As red, green and blue. Other programs may have used gray or CMYK."""
    parts = tuple(note.colors.get("stroke") or (1, 1, 0))
    if len(parts) == 1:
        return parts * 3
    if len(parts) == 4:
        cyan, magenta, yellow, black = parts
        return tuple((1 - ink) * (1 - black) for ink in (cyan, magenta, yellow))
    return parts


def _boxes(note):
    corners = note.vertices or []
    if len(corners) < 4:
        return (tuple(note.rect),)
    quads = (corners[n:n + 4] for n in range(0, len(corners) - 3, 4))
    return tuple((min(x for x, _ in quad), min(y for _, y in quad), max(x for x, _ in quad), max(y for _, y in quad))
                 for quad in quads)


def _without(boxes, holes, cut):
    """What is left of the boxes when the holes are cut out of them."""
    for hole in holes:
        boxes = [part for box in boxes for part in cut(box, hole)]
    return list(boxes)


def _cut(box, hole):
    """Cut a hole out of one line: the parts before and after it."""
    x0, y0, x1, y1 = box
    wide = min(x1, hole[2]) - max(x0, hole[0])
    high = min(y1, hole[3]) - max(y0, hole[1])
    if wide <= 0 or high <= 0:
        return [box]
    if high >= COVERED * min(y1 - y0, hole[3] - hole[1]):
        parts = [(x0, y0, hole[0], y1), (hole[2], y0, x1, y1)]
    elif y1 - y0 > 3 * (x1 - x0) and wide >= COVERED * (x1 - x0):  # a line that runs down the page
        parts = [(x0, y0, x1, hole[1]), (x0, hole[3], x1, y1)]
    else:
        return [box]  # only grazed, by the line above or below
    return _worth_keeping(parts)


def _cut_exactly(box, hole):
    """The parts of a box above, below, before and after a hole."""
    x0, y0, x1, y1 = box
    left, top, right, bottom = max(x0, hole[0]), max(y0, hole[1]), min(x1, hole[2]), min(y1, hole[3])
    if left >= right or top >= bottom:
        return [box]
    return _worth_keeping([(x0, y0, x1, top), (x0, bottom, x1, y1), (x0, top, left, bottom), (right, top, x1, bottom)])


def _worth_keeping(parts):
    return [p for p in parts if p[2] - p[0] > SMALLEST and p[3] - p[1] > SMALLEST]
