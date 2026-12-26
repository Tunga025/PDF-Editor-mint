"""Tables on a page: where their cells are, and which cell comes next.

A PDF knows no tables, only lines and coloured areas. Every edge of these is a wall here, and a cell is a room that
walls close off on all sides. Coordinates are those of the page before it is turned.
"""
import math
from collections import defaultdict
from dataclasses import dataclass
from typing import NamedTuple

import pymupdf

from . import ruling
from .scans import enlarged, is_scan

THIN = 4.5          # points; a filled area that is no wider is a line
DASH_GAP = 4        # points between the dashes or dots of one line
UNCOLORED_ROW = 40  # points; the height of a row without colour between two that have some
SHORTEST = 5        # points; a wall that is shorter closes off nothing
SAME = 0.4          # points; walls that are so close together are one
SAME_IN_SCAN = 1.2
CORNER = 1.2        # points that may be missing where two walls meet
AWAY = 3            # points
SMALLEST = 6        # points; the sides of a cell
APART = 5           # points between neighbours in tables that have a gap between their cells
STRIPS = 60             # into how many the part of a page with boxes is cut
MOST_ROOMS = 400_000    # more walls than this belong to a drawing, such as a map
SCAN_SCALE = 2          # dots per point
LONGEST_LETTER = 24     # points
THICKEST_RULE = 3       # points
HUGGED = 1              # points between the ends of a text and those of the colour behind it, when that marks the text
MOST_AREAS = 2000       # with more of them the page has a drawing, and looking for text in each would take long


class Wall(NamedTuple):
    """A straight piece: at is its place across, start and end its extent."""
    at: float
    start: float
    end: float


class Cell(NamedTuple):
    """The inside of a cell, without its border."""
    x0: float
    y0: float
    x1: float
    y1: float

    def holds(self, x, y) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1

    def lies_in(self, other) -> bool:
        return other != self and other.holds(self.x0, self.y0) and other.holds(self.x1, self.y1)

    def inside(self) -> tuple:
        """The part of the cell that is so far from its border that the colour there is that of the cell."""
        away = min(AWAY, (self.x1 - self.x0) / 3, (self.y1 - self.y0) / 3)
        return self.x0 + away, self.y0 + away, self.x1 - away, self.y1 - away

    @property
    def area(self) -> float:
        return (self.x1 - self.x0) * (self.y1 - self.y0)

    def along(self, direction) -> tuple:
        """(start, top, end, bottom) as seen by someone who reads in this direction."""
        dx, dy = direction
        across = sorted(x * dx + y * dy for x, y in ((self.x0, self.y0), (self.x1, self.y1)))
        down = sorted(y * dx - x * dy for x, y in ((self.x0, self.y0), (self.x1, self.y1)))
        return across[0], down[0], across[1], down[1]


class Strips:
    """Boxes sorted into level strips of the page, to find those near a place without looking at all of them."""

    def __init__(self, boxes):
        self.first = min((box[1] for box in boxes), default=0)
        last = max((box[3] for box in boxes), default=0)
        self.high = max(1, (last - self.first) / STRIPS)
        self.strips = defaultdict(list)
        for number, box in enumerate(boxes):
            for strip in self._across(box[1], box[3]):
                self.strips[strip].append(number)

    def _across(self, top, bottom) -> range:
        return range(math.floor((top - self.first) / self.high), math.floor((bottom - self.first) / self.high) + 1)

    def near(self, box, away=0) -> list:
        """The numbers of the boxes that may touch this one, in order."""
        return sorted({number for strip in self._across(box[1] - away, box[3] + away) for number in self.strips.get(strip, ())})


