"""Moving the lines of a paragraph: to the left, the middle or the right, and closer together or farther apart."""
import math
from enum import Enum

from .textitem import TextItem, Unit

SAME = 0.5          # points; a smaller step is not worth a change
SINGLE = 1.2        # from one baseline to the next with a spacing of 1, as a part of the size
WIDE_ENOUGH = 0.6   # a paragraph that takes this part of the text's width has its own edges
LEAST, MOST = 0.8, 4.0


class Align(Enum):
    LEFT = 0.0       # the part of the spare room that goes before a line
    CENTER = 0.5
    RIGHT = 1.0


def lines_of(document, pno, item) -> list[TextItem]:
    """The lines of the paragraph that a word, line or paragraph belongs to, from the top."""
    every = document.text_items(pno, Unit.LINE)
    known = _arranged(document, pno, item, every)
    if known:
        return known
    whole = next((paragraph for paragraph in document.text_items(pno, Unit.PARAGRAPH) if _holds(paragraph, item)), item)
    lines = [line for line in every if _holds(whole, line)]
    return sorted(lines, key=lambda line: _down(line.origin, line.direction))


def _down(place, direction) -> float:
    """How far down a place lies for text written in a direction."""
    return -place[0] * direction[1] + place[1] * direction[0]


def _arranged(document, pno, item, every) -> list[TextItem]:
    """The lines that were arranged together before. By their looks alone, centred lines or lines
    far apart would each be a paragraph."""
    for page, places in reversed(document.arranged):
        lines = [next((line for line in every if math.dist(line.origin, place) < 1), None) for place in places]
        if page == pno and None not in lines and any(_holds(line, item) for line in lines):
            return lines
    return []


def _holds(outer, inner) -> bool:
    x, y = (inner.bbox[0] + inner.bbox[2]) / 2, (inner.bbox[1] + inner.bbox[3]) / 2
    own = {(round(a, 1), round(b, 1)) for strip in outer.strips for a, b in strip.origins}
    first = [(round(a, 1), round(b, 1)) for strip in inner.strips for a, b in strip.origins]
    inside = outer.bbox[0] - 1 <= x <= outer.bbox[2] + 1 and outer.bbox[1] - 1 <= y <= outer.bbox[3] + 1
    return outer.direction == inner.direction and outer.note == inner.note and inside and (not first or not own.isdisjoint(first))


def _stretch(line) -> tuple:
    """Where a line starts and ends along the direction in which it is written."""
    if line.strips:
        return min(strip.start for strip in line.strips), max(strip.end for strip in line.strips)
    dx, dy = line.direction
    ends = [x * dx + y * dy for x in line.bbox[::2] for y in line.bbox[1::2]]
    return min(ends), max(ends)


def _edges(document, pno, lines) -> tuple:
    """Between which edges the lines are aligned: their own when they are wide, or else those of all text on the page."""
    own = [_stretch(line) for line in lines]
    every = [_stretch(line) for line in document.text_items(pno, Unit.LINE) if line.direction == lines[0].direction]
    first, last = min(start for start, _ in own), max(end for _, end in own)
    left, right = min(start for start, _ in every), max(end for _, end in every)
    if len(lines) > 1 and last - first >= WIDE_ENOUGH * (right - left):
        return first, last
    return left, right


def alignment(document, pno, item) -> Align:
    """How the paragraph of item is aligned now."""
    lines = lines_of(document, pno, item)
    if not lines:
        return Align.LEFT
    left, right = _edges(document, pno, lines)
    away = {align: max(abs(start - left - align.value * (right - left - (end - start))) for start, end in map(_stretch, lines))
            for align in Align}
    return min(Align, key=lambda align: (round(away[align]), align.value))


def align(document, pno, item, wanted: Align) -> bool:
    """Move each line of the paragraph of item. False when all lie there already."""
    lines = lines_of(document, pno, item)
    if not lines:
        return False
    left, right = _edges(document, pno, lines)
    dx, dy = item.direction
    steps = [(line, left + wanted.value * (right - left - (end - start)) - start)
             for line, (start, end) in ((line, _stretch(line)) for line in lines)]
    return _move(document, pno, [(line, (step * dx, step * dy)) for line, step in steps])


def _downs(lines) -> list[float]:
    return [_down(line.origin, line.direction) for line in lines]


def _size(lines) -> float:
    return max(run.size for line in lines for runs in line.lines for run in runs)


def spacing(document, pno, item) -> float | None:
    """The space between the lines of a paragraph, 1 for single. None for a single line."""
    lines = lines_of(document, pno, item)
    if len(lines) < 2:
        return None
    downs = _downs(lines)
    return round((downs[-1] - downs[0]) / (len(lines) - 1) / (SINGLE * _size(lines)), 1)


def space(document, pno, item, wanted) -> bool:
    """Give the lines of a paragraph another distance. The first one stays."""
    lines = lines_of(document, pno, item)
    if len(lines) < 2:
        return False
    dx, dy = item.direction
    downs, step = _downs(lines), wanted * SINGLE * _size(lines)
    moves = [(line, downs[0] + number * step - down) for number, (line, down) in enumerate(zip(lines, downs))]
    moves = [(line, (-by * dy, by * dx)) for line, by in moves]
    grows = step * (len(lines) - 1) > downs[-1] - downs[0]
    return _move(document, pno, moves[::-1] if grows else moves)  # so that no line lies on another on the way


def _move(document, pno, moves) -> bool:
    needed = [(line, shift) for line, shift in moves if math.hypot(*shift) > SAME]
    if not needed:
        return False
    with document.change():
        for line, shift in needed:
            document.move_line(pno, line, shift)
    places = [(line.origin[0] + shift[0], line.origin[1] + shift[1]) if math.hypot(*shift) > SAME
              else line.origin for line, shift in moves]
    document.arranged.append((pno, sorted(places, key=lambda place: _down(place, moves[0][0].direction))))
    return True
