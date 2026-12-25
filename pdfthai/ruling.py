"""Finding ruled lines, such as those of tables, in the picture of a page.

A picture here is width * height bytes, one for each dot, row by row. Python's own
searches and slices do the counting, because the program has no library for pictures.
"""
from collections import defaultdict
from typing import NamedTuple

DARK, LIGHT = b"\x00", b"\xff"


class Box(NamedTuple):
    """A rectangle of dots; the last column and the last row are not part of it."""
    x0: int
    y0: int
    x1: int
    y1: int


def dark_level(dots) -> int:
    """The grey that best divides ink from paper (Otsu's method)."""
    counts = [dots.count(level) for level in range(256)]
    total, weighed = len(dots), sum(level * n for level, n in enumerate(counts))
    best, level_found, below, weighed_below = -1.0, 127, 0, 0
    for level, n in enumerate(counts):
        below += n
        weighed_below += level * n
        above = total - below
        if not below or not above:
            continue
        apart = below * above * (weighed_below / below - (weighed - weighed_below) / above) ** 2
        if apart > best:
            best, level_found = apart, level
    return level_found


def ink(dots, level) -> bytes:
    """The picture with every dot either DARK or LIGHT."""
    return bytes(dots).translate(DARK * (level + 1) + LIGHT * (255 - level))


def ruled_lines(dark, width, height, longest_letter, thickest) -> list[Box]:
    """Thin straight strokes that are longer than any part of a letter. dark is what ink() gives."""
    across = [Box(a, y, b, y + 1) for y in range(height) for a, b in _runs(dark[y * width:(y + 1) * width], longest_letter)]
    down = [Box(x, a, x + 1, b) for x in range(width) for a, b in _runs(dark[x::width], longest_letter)]
    return [*_thin(across, thickest, lambda box: (box.y0, box.x0, box.x1)),
            *_thin(down, thickest, lambda box: (box.x0, box.y0, box.y1))]


def _runs(row, least):
    """Where at least so many dark dots lie side by side."""
    wanted, end = DARK * least, 0
    while (start := row.find(wanted, end)) >= 0:
        end = row.find(LIGHT, start)
        end = len(row) if end < 0 else end
        yield start, end


def _thin(strokes, thickest, place) -> list[Box]:
    """Leave out the strokes that together make a filled area. place gives (level, start, end) of a stroke."""
    levels = defaultdict(list)
    for box in strokes:
        level, start, end = place(box)
        levels[level].append((start, end))
    return [box for box in strokes if _thickness(levels, *place(box), thickest) <= thickest]


def _thickness(levels, level, start, end, enough) -> int:
    """How many strokes lie on top of each other at the middle of this one, counted until there are enough."""
    middle, count = (start + end) // 2, 1
    for step in (-1, 1):
        beside = level + step
        while count <= enough and any(a <= middle < b for a, b in levels.get(beside, ())):
            count += 1
            beside += step
    return count


def erase(dots, width, height, boxes, margin, paper) -> bytearray:
    """The picture without what lies in boxes and in a margin across them."""
    out = bytearray(dots)
    for box in boxes:
        flat = box.x1 - box.x0 > box.y1 - box.y0
        beside, above = (0, margin) if flat else (margin, 0)
        x0, x1 = max(0, box.x0 - beside), min(width, box.x1 + beside)
        for y in range(max(0, box.y0 - above), min(height, box.y1 + above)):
            out[y * width + x0:y * width + x1] = bytes([paper]) * (x1 - x0)
    return out


def joined(strokes, area) -> list[Box]:
    """The parts of ruled lines inside an area, with strokes that touch each other made one."""
    out = []
    for stroke in strokes:
        part = Box(max(stroke.x0, area.x0), max(stroke.y0, area.y0), min(stroke.x1, area.x1), min(stroke.y1, area.y1))
        if part.x0 >= part.x1 or part.y0 >= part.y1:
            continue
        flat = stroke.x1 - stroke.x0 > stroke.y1 - stroke.y0
        for n, (other, lies) in enumerate(out):
            if lies == flat and part.x0 <= other.x1 and other.x0 <= part.x1 and part.y0 <= other.y1 and other.y0 <= part.y1:
                out[n] = Box(min(part.x0, other.x0), min(part.y0, other.y0), max(part.x1, other.x1), max(part.y1, other.y1)), lies
                break
        else:
            out.append((part, flat))
    return [box for box, _ in out]