@dataclass
class Table:
    """Cells that lie side by side, and the direction in which they are read."""
    cells: list
    direction: tuple = (1.0, 0.0)

    def in_order(self) -> list[Cell]:
        """Row by row, by the top edge of the cells."""
        places = {cell: cell.along(self.direction) for cell in self.cells}
        rows = []
        for cell in sorted(self.cells, key=lambda cell: places[cell][1]):
            if rows and places[cell][1] - places[rows[-1][0]][1] < SMALLEST / 2:
                rows[-1].append(cell)
            else:
                rows.append([cell])
        return [cell for row in rows for cell in sorted(row, key=lambda cell: places[cell][0])]

    def beside(self, cell, step) -> Cell | None:
        """The next cell (step 1) or the one before (-1)."""
        order = self.in_order()
        place = order.index(cell) + step
        return order[place] if 0 <= place < len(order) else None

    def below(self, cell) -> Cell | None:
        """The cell under the start of this one."""
        start, _, _, bottom = cell.along(self.direction)
        for other in self.in_order():
            left, top, right, _ = other.along(self.direction)
            if abs(top - bottom) <= APART and left - APART < start < right - APART:
                return other
        return None

    def column(self, cell) -> list[Cell]:
        """The other cells with the same sides, nearest first."""
        start, top, end, _ = cell.along(self.direction)
        same = [other for other in self.cells if other != cell and abs(other.along(self.direction)[0] - start) < 2
                and abs(other.along(self.direction)[2] - end) < 2]
        return sorted(same, key=lambda other: abs(other.along(self.direction)[1] - top))

    def row(self, cell) -> list[Cell]:
        """The other cells with the same top and bottom, nearest first."""
        start, top, _, bottom = cell.along(self.direction)
        same = [other for other in self.cells if other != cell and abs(other.along(self.direction)[1] - top) < 2
                and abs(other.along(self.direction)[3] - bottom) < 2]
        return sorted(same, key=lambda other: abs(other.along(self.direction)[0] - start))


def find(document, pno, direction) -> list[Table]:
    """The tables on a page."""
    with document.flat(pno) as page:
        lines, areas = _drawn_on(page)
    found = _tables(*lines, SAME)
    areas = _walls_around(_without_marks(areas, document.text_rows(pno)) if len(areas) <= MOST_AREAS else areas)
    if any(areas):
        # Colours alone also make a table, such as one with a grey row after each white one.
        level, upright = (a + b for a, b in zip(lines, areas))
        found = _better(found, [cells for cells in _tables(level, upright, SAME, UNCOLORED_ROW) if _is_grid(cells)])
    if not found and is_scan(document, pno):
        found = _tables_in_picture(document, pno)
    return [Table(cells, direction) for cells in found]


def _better(ruled, colored) -> list:
    """Of tables that were found in the same place, those with more cells."""
    for cells in colored:
        same = [table for table in ruled if any(_overlap(cell, other) for cell in cells for other in table)]
        if len(cells) > sum(map(len, same)):
            ruled = [table for table in ruled if table not in same] + [cells]
    return ruled


# -- walls ---------------------------------------------------------------------


def _drawn_on(page) -> tuple:
    """((level walls, upright walls) of the lines on a page, [box of every larger area])."""
    lines, areas = ([], []), []
    for drawing in page.get_cdrawings():
        half = (drawing.get("width") or 0) / 2 if "s" in drawing["type"] else 0
        if half:
            for a, b in (item[1:3] for item in drawing["items"] if item[0] == "l"):
                _add_line(lines, a, b, half)
        for box in _boxes_of(drawing["items"], with_polygons=not half):
            if half or min(box.width, box.height) <= THIN:
                _add_box(lines, box, half)
            else:
                areas.append(box)
    return lines, areas


def _boxes_of(items, with_polygons) -> list:
    """The rectangles in a drawing, if wanted with those that were filled as polygons."""
    boxes = [pymupdf.Rect(what) if kind == "re" else pymupdf.Quad(what).rect for kind, what, *_ in items if kind in ("re", "qu")]
    return boxes + [box for box in map(_box_of_corners, _polygons(items)) if box] if with_polygons else boxes


def _polygons(items) -> list:
    """The corners of every shape made of straight lines only."""
    shapes, end = [], None
    for kind, *what in items:
        if kind != "l":
            end = None
            continue
        a, b = what[:2]
        if a != end:
            shapes.append([a])
        shapes[-1].append(b)
        end = b
    return shapes


def _box_of_corners(corners) -> pymupdf.Rect | None:
    """The rectangle with these corners, None for any other shape."""
    xs, ys = [x for x, _ in corners], [y for _, y in corners]
    box = pymupdf.Rect(min(xs), min(ys), max(xs), max(ys))
    is_box = len({(round(x, 1), round(y, 1)) for x, y in corners}) == 4 and all(
        min(x - box.x0, box.x1 - x) < 0.1 and min(y - box.y0, box.y1 - y) < 0.1 for x, y in corners)
    return box if is_box else None


def _walls_around(boxes) -> tuple:
    walls = [], []
    for box in boxes:
        _add_box(walls, box, 0)
    return walls


def _without_marks(areas, rows) -> list:
    """The areas without those that mark text, as a highlighter does. In a cell there is some space beside the text."""
    texts = [(row["dir"], [char["bbox"] for span in row["spans"] for char in span["chars"] if char["bbox"]]) for row in rows]
    texts = [(direction, boxes, tuple(_around(boxes))) for direction, boxes in texts if boxes]

    strips = Strips([whole for *_, whole in texts])

    def is_mark(area):
        x0, y0, x1, y1 = area
        return any(a < x1 and x0 < c and b < y1 and y0 < d and _marks(area, direction, boxes)
                   for direction, boxes, (a, b, c, d) in map(texts.__getitem__, strips.near(area)))

    return [area for area in areas if not is_mark(area)]


def _around(boxes) -> pymupdf.Rect:
    return pymupdf.Rect(*(min(box[n] for box in boxes) for n in (0, 1)), *(max(box[n] for box in boxes) for n in (2, 3)))


def _marks(area, direction, boxes) -> bool:
    """Whether the letters of a line that lie on an area start and end where it does."""
    x0, y0, x1, y1 = area
    inside = [box for box in boxes if x0 <= (box[0] + box[2]) / 2 <= x1 and y0 <= (box[1] + box[3]) / 2 <= y1]
    if not inside:
        return False
    start, _, end, _ = Cell(*area).along(direction)
    first, _, last, _ = Cell(*_around(inside)).along(direction)
    return first - start < HUGGED and end - last < HUGGED


def _add_line(walls, a, b, half):
    level, upright = walls
    if abs(a[1] - b[1]) < 0.1 * abs(a[0] - b[0]) and abs(a[1] - b[1]) < 1:
        level += [Wall((a[1] + b[1]) / 2 + side, min(a[0], b[0]) - half, max(a[0], b[0]) + half) for side in {-half, half}]
    elif abs(a[0] - b[0]) < 0.1 * abs(a[1] - b[1]) and abs(a[0] - b[0]) < 1:
        upright += [Wall((a[0] + b[0]) / 2 + side, min(a[1], b[1]) - half, max(a[1], b[1]) + half) for side in {-half, half}]


def _add_box(walls, box, half):
    for a, b in ((box.tl, box.tr), (box.bl, box.br), (box.tl, box.bl), (box.tr, box.br)):
        _add_line(walls, a, b, half)


def _tables_in_picture(document, pno) -> list[list[Cell]]:
    """The tables of a scanned page. They are looked for as if the page were a sheet of paper, however large it is."""
    times = enlarged(document.doc[pno].rect)
    found = _tables(*_walls_in_picture(document, pno, SCAN_SCALE / times), SAME_IN_SCAN)
    return [[Cell(*(side * times for side in cell)) for cell in cells] for cells in found]


def _walls_in_picture(document, pno, scale) -> tuple:
    """The level and the upright walls, SCAN_SCALE dots of the picture taken as one point."""
    width, height, _, data = document.gray(pno, scale)
    dark = ruling.ink(data, ruling.dark_level(data))
    level, upright = [], []
    for box in ruling.ruled_lines(dark, width, height, LONGEST_LETTER * SCAN_SCALE, THICKEST_RULE * SCAN_SCALE):
        x0, y0, x1, y1 = (side / SCAN_SCALE for side in box)
        if x1 - x0 > y1 - y0:
            level += [Wall(y0, x0, x1), Wall(y1, x0, x1)]
        else:
            upright += [Wall(x0, y0, y1), Wall(x1, y0, y1)]
    return level, upright


def _joined(walls, same, gap=DASH_GAP) -> list[Wall]:
    """Walls in one line and close to each other made one, without the short ones."""
    levels, out = _merged_places([wall.at for wall in walls], same), []
    by_level = defaultdict(list)
    for wall in walls:
        by_level[levels[wall.at]].append((wall.start, wall.end))
    for at, pieces in by_level.items():
        pieces.sort()
        start, end = pieces[0]
        for a, b in pieces[1:]:
            if a - end > gap:
                out.append(Wall(at, start, end))
                start, end = a, b
            end = max(end, b)
        out.append(Wall(at, start, end))
    return [wall for wall in out if wall.end - wall.start >= SHORTEST]


def _merged_places(places, same) -> dict:
    """For every place the middle of the places close to it."""
    groups = []
    for place in sorted(set(places)):
        if groups and place - groups[-1][0] <= same:
            groups[-1].append(place)
        else:
            groups.append([place])
    return {place: (group[0] + group[-1]) / 2 for group in groups for place in group}


# -- rooms between walls -------------------------------------------------------


def _tables(level, upright, same, gap=DASH_GAP) -> list[list[Cell]]:
    """The cells between walls, those that belong together in one list."""
    level, upright = _joined(level, same), _joined(upright, same, gap)
    xs, ys = sorted({wall.at for wall in upright}), sorted({wall.at for wall in level})
    if len(xs) < 2 or len(ys) < 2 or len(xs) * len(ys) > MOST_ROOMS:
        return []
    closed_above, closed_left = _closed(level, ys, xs), _closed(upright, xs, ys)
    cells = [Cell(xs[a], ys[b], xs[c], ys[d]) for a, b, c, d in _rooms(closed_above, closed_left, len(xs) - 1, len(ys) - 1)]
    return _neighbours([cell for cell in cells if min(cell.x1 - cell.x0, cell.y1 - cell.y0) >= SMALLEST])


def _closed(walls, places, steps) -> set:
    """{(number of the place, number of the step)} wherever a wall stands."""
    number = {at: n for n, at in enumerate(places)}
    middles = [((a + b) / 2, n) for n, (a, b) in enumerate(zip(steps, steps[1:]))]
    return {(number[wall.at], n) for wall in walls for middle, n in middles
            if wall.start - CORNER < middle < wall.end + CORNER}


def _rooms(closed_above, closed_left, wide, high):
    """Yield (first column, first row, last wall, last wall) for every room that is closed all around."""
    seen = set()
    for start in ((column, row) for row in range(high) for column in range(wide)):
        if start in seen:
            continue
        room, todo = {start}, [start]
        while todo:
            column, row = todo.pop()
            for beside, is_closed in (((column - 1, row), (column, row) in closed_left),
                                      ((column + 1, row), (column + 1, row) in closed_left),
                                      ((column, row - 1), (row, column) in closed_above),
                                      ((column, row + 1), (row + 1, column) in closed_above)):
                if not is_closed and beside not in room and 0 <= beside[0] < wide and 0 <= beside[1] < high:
                    room.add(beside)
                    todo.append(beside)
        seen |= room
        columns, rows = [column for column, _ in room], [row for _, row in room]
        a, b, c, d = min(columns), min(rows), max(columns) + 1, max(rows) + 1
        if (all((a, row) in room and (c - 1, row) in room and (a, row) in closed_left and (c, row) in closed_left for row in range(b, d))
                and all((column, b) in room and (column, d - 1) in room and (b, column) in closed_above
                        and (d, column) in closed_above for column in range(a, c))):
            yield a, b, c, d


def _neighbours(cells) -> list[list[Cell]]:
    """Cells that touch, as lists. One that stands alone is a frame and no table."""
    strips = Strips(cells)
    near = {cell: [cells[number] for number in strips.near(cell, APART)] for cell in cells}
    around = {cell: min((other for other in near[cell] if cell.lies_in(other)), key=lambda other: other.area, default=None)
              for cell in cells}
    left, tables = set(cells), []
    while left:
        table = [left.pop()]
        for cell in table:
            beside = [other for other in near[cell] if other in left and around[cell] == around[other] and _touch(cell, other)]
            left.difference_update(beside)
            table += beside
        if len(table) > 1:
            tables.append(sorted(table))
    return tables


def _touch(a, b) -> bool:
    """Whether two cells lie side by side or one above the other."""
    beside = min(abs(a.x1 - b.x0), abs(b.x1 - a.x0)) <= APART and min(a.y1, b.y1) - max(a.y0, b.y0) > SMALLEST / 2
    above = min(abs(a.y1 - b.y0), abs(b.y1 - a.y0)) <= APART and min(a.x1, b.x1) - max(a.x0, b.x0) > SMALLEST / 2
    return beside or above


def _is_grid(cells) -> bool:
    return len({round(cell.x0) for cell in cells}) > 1 and len({round(cell.y0) for cell in cells}) > 1


def _overlap(a, b) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1
